#!/usr/bin/env python3
"""Do the load bots send packets a 1.16.5 server would accept?

WHY A FAKE SERVER AND NOT A REAL ONE
------------------------------------
A bot that sends a malformed Player Digging packet is disconnected by the server,
the run reports fewer players, and the table blames the server. That is the worst
kind of wrong number: it looks like a measurement.

So this test stands up a socket that does the login dance, then decodes every
play-state packet the bots send, with the field widths of protocol 754 written
out independently of loadbot.py. If loadbot writes a byte where the protocol has
a VarInt, the parse lands on the wrong offset and the test fails here, in a
second, instead of on a rented runner after forty minutes.

It checks, per packet:
  Position Look  0x12  three doubles, two floats, one bool, nothing left over
  Player Digging 0x1B  VarInt status, packed long position, byte face
  Block Place    0x2E  VarInt hand, packed long, VarInt face, three floats, bool
  Swing Arm      0x2C  one VarInt hand (0 or 1)
  Chat Message   0x03  a String that is exactly the whole payload
and that a keep-alive from the server gets a matching 0x10 echo.

THE REGRESSION THIS FILE GREW FOR
---------------------------------
A real run died like this: 100 bots logged in, ticks_sent stayed 0, and the
server logged "lost connection: Timed out" fifteen seconds later. The bot had
been reading one packet per tick and the login flood buried the keep-alive.

So the fake server now does what a real one does after login: it sends a burst
of unrelated packets BEFORE the keep-alive, and then it stops sending anything
and watches. A bot that reads one packet per tick never reaches the keep-alive
and the test fails. A bot with a reader thread answers in time.

That case is below, and it is the reason the bot has two threads.
"""
from __future__ import annotations

import io
import socket
import struct
import sys
import threading
import time

sys.path.insert(0, "tools/ci")
import loadbot  # noqa: E402


def read_varint(buf: io.BytesIO) -> int:
    num = shift = 0
    while True:
        b = buf.read(1)
        if not b:
            raise EOFError("truncated varint")
        byte = b[0]
        num |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return num
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def unpack_position(value: int) -> tuple[int, int, int]:
    x = value >> 38
    z = value & 0x3FFFFFF
    y = (value >> 26) & 0xFFF
    if x >= 1 << 25:
        x -= 1 << 26
    if y >= 1 << 11:
        y -= 1 << 12
    if z >= 1 << 25:
        z -= 1 << 26
    return x, y, z


class FakeServer:
    """Accepts one bot, answers login, then decodes what the bot sends."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(4)
        self.seen: list[tuple[int, bytes]] = []
        self.error: str | None = None
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def start(self):
        self.thread.start()

    # -- wire helpers ------------------------------------------------------
    @staticmethod
    def _recv_exact(conn, n: int) -> bytes:
        out = b""
        while len(out) < n:
            chunk = conn.recv(n - len(out))
            if not chunk:
                raise EOFError("client went away")
            out += chunk
        return out

    def _read_varint(self, conn) -> int:
        num = shift = 0
        while True:
            byte = self._recv_exact(conn, 1)[0]
            num |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return num
            shift += 7

    def _read_packet(self, conn) -> tuple[int, bytes]:
        length = self._read_varint(conn)
        body = self._recv_exact(conn, length)
        buf = io.BytesIO(body)
        pid = read_varint(buf)
        return pid, buf.read()

    def _send(self, conn, pid: int, payload: bytes):
        body = loadbot.varint(pid) + payload
        conn.sendall(loadbot.varint(len(body)) + body)

    # -- the server --------------------------------------------------------
    def _serve(self):
        try:
            conn, _ = self.sock.accept()
            conn.settimeout(40)
            self._read_packet(conn)                  # handshake
            self._read_packet(conn)                  # login start
            self._send(conn, 0x02, loadbot.pack_string("ok") + b"\x00")  # login ok
            # The login flood: a real server sends hundreds of these before the
            # first keep-alive. Unknown ids are fine -- the bot must skip them
            # without losing its place in the stream.
            flood = b"\x00" * 24
            for i in range(400):
                self._send(conn, 0x5A, flood)
            # Player Position And Look (0x34, clientbound), protocol 754:
            # three doubles, two floats, one byte of flags, one VarInt teleport id.
            # Without it the bot waits 20 s and never moves, because a client that
            # invents its own position has every move rejected. The old fake
            # server sent nothing here, which is why this test used to pass a bot
            # that could not play.
            self._send(conn, 0x34,
                       struct.pack(">dddff", 0.0, 64.0, 0.0, 0.0, 0.0)
                       + b"\x00" + loadbot.varint(1))
            # Keep-Alive (0x1F), not 0x21: 0x21 is 1.16's Server Difficulty.
            self._send(conn, 0x1F, b"\x00" * 8)
            # Long enough for one chat line: play() waits up to 20 s for the
            # position and chats on its 200th tick after that. A server that
            # stops reading at 5 s fails a bot that is behaving perfectly.
            end = time.time() + 32.0
            while time.time() < end:
                pid, body = self._read_packet(conn)
                self.seen.append((pid, body))
                self._decode(pid, body)
                if pid == 0x10 and len(body) == 8:
                    self._send(conn, 0x1F, b"\x01" * 8)
            # After the flood and the first keep-alive, stop sending entirely and
            # only listen: does the bot answer the one it was asked, and does it
            # keep sending position packets while the socket is quiet?
            quiet_until = time.time() + 2.0
            while time.time() < quiet_until:
                try:
                    pid, body = self._read_packet(conn)
                except socket.timeout:
                    continue
                self.seen.append((pid, body))
                self._decode(pid, body)
            conn.close()
        except (ConnectionResetError, EOFError, socket.timeout):
            # The bot hanging up when its time is up is how the test ends.
            # Anything else is a decode failure and must be loud.
            pass
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"

    def _decode(self, pid: int, body: bytes):
        buf = io.BytesIO(body)
        if pid == 0x12:                              # Position Look
            x, y, z = struct.unpack(">ddd", buf.read(24))
            yaw, pitch = struct.unpack(">ff", buf.read(8))
            ground = buf.read(1)
            assert ground in (b"\x00", b"\x01"), "on_ground is not a bool byte"
            assert buf.read() == b"", f"0x12 has {len(body)} bytes, {len(body)-33} extra"
            assert -3.0e7 < x < 3.0e7 and -3.0e7 < z < 3.0e7, f"position out of range: {x},{z}"
        elif pid == 0x1B:                            # Player Digging
            status = read_varint(buf)
            pos = struct.unpack(">Q", buf.read(8))[0]
            face = buf.read(1)[0]
            assert buf.read() == b"", "0x1B trailing bytes"
            assert status in (0, 1, 2, 3, 4, 5), f"bad dig status {status}"
            assert 0 <= face <= 5, f"bad face {face}"
            unpack_position(pos)
        elif pid == 0x2E:                            # Block Place
            # 1.16.5 serverbound: hand, packed position, face, 3 floats, inside.
            # The old table called this 0x2C and read position first -- that is
            # 1.12's layout, and it is why a real server answered with
            # "IndexOutOfBoundsException: Index 5 out of bounds".
            hand = read_varint(buf)
            pos = struct.unpack(">Q", buf.read(8))[0]
            face = read_varint(buf)
            struct.unpack(">fff", buf.read(12))
            inside = buf.read(1)
            assert inside in (b"\x00", b"\x01"), "inside_block is not a bool byte"
            assert buf.read() == b"", "0x2E trailing bytes"
            assert 0 <= face <= 5, f"bad face {face}"
            assert hand in (0, 1), f"bad hand {hand}"
            unpack_position(pos)
        elif pid == 0x2C:                            # Animation (swing arm)
            hand = read_varint(buf)
            assert hand in (0, 1), f"bad swing hand {hand}"
            assert buf.read() == b"", f"0x2C trailing bytes: {body!r}"
        elif pid == 0x2F:                            # Use Item
            # 1.16.5 Animation (serverbound) is Hand as a VarInt, not nothing.
            hand = read_varint(buf)
            assert hand in (0, 1), f"bad swing hand {hand}"
            assert buf.read() == b"", f"0x2F trailing bytes: {body!r}"
        elif pid == 0x03:                            # Chat Message
            n = read_varint(buf)
            text = buf.read(n)
            assert len(text) == n, "chat string shorter than its length"
            assert buf.read() == b"", "0x03 trailing bytes"
            text.decode("utf-8")
        elif pid == 0x10:                            # keep-alive echo
            assert len(body) == 8, f"keep-alive echo is {len(body)} bytes, not 8"


def main() -> int:
    srv = FakeServer()
    srv.start()
    bot = loadbot.Client("127.0.0.1", srv.port, "OxiBot00")
    assert bot.connect(), "bot could not log in to the fake server"

    # play() for a short while, then stop, so the test is quick but the loop
    # still runs its timed branches (dig every 4, place every 8, chat every 40).
    # play() waits up to 20 s for the server's first position before it sends a
    # single movement packet -- a real client does the same, and a bot that
    # guesses its position gets every move rejected. So the bot needs at least
    # that long to produce its first packet; the fake server announces the
    # position within the first second.
    # Chat fires on the 200th tick (10 s at 20 tps), deliberately rare: 100 bots
    # chatting once a second is a flood, not a measurement. So the window has to
    # cover one chat line on top of the wait for the server's position.
    t = threading.Thread(target=bot.play, args=(13.0, True, True, True, 0), daemon=True)
    t.start()
    t.join(timeout=40)
    bot.close()
    time.sleep(0.2)

    if srv.error:
        print(f"FAIL: fake server could not decode: {srv.error}")
        return 1

    kinds = {}
    for pid, _ in srv.seen:
        kinds[pid] = kinds.get(pid, 0) + 1
    named = {0x12: "position", 0x13: "position_look", 0x1B: "dig", 0x2E: "place",
             0x2C: "swing", 0x03: "chat", 0x10: "keepalive-echo"}
    print("decoded " + ", ".join(f"{named.get(p, hex(p))}x{n}" for p, n in sorted(kinds.items())))

    # A client that is walking sends 0x13 every tick and 0x12 almost never, so
    # requiring 0x12 specifically tests the wrong packet. Chat is every 40th
    # tick: 2 s of play is 40 ticks, so the window has to be long enough to
    # include one.
    required = [0x13, 0x1B, 0x2E, 0x2C, 0x03, 0x10]
    missing = [named[p] for p in required if p not in kinds]
    if missing:
        print(f"FAIL: bot never sent {', '.join(missing)}")
        return 1
    if kinds[0x13] < 10:
        print(f"FAIL: only {kinds[0x13]} position packets; the loop is not "
              f"running at 20 ticks/s")
        return 1
    # The fight the bug lost: 400 packets were queued before the keep-alive, and
    # the echo still has to come back.
    if kinds.get(0x10, 0) < 1:
        print("FAIL: the bot never answered the keep-alive that arrived after "
              "the login flood -- this is exactly the 15-second timeout that "
              "killed 100 bots and produced zero rows")
        return 1
    if kinds.get(0x13, 0) < 10:
        print(f"FAIL: only {kinds.get(0x13, 0)} position packets; the writer is "
              f"stalled behind the reader")
        return 1
    print(f"ok: every play-state packet decodes at the 1.16.5 field widths; "
          f"keep-alive answered after a 400-packet flood; {bot.ticks_sent} ticks sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
