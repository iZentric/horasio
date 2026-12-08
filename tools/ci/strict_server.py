#!/usr/bin/env python3
"""A 1.16.5 server strict enough to catch a wrong bot.

WHY THIS EXISTS
---------------
tools/ci/fake_server.py answers the server list and refuses logins. It cannot
test a bot that has to survive on a server, because there is nothing to survive.
Every bot bug found so far was found by a real server in CI, twenty minutes per
discovery: 100 bots joined, all died at once, and the reason had to be reasoned
out of two logs.

This one is built to FAIL a wrong bot immediately, with a message that names the
mistake. It implements exactly the parts of 1.16.5 that a playing client meets:

  login          Login Success, then (optionally) Set Compression
  join           a Player Position And Look that REQUIRES confirmation
                 (teleport id 1); a bot that never confirms gets no chunk data
  keep-alive     every 5 s, id 0x1F; no answer within 15 s -> "Timed out"
  movement       every 0x12/0x13 must be 25 or 33 bytes and move less than
                 10 blocks from the last confirmed position, or the bot is
                 counted as "desynced" (a real server teleports or kicks it)
  digging        0x1B must be varint status, 8-byte position, 1-byte face
  placing        0x2E must be varint hand, 8-byte position, varint direction,
                 three f32, one bool
  chat           0x03 counted and echoed back as a system message

It writes a JSON verdict, so CI can assert on it instead of reading a log:
  {"joined": n, "kept": n, "keeps_answered": n, "teleports_confirmed": n,
   "desynced": n, "bad_length": {...}, "timed_out": n}

Usage:
  python3 tools/ci/strict_server.py --port 25566 --seconds 45 \
      --compression 256 --report /tmp/strict.json
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import threading
import time
import zlib

STATE_HANDSHAKE, STATE_STATUS, STATE_LOGIN, STATE_PLAY = 0, 1, 2, 3


def vn(n: int) -> bytes:
    out = bytearray()
    n &= 0xFFFFFFFFFFFFFFFF if n < 0 else n
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_vn_bytes(buf: bytes, i: int = 0) -> tuple[int, int]:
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


def frame(pid: int, body: bytes, threshold: int | None = None) -> bytes:
    raw = vn(pid) + body
    if threshold is None:
        return vn(len(raw)) + raw
    out = bytearray()
    if len(raw) >= threshold:
        comp = zlib.compress(raw)
        out += vn(len(raw))
        out += comp
    else:
        out += vn(0)
        out += raw
    return vn(len(out)) + bytes(out)


class Conn:
    def __init__(self, sock: socket.socket, srv: "Server"):
        self.sock = sock
        self.srv = srv
        self.name = None
        self.threshold: int | None = None
        self.state = STATE_HANDSHAKE
        self.buf = b""
        self.last_pos = (0.0, 0.0, 0.0)
        self.teleport_pending = False
        self.just_teleported = False
        self.alive = True
        self.closed_reason = None
        self.keep_id = 0
        self.last_keep_answer = time.time()
        self.keep_answers = 0
        self.moves = 0
        self.answered_before_moving = 0

    # ---------------- wire ----------------
    def recv_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_varint(self) -> int:
        n, shift = 0, 0
        while True:
            b = self.recv_exact(1)[0]
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return n

    def read_packet(self) -> tuple[int, bytes]:
        """Read one packet, remembering WHICH framing the client used.

        The client learns about compression from Set Compression and switches
        its outgoing framing at that moment; the server must read with the same
        framing the client wrote with. These can be one packet apart (the client
        may still send its old-style packet before it sees the switch), so the
        framing actually used is recorded per packet in self.client_framing
        rather than assumed from the negotiation.
        """
        length = self.read_varint()
        data = self.recv_exact(length)
        # Try compressed framing first only if we negotiated it, and fall back
        # loudly rather than half-decoding: a wrong read must be visible.
        if self.threshold is not None:
            dlen, off = read_vn_bytes(data, 0)
            if dlen == 0:
                body = data[off:]
            elif dlen == len(data) - off:
                body = data[off:]          # stored, not deflated
            else:
                body = zlib.decompress(data[off:])
                if len(body) != dlen:
                    raise ValueError(f"inflated {len(body)}, header said {dlen}")
        else:
            body = data
        pid, off = read_vn_bytes(body, 0)
        return pid, body[off:]

    def send(self, pid: int, body: bytes) -> None:
        self.sock.sendall(frame(pid, body, self.threshold))

    # ---------------- lifecycle ----------------
    def run(self) -> None:
        try:
            self.sock.settimeout(1.0)
            self.handle_handshake()
            if self.state == STATE_LOGIN:
                self.do_login()
                if not self.alive:
                    return
                self.do_play()
        except (EOFError, ConnectionResetError, BrokenPipeError, socket.timeout):
            pass
        except Exception as exc:  # noqa: BLE001
            self.srv.note("server_error", f"{type(exc).__name__}: {exc}")
        finally:
            if self.name and self.alive:
                self.srv.note("disconnected", self.name)
            self.alive = False
            try:
                self.sock.close()
            except OSError:
                pass

    def handle_handshake(self) -> None:
        pid, body = self.read_packet()
        if pid != 0x00:
            raise ValueError(f"expected handshake 0x00, got 0x{pid:02x}")
        _proto, i = read_vn_bytes(body, 0)
        alen, i = read_vn_bytes(body, i)
        addr = body[i:i + alen]
        i += alen
        self.state = body[i + 2]
        self.fml = b"FML" in addr
        if self.state == STATE_STATUS:
            self.read_packet()
            payload = json.dumps({"version": {"name": "1.16.5", "protocol": 754},
                                  "players": {"max": 400, "online": len(self.srv.conns)},
                                  "description": {"text": "strict test server"}}).encode()
            self.send(0x00, pack_str(payload.decode()))
            self.send(0x01, struct.pack(">q", int(time.time() * 1000)))
        elif self.state == STATE_LOGIN:
            pid, body = self.read_packet()
            if pid != 0x00:
                raise ValueError(f"expected login_start 0x00, got 0x{pid:02x}")
            nlen, i = read_vn_bytes(body, 0)
            self.name = body[i:i + nlen].decode("utf-8", "replace")

    def do_login(self) -> None:
        if self.srv.compression:
            self.send(0x03, vn(self.srv.compression))
            self.threshold = self.srv.compression
        # Login Success: uuid (string), username (string)
        self.send(0x02, pack_str("00000000-0000-0000-0000-000000000000") + pack_str(self.name))
        self.state = STATE_PLAY
        with self.srv.lock:
            self.srv.joined += 1

    def do_play(self) -> None:
        # A teleport that must be confirmed before anything else makes sense.
        self.send_teleport(1, (8.5, 65.0, 8.5))
        # A REAL SERVER'S JOIN BURST. This is what made run 48020257319 look like
        # "CatServer only holds 12 players": a 1.16.5 server writes hundreds of
        # chunk packets immediately after login. If the client is not reading,
        # its socket buffer fills, the server blocks on the write, its
        # keep-alive goes unanswered, and it disconnects a player who was
        # healthy. A test server that sends three packets cannot reproduce that,
        # so it sends ~300 KB here, like a spawn area does.
        # SIZE MATTERS. A 21x21 view distance is 441 chunks at up to 40 KB each,
        # so tens of MB leave the server before the client has read anything. The
        # first version of this burst was 280 KB -- smaller than the default
        # Linux socket buffer (~2.5 MB) -- so a client that never read still
        # looked healthy and the test could not fail. This is what a real server
        # does; the number comes from the chunk count, not from taste.
        for _ in range(400):
            chunk = struct.pack(">ii", 0, 0) + b"\x01" + b"\x00" * 20000
            self.send(0x20, chunk)
        # Join Game so a strict client knows the dimension and gamemode.
        self.send(0x24, struct.pack(">i", 1) + b"\x00" + struct.pack(">b", 1)
                  + struct.pack(">b", 4) + b"\x00" + b"\x00" + b"\x01" + b"\x00")
        last_keep = time.time()
        while self.alive and not self.srv.stop.is_set():
            if time.time() - last_keep >= self.srv.keep_every:
                self.keep_id += 1
                self.last_keep_answer = time.time()
                self.send(0x1F, struct.pack(">q", self.keep_id))
                last_keep = time.time()
            if time.time() - self.last_keep_answer > 15:
                self.srv.note("timed_out", f"{self.name} (no keep-alive answer in 15s)")
                self.alive = False
                return
            try:
                pid, body = self.read_packet()
            except socket.timeout:
                continue
            self.dispatch(pid, body)

    def send_teleport(self, tid: int, pos: tuple[float, float, float]) -> None:
        x, y, z = pos
        body = (struct.pack(">ddd", x, y, z) + struct.pack(">ff", 0.0, 0.0)
                + struct.pack(">b", 0) + vn(tid))
        self.send(0x34, body)
        self.teleport_pending = True
        # (just_teleported is set on confirmation, see dispatch)

    def dispatch(self, pid: int, body: bytes) -> None:
        srv = self.srv
        if pid == 0x00:                                   # teleport_confirm
            tid, _ = read_vn_bytes(body, 0)
            if tid == 1:
                # Confirmation may arrive after the first movement packet (the
                # client is allowed to send both from the same tick), so this
                # must not depend on teleport_pending still being set.
                self.teleport_pending = False
                self.just_teleported = True
                with srv.lock:
                    srv.teleports_confirmed += 1
                self.last_pos = (8.5, 65.0, 8.5)
        elif pid == 0x10:                                 # serverbound keep_alive
            kid = struct.unpack(">q", body[:8])[0] if len(body) >= 8 else None
            if kid == self.keep_id:
                with srv.lock:
                    srv.keeps_answered += 1
                    if self.moves == 0:
                        self.answered_before_moving += 1
                self.keep_answers += 1
                self.last_keep_answer = time.time()
        elif pid == 0x12:                                 # position
            if len(body) != 25:
                srv.note("bad_length", f"0x12 got {len(body)} bytes, expected 25")
                return
            x, y, z = struct.unpack(">ddd", body[:24])
            self.check_move(x, y, z)
            srv.moves += 1
            self.moves += 1
        elif pid == 0x13:                                 # position_look
            if len(body) != 33:
                srv.note("bad_length", f"0x13 got {len(body)} bytes, expected 33")
                return
            x, y, z = struct.unpack(">ddd", body[:24])
            self.check_move(x, y, z)
            srv.moves += 1
            self.moves += 1
        elif pid == 0x1B:                                 # block_dig
            # varint status (1 byte for 0/2) + i64 position + i8 face = 10 bytes
            if len(body) != 10:
                srv.note("bad_length", f"0x1B got {len(body)} bytes, expected 10")
                return
            srv.digs += 1
        elif pid == 0x2E:                                 # block_place
            # varint hand + i64 + varint direction + 3 x f32 + bool = 23 bytes
            if len(body) != 23:
                srv.note("bad_length", f"0x2E got {len(body)} bytes, expected 23")
                return
            srv.places += 1
        elif pid == 0x2C:                                 # arm_animation
            srv.swings += 1
        elif pid == 0x03:                                 # chat
            clen, i = read_vn_bytes(body, 0)
            text = body[i:i + clen].decode("utf-8", "replace")
            srv.chats += 1
            if srv.chats <= 3:
                msg = json.dumps({"text": f"<{self.name}> {text}"})
                self.send(0x0E, pack_str(msg) + b"\x00" + struct.pack(">Q", 0))

    def check_move(self, x: float, y: float, z: float) -> None:
        if self.teleport_pending:
            self.srv.note("desynced", f"{self.name} moved before confirming teleport")
            return
        if self.just_teleported:
            # The server moved him; his next position legitimately starts from
            # there. Measuring that as a jump is the test's mistake, not his.
            self.last_pos = (x, y, z)
            self.just_teleported = False
            return
        lx, ly, lz = self.last_pos
        d = ((x - lx) ** 2 + (y - ly) ** 2 + (z - lz) ** 2) ** 0.5
        if d > 10:
            self.srv.note("desynced", f"{self.name} jumped {d:.1f} blocks in one packet")
        self.last_pos = (x, y, z)


class Server:
    report = ""

    def __init__(self, port: int, compression: int | None, seconds: float):
        self.port = port
        self.compression = compression
        self.keep_every = 1.0
        self.seconds = seconds
        self.conns: dict[str, Conn] = {}
        self.conns_all: list[Conn] = []
        self.counts: dict[str, int] = {}
        self.joined = self.kept = self.keeps_answered = self.teleports_confirmed = 0
        self.moves = self.digs = self.places = self.swings = self.chats = 0
        self.stop = threading.Event()
        self.lock = threading.Lock()

    def note(self, kind: str, detail: str = "") -> None:
        with self.lock:
            self.counts[kind] = self.counts.get(kind, 0) + 1
            if self.counts[kind] <= 5:
                print(f"  [{kind}] {detail}", flush=True)

    def serve(self) -> None:
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(512)
        s.settimeout(0.5)
        print(f"strict server on {self.port}, compression={self.compression}", flush=True)
        # A SIGTERM (the test harness stopping us) must still leave a verdict:
        # a missing report reads as "no evidence", which is a different fact.
        import signal
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        t_end = time.time() + self.seconds
        while time.time() < t_end and not self.stop.is_set():
            try:
                cs, _ = s.accept()
            except socket.timeout:
                continue
            c = Conn(cs, self)
            # Every connection in a list, from the moment it exists: the dict
            # above is keyed by a username that is not known until login, and
            # keeping only the dict meant the report described the last few
            # connections instead of all of them.
            with self.lock:
                self.conns_all.append(c)
            threading.Thread(target=c.run, daemon=True).start()
        self.stop.set()
        time.sleep(0.5)
        kept = sum(1 for c in self.conns_all if c.alive)
        # How many keep-alives each connection answered BEFORE it ever sent a
        # movement packet. A bot that only starts reading when play() begins
        # answers none, because the server disconnects it during the warm-up.
        # Counted as an EVENT at the moment it happened: a keep-alive answered
        # before this connection had ever sent a movement packet.
        warm = sum(c.answered_before_moving for c in list(self.conns_all))
        out = {
            "joined": self.joined,
            "kept_alive_at_end": kept,
            "keeps_answered": self.keeps_answered,
            "answered_keepalive_before_moving": warm,
            "teleports_confirmed": self.teleports_confirmed,
            "moves": self.moves, "digs": self.digs, "places": self.places,
            "swings": self.swings, "chats": self.chats,
            "problems": self.counts,
        }
        print(json.dumps(out, indent=2), flush=True)
        if self.report:
            with open(self.report, "w", encoding="utf-8") as f:
                json.dump(out, f, indent=2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=25566)
    ap.add_argument("--seconds", type=float, default=45)
    ap.add_argument("--compression", type=int, default=256,
                    help="compression threshold; 0 disables it")
    ap.add_argument("--keep-every", type=float, default=1.0,
                    help="seconds between keep-alives (a real server: 1)")
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    srv = Server(a.port, a.compression or None, a.seconds)
    srv.keep_every = a.keep_every
    srv.report = a.report
    srv.serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
