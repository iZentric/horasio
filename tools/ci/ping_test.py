#!/usr/bin/env python3
"""Probe a server with a status ping and print what it said.

This is the only honest way to check a Minecraft server without a client: send
the handshake with next-state=1, ask for status, read the JSON. If a server
answers this, it is speaking the protocol; if it does not, nothing else it claims
matters.
"""
import socket, struct, json, sys

def varint(v):
    out = b""
    v &= 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out += bytes([b | 0x80])
        else:
            out += bytes([b])
            return out

def string(s):
    b = s.encode()
    return varint(len(b)) + b

def packet(pid, body):
    inner = varint(pid) + body
    return varint(len(inner)) + inner

def read_varint(buf, pos):
    v = 0
    sh = 0
    while True:
        b = buf[pos]
        pos += 1
        v |= (b & 0x7F) << sh
        if not b & 0x80:
            return v, pos
        sh += 7

def main(host="127.0.0.1", port=25565, want_protocol=754):
    try:
        s = socket.create_connection((host, port), timeout=10)
    except OSError as e:
        print("FAIL: connect:", e)
        return 1
    s.sendall(packet(0x00, varint(want_protocol) + string(host) + struct.pack(">H", port) + varint(1)))
    s.sendall(packet(0x00, b""))
    raw = b""
    while len(raw) < 5:
        chunk = s.recv(4096)
        if not chunk:
            break
        raw += chunk
    s.close()
    if not raw:
        print("FAIL: no answer")
        return 1
    _, p = read_varint(raw, 0)
    pid, p = read_varint(raw, p)
    slen, p = read_varint(raw, p)
    js = raw[p:p + slen].decode("utf-8", "replace")
    print("STATUS:", js[:200])
    try:
        data = json.loads(js)
    except Exception:
        print("FAIL: not JSON")
        return 1
    proto = data.get("version", {}).get("protocol")
    print("protocol:", proto, "version:", data.get("version", {}).get("name"),
          "motd:", (data.get("description") or {}).get("text"))
    if proto != want_protocol:
        print("FAIL: answered a different protocol")
        return 1
    print("PING OK")
    return 0

if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 25565
    sys.exit(main(host, port))
