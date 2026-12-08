#!/usr/bin/env python3
"""The bot must speak the protocol the server is actually speaking.

WHY THIS EXISTS
---------------
On 2026-12-08 a hold run booted Arclight, CatServer and plain Forge, put 30
bots on each, and reported 0 still connected on all three with
`ticks_sent` 0 of 54000. The verdict line said "BOȚII AU MURIT", which was
right, but the cause was in this repo:

  * `hold()` watched packet 0x21 for keep-alive. In the 1.16.5 play state
    clientbound keep-alive is 0x1F and 0x21 is chunk_data. So it answered
    chunks with a fabricated 8-byte keep-alive built from chunk coordinates,
    and the server kicked every bot with
        DecoderException: IndexOutOfBoundsException: Index 5 out of bounds
    That exact kick appeared on plain Forge too, which is the tell: a server
    that certainly works was being fed malformed packets.
  * `hold()` used the uncompressed reader while the connection had Set
    Compression applied at the threshold in our own server.properties.
  * `hold()` never sent teleport_confirm, so the joining player stayed "in
    teleport", got no chunks, and had no movement applied.

Every one of those three is described in `_reader`'s own docstring as a bug
that was already fixed there. `hold` was the older copy. A comment cannot
enforce that; this check can.

WHAT IT CHECKS
--------------
Structural, on the parsed function body and with the docstring excluded, so
prose about 0x21 cannot satisfy a check about code. It does not need a
Minecraft server, which means it runs in CI on every push.
"""
from __future__ import annotations

import ast
import pathlib
import sys

SRC = (pathlib.Path(__file__).resolve().parent.parent
       / "tools" / "ci" / "loadbot.py")


def main() -> int:
    src = SRC.read_text()
    tree = ast.parse(src)

    fn = next((n for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef) and n.name == "hold"), None)
    if fn is None:
        print("FAIL: loadbot.py has no hold()")
        return 1

    # Everything except the docstring: a check must not be satisfied by a
    # sentence describing the fix.
    body = fn.body[1:] if (fn.body and isinstance(fn.body[0], ast.Expr)
                           and isinstance(fn.body[0].value, ast.Constant)) else fn.body
    code = "\n".join(ast.unparse(stmt) for stmt in body)

    checks = {
        # The id table, not a remembered literal. 0x21 is chunk_data.
        "hold: keep-alive comes from the CB table":
            "CB['keep_alive']" in code,
        "hold: no hardcoded 0x21":
            "0x21" not in code,
        "hold: answers on the SB keep-alive id":
            "SB['keep_alive']" in code,
        # Compression is on for every real server; the raw reader misslices.
        "hold: reads in the connection's current framing":
            "_read_packet_any" in code,
        # Without this the player never leaves the teleport and gets no chunks.
        "hold: confirms player position and look":
            "send_teleport_confirm" in code,
        # A kick must be recorded, not silently turned into a disconnect.
        "hold: records a kick":
            "CB['disconnect']" in code,
        # One malformed frame is one malformed frame.
        "hold: survives a bad packet":
            "bad_packets" in code,
    }

    bad = 0
    for name, ok in checks.items():
        print(f"  [{'ok  ' if ok else 'FAIL'}] {name}")
        bad += 0 if ok else 1

    if bad:
        print(f"\n{bad} check(s) failed -- the bot would blame the server again")
        return 1
    print(f"\nall {len(checks)} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
