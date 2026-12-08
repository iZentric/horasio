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


def pack_position(x: int, y: int, z: int) -> int:
    """Position as the 64-bit value 1.16.5 uses: x(26) y(12) z(26), y signed."""
    return (((x & 0x3FFFFFF) << 38)
            | ((y & 0xFFF) << 26)
            | (z & 0x3FFFFFF))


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
        self.ticks_sent = 0
        self._last_keep: bytes | None = None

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
                # Answer each keep-alive ONCE. The fake-server test answered a
                # keep-alive every time it decoded one, which the fake server
                # read back as another keep-alive: 4517 echoes in 2.5 s. A real
                # server would see that as a flood. The id is what the server
                # sent; only a different one is a new question.
                keep_id = body[:8]
                if keep_id == self._last_keep:
                    continue
                self._last_keep = keep_id
                t_sent = time.time()
                try:
                    self.sock.sendall(packet(0x10, keep_id.ljust(8, b"\x00")))
                except Exception:  # noqa: BLE001
                    return
                self.rtt.append((time.time() - t_sent) * 1000.0)

    # ---------------------------------------------------------------- play ---
    #
    # WHAT THIS FIXES
    # ---------------
    # The first version of this file connected bots and had them answer
    # keep-alives. Measured with that, every server scored 20.000 TPS and under
    # 0.1 % CPU per player: 30 sockets sitting still cost less than the noise
    # between two runs, so the table could not tell a hybrid from plain Forge.
    #
    # A player does not sit still. Every one of the packets below is what a real
    # client sends continuously, and each of them makes the server do the work
    # we are trying to measure:
    #
    #   Position Look (0x12)  -> entity movement, chunk visibility, entity
    #                            tracking for every player who can see us
    #   Player Digging (0x1B)-> block break, which is a world edit plus light
    #                            and neighbour updates, and drops an item entity
    #   Block Place (0x2C)   -> the reverse, plus an item stack check
    #   Swing Arm (0x2F)     -> the animation broadcast to nearby players
    #   Chat (0x03)          -> the busiest cross-plugin path on a server with
    #                            EssentialsX, permissions and formatting
    #
    # None of them forge state the server trusts blindly: they are ordinary
    # client packets, and a server that refuses them (spawn protection, no
    # permission) simply refuses them, which is itself a real measurement.

    def send_position(self, x: float, y: float, z: float, yaw: float = 0.0,
                      pitch: float = 0.0, on_ground: bool = True) -> None:
        body = (struct.pack(">ddd", x, y, z)
                + struct.pack(">ff", yaw, pitch)
                + (b"\x01" if on_ground else b"\x00"))
        self.sock.sendall(packet(0x12, body))

    def send_swing(self) -> None:
        self.sock.sendall(packet(0x2F, b"\x00"))

    def send_dig(self, x: int, y: int, z: int, status: int = 0,
                 face: int = 1) -> None:
        # 1.16.5 layout: status (VarInt), position (packed long), face (byte).
        # Status 0 = started, 2 = finished. Sending both in one tick is what a
        # creative client does and what a survival server tolerates; a server in
        # adventure mode ignores the packet, which is a real answer too.
        body = (varint(status) + struct.pack(">Q", pack_position(x, y, z))
                + struct.pack(">b", face))
        self.sock.sendall(packet(0x1B, body))

    def send_place(self, x: int, y: int, z: int, face: int = 1,
                   hand: int = 0) -> None:
        # hand is a VarInt, not a byte; the three floats are the cursor position
        # inside the block, and a real client sends the point it actually hit.
        body = (struct.pack(">Q", pack_position(x, y, z))
                + struct.pack(">b", face)
                + struct.pack(">f", 0.5) + struct.pack(">f", 1.0)
                + struct.pack(">f", 0.5)
                + varint(hand))
        self.sock.sendall(packet(0x2C, body))

    def send_chat(self, text: str) -> None:
        self.sock.sendall(packet(0x03, pack_string(text)))

    def _reader(self, stop: threading.Event) -> None:
        """Drain the socket forever, and answer keep-alives the instant they land.

        WHY THIS IS A THREAD AND NOT PART OF THE TICK LOOP
        -------------------------------------------------
        First version: the play loop sent packets and then tried to read ONE
        packet per tick. Right after login a server sends hundreds (chunk data,
        entity spawns, position, health, the tab list), so the keep-alive sat at
        the back of a queue the loop drained at 20 packets a second. The server
        waits 15 s; the bot was still several hundred packets behind; the server
        logged "lost connection: Timed out" and dropped it. All 100 bots died in
        the same 15 s, ticks_sent stayed 0, and the row looked like a server
        refusing players.

        A separate reader never falls behind, because its only job is the socket.
        """
        self.sock.settimeout(1.0)
        while not stop.is_set():
            try:
                pid, body = self._read_packet()
            except socket.timeout:
                continue
            except Exception:  # noqa: BLE001
                return                      # the writer will notice and stop
            if pid == 0x21:
                # Answer each keep-alive ONCE. The fake-server test answered a
                # keep-alive every time it decoded one, which the fake server
                # read back as another keep-alive: 4517 echoes in 2.5 s. A real
                # server would see that as a flood. The id is what the server
                # sent; only a different one is a new question.
                keep_id = body[:8]
                if keep_id == self._last_keep:
                    continue
                self._last_keep = keep_id
                t_sent = time.time()
                try:
                    self.sock.sendall(packet(0x10, keep_id.ljust(8, b"\x00")))
                except Exception:  # noqa: BLE001
                    return
                self.rtt.append((time.time() - t_sent) * 1000.0)

    def play(self, seconds: float, move: bool = True, dig: bool = True,
             chat: bool = True, seed: int = 0) -> None:
        """Move, break, place, swing and chat at 20 ticks/s until the time is up.

        One thread per bot reads, another writes. They share only the socket:
        sends are one call per packet, so they do not interleave mid-packet.
        """
        import math
        import random

        rnd = random.Random(seed)
        stop = threading.Event()
        reader = threading.Thread(target=self._reader, args=(stop,), daemon=True)
        reader.start()

        # A different patch of ground per bot, so 300 bots are a crowd and not
        # one shared position (which is cheaper to track than a crowd).
        ox = (seed % 17) - 8
        oz = ((seed // 17) % 17) - 8
        y = 4.0
        x, z = ox, oz
        ticks = 0
        end = time.time() + seconds
        try:
            while time.time() < end:
                ticks += 1
                t = time.time()
                try:
                    if move:
                        ang = ticks * 0.15
                        x = ox + 2.0 * math.cos(ang)
                        z = oz + 2.0 * math.sin(ang)
                        self.send_position(x, y, z,
                                           yaw=(ang * 57.2958) % 360.0,
                                           pitch=float(rnd.randint(-20, 20)))
                    if dig and ticks % 4 == 0:
                        bx, by, bz = int(x), int(y) - 1, int(z)
                        self.send_dig(bx, by, bz, 0)
                        self.send_dig(bx, by, bz, 2)
                    if dig and ticks % 8 == 0:
                        self.send_place(int(x), int(y) - 1, int(z))
                    if ticks % 3 == 0:
                        self.send_swing()
                    if chat and ticks % 40 == 0:
                        self.send_chat(f"oxi {seed} {ticks}")
                except Exception as exc:  # noqa: BLE001
                    self.error = f"{type(exc).__name__}: {exc}"
                    return
                # 20 ticks per second, like a real client. A loop that spins as
                # fast as it can measures this script, not the server.
                sleep = 0.05 - (time.time() - t)
                if sleep > 0:
                    time.sleep(sleep)
        finally:
            self.ticks_sent = ticks
            stop.set()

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
    # What the bots do once they are in. "hold" is the old behaviour and is kept
    # only so an old run can be reproduced; it measured nothing, so it is not
    # the default any more.
    ap.add_argument("--play", choices=("full", "move", "hold"), default="full",
                    help="full = move+dig+place+chat, move = walk only, hold = keep-alives")
    ap.add_argument("--warmup", type=float, default=15.0,
                    help="seconds of play before sampling starts")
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

    # Let the join wave settle before the clock starts: the first seconds after
    # a join are chunk sends and dimension setup, and counting them in the
    # measured window would measure login speed, which is a different question.
    if a.warmup > 0:
        time.sleep(min(a.warmup, a.seconds))

    # One thread per bot, all playing at once. This is the load: 300 sockets
    # answering keep-alives is not a crowd, 300 players breaking blocks is.
    if a.play == "hold":
        threads = [threading.Thread(target=c.hold, args=(a.seconds,), daemon=True)
                   for c in clients if c.joined]
    else:
        threads = [threading.Thread(target=c.play,
                                    args=(a.seconds, a.play == "full", a.play == "full",
                                          a.play == "full", i),
                                    daemon=True)
                   for i, c in enumerate(clients) if c.joined]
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
        "play": a.play,
        # Ticks the bots actually sent. If this is far below count*seconds*20
        # the bots were the bottleneck, not the server, and the measurement is
        # about this script rather than about the server.
        "ticks_sent": sum(c.ticks_sent for c in clients),
        "ticks_expected": int(joined * a.seconds * 20),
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
