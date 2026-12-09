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
    whose handshake address has no \\0FML2\\0 marker is a VANILLA connection. With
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
    """A STRICT reader: reading past the end raises, it does not return empty.

    That distinction is the whole reason this class exists. Java's decoder threw
    IndexOutOfBoundsException on CatServer; a permissive Python reader would
    slice to an empty string and report success, and we would have shipped a
    broken bot that the fake server called healthy.
    """

    def __init__(self, d):
        self.b, self.i = d, 0

    def _need(self, n: int) -> None:
        if self.i + n > len(self.b):
            raise IndexError(f"Index {self.i + n} out of bounds for length {len(self.b)}")

    def varint(self):
        v, self.i = read_vn(self.b, self.i)
        return v

    def string(self, mx=0x8000):
        n = self.varint()
        self._need(n)
        s = self.b[self.i:self.i + n]
        self.i += n
        return s.decode("utf-8", "replace")

    def byte(self):
        self._need(1)
        v = self.b[self.i]
        self.i += 1
        return v

    def fixed(self, n: int) -> bytes:
        self._need(n)
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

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
            # MATCH THE REAL SERVER'S RULE, NOT A LOOSER ONE.
            # NetworkHooks.getFMLVersion splits the address on \0 and compares
            # the SECOND field with NETVERSION ("FML2"). A marker of "FML" alone
            # is NOT a Forge client to a 1.16.5 server -- it is a connection
            # claiming an unknown version, and the server skips the handshake.
            # When this check was `b"FML" in addr`, the fake server accepted a
            # marker the real one ignores, so the bot passed locally and logged
            # in un-negotiated in CI. A test that is looser than the thing it
            # stands in for is worse than no test.
            # addr is BYTES here (decoded later), so split on bytes and compare
            # with bytes. Comparing bytes to str is how this check silently threw
            # TypeError and made every connection vanish instead of failing a
            # named assertion.
            parts = addr.split(b"\0")
            self.vanilla = not (len(parts) >= 2 and parts[1] == b"FML2")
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

            # --- THE PLAY PHASE, DECODED STRICTLY -----------------------
            # THIS IS THE POINT OF THE WHOLE FAKE SERVER.
            # The 11:05 runs on CatServer and Arclight died with
            #   DecoderException: IndexOutOfBoundsException: Index 5 out of bounds
            # which is the server reading PAST the end of a packet we sent, and
            # then kicking us. A fake server that only says "login success" can
            # never catch that. This one reads every play packet for a window,
            # decodes it with a strict reader, and NAMES the packet that is
            # malformed -- in two seconds, locally, without a runner round trip.
            if self.srv.expect_settings:
                # A real server puts the player somewhere before he can move:
                # Player Position And Look (0x34), f64 x,y,z, f32 yaw,pitch,
                # i8 flags, VarInt teleport id. Without this the bot waits for a
                # position it never gets and sends nothing to decode -- which is
                # exactly what happened the first time this window was tried.
                # THE SPAWN BURST. A real 1.16.5 server sends the whole spawn
                # area right after login -- hundreds of Map Chunk / Light
                # packets, some of them large enough to be compressed. That
                # storm is the one thing the fake server was NOT reproducing,
                # and it is the most likely place a bot loses framing.
                try:
                    import zlib as _z
                    for k in range(200):
                        # 0x20 Map Chunk, 0x21 Update Light, 0x26 Chunk Bulk:
                        # the ids a real server uses for terrain. The BODY does
                        # not matter to the client's framing (it is buffered),
                        # only the LENGTH does -- so vary it, including past the
                        # compression threshold of 256 bytes.
                        cid = (0x20, 0x21, 0x26)[k % 3]
                        n = 64 + (k * 37) % 9000
                        self.send(cid, bytes(n))
                except Exception as exc:  # noqa: BLE001
                    self.srv.log("burst", f"failed: {exc}")
                self.send(0x34, struct.pack(">ddd", 0.5, 4.0, 0.5)
                          + struct.pack(">ff", 0.0, 0.0) + b"\x00" + vn(1))
                self._decode_play_window(float(self.srv.expect_seconds))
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

    # Serverbound play packet ids for protocol 754, and how to read each body.
    # Taken from the same table the bot sends with, which is the point: if the
    # bot changes a packet, this decoder fails on the next line instead of the
    # server failing on the runner.
    PLAY_DECODERS = {
        0x00: ("teleport_confirm", ("varint",)),
        0x03: ("chat", ("string:256",)),
        0x05: ("client_settings", ("string:16", "byte", "varint", "byte", "byte", "varint")),
        0x12: ("position", ("f64", "f64", "f64", "bool")),
        0x13: ("position_look", ("f64", "f64", "f64", "f32", "f32", "bool")),
        0x14: ("look", ("f32", "f32", "bool")),
        0x1B: ("block_dig", ("varint", "u64", "byte")),
        0x2C: ("arm_animation", ("varint",)),
        0x2E: ("block_place", ("varint", "u64", "varint", "f32", "f32", "f32", "bool")),
    }

    def _read_field(self, r: Reader, spec: str) -> None:
        if spec == "varint":
            r.varint()
        elif spec == "byte":
            r.byte()
        elif spec.startswith("string:"):
            r.string(int(spec.split(":")[1]))
        elif spec in ("f64", "u64"):
            r.fixed(8)
        elif spec == "f32":
            r.fixed(4)
        elif spec == "bool":
            r.byte()
        else:
            raise ValueError(f"unknown field spec {spec}")

    def _decode_play_window(self, seconds: float) -> None:
        """Read play packets for `seconds`, decode each, name the bad one.

        A packet that decodes but leaves trailing bytes is ALSO bad: the server
        reads exactly the fields it knows and then either ignores the rest or
        fails on the next read, which is how a 1-byte error becomes
        IndexOutOfBounds two packets later.
        """
        end = time.time() + seconds
        seen: dict[str, int] = {}
        while time.time() < end:
            try:
                pid, body = self.read_packet()
            except (EOFError, ConnectionResetError, OSError):
                self.srv.log("play window", f"client gone after {sum(seen.values())} packets")
                return
            except Exception as exc:  # noqa: BLE001
                self.srv.log("play BAD", f"could not frame a packet: {exc}")
                self.srv.bad_settings += 1
                return
            name, specs = self.PLAY_DECODERS.get(pid, (f"unknown_0x{pid:02x}", ()))
            try:
                r = Reader(body)
                for spec in specs:
                    self._read_field(r, spec)
                if specs and r.remaining():
                    raise ValueError(f"{r.remaining()} trailing byte(s)")
            except Exception as exc:  # noqa: BLE001
                self.srv.log("play BAD",
                             f"{name} (0x{pid:02x}, {len(body)}B): "
                             f"{type(exc).__name__}: {exc} -- THIS is the packet "
                             f"the real server threw IndexOutOfBounds on")
                self.srv.bad_settings += 1
                continue
            seen[name] = seen.get(name, 0) + 1
        self.srv.log("play window", ", ".join(f"{k}x{v}" for k, v in sorted(seen.items())))

    def _decode_client_settings(self, pid: int, body: bytes) -> None:
        """Read Client Settings exactly as the 1.16.5 server reads it.

        locale(String) viewDistance(Byte) chatMode(VarInt) chatColors(Bool)
        displayedSkinParts(UnsignedByte) mainHand(VarInt)

        Deliberately strict: every read is bounds-checked by Reader, so a short
        or mis-ordered body raises instead of silently passing. That is what
        turns "the bots died somewhere after login" into a named field.
        """
        if pid != 0x05:
            raise ValueError(f"expected Client Settings 0x05, got 0x{pid:02x}")
        r = Reader(body)
        r.string(16)        # locale
        r.byte()            # view distance (signed byte)
        r.varint()          # chat mode
        r.byte()            # chat colours (bool)
        r.byte()            # displayed skin parts (unsigned)
        r.varint()          # main hand
        if r.remaining() != 0:
            raise ValueError(f"{r.remaining()} trailing byte(s) after 6 fields")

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
    def __init__(self, port, channels, registries, hold, expect_settings=False,
                 expect_seconds=0.0):
        self.port, self.channels, self.registries, self.hold = port, channels, registries, hold
        self.mods = ["forge", "minecraft", "supplementaries", "selene", "roadstuff"]
        self.joined = 0
        # When set, the connection decodes the first PLAY packet strictly. This
        # is off by default so the existing handshake tests measure the
        # handshake; it is turned on by the test that checks client settings.
        self.expect_settings = expect_settings
        self.expect_seconds = expect_seconds
        self.bad_settings = 0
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
        out = {"joined": self.joined, "bad_settings": self.bad_settings,
               "events": self.events[-40:]}
        print(json.dumps(out, indent=2))
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=25568)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--hold", type=float, default=3)
    ap.add_argument("--expect-settings", action="store_true",
                    help="decode every PLAY packet strictly and name the bad one")
    ap.add_argument("--expect-seconds", type=float, default=8.0,
                    help="how long to decode play packets (with --expect-settings)")
    ap.add_argument("--channels", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    channels = CHANNELS_DEFAULT
    if a.channels:
        channels = {c: "1" for c in a.channels.split(",")}
    srv = Server(a.port, channels, REGISTRIES_DEFAULT, a.hold, a.expect_settings,
                 a.expect_seconds)
    out = srv.serve(a.seconds)
    if a.report:
        with open(a.report, "w") as f:
            json.dump(out, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
