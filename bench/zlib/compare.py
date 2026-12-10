#!/usr/bin/env python3
"""Two races, one table, and a verdict that is allowed to say 'no'.

The rule this file enforces: a kernel that is not faster does not get wired.
Seven kernels in this repo were written, packed, and never called. Two were
measured and rejected. This one gets a number before it gets a call site.

Input: the Java race and the Rust race, both printed by the programs next to
this file. Output: nanoseconds per call for each, the ratio, and one sentence.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def parse(stdout: str) -> dict[str, tuple[int, int]]:
    out = {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 3:
            continue
        name, nbytes, ns = parts
        out[name] = (int(nbytes), int(ns))
    return out


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=1800)
    if p.returncode != 0:
        print(f"FAILED: {' '.join(cmd)}", file=sys.stderr)
        print(p.stdout[-3000:], file=sys.stderr)
        print(p.stderr[-3000:], file=sys.stderr)
        sys.exit(1)
    return p.stdout


def main() -> int:
    java_out = run(["java", "-XX:+UseSerialGC", "-Xms512M", "-Xmx512M",
                    "bench/zlib/ZlibRace.java"], ROOT)
    rust_out = run(["cargo", "run", "--release", "-q",
                    "-p", "oxihybrid-packet-zlib", "--example", "race"], ROOT / "native")

    java = parse(java_out)
    rust = parse(rust_out)
    if not java or not rust:
        print("no numbers parsed", file=sys.stderr)
        return 1

    print("| payload | bytes | JDK ns/call | Rust ns/call | Rust vs JDK |")
    print("|---|---|---|---|---|")
    wins = 0
    rows = []
    for name in java:
        if name not in rust:
            continue
        nbytes, j_ns = java[name]
        _, r_ns = rust[name]
        ratio = r_ns / j_ns if j_ns else float("nan")
        verdict = "faster" if ratio < 0.95 else ("slower" if ratio > 1.05 else "same")
        if ratio < 0.95:
            wins += 1
        rows.append(f"| {name} | {nbytes} | {j_ns} | {r_ns} | {ratio:.2f}x {verdict} |")
        print(rows[-1])

    print()
    if wins == 0:
        print("VERDICT: the kernel is not faster on any payload. Do not wire it.")
        print("A call site that is not faster is a new failure mode for no reason,")
        print("which is the definition of what this project is trying not to be.")
        return 0
    print(f"VERDICT: faster on {wins}/{len(rows)} payloads.")
    print("Wiring is justified only for the payloads that won, and the hook must")
    print("fall back for the rest -- a slower case inside a hot loop is worse than")
    print("no kernel at all.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
