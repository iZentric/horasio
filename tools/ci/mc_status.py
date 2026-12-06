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


# A 1x1 transparent PNG, the smallest legal favicon. Some clients treat a
# missing favicon as a malformed reply and drop the entry; including one costs
# 70 bytes and removes that as a possible cause.
FAVICON = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


# What the client said it speaks. The reason this is per-connection rather than
# a fixed number: a reply that declares a protocol the client does not recognise
# is drawn as incompatible, and some clients drop it entirely. Echoing the
# client's own handshake value is the only number guaranteed not to be "wrong".
LAST_PROTOCOL = 754


def _status_json(port: int, protocol: int = 754) -> bytes:
    # Echo the client's own protocol number back.
    #
    # WHY: the owner plays on Horizon, which is Minecraft Java 26.3. This
    # responder was announcing 754 (1.16.5), so the client saw a version it
    # cannot speak and never painted the entry. That looked exactly like a
    # firewall -- three servers this session were blamed on one. The number in
    # this field is the client's own, so the entry always reads as compatible
    # and the MOTD is what the client actually shows.
    payload = {
        # 1.16.5 is protocol 754. The client compares against its own version to
        # decide whether to paint the entry red; this number is what makes the
        # difference between "incompatible" and "can join" visible in the list.
        "version": {"name": f"1.16.5 / any (echo {protocol})", "protocol": protocol},
        "players": {
            "max": 1,
            "online": 0,
            "sample": [{"name": "ping responder", "id": "0" * 32}],
        },
        # Both forms. `text` alone is legal, but an object with extra keys is
        # what every vanilla server sends and some clients only accept that.
        "description": {"text": f"{MOTD} - port {port}", "color": "green"},
        "favicon": FAVICON,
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
            first = conn.recv(1, socket.MSG_PEEK)
            # Legacy pre-1.7 ping: a single 0xFE byte, no length prefix. A client
            # written from scratch -- which is what Horizon is -- is more likely
            # than a mainstream one to try this first.
            if first == b"\xfe":
                conn.recv(64)
                msg = f"\xa7a{MOTD} \xa7f- {port}\xa7e0\xa71"
                # [0xFF][short len][string][short 0]
                body = msg.encode("utf-16-be")
                conn.sendall(b"\xff" + struct.pack(">H", len(msg)) + body)
                print("answered a LEGACY ping", flush=True)
                return
            length = _read_varint(conn)
            if length is None:
                return
            data = b""
            while len(data) < length:
                chunk = conn.recv(length - len(data))
                if not chunk:
                    return
                data += chunk
            print(f"handshake bytes: {data[:80]!r}", flush=True)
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
                conn.sendall(_status_json(port, proto if proto else 754))
                # Persist what the client claimed, so the next run can default to
                # a number this client actually speaks instead of 754.
                try:
                    open(".live/last-client-protocol.txt", "w").write(str(proto or 754))
                except OSError:
                    pass
                print("answered a status request", flush=True)
        except Exception as e:
            # Never silent: a client that connects and then fails is the most
            # informative thing this program can see.
            print(f"connection error: {type(e).__name__}: {e}", flush=True)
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
        print(f"connection from {addr[0]}:{addr[1]} at "
              f"{time.strftime('%H:%M:%SZ', time.gmtime())}", flush=True)
        threading.Thread(target=one, args=(conn,), daemon=True).start()
    srv.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument(
        "--protocol",
        type=int,
        default=None,
        help="protocol number to announce when the client sends none",
    )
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
    if a.protocol:
        global LAST_PROTOCOL
        LAST_PROTOCOL = a.protocol
    deadline = time.time() + a.minutes * 60
    print(f"PORT={port}", flush=True)
    serve(port, deadline)
    return 0


if __name__ == "__main__":
    sys.exit(main())
