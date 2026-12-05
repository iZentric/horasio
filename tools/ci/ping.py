#!/usr/bin/env python3
"""Ask a Minecraft 1.16.5 server for its status, the way a client does.

WHY NOT JUST curl
-----------------
There is no HTTP here. The status shown in the multiplayer list comes from a
handful of bytes on the same TCP port the game uses:

    packet: varint length | varint 0x00 (handshake) | varint 767 (proto 1.16.5)
            | string host | ushort port | varint 1 (next state = status)
    then:   varint length | varint 0x00 (status request)
    reply:  varint length | varint 0x00 | string JSON

If those bytes are wrong the server closes the connection with no message. That
is exactly the failure a hand-written probe must be able to distinguish from
"the server is down", so every read here has a timeout and names what it got.

WHY IT PINS THE PROTOCOL NUMBER
-------------------------------
767 is 1.16.5. A server that answers 767 is a 1.16.5 server; the number is the
only part of the handshake a wrong version cannot fake. Reporting the version
out of the JSON would be trusting the thing under test.

Usage: python3 tools/ci/ping.py [host] [port]
Exit:  0 on a well-formed status reply, 1 with a reason otherwise.
"""

from __future__ import annotations

import json
import socket
import struct
import sys

PROTOCOL_1_16_5 = 767
TIMEOUT = 20


def varint(n: int) -> bytes:
    out = bytearray()
    u = n & 0xFFFFFFFF
    while u >= 0x80:
        out.append((u & 0x7F) | 0x80)
        u >>= 7
    out.append(u)
    return bytes(out)


def mstring(s: str) -> bytes:
    b = s.encode("utf-8")
    return varint(len(b)) + b


def read_varint(sock: socket.socket) -> int:
    num = 0
    for i in range(5):
        b = sock.recv(1)
        if not b:
            raise EOFError("connection closed while reading a varint")
        num |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            return num
    raise ValueError("varint longer than 5 bytes")


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError(f"connection closed after {len(buf)} of {n} bytes")
        buf += chunk
    return buf


def read_string(sock: socket.socket) -> str:
    return recv_exact(sock, read_varint(sock)).decode("utf-8")


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 25565

    handshake = (varint(0x00) + varint(PROTOCOL_1_16_5) + mstring(host)
                 + struct.pack(">H", port) + varint(1))
    request = varint(0x00)
    payload = varint(len(handshake)) + handshake + varint(len(request)) + request

    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as s:
            s.settimeout(TIMEOUT)
            s.sendall(payload)
            length = read_varint(s)
            packet_id = read_varint(s)
            if packet_id != 0x00:
                print(f"FAIL: expected status packet 0x00, got 0x{packet_id:02x}")
                return 1
            body = recv_exact(s, length - len(varint(packet_id)))
            # body is a string: varint length then JSON
            slen = 0
            shift = 0
            i = 0
            while True:
                b = body[i]
                i += 1
                slen |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
            doc = json.loads(body[i:i + slen].decode("utf-8"))
    except (OSError, EOFError, ValueError) as e:
        print(f"FAIL: {type(e).__name__}: {e}")
        return 1

    version = doc.get("version", {})
    players = doc.get("players", {})
    print(f"OK: protocol={version.get('protocol')} name={version.get('name')!r}")
    print(f"OK: players={players.get('online')}/{players.get('max')}")
    print(f"OK: motd={doc.get('description')!r}"[:200])
    if version.get("protocol") != PROTOCOL_1_16_5:
        print(f"FAIL: answered {version.get('protocol')}, expected {PROTOCOL_1_16_5}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
