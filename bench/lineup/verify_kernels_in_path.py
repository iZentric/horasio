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
#
# The FIRST marker is the one the mod itself writes after a real call whose
# answer was checked against the Java implementation (NativeSelfTest). It is the
# only one that means "a kernel ran and returned a correct result", rather than
# "somebody called something". The others are per-kernel lines from the kernels
# themselves, kept because a server with EssentialsX prints them too -- but a
# rust cell is only accepted on a line that proves an answer was right.
PROOF = re.compile(r"OxiHybrid kernel: kernel apelat", re.I)
MARKERS = {
    "selftest": PROOF,
    "afk kernel": re.compile(r"OxiHybrid afk kernel \(JNI\)", re.I),
    "afk batch": re.compile(r"OxiHybrid afk: native batch", re.I),
    "stove kernel": re.compile(r"OxiHybrid stove kernel", re.I),
    "native line": re.compile(r"\[OxiHybrid/native\] \w+: kernel apelat", re.I),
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
        # The backend line is written by OxiHybridCore in Romanian, so the old
        # check for the English string "backend: native" reported "fell back to
        # Java (no native library)" for logs that said "nativ activ (ABI 1)".
        # A verifier that misreads its own evidence is worse than no verifier:
        # it sent the last two rounds looking for a packaging bug that had
        # already been fixed. Both spellings are accepted; anything else is not.
        if "OxiHybrid backend" not in text:
            problems.append(f"{name}: no 'OxiHybrid backend:' line at all -- "
                            f"the mod did not load, or the log was not kept")
            continue
        loaded = ("nativ activ" in text) or ("backend: native" in text)
        if not loaded:
            why = next((ln.strip() for ln in text.splitlines()
                        if "OxiHybrid backend" in ln), "(backend line not readable)")
            problems.append(f"{name}: the mod loaded but the native half is not active "
                            f"-- Rust did nothing here. Log said: {why[-160:]}")
            continue
        if not PROOF.search(text):
            # A per-kernel line without the checked answer is weaker evidence:
            # the call may have been made with a wrong signature and returned an
            # error, which the old exports did on every single call.
            weak = [k for k, rx in MARKERS.items() if rx.search(text)]
            problems.append(
                f"{name}: native loaded but no kernel returned a checked answer"
                + (f" (only weaker markers: {', '.join(weak)})" if weak else
                   " -- the Rust half is a passenger in this run"))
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
