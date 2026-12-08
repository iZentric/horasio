#!/usr/bin/env python3
"""A fake Forge 1.16.5 server, strict about the FML handshake.

WHY
---
tools/ci/fml_handshake.py implements the mod-list negotiation from the Forge
source. Without a server that behaves like Forge, the only way to find out
whether it is right is to spend five minutes on a CI run and read a log -- and
that is exactly how this project lost a day to bot bugs. This server says no in a
sentence instead.

It reproduces the two decisions Forge makes, both read from the 1.16.x source:

  * `NetworkFilters` / `NetworkRegistry.listRejectedVanillaMods`: a connection
    whose handshake address has no \\0FML\\0 marker is a VANILLA connection. With
    channel mods present it is rejected with the exact message Forge prints.
  * `FMLHandshakeHandler.handleClientModListOnServer`:
    `NetworkRegistry.validateServerChannels(clientChannels)` -- every channel the
    server published must come back with a version the server accepts. Here the
    accepted versions are the ones the server published: that is what
    `NetworkRegistry.acceptMissingOr(version)` reduces to for a client that
    claims the same version.

So: vanilla -> rejected; wrong channel version -> "mismatched mod list"; correct
echo -> S2CRegistry for each registry, each acknowledged, then Login Success.

Usage:
  python3 tools/ci/fake_fml_server.py --port 25568 --channels roadstuff:roadstuff_channel,supplementaries:network
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import threading
import time
import zlib

FML_CHANNEL = "fml:handshake"
CHANNELS_DEFAULT = {
    "roadstuff:roadstuff_channel": "1",
    "selene:network": "1",
    "supplementaries:network": "1",
}
REGISTRIES_DEFAULT = ["minecraft:blocks", "minecraft:items", "minecraft:entity_types"]


def vn(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_vn(buf: bytes, i: int = 0) -> tuple[int, int]:
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n, i


def pack_str(s: str) -> bytes:
    b = s.encode()
    return vn(len(b)) + b


class Reader:
    def __init__(self, d):
        self.b, self.i = d, 0

    def varint(self):
        v, self.i = read_vn(self.b, self.i)
        return v

    def string(self, mx=0x8000):
        n = self.varint()
        s = self.b[self.i:self.i + n]
        self.i += n
        return s.decode("utf-8", "replace")

    def remaining(self):
        return len(self.b) - self.i


class Conn:
    def __init__(self, sock, srv):
        self.sock, self.srv = sock, srv
        self.buf = b""
        self.vanilla = None
        self.name = None
        self.pending: list[tuple[int, bytes]] = []
        self.acked = 0

    def send(self, pid, body):
        raw = vn(pid) + body
        self.sock.sendall(vn(len(raw)) + raw)

    def recv_exact(self, n):
        while len(self.buf) < n:
            c = self.sock.recv(65536)
            if not c:
                raise EOFError
            self.buf += c
        o, self.buf = self.buf[:n], self.buf[n:]
        return o

    def read_packet(self):
        n = 0
        sh = 0
        while True:
            b = self.recv_exact(1)[0]
            n |= (b & 0x7F) << sh
            sh += 7
            if not b & 0x80:
                break
        data = self.recv_exact(n)
        pid, off = read_vn(data, 0)
        return pid, data[off:]

    def run(self):
        try:
            self.sock.settimeout(30)
            pid, body = self.read_packet()
            if pid != 0:
                raise ValueError("expected handshake")
            _p, i = read_vn(body, 0)
            alen, i = read_vn(body, i)
            addr = body[i:i + alen]
            i += alen
            nxt = body[i + 2]
            self.vanilla = b"FML" not in addr
            if nxt != 2:
                self.sock.close()
                return
            pid, body = self.read_packet()
            r = Reader(body)
            self.name = r.string(16)

            # --- Forge's vanilla check -----------------------------------
            if self.vanilla and self.srv.channels:
                names = ",".join(self.srv.channels)
                self.srv.log("rejected vanilla", f"{self.name}: channels [{names}]")
                reason = json.dumps({"text": "This server has mods that require Forge to be "
                                             "installed on the client. Contact your server admin "
                                             "for more details."})
                self.send(0x00, pack_str(reason))
                return

            # --- S2CModList ----------------------------------------------
            b = bytearray()
            b += vn(len(self.srv.mods))
            for m in self.srv.mods:
                b += pack_str(m)
            b += vn(len(self.srv.channels))
            for k, v in self.srv.channels.items():
                b += pack_str(k) + pack_str(v)
            b += vn(len(self.srv.registries))
            for rname in self.srv.registries:
                b += pack_str(rname)
            self._fml(1, bytes(b))   # S2CModList, index 0 (id 1, per NetworkInitialization)
            self.srv.log("sent S2CModList", f"{len(self.srv.mods)} mods, {len(self.srv.channels)} channels")

            # wait for the client's reply
            pid, body = self.read_packet()
            if pid != 0x04:
                self.srv.log("bad", f"expected custom payload, got 0x{pid:02x}")
                return
            r = Reader(body)
            chan = r.string(0x8000)
            idx = r.varint()
            msg = r.varint()
            if chan != FML_CHANNEL or msg != 2:
                self.srv.log("bad", f"channel {chan} msg {msg}")
                return
            nmods = r.varint()
            theirs = [r.string(16) for _ in range(nmods)]
            nch = r.varint()
            tch = {}
            for _ in range(nch):
                k = r.string(0x8000)
                tch[k] = r.string(0x100)
            self.srv.log("C2SModListReply", f"{len(theirs)} mods, {len(tch)} channels")

            # --- validateServerChannels ----------------------------------
            bad = [k for k in self.srv.channels if tch.get(k) != self.srv.channels[k]]
            if bad:
                self.srv.log("mismatched mod list", ",".join(bad))
                reason = json.dumps({"text": "Connection closed - mismatched mod channel list"})
                self.send(0x00, pack_str(reason))
                return
            self.srv.log("mod list accepted", f"{self.name}")

            # --- one S2CRegistry per registry, each acknowledged ---------
            for i, rname in enumerate(self.srv.registries):
                self._fml(3, pack_str(rname) + vn(0), extra_index=i + 3)  # S2CRegistry (id 3)
                pid, body = self.read_packet()
                rr = Reader(body)
                rr.string(0x8000)          # channel
                aix = rr.varint()          # ack index
                amsg = rr.varint()
                if amsg != 99:   # C2SAcknowledge
                    self.srv.log("bad", f"expected C2SAcknowledge, got msg {amsg}")
                    return
                self.acked += 1
                self.srv.log("C2SAcknowledge", f"registry {rname}")

            # --- Login Success ------------------------------------------
            self.send(0x02, pack_str("00000000-0000-0000-0000-000000000000") + pack_str(self.name))
            self.srv.log("LOGIN SUCCESS", self.name)
            self.srv.joined += 1
            # hold the socket open briefly so the client can see it was accepted
            time.sleep(float(self.srv.hold))
        except (EOFError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception as exc:  # noqa: BLE001
            self.srv.log("error", f"{type(exc).__name__}: {exc}")
        finally:
            try:
                self.sock.close()
            except OSError:
                pass

    def _fml(self, msg_id: int, payload: bytes, extra_index: int | None = None) -> None:
        """Wrap a FML message in a login custom payload.

        Layout: channel(String), index(VarInt), message_id(VarInt), payload.
        `LoginIndexedMessage` gives every message an index; the client answers
        with the same index in C2SAcknowledge.
        """
        idx = 0 if extra_index is None else extra_index
        body = pack_str(FML_CHANNEL) + vn(idx) + vn(msg_id) + payload
        self.send(0x04, body)


class Server:
    def __init__(self, port, channels, registries, hold):
        self.port, self.channels, self.registries, self.hold = port, channels, registries, hold
        self.mods = ["forge", "minecraft", "supplementaries", "selene", "roadstuff"]
        self.joined = 0
        self.events: list[str] = []
        self.lock = threading.Lock()

    def log(self, kind, detail=""):
        with self.lock:
            self.events.append(f"{kind}: {detail}")
        print(f"  [{kind}] {detail}", flush=True)

    def serve(self, seconds):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(16)
        s.settimeout(0.5)
        print(f"fake FML server on {self.port}: {len(self.channels)} channels", flush=True)
        end = time.time() + seconds
        while time.time() < end:
            try:
                cs, _ = s.accept()
            except socket.timeout:
                continue
            threading.Thread(target=Conn(cs, self).run, daemon=True).start()
        time.sleep(1.0)
        out = {"joined": self.joined, "events": self.events[-40:]}
        print(json.dumps(out, indent=2))
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=25568)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--hold", type=float, default=3)
    ap.add_argument("--channels", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    channels = CHANNELS_DEFAULT
    if a.channels:
        channels = {c: "1" for c in a.channels.split(",")}
    srv = Server(a.port, channels, REGISTRIES_DEFAULT, a.hold)
    out = srv.serve(a.seconds)
    if a.report:
        with open(a.report, "w") as f:
            json.dump(out, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
