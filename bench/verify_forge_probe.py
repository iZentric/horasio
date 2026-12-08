#!/usr/bin/env python3
"""Prove the Forge probe reads the right packet ids, before it reports anything.

WHY
---
tools/ci/forge_probe.js printed the opposite of the truth for two runs, and both
times the mistake was a constant, not a judgement: first \\0FML\\0 outside the
packet, then the 1.16.5 login packet ids swapped (0x00 is Disconnect, 0x02 is
Login Success). A probe that cannot be tested is a random number generator with
a network card.

So this test plays the server, twice, in both branches Forge has:

  A. vanilla handshake (no marker)      -> reply Disconnect, as Forge does when
                                           channel mods are installed
  B. marked handshake (\\0FML\\0)         -> stay silent, as Forge does while it
                                           waits for a mod registry

and asserts what the probe reports for each. It also asserts the marker is
inside the address string, because that was bug number two.

Run: python3 bench/verify_forge_probe.py
Needs: node (available in this sandbox and on the runner).
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tools/ci/forge_probe.js"

checks = 0
failures: list[str] = []


def check(what: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if ok:
        print(f"  [ok  ] {what}")
    else:
        failures.append(what)
        print(f"  [FAIL] {what}" + (f" — {detail}" if detail else ""))


def varint(n: int) -> bytes:
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def read_varint(buf: bytes, i: int) -> tuple[int, int]:
    n = s = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << s
        s += 7
        if not b & 0x80:
            return n, i


class FakeForge(threading.Thread):
    """One connection: record the address, answer like Forge would."""

    def __init__(self, port: int):
        super().__init__(daemon=True)
        self.port = port
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(1)
        self.address = None

    def run(self) -> None:
        conn, _ = self.sock.accept()
        data = conn.recv(4096)
        # THE FRAME, IN ORDER -- getting this wrong is how this test lied once:
        #   varint packet_length | varint packet_id | varint protocol |
        #   varint address_len | address bytes | u16 port | varint next_state
        # The first version read the length prefix as the packet id, so every
        # field shifted by one and the address came back with the length byte
        # glued to the front. The probe was right; the referee was wrong.
        _length, i = read_varint(data, 0)
        _pid, i = read_varint(data, i)
        _protocol, i = read_varint(data, i)
        alen, i = read_varint(data, i)
        self.address = data[i:i + alen].decode("utf-8", "replace")
        if "FML" not in self.address:
            reason = b"This server has mods that require Forge to be installed on the client."
            payload = bytes([0x00]) + varint(len(reason)) + reason  # 0x00 = Disconnect
            conn.sendall(varint(len(payload)) + payload)
        # marker present: say nothing, like Forge waiting for a mod registry
        time.sleep(0.5)
        conn.close()
        self.sock.close()


def run_probe(port: int, extra: list[str]) -> dict:
    r = subprocess.run(["node", str(PROBE), "127.0.0.1", str(port), "TestBot"] + extra,
                       capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"verdict": "NO-JSON", "stdout": r.stdout[-400:], "stderr": r.stderr[-400:]}


def main() -> int:
    if not PROBE.exists():
        print(f"BLOCKED: {PROBE} is missing")
        return 2
    r = subprocess.run(["node", "--check", str(PROBE)], capture_output=True, text=True)
    check("probe parses", r.returncode == 0, r.stderr[-300:])

    # A: no marker -> Forge rejects -> the probe must report the rejection
    srv = FakeForge(25611)
    srv.start()
    got = run_probe(25611, ["--no-fml"])
    srv.join(timeout=5)
    check("no-marker: address has no FML marker", srv.address == "127.0.0.1", repr(srv.address))
    check("no-marker: probe reports the rejection", got.get("verdict") == "disconnect-message-seen",
          str(got.get("verdict")))
    reason = " ".join(s.get("note", "") for s in got.get("steps", []) if s.get("step") == "disconnect")
    check("no-marker: the reason text is the server's", "require Forge" in reason, reason[:120])

    # B: marked -> Forge silent -> the probe must NOT claim a rejection or a login
    srv = FakeForge(25612)
    srv.start()
    got = run_probe(25612, [])
    srv.join(timeout=5)
    check("marker: address carries \\0FML\\0", srv.address == "127.0.0.1\0FML\0", repr(srv.address))
    check("marker: probe does not invent a rejection", got.get("verdict") == "modded-silence",
          str(got.get("verdict")))
    check("marker: probe does not claim login", got.get("verdict") != "login-accepted")

    # C: the id map, asserted directly. A server that answers 0x02 must be read
    # as a login, and one that answers 0x00 as a rejection. This is the exact
    # inversion that produced two wrong reports.
    class Direct(FakeForge):
        def __init__(self, port, pkt):
            super().__init__(port)
            self.pkt = pkt

        def run(self):
            conn, _ = self.sock.accept()
            conn.recv(4096)
            if self.pkt == 0x02:
                conn.sendall(varint(1) + bytes([0x02]))
            else:
                reason = b"no"
                payload = bytes([0x00]) + varint(len(reason)) + reason
                conn.sendall(varint(len(payload)) + payload)
            time.sleep(0.2)
            conn.close()
            self.sock.close()

    srv = Direct(25613, 0x02)
    srv.start()
    got = run_probe(25613, ["--no-fml"])
    srv.join(timeout=5)
    check("0x02 is read as Login Success", got.get("verdict") == "login-accepted", str(got.get("verdict")))

    srv = Direct(25614, 0x00)
    srv.start()
    got = run_probe(25614, ["--no-fml"])
    srv.join(timeout=5)
    check("0x00 is read as Disconnect", got.get("verdict") == "disconnect-message-seen", str(got.get("verdict")))

    print(f"\n{'all' if not failures else str(len(failures)) + ' failed of'} {checks} checks"
          + ("" if not failures else ": " + ", ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
