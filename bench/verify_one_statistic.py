#!/usr/bin/env python3
"""The delta column must not compare a mean to a median, or Java to Java.

WHY THIS EXISTS
---------------
docs/HIBRIZI-PROBLEME.csv printed +20.7% for oxihybrid-with-Rust for two days.
It was arithmetic on a column that had two definitions (Paper's mean on one day,
our p50 over 5-second windows on the next) and on runs where no kernel was ever
called. Both failures were invisible in the output: the number looked like a
number.

So this checks the properties that made it wrong, on the artefact, not on the
generator:

  1. every non-empty delta names the statistic it came from, and that statistic
     is the same for the stock and rust columns of that row;
  2. a non-empty delta means a kernel actually ran in the rust rows -- a delta
     labelled Rust over rows where native was never called is a lie no matter
     how the arithmetic came out;
  3. no row pools the two note shapes: if a cell has both `tick_p50=` and
     `tick=` rows, exactly one definition may reach the median.
"""
from __future__ import annotations

import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLE = ROOT / "docs/HIBRIZI-PROBLEME.csv"

REQUIRED = ["hybrid", "stock_mspt_p50", "rust_mspt_p50", "delta_pct",
            "statistic", "rust_kernel_called", "comparable"]


def main() -> int:
    if not TABLE.exists():
        print(f"BLOCKED: {TABLE} does not exist")
        return 2
    rows = list(csv.DictReader(open(TABLE, encoding="utf-8")))
    bad = []

    header = set(rows[0].keys()) if rows else set()
    for col in REQUIRED:
        if col not in header:
            bad.append(f"column {col!r} is missing: a reader cannot tell which "
                       f"statistic the numbers are")

    for r in rows:
        name = r.get("hybrid", "?")
        delta = (r.get("delta_pct") or "").strip()
        stat = (r.get("statistic") or "").strip()
        called = (r.get("rust_kernel_called") or "").strip()
        comparable = (r.get("comparable") or "").strip()

        if delta:
            if not stat or stat == "MIXED":
                bad.append(f"{name}: delta {delta} but statistic is "
                           f"{stat or 'empty'} -- a delta must name one statistic")
            if comparable != "yes":
                bad.append(f"{name}: delta {delta} on rows marked "
                           f"comparable={comparable or 'empty'}")
            ran = called.split("/")[0] if "/" in called else "0"
            if ran in ("", "0"):
                bad.append(f"{name}: delta {delta} but rust_kernel_called={called} "
                           f"-- Java measured against Java, labelled Rust")
        else:
            # Empty is the honest value here, but it must say why.
            if comparable == "yes":
                bad.append(f"{name}: comparable=yes but no delta -- if the rows "
                           f"can be compared, print the number")

    for b in bad:
        print(f"  [FAIL] {b}")
    print(f"\n{'FAILED' if bad else 'ok:'} {len(bad)} problem(s) in "
          f"{len(rows)} row(s)")
    print("A delta is a claim about Rust. These three checks are what made the "
          "first version of this table print +20.7% for a kernel that never ran.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
