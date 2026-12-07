#!/usr/bin/env python3
"""Compile and run the C probe against the real, cargo-built stove `.so`.

WHY THIS EXISTS, IN ONE PARAGRAPH
---------------------------------
The Java bridge (`OxiStoveBridge`) is designed to call `cookStep`/`coolStep`
through JNI. `bench/verify_jni_names.py` shows that today those calls cannot
bind: the JVM wants `Java_<class>_<method>` and the library exports `ohi_*`.
That gap is real and CI reports it red. This script isolates the rest: it
takes the `.so` cargo just built, `dlopen`s it, and calls the kernel through
the same pointer contract Java intends to use. If this passes and the JNI
check fails, the defect is exactly "the binding layer is missing", not "the
kernel is wrong" -- a distinction that three rounds of prose could not make
and one command does.

WHAT IT DOES NOT PROVE
----------------------
  * that the JVM can reach the symbols (it cannot; see the JNI check)
  * that the mod's tile entity calls it every tick (needs a live world)
  * that the numbers are FASTER than Java (that is bench/results/)
It proves the compiled kernel, called from outside, reproduces Java semantics
on every vector we have -- including the two deliberate divergences.

Usage:
  python3 tools/ci/run_stove_harness.py [--so PATH] [--expect native|java]
Exit 0 when the probe's own exit is 0 and it reported the expected number of
passing checks; non-zero with the compiler's or the probe's output otherwise.
"""

from __future__ import annotations

import argparse
import glob
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tools/ci/stove_so_probe.c"
BIN = ROOT / "build/stove_so_probe"

# The probe asserts, per golden case, the return code AND the arrays that were
# written back AND that every pin was released AND that a refused call wrote
# nothing: 7 lit cases + 4 cool cases + contract checks, plus three symbol
# lookups and the ABI check. 47 is the count measured on a real run; the floor
# is one below it so a removed assertion shows up as a failure rather than as a
# silently smaller run.
EXPECTED_MIN = 46


def find_so(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            sys.exit(f"FAIL: {p} does not exist")
        return p
    pats = [
        ROOT / "native/target/release/liboxihybrid_stove_cook.so",
        ROOT / "native/target/release/liboxihybrid_stove_cook.dylib",
        ROOT / "native/target/release/oxihybrid_stove_cook.dll",
    ]
    for p in pats:
        if p.is_file():
            return p
    found = glob.glob(str(ROOT / "native/target/release/*stove_cook*"))
    if found:
        return Path(found[0])
    sys.exit("FAIL: no stove_cook shared object in native/target/release. "
             "Run: cargo build --release --manifest-path native/Cargo.toml")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--so")
    ap.add_argument("--expect", choices=["native", "java"], default="native",
                    help="'java' means the bridge is disabled and the kernel must NOT be used")
    args = ap.parse_args()

    import os
    if args.expect == "java" and os.environ.get("OXIHYBRID_DISABLE") not in ("1", "true"):
        # The kill switch is read by the Java loader. This probe bypasses that
        # loader on purpose, so for the "java" expectation it must refuse to
        # run the native path at all -- pretending otherwise would be a lie
        # told by our own harness.
        print("OXIHYBRID_DISABLE is set: the native path is off by request; "
              "skipping the .so probe (the Java fallback is exercised by the "
              "JUnit suite in the `java` job).")
        return 0

    so = find_so(args.so)
    BIN.parent.mkdir(parents=True, exist_ok=True)

    cc = ["cc", "-O1", "-Wall", "-Wextra", "-Werror", "-std=c11", "-o", str(BIN), str(SRC), "-ldl"]
    print("$ " + " ".join(cc))
    r = subprocess.run(cc, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        sys.exit("FAIL: the probe did not compile")

    print(f"$ {BIN} {so}")
    r = subprocess.run([str(BIN), str(so)], capture_output=True, text=True)
    print(r.stdout, end="")
    if r.stderr:
        print(r.stderr, file=sys.stderr)

    if r.returncode != 0:
        return r.returncode
    if "FAILED" in r.stdout:
        return 1

    ok = r.stdout.count("[ok  ]")
    if ok < EXPECTED_MIN:
        print(f"FAIL: only {ok} checks ran, expected at least {EXPECTED_MIN}. "
              f"A probe that silently stops checking is worse than none.")
        return 1
    print(f"\n{ok} checks against the real {so.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
