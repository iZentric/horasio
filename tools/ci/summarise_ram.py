#!/usr/bin/env python3
"""Print one line per row of bench/results/ram_matrix.csv, as a notice.

WHY THIS IS A FILE AND NOT A HEREDOC INSIDE THE WORKFLOW
-------------------------------------------------------
It was a heredoc, and the heredoc body sat at column 0 -- which ends the YAML
block scalar that `run: |` opens. The workflow stopped parsing, GitHub created
a run with ZERO jobs, and the run was red with no job, no step and no log
anywhere to say why. That is the worst failure mode available: a red X with
nothing behind it.

A script in tools/ci/ cannot do that.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path


def mb(v: str) -> str:
    try:
        return f"{int(v) // 1024} MB"
    except (TypeError, ValueError):
        return "-"


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "bench/results/ram_matrix.csv")
    if not path.is_file():
        print(f"FAIL: no {path}; the matrix did not run or wrote nothing")
        return 1
    rows = list(csv.DictReader(path.open()))
    if not rows:
        print("FAIL: the CSV has a header and no rows")
        return 1
    for r in rows:
        print(
            f"::notice::RAM {r['set']} ({r['heap']}): idle {mb(r.get('VmRSS',''))}, "
            f"peak {mb(r.get('VmHWM',''))}, gc={r.get('collector') or '?'}, "
            f"max pause {r.get('pause_max_ms') or '?'} ms, "
            f"booted={r.get('booted')}"
        )
    print(f"\n{len(rows)} sets measured. Idle figures: no players, no world traffic.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
