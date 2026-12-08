#!/usr/bin/env python3
"""Merge the per-cell row files of one day into raw.csv.

WHY THIS EXISTS
---------------
Eighteen CI jobs run in parallel and each one only knows its own row. They all
try to append to the same CSV on the same branch, and git resolves that as a
conflict or, after a rebase, as a lost row. So each job publishes a file named
after its cell and this script -- which runs once, afterwards -- builds the CSV
from the files. The file names are the index; a missing file is a missing cell,
which is visible, unlike a row silently overwritten.

Cell files are named <candidate>-<variant>-r<rep>.row.csv and contain one line
without the header. Anything else in the directory is ignored on purpose: logs
are evidence, not data.
"""
from __future__ import annotations

import csv
import pathlib
import sys

HEADER = [
    "date", "candidate", "variant", "rep", "boot_s", "jvm",
    "players_requested", "players_joined", "players_stayed", "join_s",
    "idle_cpu_pct", "load_cpu_pct", "cpu_pct_per_player",
    "idle_rss_mb", "load_rss_mb", "tps_5s", "tps_1m",
    "mspt_p50_ms", "mspt_p95_ms", "overruns", "players_level",
    "status", "note", "versions",
]

# Days measured before the p95 column and the load levels existed have 22
# columns. Those are real measurements and must not be thrown away or padded
# into the wrong slots; they are simply older. The insertion happens at the
# index where each new column belongs, not at the end.
LEGACY_22 = [
    "date", "candidate", "variant", "rep", "boot_s", "jvm",
    "players_requested", "players_joined", "players_stayed", "join_s",
    "idle_cpu_pct", "load_cpu_pct", "cpu_pct_per_player",
    "idle_rss_mb", "load_rss_mb", "tps_5s", "tps_1m",
    "mspt_p50_ms", "overruns", "status", "note", "versions",
]


def main() -> int:
    day = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                       "bench/lineup/" + __import__("datetime").date.today().isoformat())
    rows = []
    bad = []
    for f in sorted(day.glob("*.row.csv")):
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("date,"):
                continue
            parts = next(csv.reader([line]))
            # rows written before the versions column existed end at 'note';
            # the mods scene is exactly the rep-0 rows, so that is decidable.
            if len(parts) == len(HEADER) - 1 and "versions" not in line:
                parts.append("mods" if parts[3] == "0" else "base")
            if len(parts) == len(LEGACY_22) and len(HEADER) > len(LEGACY_22):
                # A row from before the p95 and players_level columns existed.
                # Rebuild it by name, leaving the two new cells empty: empty
                # means "this was never measured in that run", which is the
                # truth, and the page renders it as nemăsurat.
                by_name = dict(zip(LEGACY_22, parts))
                parts = [by_name.get(col, "") for col in HEADER]
                if not parts[-1]:
                    parts[-1] = "base"
            elif len(parts) < len(HEADER):
                # an older day's row has no 'versions' column: it was run before
                # the mod set existed, so "base" is the truth, not a guess
                parts += [""] * (len(HEADER) - len(parts))
                if len(parts) == len(HEADER) and not parts[-1]:
                    parts[-1] = "base"
            if len(parts) > len(HEADER):
                # A comma inside a field shifts every later column by one. The
                # first run wrote "G1,jdk11" and produced rows that read as
                # "18 % CPU per player" when 18 was idle CPU. Refuse them, and
                # say which file, instead of ranking nonsense.
                bad.append((f.name, len(parts)))
                continue
            rows.append(parts)
    out = day / "raw.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)
    for name, n in bad:
        print(f"REJECTED {name}: {n} fields, expected {len(HEADER)} "
              f"(a comma inside a field shifts every column)")
    print(f"merged {len(rows)} rows from {len(list(day.glob('*.row.csv')))} cell files into {out}")
    expected = 18
    if len(rows) < expected:
        print(f"WARNING: {expected - len(rows)} cells did not publish a row")
    return 0


if __name__ == "__main__":
    sys.exit(main())
