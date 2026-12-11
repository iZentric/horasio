"""Poate un jucator sa ajunga la server?

Verifica doua lucruri, si le tine separate pentru ca au insemnataturi
diferite cand owner-ul nu poate intra:

  1. socket TCP -- se deschide? Daca nu: nu asculta, sau firewall-ul opreste.
  2. handshake Minecraft -- raspunde? Daca TCP se deschide dar handshake-ul
     nu raspunde, ceva asculta pe port dar nu e un server Minecraft (sau e
     inca la boot).

Assert-ul de pe 6 decembrie a ratat tocmai distinctia asta si a raportat
"RASPUNDE la status: 702B" pentru un socket care nu era inca server.
"""

from __future__ import annotations

import socket
import struct
import sys


def _varint(value: int) -> bytes:
    out = b""
    while True:
        byte = value & 0x7F
        value >>= 7
        out += struct.pack("B", byte | (0x80 if value else 0))
        if not value:
            return out


def _handshake(host: str, port: int) -> bytes:
    """Status request, protocol 754 (1.16.5), as the client sends it."""
    body = (
        b"\x00"                       # packet id: handshake
        + _varint(754)                # protocol version
        + _varint(len(host.encode())) + host.encode()
        + struct.pack(">H", port)
        + b"\x01"                     # next state: status
    )
    return _varint(len(body)) + body + _varint(1) + b"\x00"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: probe.py <host> [port]")
        return 2
    host = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 25574
    if host in ("", "?"):
        print("   adresa necunoscuta; sar peste proba")
        return 0

    s = socket.socket()
    s.settimeout(8)
    try:
        s.connect((host, port))
    except Exception as exc:                                # noqa: BLE001
        print(f"   TCP  {host}:{port} -- NU: {type(exc).__name__}: {exc}")
        print("        daca e 'timed out': firewall. 'refused': nu asculta.")
        return 1
    print(f"   TCP  {host}:{port} -- deschis")

    try:
        s.sendall(_handshake(host, port))
        first = s.recv(1)
        if not first:
            print("   MC   -- socket-ul s-a inchis fara sa raspunda")
            return 1
        # raspunsul la status incepe cu lungimea, apoi id-ul 0x00
        rest = s.recv(4096)
        payload = first + rest
        print(f"   MC   -- raspunde, {len(payload)} bytes de status")
        return 0
    except Exception as exc:                                # noqa: BLE001
        print(f"   MC   -- n-a raspuns la handshake: {type(exc).__name__}: {exc}")
        print("        ceva asculta pe port, dar nu e inca serverul")
        return 1
    finally:
        s.close()


if __name__ == "__main__":
    sys.exit(main())
