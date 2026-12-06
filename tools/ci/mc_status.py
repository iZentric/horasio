#!/usr/bin/env python3
"""A Minecraft server-list entry, with no server behind it.

WHY THIS EXISTS
---------------
Three servers have been started on this machine and the owner could not see any
of them in the multiplayer list. Every version of the test so far needed
something to work first: a jar to download, a world to generate, Forge to load.
Each of those is a place where the test can fail for a reason that has nothing
to do with the question.

So: no jar. This speaks the one part of the protocol that matters for the
server list -- handshake, status request, status response -- and nothing else.
If the owner's client shows "PORT WORKS" next to an address, then the network
path from their machine to this port is open and every earlier failure was
inside the game. If it shows nothing, the path is closed and no jar will fix it.

It refuses every login on purpose. It is a ping responder, not a server.

    python3 tools/ci/mc_status.py --port 0 --minutes 20
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time

MOTD = "PORT WORKS"


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _read_varint(sock: socket.socket) -> int | None:
    n = 0
    shift = 0
    while True:
        chunk = sock.recv(1)
        if not chunk:
            return None
        b = chunk[0]
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n
        if shift > 35:
            return None


def _status_json(port: int) -> bytes:
    payload = {
        # 1.16.5 is protocol 754. The client compares against its own version to
        # decide whether to paint the entry red; this number is what makes the
        # difference between "incompatible" and "can join" visible in the list.
        "version": {"name": "1.16.5", "protocol": 754},
        "players": {"max": 1, "online": 0, "sample": []},
        "description": {"text": f"{MOTD} - port {port}"},
    }
    body = json.dumps(payload).encode()
    pkt = b"\x00" + _varint(len(body)) + body
    return _varint(len(pkt)) + pkt


def serve(port: int, deadline: float) -> None:
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(16)
    print(f"listening on 0.0.0.0:{srv.getsockname()[1]}", flush=True)

    def one(conn: socket.socket) -> None:
        try:
            conn.settimeout(10)
            length = _read_varint(conn)
            if length is None:
                return
            data = b""
            while len(data) < length:
                chunk = conn.recv(length - len(data))
                if not chunk:
                    return
                data += chunk
            # data[0] is the packet id: 0x00 handshake, 0x01 status request.
            if data and data[0] == 0x00:
                # Handshake: protocol, address, port, next state. Next state 1
                # means "status", 2 means "login". We answer 1 and drop 2.
                i = 1
                for _ in range(2):
                    n = 0
                    shift = 0
                    while True:
                        b = data[i]
                        i += 1
                        n |= (b & 0x7F) << shift
                        shift += 7
                        if not b & 0x80:
                            break
                    if _ == 0:
                        proto = n
                    else:
                        i += n
                i += 2
                nxt = data[i]
                if nxt == 2:
                    print("refused a login: this is a ping responder", flush=True)
                    return
                length = _read_varint(conn)
                if length is None:
                    return
                req = b""
                while len(req) < length:
                    chunk = conn.recv(length - len(req))
                    if not chunk:
                        return
                    req += chunk
                conn.sendall(_status_json(port))
                print("answered a status request", flush=True)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    srv.settimeout(1.0)
    while time.time() < deadline:
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        print(f"connection from {addr[0]}:{addr[1]}", flush=True)
        threading.Thread(target=one, args=(conn,), daemon=True).start()
    srv.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=20)
    a = ap.parse_args()
    # Reserve the port first so the number printed is the number that will be
    # used; the kernel picks it, because every guessed port so far was wrong.
    # --port given: use it as asked. --port 0: the kernel assigns one, which is
    # the only way to be sure nothing else already holds it. Both are printed.
    if a.port:
        port = a.port
    else:
        probe = socket.socket()
        probe.bind(("0.0.0.0", 0))
        port = probe.getsockname()[1]
        probe.close()
    deadline = time.time() + a.minutes * 60
    print(f"PORT={port}", flush=True)
    serve(port, deadline)
    return 0


if __name__ == "__main__":
    sys.exit(main())
