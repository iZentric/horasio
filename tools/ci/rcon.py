#!/usr/bin/env python3
"""Minimal RCON client -- 40 lines instead of a package.

The measurement needs to talk to the server after it has booted: force a
known set of chunks to load, then read the tick average. That is a real load
with no players, no bots, no mods and no plugins, and unlike a boot-time number
it is repeatable -- the same 49 chunks every run.

Protocol: little-endian length, id, type, body, two nulls. Type 3 = login,
type 2 = command.
"""
import socket, struct, sys, time

def pkt(rid, rtype, body):
    b = body.encode("utf8") + b"\x00\x00"
    return struct.pack("<iii", 4 + 4 + len(b), rid, rtype) + b

def read(sock):
    raw = b""
    while len(raw) < 4:
        c = sock.recv(4 - len(raw))
        if not c: raise RuntimeError("rcon: closed")
        raw += c
    (ln,) = struct.unpack("<i", raw)
    data = b""
    while len(data) < ln:
        c = sock.recv(ln - len(data))
        if not c: raise RuntimeError("rcon: closed")
        data += c
    rid, rtype = struct.unpack("<ii", data[:8])
    return rid, rtype, data[8:-2].decode("utf8", "replace")

def run(host, port, password, cmds, retries=40):
    for attempt in range(retries):
        try:
            s = socket.create_connection((host, port), timeout=10)
            break
        except OSError:
            if attempt == retries - 1: raise
            time.sleep(3)
    s.sendall(pkt(1, 3, password))
    rid, _, _ = read(s)
    if rid == -1: raise RuntimeError("rcon: bad password")
    out = []
    for c in cmds:
        s.sendall(pkt(2, 2, c))
        _, _, body = read(s)
        out.append(body)
    s.close()
    return out

if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("usage: rcon.py host port pass cmd [cmd...]", file=sys.stderr)
        sys.exit(2)
    for r in run(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:]):
        print(r)
