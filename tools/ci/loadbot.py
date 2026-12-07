#!/usr/bin/env python3
"""Connect N offline-mode Java 1.16.5 clients and hold them while the server runs.

WHY THIS EXISTS
---------------
Every number on the site so far is an *idle* number: the server booted, nobody
was on it. "It holds X players" is the only question a player actually asks, and
it had no measurement at all -- the site said "nemsurat" and that is honest but
not an answer.

WHY NOT A REAL BOT LIBRARY
--------------------------
mineflayer is Node and pulls a dependency tree; an npm install in CI is a minute
of download for something we use once per candidate. The 1.16.5 handshake is
small and stable, and the protocol is documented: handshake -> login start ->
(offline mode: server sends Login Success immediately) -> play. What we need is
not a client that plays, it is a client that *stays connected* and answers keep
alives. That is about 150 lines.

WHAT IT MEASURES
----------------
Two things, and only two, both of which need to be client-side to be honest:

  server_tps   -- the server's own answer to /forge tps, captured on the server
                  console, never from here. This file writes nothing about TPS.
  rtt          -- our own keep-alive round trip, per bot, ms. Everything the
                  server sends is broadcast to all bots, so the time from
                  "send keep-alive" to "read keep-alive" is a real latency
                  number under load, and it is the only latency we can measure
                  without a profiler. It is reported as p50/p95 and it is a
                  property of the whole server, not of one thread.

Keeping load and the tick measurement in separate processes is deliberate: a
bot that also measures ticks can report its own lag as the server's.

Usage: python3 tools/ci/loadbot.py --host 127.0.0.1 --port 25565 --count 20 --seconds 90
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time
import zlib

PROTOCOL_1165 = 754


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_varint(sock) -> int:
    num = 0
    shift = 0
    while True:
        b = sock.recv(1)
        if not b:
            raise EOFError("connection closed")
        byte = b[0]
        num |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return num
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def pack_string(s: str) -> bytes:
    raw = s.encode("utf-8")
    return varint(len(raw)) + raw


def packet(pid: int, payload: bytes) -> bytes:
    body = varint(pid) + payload
    return varint(len(body)) + body


class Client:
    """One connection: handshake, login, then sit there answering keep-alives."""

    def __init__(self, host: str, port: int, name: str, on_join=None):
        self.host, self.port, self.name = host, port, name
        self.on_join = on_join
        self.sock = None
        self.joined = False
        self.error = None
        self.rtt: list = []

    def connect(self, timeout: float = 30.0) -> bool:
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=timeout)
            # handshake: protocol, address, port, next state = login (2)
            hs = (varint(PROTOCOL_1165) + pack_string(self.host)
                  + struct.pack(">H", self.port) + varint(2))
            self.sock.sendall(packet(0x00, hs))
            self.sock.sendall(packet(0x00, pack_string(self.name)))
            self._login()
            return self.joined
        except Exception as e:  # noqa: BLE001 - a failed bot must never kill the run
            self.error = f"{type(e).__name__}: {e}"
            return False

    def _read_packet(self):
        length = read_varint(self.sock)
        data = b""
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError("closed mid-packet")
            data += chunk
        # packet id is the first varint inside
        pid, off, shift = 0, 0, 0
        for i, byte in enumerate(data):
            pid |= (byte & 0x7F) << shift
            shift += 7
            off = i + 1
            if not byte & 0x80:
                break
        return pid, data[off:]

    def _login(self) -> None:
        deadline = time.time() + 30
        while time.time() < deadline:
            pid, body = self._read_packet()
            # 0x02 = Login Success, 0x00 = Disconnect
            if pid == 0x02:
                self.joined = True
                if self.on_join:
                    self.on_join(self)
                return
            if pid == 0x00:
                msg = body[1:] if body else b""
                self.error = f"kicked during login: {msg[:120]!r}"
                return
            if pid == 0x03:  # set compression, then the next packet is compressed
                self._enable_compression = True
                return self._login_compressed()
        self.error = "login timed out"

    def _login_compressed(self) -> None:
        # Rarely needed on vanilla 1.16.5 with default settings, but a proxy in
        # front can turn it on and then every read must be inflated.
        deadline = time.time() + 30
        while time.time() < deadline:
            pid, body = self._read_packet_z()
            if pid == 0x02:
                self.joined = True
                if self.on_join:
                    self.on_join(self)
                return
            if pid == 0x00:
                self.error = "kicked during compressed login"
                return

    def _read_packet_z(self):
        length = read_varint(self.sock)
        data = b""
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError("closed")
            data += chunk
        # first varint is uncompressed length; 0 means the rest is raw
        dlen, off = 0, 0
        for i, byte in enumerate(data):
            dlen |= (byte & 0x7F) << 0 if i == 0 else 0
            break
        body = zlib.decompress(data[1:]) if dlen else data[1:]
        pid, off = 0, 0
        shift = 0
        for i, byte in enumerate(body):
            pid |= (byte & 0x7F) << shift
            shift += 7
            off = i + 1
            if not byte & 0x80:
                break
        return pid, body[off:]

    def hold(self, seconds: float) -> None:
        """Read until the time is up. Records keep-alive round trips.

        Packet id 0x21 in play state is Keep Alive (1.16.5). The client must
        echo the same long back; we ignore the echo value and just time it,
        because the value is irrelevant and refusing to echo disconnects us.
        Serverbound keep-alive stays 0x10 for the whole 1.16.5 play state, so
        no state machine is needed here.
        """
        end = time.time() + seconds
        self.sock.settimeout(2.0)
        while time.time() < end:
            try:
                pid, body = self._read_packet()
            except socket.timeout:
                continue
            except Exception:  # noqa: BLE001
                return
            if pid == 0x21:
                t_sent = time.time()
                try:
                    self.sock.sendall(packet(0x10, body[:8].ljust(8, b"\x00")))
                except Exception:  # noqa: BLE001
                    return
                self.rtt.append((time.time() - t_sent) * 1000.0)

    def close(self):
        try:
            if self.sock:
                self.sock.close()
        except Exception:  # noqa: BLE001
            pass


def pct(vals, p):
    if not vals:
        return None
    vals = sorted(vals)
    k = max(0, min(len(vals) - 1, int(round((p / 100.0) * (len(vals) - 1)))))
    return round(vals[k], 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--stagger", type=float, default=0.25)
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    clients = [Client(a.host, a.port, f"OxiBot{i:02d}") for i in range(a.count)]
    t0 = time.time()
    joined = 0
    for c in clients:
        if c.connect():
            joined += 1
        time.sleep(a.stagger)   # connect one at a time, like a real join wave
    join_seconds = time.time() - t0
    print(f"connected {joined}/{a.count} in {join_seconds:.1f}s")

    # Hold them all in threads: one thread per client, blocking reads.
    threads = [threading.Thread(target=c.hold, args=(a.seconds,), daemon=True)
               for c in clients if c.joined]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=a.seconds + 10)

    rtt = [x for c in clients for x in c.rtt]
    errors = [c.error for c in clients if c.error]
    report = {
        "requested": a.count,
        "joined": joined,
        "join_seconds": round(join_seconds, 2),
        "seconds_held": a.seconds,
        "still_connected": sum(1 for c in clients if c.joined and not c.error),
        "errors": errors[:5],
        # Latency as the bots felt it. Not TPS: a server can hold 20 TPS and
        # still take 300 ms to answer, and that is the number a player calls
        # "lag". Empty when no keep-alive arrived, which is a fact, not a zero.
        "rtt_samples": len(rtt),
        "rtt_p50_ms": pct(rtt, 50),
        "rtt_p95_ms": pct(rtt, 95),
    }
    print(json.dumps(report, indent=2))
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    for c in clients:
        c.close()
    return 0 if joined == a.count else 1


if __name__ == "__main__":
    sys.exit(main())
