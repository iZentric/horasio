#!/usr/bin/env python3
"""The bot must speak the protocol the server is actually speaking.

WHY THIS EXISTS
---------------
On 2026-12-08 a hold run booted Arclight, CatServer and plain Forge, put 30
bots on each, and reported 0 still connected on all three with
`ticks_sent` 0 of 54000. The verdict line said "BOȚII AU MURIT", which was
right, but the cause was in this repo:

  * `hold()` opened a second read loop on a socket the login-time reader
    already owned. Two threads on one TCP stream consume bytes out of order
    and invent frames; the server answered with
        DecoderException ... NoSuchElementException: packet_handler
    on all three jars, plain Forge included, which is what a bot bug looks
    like when it is read as a server bug.
  * (before that)` hold()` watched packet 0x21 for keep-alive. In the 1.16.5 play state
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
        # THE RULE THAT MATTERS MOST: exactly one thread reads a socket.
        # hold() opening its own read loop alongside the login-time reader
        # consumed bytes out of order and made the server decode frames that
        # were never sent -- DecoderException and "NoSuchElementException:
        # packet_handler" on all three jars, plain Forge included.
        "hold: does not open a second reader on the socket":
            "_read_packet_any" not in code and "_read_packet" not in code,
        "hold: does not send packets the reader already owns":
            "_send(" not in code,
        "hold: stops when the reader recorded an error":
            "self.error" in code,
        # A hold row that prints 0 ticks for a bot that held the whole window
        # is a lie in the harmless direction, and harmless lies still get read
        # as measurements.
        "hold: counts its own ticks":
            "ticks_sent" in code,
    }

    # THE STRUCTURAL RULE, checked on the whole file: once the login-time
    # reader owns the socket, nothing else may read it. That is the precise
    # fault -- hold() and play()'s older copy both opened a second loop
    # *concurrently* with _reader, and two threads consuming one TCP stream
    # out of order is what the server decoded as corrupt frames.
    #
    # _login and _login_compressed are not a violation: they read the login
    # response *before* calling _start_reader(), sequentially, in the same
    # thread. So the rule is about readers that coexist, not about the number
    # of functions that mention a read -- and getting that distinction wrong
    # in the check would forbid the only correct way to log in.
    ALLOWED_BEFORE_READER = {"_login", "_login_compressed", "_read_packet",
                             "_read_packet_z", "_read_packet_any", "_reader"}
    readers = {n.name for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef)
               and ("_read_packet" in ast.unparse(n)
                    or "read_varint(self.sock)" in ast.unparse(n))}
    extra = readers - ALLOWED_BEFORE_READER
    checks["no reader coexists with the login-time reader"] = not extra
    print(f"  [..] readers beyond the login-time one: "
          f"{', '.join(sorted(extra)) if extra else 'none'}")
    # and the reader must actually be started at login, or nothing keeps the
    # bot alive at all
    checks["the reader starts at login"] = "_start_reader()" in ast.unparse(
        next(n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef) and n.name == "_start_reader")) or any(
        "_start_reader()" in ast.unparse(fn)
        for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
        and fn.name in ("_login", "_login_compressed"))

    # THE SHORT-FRAME RULE, checked on the whole file: every place that builds
    # a keep-alive reply from a received payload must pad it to 8 bytes. The
    # server reads exactly one i64 and throws IndexOutOfBoundsException when it
    # gets three bytes -- log in, lost connection, same second, on every jar
    # including plain Forge, which is how a bot bug reads as four broken
    # servers.
    whole = src
    unpadded = []
    for i, line in enumerate(whole.splitlines(), 1):
        if "keep_id = body[:8]" in line and "ljust" not in line:
            unpadded.append(i)
    checks["every keep-alive reply is padded to 8 bytes"] = not unpadded
    if unpadded:
        print(f"  [..] unpadded keep_id at lines {unpadded}")

    # THE LOCK RULE, on the whole file: every write to the socket goes through
    # _send, because _send is the only place holding the per-client write lock.
    # A bare sock.sendall outside it races the reader thread and truncates a
    # frame -- one packet lost per join, roughly two bots in thirty surviving.
    # The line that did this was the Client Settings sent immediately after
    # Login Success, and it is exactly when the reader has just started.
    # comments are not code: "sock.sendall" appears in the explanation of this
    # very rule, and a check that trips over its own documentation teaches
    # people to delete the documentation.
    bare = [i for i, line in enumerate(src.splitlines(), 1)
            if "sock.sendall" in line and "with self._wlock" not in line
            and not line.lstrip().startswith("#")]
    # the single legitimate one lives inside _send, guarded by the lock; find
    # its line number so it is not counted
    send_fn = next((n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef) and n.name == "_send"), None)
    allowed = set()
    if send_fn is not None:
        for i in range(send_fn.lineno, (send_fn.end_lineno or send_fn.lineno) + 1):
            allowed.add(i)
    stray = [n for n in bare if n not in allowed]
    checks["every socket write goes through the locked _send"] = not stray
    if stray:
        print(f"  [..] unlocked writes at lines {stray}")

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
