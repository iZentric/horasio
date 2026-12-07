#!/usr/bin/env python3
"""Fail until our Rust actually runs inside EVERY hybrid, not just loads.

WHY THIS FILE EXISTS
--------------------
"All the hybrids in Rust" is easy to fake. The mod boots, prints

    OxiHybrid backend: native (abi 1)

and that sentence means exactly one thing: the .so loaded. It does not mean a
single line of Rust ran. Two rounds of the lineup proved it: the row with the
mod was indistinguishable from the row without it, because no kernel was ever
called. The mod was a passenger.

So the log is read for the line each kernel writes the first time it is asked
to do work. If a hybrid was measured with `rust` and that line is absent, this
script says so, by name, and exits 1.

USAGE
  verify_kernels_in_path.py bench/lineup/2026-12-07
Exit 0 only if every 'rust' cell in every day has a kernel line in its log.
"""
from __future__ import annotations

import pathlib
import re
import sys

# The lines the kernels print when they are actually used. Derived from the Java
# side (NativeLibrary / the providers), not invented here: a marker name in this
# file that no code emits would make the check always fail, and a marker that
# code emits but this file does not know would make it always pass.
# Verified against the Java sources: OxiHybridCore prints "OxiHybrid backend: ",
# the AFK provider prints "OxiHybrid afk kernel (JNI)". Anything else would be a
# marker I made up, and a made-up marker makes this test either always-fail or
# always-pass, both useless.
MARKERS = {
    "afk kernel": re.compile(r"OxiHybrid afk kernel \(JNI\)", re.I),
    "afk batch": re.compile(r"OxiHybrid afk: native batch", re.I),
    "stove kernel": re.compile(r"OxiHybrid stove kernel", re.I),
}


def check(day: pathlib.Path) -> list[str]:
    problems = []
    logs = sorted(day.glob("*.log"))
    boots = sorted(day.glob("*-boot.log"))
    if not logs and not boots:
        return [f"{day}: no logs at all"]
    # Prefer the server's own log; the tee'd summary says nothing about mods.
    for log in boots or logs:
        name = log.name
        if "-rust-" not in name:
            continue
        text = log.read_text(encoding="utf-8", errors="replace")
        if "backend:" not in text:
            problems.append(f"{name}: no 'OxiHybrid backend:' line at all -- "
                            f"the mod did not load, or the log was not kept")
            continue
        if "backend: native" not in text:
            problems.append(f"{name}: the mod loaded but fell back to Java "
                            f"(no native library) -- Rust did nothing here")
            continue
        if not any(rx.search(text) for rx in MARKERS.values()):
            problems.append(
                f"{name}: native loaded but NO kernel was ever called -- "
                f"the Rust half is a passenger in this run")
    return problems


def main() -> int:
    days = [pathlib.Path(a) for a in sys.argv[1:]] or \
           sorted(pathlib.Path("bench/lineup").glob("20*-*-*"))
    problems: list[str] = []
    for d in days:
        problems += check(d)
    print(f"checked {len(days)} day(s): {', '.join(d.name for d in days)}")
    if not problems:
        print("every rust cell called at least one kernel")
        return 0
    print()
    print("NU E ÎNDEPLINIT: Rust-ul nostru nu rulează în toate hibridele.")
    for p in problems:
        print("  X", p)
    print()
    print("Ce înseamnă: modul se încarcă, dar codul Rust nu e apelat. Un server")
    print("cu modul nostru trebuie să arate altfel decât același server fără el;")
    print("dacă arată la fel, n-am optimizat nimic, doar am adăugat un jar.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
