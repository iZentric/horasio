#!/usr/bin/env python3
"""Speak Forge's FML handshake, so a bot can join a modded 1.16.5 server.

WHY THIS EXISTS
---------------
Every bot on the market sends a vanilla handshake, and a Forge server with
channel mods rejects it:
    Channels [roadstuff:roadstuff_channel, selene:network,
              supplementaries:network] rejected vanilla connections
    Disconnecting VANILLA connection attempt: This server has mods that require
    Forge to be installed on the client.
That is not a plugin, not a bug and not something a proxy can fix: Forge asks the
client to prove it knows the mod list, and a client that cannot is vanilla.

WHAT FORGE ACTUALLY ASKS FOR (read in the 1.16.x source, not remembered)
-----------------------------------------------------------------------
`NetworkRegistry.listRejectedVanillaMods` sends the literal string ACCEPTVANILLA
("ALLOWVANILLA 💓💓💓") as the incoming version and asks every registered channel
`acceptVanilla` / `tryClientVersionOnServer`. A channel answers yes only if the mod
registered it with `NetworkRegistry.newSimpleChannel(..., NetworkRegistry.acceptMissingOr(...))`
-- i.e. the channel MUST accept a missing client. Most mods do not.

Then `FMLHandshakeHandler.handleClientModListOnServer` validates the reply with
`NetworkRegistry.validateServerChannels(...)`, and on a mismatch:
    "Terminating connection with client, mismatched mod list"
So the reply has to carry the server's own channel names with versions the
server's predicate accepts. The safest version string a server-side predicate
accepts is the one the server publishes in S2CModList -- we echo it back.

The sequence, over the login-state custom payload packet (0x04):
    S2C S2CModList      <- server: mods, channels+versions, registries
    C2S C2SModListReply -> we send: same mods, same channels+versions, no registries
    S2C S2CRegistry     <- per registry, one at a time
    C2S C2SAcknowledge  -> we acknowledge each
    ... S2CConfigData, more registries ...
    then the normal Login Success and the play state.

WHAT THIS DOES NOT DO
---------------------
It does not register the mods' blocks and items client-side (that is the mod
jars' job on a real client). So a bot that gets through the handshake can join
and stand in the world, but it will not understand custom blocks. For measuring
what a server costs under many players -- ticks, RAM, CPU -- that is enough, and
it is the only thing this file claims.

Usage:
  python3 tools/ci/fml_handshake.py --host 127.0.0.1 --port 25565 --probe
Writes a JSON verdict. Exit 0 if the handshake completed.
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import time
import zlib

PROTOCOL = 754
LOGIN_CUSTOM_PAYLOAD = 0x04
LOGIN_SUCCESS = 0x02
LOGIN_DISCONNECT = 0x00
LOGIN_SET_COMPRESSION = 0x03

# FML's channel for the handshake itself
FML_CHANNEL = "fml:handshake"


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
    b = s.encode("utf-8")
    return vn(len(b)) + b


class Reader:
    """Buffer that knows how to read Minecraft's primitives."""

    def __init__(self, data: bytes = b""):
        self.b = data
        self.i = 0

    def remaining(self) -> int:
        return len(self.b) - self.i

    def varint(self) -> int:
        v, self.i = read_vn(self.b, self.i)
        return v

    def string(self, maxlen: int = 0x100) -> str:
        n = self.varint()
        s = self.b[self.i:self.i + n]
        self.i += n
        return s.decode("utf-8", "replace")

    def byte(self) -> int:
        v = self.b[self.i]
        self.i += 1
        return v


def resource_location(r: Reader) -> str:
    return r.string(0x8000)


class ForgeClient:
    def __init__(self, host: str, port: int, name: str, password_hint: str = ""):
        self.host, self.port, self.name = host, port, name
        self.sock: socket.socket | None = None
        self.threshold: int | None = None
        self.buf = b""
        self.log: list[dict] = []
        self.server_mods: list[str] = []
        self.server_channels: dict[str, str] = {}
        self.server_registries: list[str] = []

    # ---------- framing ----------
    def send(self, pid: int, body: bytes) -> None:
        raw = vn(pid) + body
        if self.threshold is None:
            self.sock.sendall(vn(len(raw)) + raw)
        else:
            if len(raw) >= self.threshold:
                comp = zlib.compress(raw)
                out = vn(len(raw)) + comp
            else:
                out = vn(0) + raw
            self.sock.sendall(vn(len(out)) + out)

    def _recv_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_packet(self) -> tuple[int, bytes]:
        length = 0
        shift = 0
        while True:
            b = self._recv_exact(1)[0]
            length |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        data = self._recv_exact(length)
        if self.threshold is not None:
            dlen, off = read_vn(data, 0)
            body = data[off:]
            if dlen:
                body = zlib.decompress(body)
        else:
            body = data
        pid, off = read_vn(body, 0)
        return pid, body[off:]

    # ---------- flow ----------
    def note(self, step: str, detail: str = "") -> None:
        self.log.append({"t": round(time.time() % 100000, 2), "step": step,
                         "detail": detail[:300]})
        print(f"  {step}: {detail[:200]}", flush=True)

    def connect(self) -> None:
        self.sock = socket.create_connection((self.host, self.port), timeout=30)
        self.sock.settimeout(30)
        # The handshake address carries the \0FML\0 marker: without it Forge does
        # not even start the mod negotiation and disconnects as "VANILLA".
        hs = vn(PROTOCOL) + pack_str(self.host + "\0FML2\0") + struct.pack(">H", self.port) + vn(2)
        self.send(0x00, hs)
        self.send(0x00, pack_str(self.name))
        self.note("handshake", 'address carries \\0FML2\\0')

    def handle_modlist(self, body: bytes) -> None:
        r = Reader(body)
        n = r.varint()
        self.server_mods = [r.string() for _ in range(n)]
        n = r.varint()
        self.server_channels = {}
        for _ in range(n):
            key = resource_location(r)
            ver = r.string()
            self.server_channels[key] = ver
        n = r.varint()
        self.server_registries = [resource_location(r) for _ in range(n)]
        self.note("S2CModList",
                  f"{len(self.server_mods)} mods, {len(self.server_channels)} channels, "
                  f"{len(self.server_registries)} registries")
        self.note("channels", ", ".join(f"{k}={v}" for k, v in list(self.server_channels.items())[:4]))
        self.send_modlist_reply()

    def send_modlist_reply(self) -> None:
        """C2SModListReply: echo the server's own mods and channel versions.

        Echoing the server's versions is not laziness, it is the only answer that
        satisfies `validateServerChannels`: the server compares our version with
        its own predicate, and its own published version is by definition one it
        accepts. A real client computes this from the jars it has; a bot has none,
        and pretending to have a different version would be rejected.
        """
        body = bytearray()
        body += vn(len(self.server_mods))
        for m in self.server_mods:
            body += pack_str(m)
        body += vn(len(self.server_channels))
        for k, v in self.server_channels.items():
            body += pack_str(k) + pack_str(v)
        body += vn(0)  # registries we claim to have hashes for: none
        # The envelope: channel, index, message id, payload -- in that order.
        # This file sent the payload without them at first, and the server read
        # the first field of our mod list as a message id ("msg 5"). The index is
        # the index of the S2CModList we are answering (0 for the first one).
        self.send(LOGIN_CUSTOM_PAYLOAD,
                  pack_str(FML_CHANNEL) + vn(0) + vn(2) + bytes(body))
        self.note("C2SModListReply",
                  f"echoed {len(self.server_mods)} mods and {len(self.server_channels)} channel versions")

    def acknowledge(self, index: int) -> None:
        # C2SAcknowledge has an empty body; the login-indexed wrapper adds the index.
        # C2SAcknowledge is message id 99 on this channel (NetworkInitialization).
        self.send(LOGIN_CUSTOM_PAYLOAD, pack_str(FML_CHANNEL) + vn(index) + vn(99) + vn(index))
        self.note("C2SAcknowledge", f"index {index}")

    def run(self, seconds: float = 45) -> dict:
        self.connect()
        end = time.time() + seconds
        got_modlist = False
        while time.time() < end:
            try:
                pid, body = self.read_packet()
            except socket.timeout:
                self.note("timeout", "no packet")
                break
            except EOFError:
                self.note("closed", "server closed the connection")
                break
            if pid == LOGIN_SET_COMPRESSION:
                self.threshold, _ = read_vn(body, 0)
                self.note("SetCompression", f"threshold {self.threshold}")
            elif pid == LOGIN_CUSTOM_PAYLOAD:
                r = Reader(body)
                chan = resource_location(r)
                if chan != FML_CHANNEL:
                    self.note("payload", f"channel {chan} (ignored)")
                    continue
                # index (varint), then the FML message id (varint)
                idx = r.varint()
                msg = r.varint()
                # Message ids: check NetworkInitialization, not the enum order.
                # C2SAcknowledge=99, S2CModList=1, C2SModListReply=2,
                # S2CRegistry=3, S2CConfigData=4.
                if msg == 1:      # S2CModList
                    got_modlist = True
                    self.handle_modlist(body[r.i:])
                elif msg == 3:    # S2CRegistry
                    reg = resource_location(r)
                    self.note("S2CRegistry", f"{reg} (index {idx})")
                    self.acknowledge(idx)
                elif msg == 4:    # S2CConfigData
                    self.note("S2CConfigData", f"index {idx} (len {r.remaining()})")
                    self.acknowledge(idx)
                else:
                    self.note("FML message", f"id {msg} index {idx}")
                    self.acknowledge(idx)
            elif pid == LOGIN_SUCCESS:
                self.note("LOGIN SUCCESS", "the server accepted us")
                return {"result": "joined", "log": self.log,
                        "mods": len(self.server_mods), "channels": self.server_channels,
                        "got_modlist": got_modlist}
            elif pid == LOGIN_DISCONNECT:
                r = Reader(body)
                try:
                    reason = r.string(0x8000)
                except Exception:  # noqa: BLE001
                    reason = repr(body[:200])
                self.note("DISCONNECT", reason)
                return {"result": "disconnected", "reason": reason, "log": self.log,
                        "got_modlist": got_modlist}
            else:
                self.note("other login packet", f"0x{pid:02x} len {len(body)}")
        return {"result": "no_verdict", "log": self.log, "got_modlist": got_modlist}

    def close(self) -> None:
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--name", default="ForgeProbe")
    ap.add_argument("--seconds", type=float, default=45)
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    c = ForgeClient(a.host, a.port, a.name)
    try:
        out = c.run(a.seconds)
    finally:
        c.close()
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != "log"}, indent=2))
    return 0 if out.get("result") == "joined" else 1


if __name__ == "__main__":
    sys.exit(main())
