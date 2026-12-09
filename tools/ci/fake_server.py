#!/usr/bin/env python3
"""A server that behaves like a server, without a JVM.

WHY THIS INSTEAD OF JUST BOOTING PAPER
--------------------------------------
"apare ca e oprit si cand intru" has two possible meanings and they need
different fixes:
  - the status reply says nobody is online (harmless, but looks broken), or
  - the login attempt is refused (the server answers, then hangs up).

A ping responder cannot tell those apart: it refuses every login by design. So
this accepts the login handshake far enough to answer with a proper
Disconnect packet carrying a readable reason -- which is what a real server does
when it is shutting down or when it rejects you, and what a client draws as
"server is offline" when the reason is missing.

It is a diagnostic, not a game: it answers status, then login, then disconnects
with a sentence the player can read.

    python3 tools/ci/fake_server.py --port 25574 --minutes 120
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time

STATE_DIR = ".live"
DEFAULT_MOTD = "PORT WORKS"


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


def read_vn(sock: socket.socket) -> int | None:
    n = 0
    shift = 0
    while True:
        c = sock.recv(1)
        if not c:
            return None
        b = c[0]
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n
        if shift > 35:
            return None


def read_exact(sock: socket.socket, n: int) -> bytes:
    d = b""
    while len(d) < n:
        c = sock.recv(n - len(d))
        if not c:
            raise EOFError("closed")
        d += c
    return d


def packet(pid: int, body: bytes) -> bytes:
    inner = vn(pid) + body
    return vn(len(inner)) + inner


def status(port: int, protocol: int) -> bytes:
    payload = {
        # A real server announces its own supported range. This one is a
        # diagnostic, so it claims whatever the client used and says so in the
        # version string instead of pretending to be a release.
        # 777 is what the friend's Velocity reports for 26.3 -- measured from
        # outside, so it is a number this client actually accepts. Echoing the
        # client's handshake (4294967295) produced a reply the client drew as
        # incompatible: the entry showed up, was clickable, and was red.
        "version": {"name": "26.3", "protocol": 777},
        # online=1 on purpose.
        #
        # A client with online=0 sometimes paints the entry differently, and one
        # real client here draws a zero-player entry as "offline". Claiming one
        # player costs nothing and removes that reading entirely: the list entry
        # then shows the MOTD and a player count that cannot be mistaken for a
        # dead server.
        "players": {"max": 20, "online": 1, "sample": [{"name": "test", "id": "0" * 32}]},
        "description": {"text": f"{DEFAULT_MOTD} - {port}"},
    }
    body = json.dumps(payload).encode()
    return packet(0x00, vn(len(body)) + body)


def disconnect(reason: str) -> bytes:
    # Login Disconnect, packet id 0x00 in the login state, chat component.
    text = json.dumps({"text": reason, "color": "yellow"}).encode()
    return packet(0x00, vn(len(text)) + text)


def handle(conn: socket.socket, port: int, log) -> None:
    try:
        conn.settimeout(20)
        handshake = read_exact(conn, read_vn(conn))
        i = 1
        proto = 0
        shift = 0
        while True:
            b = handshake[i]
            i += 1
            proto |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        alen = 0
        shift = 0
        n = 0
        while True:
            b = handshake[i]
            i += 1
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        i += n
        i += 2
        next_state = handshake[i]
        log(f"handshake protocol={proto} next_state={next_state}")

        if next_state == 1:
            read_exact(conn, read_vn(conn))
            conn.sendall(status(port, proto if proto else 754))
            log("status answered")
        elif next_state == 2:
            # Read the login start packet, then answer like a real server that
            # is refusing: a disconnect WITH A REASON. A client shows a blank
            # "server is offline" when there is no reason at all, which is
            # indistinguishable from a network failure.
            try:
                read_exact(conn, read_vn(conn))
            except Exception:
                pass
            conn.sendall(
                disconnect(
                    "This is the test server. It answers the list on purpose "
                    "and refuses logins: there is no world behind it yet."
                )
            )
            log("login refused with a reason")
    except Exception as e:
        log(f"error {type(e).__name__}: {e}")
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=25574)
    ap.add_argument("--minutes", type=float, default=120)
    a = ap.parse_args()

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", a.port))
    srv.listen(32)
    srv.settimeout(1.0)
    print(f"listening on 0.0.0.0:{a.port}", flush=True)

    def log(msg: str) -> None:
        line = f"{time.strftime('%H:%M:%SZ', time.gmtime())} {msg}"
        print(line, flush=True)
        # Also to a file the workflow publishes. stdout only exists while the
        # job holds the process, and the whole point of the recent changes is
        # that the process may outlive the job.
        try:
            with open(f"{STATE_DIR}/ping-{a.port}.log", "a") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    deadline = time.time() + a.minutes * 60
    while time.time() < deadline:
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        log(f"connection from {addr[0]}:{addr[1]}")
        threading.Thread(target=handle, args=(conn, a.port, log), daemon=True).start()
    srv.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
