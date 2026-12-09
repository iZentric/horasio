#!/usr/bin/env python3
"""Make the owner's mods boot on a hybrid, without editing the mods.

WHY THIS FILE EXISTS
--------------------
Arclight 1.0.25 does not boot with the owner's nine mods. The log says:

    @Redirect conflict. Skipping mixins.arclight.core.json:entity.ai.goal.
    BreakBlockGoalMixin->@Redirect::arclight$mobGriefing(...) with priority 500,
    already redirected by modernfix-forge.mixins.json:bugfix.remove_block_
    chunkloading.RemoveBlockGoalMixin->@Redirect::fireGriefingEvent(...)
    with priority 1000

    Critical injection failure: Redirector arclight$mobGriefing failed
    injection check, (0/1) succeeded.
    Fail to launch Arclight.

Two mods want to rewrite the same instruction and the higher priority one wins.
ModernFix keeps its redirect; Arclight's is declared with require=1 and throws
when it cannot apply. The server dies in bootloader code, before a world exists.

This is NOT a Rust problem and NOT a performance problem. It is a mixin
ownership conflict, and the fix is one option ModernFix already exposes:

    mixin.bugfix.remove_block_chunkloading=false

ModernFix disables the offending rule by itself when it detects the mod
"performant" -- it does not know about Arclight, because Arclight is a server
and the compat list was written for clients. So we write the disable into
config/modernfix-mixins.properties, which is the file the mod reads at the very
start of mixin initialisation, before any class is transformed.

WHY A CONFIG FILE AND NOT A PATCHED MOD
---------------------------------------
A patched jar would work once and rot on the next version. Every option on this
list is a key the mod itself publishes and documents in that same file (it
writes "Available options:" above them). Setting it is using the mod's API, and
an option the mod no longer has produces a warning line in the boot log, which
the run already captures.

WHERE IT IS APPLIED
-------------------
tools/ci/mf_hold.sh, immediately after mods/ is populated, before java runs.
tools/ci/lineup.sh, same place, when VERSIONS=mods.

Both call this file with the server directory and the cell name; the table
below decides what, if anything, that cell needs. A cell with no conflicts
writes nothing -- silence here means "no known conflict", not "we did not look",
so the boot log stays comparable with earlier receipts.

ADDING A CONFLICT
-----------------
One line in CONFLICTS with the exact rule name from the log, the file, the key,
and the command that reproduces it. A key without a reproduction is a guess and
will not be merged -- see the last three "written-not-wired" kernels for what
guesses cost.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

# (cell, file relative to the server dir, key, why + where the log proves it)
CONFLICTS = [
    ("arclight-1025", "config/modernfix-mixins.properties",
     "mixin.bugfix.remove_block_chunkloading",
     "modernfix-forge.mixins.json:bugfix.remove_block_chunkloading."
     "RemoveBlockGoalMixin takes BreakBlockGoal#func_220714_a with priority 1000; "
     "mixins.arclight.core.json:entity.ai.goal.BreakBlockGoalMixin needs the same "
     "instruction at priority 500 and require=1, so it throws InjectionError. "
     "ModernFix itself ships the disable rule for the 'performant' mod, so the "
     "key is supported by the version we run."),
    # oxihybrid is the same Arclight jar plus our mod, so it gets the same fix.
    ("oxihybrid", "config/modernfix-mixins.properties",
     "mixin.bugfix.remove_block_chunkloading",
     "same jar as arclight-1025, same conflict"),
]

HEADER = """# Written by tools/ci/hybrid_mod_fixes.py, not by hand.
#
# This file exists because ModernFix and Arclight both rewrite the same
# instruction in BreakBlockGoal and one of them has to give way. ModernFix
# exposes the switch, so the switch is what gets set -- no jar is patched.
#
# Every key below is one ModernFix documents in the comment block it writes
# itself. A key this version no longer has produces a warning in the boot log;
# the run already captures that log, so the failure mode is loud.
"""


def apply(server_dir: pathlib.Path, cell: str) -> int:
    wanted = [(f, k, why) for (c, f, k, why) in CONFLICTS if c == cell]
    if not wanted:
        return 0

    by_file: dict[str, list[tuple[str, str]]] = {}
    for f, key, why in wanted:
        by_file.setdefault(f, []).append((key, why))

    written = 0
    for rel, entries in by_file.items():
        path = server_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # Read what is there and keep it: the mod may have written its own copy
        # on a previous boot, and overwriting the whole file would revert options
        # nobody asked about.
        existing = path.read_text(encoding="utf-8") if path.exists() else None
        lines = existing.splitlines() if existing else HEADER.splitlines()
        present = set()
        out = []
        for line in lines:
            out.append(line)
            key = line.split("=", 1)[0].strip()
            if key:
                present.add(key)
        for key, why in entries:
            if key in present:
                continue
            out.append("")
            for ln in why.split(". "):
                if ln.strip():
                    out.append(f"# {ln.strip().rstrip('.')}.")
            out.append(f"{key}=false")
            written += 1
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        print(f"hybrid-fix: {cell}: {rel} <- {', '.join(k for k, _ in entries)}")

    if written:
        print(f"hybrid-fix: {written} option(s) written for {cell}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="the server directory (holds mods/, config/)")
    ap.add_argument("--cell", required=True, help="cell name, e.g. arclight-1025")
    ap.add_argument("--list", action="store_true", help="print the table and exit")
    a = ap.parse_args()

    if a.list:
        for cell, f, key, why in CONFLICTS:
            print(f"{cell:16} {f}\n{'':16} {key}=false")
        return 0

    d = pathlib.Path(a.dir)
    if not d.is_dir():
        print(f"BLOCKED: {d} is not a directory")
        return 2
    return apply(d, a.cell)


if __name__ == "__main__":
    sys.exit(main())
