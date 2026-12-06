#!/usr/bin/env python3
"""Rank the per-candidate results into one table and pick a winner.

Two numbers, because they answer different questions and the owner asked for
"performance and overall consumption":

  - idle CPU: what the server costs while empty. Lower is better.
  - RAM: what it holds. Lower is better.

The winner is the lowest CPU among candidates that actually booted; RAM breaks a
near-tie. That ranking is a choice and it is written down here so it can be
argued with, instead of living in somebody's head.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--winner", required=True)
    a = ap.parse_args()

    rows = []
    for f in sorted(Path(a.dir).glob("*.json")):
        try:
            rows.append(json.loads(f.read_text()))
        except Exception as e:  # a corrupt artifact is a row, not a crash
            rows.append({"name": f.stem, "state": f"unreadable: {e}"})

    measured = [r for r in rows if r.get("idle_cpu_pct") is not None]
    measured.sort(key=lambda r: (r["idle_cpu_pct"], r.get("rss_mb") or 10**6))

    lines = [
        "| server | boot s | idle CPU % | RAM MB | threads | state |",
        "|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: r.get("idle_cpu_pct") or 10**6):
        cpu = r.get("idle_cpu_pct")
        lines.append(
            f"| {r['name']} | {r.get('boot_seconds') or '—'} | "
            f"{cpu if cpu is not None else '—'} | {r.get('rss_mb') or '—'} | "
            f"{r.get('threads') or '—'} | {r.get('state')} |"
        )
    lines.append("")
    lines.append(
        "Measured on GitHub-hosted runners (identical machines), 120 s per "
        "candidate after a 25 s warm-up, same world settings, same JVM flags."
    )
    lines.append("")
    lines.append(
        "**Not measured:** ticks per second under player load. That needs "
        "simulated clients, which this does not have. Any MSPT figure without "
        "load would be a guess wearing a number."
    )
    lines.append("")
    if measured:
        w = measured[0]
        lines.append(
            f"**Winner:** `{w['name']}` — idle CPU {w['idle_cpu_pct']}%, "
            f"{w.get('rss_mb')} MB RAM, boot {w.get('boot_seconds')} s."
        )
        Path(a.winner).write_text(w["name"] + "\n")
    else:
        lines.append("**Winner:** none — no candidate produced a measurement.")
        Path(a.winner).write_text("none\n")

    report = "\n".join(lines) + "\n"
    Path(a.report).write_text(report)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
