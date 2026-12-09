#!/usr/bin/env python3
"""Rank the lineup: median of the repetitions, with the spread next to it.

THE RULE THIS FILE ENFORCES
---------------------------
A cell is only ranked if it has at least two successful repetitions. With one,
the spread is unknown, and this project has already published a 0.32 % and a
0.52 % for the same configuration in the same afternoon. A ranking built on one
run per cell ranks the runner's mood.

The output is a markdown table sorted by the metric, with the min-max range
printed beside every median. A cell whose ranges overlap the next cell's is
marked as tied, because "0.31 beats 0.38" is not a finding when the ranges are
0.24-0.47 and 0.31-0.46.
"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict


def load(path: str):
    cells = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("status") != "measured":
                continue
            key = (row["candidate"], row["variant"])
            cells[key].append(row)
    return cells


def num(row, field):
    # A column that a day's CSV does not have yet is "not measured", not a
    # crash. The schema changed once already; a report that dies on an old file
    # is a report nobody can rerun.
    if field not in row:
        return None
    try:
        return float(row[field])
    except (TypeError, ValueError):
        return None


def summary(rows, field):
    vals = [v for v in (num(r, field) for r in rows) if v is not None]
    if not vals:
        return None
    return statistics.median(vals), min(vals), max(vals), len(vals)


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "bench/lineup/raw.csv"
    cells = load(path)
    ranked = []
    for (cand, var), rows in cells.items():
        s = summary(rows, "cpu_pct_per_player")
        if s is None or s[3] < 2:
            ranked.append((cand, var, None, rows))
            continue
        ranked.append((cand, var, s, rows))
    ranked.sort(key=lambda t: (t[2][0] if t[2] else 9e9))

    print("| # | Candidate | Variant | CPU %/player (median) | range | runs | TPS 5s | overruns | boot s | RAM MB |")
    print("|---|---|---|---|---|---|---|---|---|---|")

    def fmt(t):
        return f"{t[0]:.1f}" if t else "–"

    prev = None
    rank_no = 0
    for cand, var, s, rows in ranked:
        if s is None:
            # Not ranked rather than ranked last: fewer than two runs is not a
            # measurement, and putting it at the bottom would still be a claim.
            print(f"| – | {cand} | {var} | **not ranked** (one run) | — | {len(rows)} "
                  f"| {fmt(summary(rows,'tps_5s'))} | {fmt(summary(rows,'overruns'))} "
                  f"| {fmt(summary(rows,'boot_s'))} | {fmt(summary(rows,'load_rss_mb'))} |")
            continue
        rank_no += 1
        med, lo, hi, n = s
        tied = prev is not None and lo <= prev[2] and hi >= prev[1]
        print(f"| {rank_no}{' (tied)' if tied else ''} | {cand} | {var} | **{med:.2f}** "
              f"| {lo:.2f}–{hi:.2f} | {n} | {fmt(summary(rows,'tps_5s'))} "
              f"| {fmt(summary(rows,'overruns'))} | {fmt(summary(rows,'boot_s'))} "
              f"| {fmt(summary(rows,'load_rss_mb'))} |")
        prev = (med, lo, hi)
    print()
    print("A cell needs two or more successful runs to be ranked. `tied` means its")
    print("range overlaps the cell above it: the ordering between them is not supported.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
