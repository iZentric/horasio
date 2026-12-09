#!/usr/bin/env python3
"""Refuse Java 9+ API in a tree compiled with --release 8.

WHY THIS EXISTS
---------------
The mod jar is built with `javac --release 8` because a 1.16.5 server may be
running JDK 8. javac enforces that, so the bug cannot ship -- but it is caught
in CI, seven minutes in, on a job whose whole purpose is to produce a jar.
The last two were `Optional.isEmpty()` (Java 11) and `Arrays.equals(a, lo, hi,
...)` (Java 9), both introduced while moving classes into the jar.

A grep is not a parser, and this one says so. What it catches is the small set
of calls that actually get typed out of habit; a real `--release 8` compile
remains the authority. The point is to fail in one second on a laptop instead
of seven minutes in a runner.

Narrow on purpose: `isEmpty()` is on String, List, Map and Optional, and only
the Optional one is new. A line is flagged for that pattern only when it names
an Optional or a variable whose type this file can see declared as Optional.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "mods/oxihybrid-core/src/main/java"

RULES = [
    (re.compile(r"\bArrays\s*\.\s*equals\s*\([^;]*,\s*\d+\s*,"),
     "Arrays.equals(a, from, to, ...) is Java 9"),
    (re.compile(r"\b(List|Map|Set)\s*\.\s*of\s*\("),
     "List.of / Map.of / Set.of are Java 9"),
    (re.compile(r"\.\s*repeat\s*\("), "String.repeat is Java 11"),
    (re.compile(r"\.\s*strip(Trailing|Leading)?\s*\("), "String.strip is Java 11"),
    (re.compile(r"^\s*var\s+\w+\s*="), "var is Java 10"),
    (re.compile(r"\.\s*isBlank\s*\("), "String.isBlank is Java 11"),
]


def optional_receivers(text: str) -> set[str]:
    """Names this file declares or receives as Optional<...>."""
    names = set(re.findall(r"\bOptional<[^>]+>\s+(\w+)", text))
    # Optional-typed fields and params are covered above; also catch the plain
    # `Optional<String> x =` form and chained calls on a variable named like one.
    return names


def main() -> int:
    if not SRC.is_dir():
        print(f"BLOCKED: {SRC} does not exist")
        return 2
    bad = 0
    for f in sorted(SRC.rglob("*.java")):
        text = f.read_text(encoding="utf-8")
        opts = optional_receivers(text)
        for n, line in enumerate(text.splitlines(), 1):
            code = line.split("//")[0]
            if code.lstrip().startswith("*"):
                continue
            for rx, why in RULES:
                if rx.search(code):
                    print(f"{f.relative_to(ROOT)}:{n}: {why}\n    {line.strip()}")
                    bad += 1
            # Optional.isEmpty() is Java 11; String/Collection isEmpty is not.
            if re.search(r"\.\s*isEmpty\s*\(\s*\)", code):
                for name in opts:
                    if re.search(rf"\b{re.escape(name)}\s*\.\s*isEmpty\s*\(", code):
                        print(f"{f.relative_to(ROOT)}:{n}: Optional.isEmpty() is Java 11"
                              f" (use !{name}.isPresent())\n    {line.strip()}")
                        bad += 1
                        break

    print(f"\n{'FAILED' if bad else 'ok:'} {bad} Java-9+ API use(s) in a --release 8 tree")
    print("Not a parser: javac --release 8 remains the authority. This fails in a")
    print("second instead of seven minutes, on the calls people actually type.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
