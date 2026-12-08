#!/usr/bin/env python3
"""Build the site's CSV from the hold receipts, and only from them.

WHY THIS REPLACES bench/lineup/2026-12-08/raw.csv
------------------------------------------------
That CSV has 22 rows and every one of them is from tools/ci/loadbot.py, the
hand-written 1.16.5 client that had five protocol bugs. Its rows all read
"joined 30, stayed 1..3", and on the page that became "30 joined, 0 stayed" --
the server blamed for the client. Publishing those numbers, or leaving them
next to good ones, would be the exact thing the owner forbade.

The replacement reads the mineflayer receipts in bench/hold/, which carry a
   VERDICT <name>: HELD all N for Ns
line and a parsed GC summary. A row is emitted only when the verdict says HELD
and the requested, joined and stayed counts all agree. Anything else is written
to REJECTED.txt with the reason, so a missing server is a documented absence
and not a silent one.

WHAT A ROW CONTAINS, AND WHAT IT DOES NOT
-----------------------------------------
boot_s, players_requested/joined/stayed, gc_pauses, gc_ms -- read from the
receipt. It does NOT contain tps, mspt, cpu or rss: the hold protocol records
those on the server side only when a server prints them, and inventing them
from a client-side count is how a table becomes fiction. They are left empty,
and the page says "nemăsurat" rather than printing a plausible number.

Usage: hold_to_csv.py [--day YYYY-MM-DD] [--out PATH]
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOLD = ROOT / "bench" / "hold"

# The header the rest of the pipeline reads. Field names must stay identical:
# chart.py indexes by name, and a rename here silently empties a column.
FIELDS = [
    "date", "candidate", "variant", "rep", "boot_s", "jvm",
    "players_requested", "players_joined", "players_stayed", "join_s",
    "idle_cpu_pct", "load_cpu_pct", "cpu_pct_per_player", "idle_rss_mb",
    "load_rss_mb", "tps_5s", "tps_1m", "mspt_p50_ms", "mspt_p95_ms",
    "overruns", "players_level", "status", "note", "versions",
]

# One block per server in a receipt, starting with "=== name ===".
BLOCK = re.compile(r"^=== (\w+) ", re.M)
BOOT = re.compile(r"BOOT: Done în (\d+)s")
VERDICT_HELD = re.compile(r"VERDICT (\w+): HELD all (\d+) for (\d+)s")
COUNTS = re.compile(r"ceruți (\d+), intrați (\d+), încă conectați (\d+)")
GC = re.compile(r"GC: pauses\s+(\d+) total\s+([\d.]+) ms")


def split_blocks(text):
    """Yield (name, body) for each server block in one receipt."""
    marks = list(BLOCK.finditer(text))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        yield m.group(1), text[m.start():end]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default="2026-12-08")
    ap.add_argument("--out", default=None)
    ap.add_argument("--receipts", default=None,
                    help="comma list of receipt filenames to use, newest first")
    a = ap.parse_args()

    out = pathlib.Path(a.out) if a.out else ROOT / "bench" / "lineup" / a.day / "raw.csv"
    rejected = out.parent / "REJECTED.txt"

    if a.receipts:
        files = [HOLD / n.strip() for n in a.receipts.split(",") if n.strip()]
    else:
        files = sorted(HOLD.glob("srv-mf-*.txt"))

    # newest receipt wins per (server): a later run supersedes an earlier one
    best = {}
    rejects = []
    for f in files:
        if not f.is_file():
            rejects.append(f"{f.name}: not found")
            continue
        for name, body in split_blocks(f.read_text(errors="replace")):
            m = VERDICT_HELD.search(body)
            c = COUNTS.search(body)
            if not m:
                why = "no HELD verdict"
                v = re.search(r"VERDICT [^:]+: (.+)", body)
                if v:
                    why = v.group(1).strip()
                elif "NU A BOOTAT" in body:
                    why = "did not boot"
                rejects.append(f"{name} ({f.name}): {why}")
                continue
            if not c:
                rejects.append(f"{name} ({f.name}): HELD verdict with no counts")
                continue
            req, joined, stayed = (int(x) for x in c.groups())
            if not (req == joined == stayed):
                rejects.append(
                    f"{name} ({f.name}): HELD verdict but {req}/{joined}/{stayed} disagree")
                continue
            boot = BOOT.search(body)
            gc = GC.search(body)
            best[name] = {
                "date": a.day,
                "candidate": name,
                "variant": "stock",   # no Rust was active in any of these runs
                "rep": 1,
                "boot_s": boot.group(1) if boot else "",
                "jvm": "G1-jdk11",
                "players_requested": req,
                "players_joined": joined,
                "players_stayed": stayed,
                "join_s": "",
                "idle_cpu_pct": "", "load_cpu_pct": "", "cpu_pct_per_player": "",
                "idle_rss_mb": "", "load_rss_mb": "",
                "tps_5s": "", "tps_1m": "",
                "mspt_p50_ms": "", "mspt_p95_ms": "", "overruns": "",
                "players_level": req,
                "status": "measured",
                "note": (f"client mineflayer 4.20.1; GC {gc.group(1)} pauze / "
                         f"{gc.group(2)} ms; sursa {f.name}") if gc else
                        f"client mineflayer 4.20.1; GC nemăsurat; sursa {f.name}",
                "versions": "base",
            }

    rows = [best[k] for k in sorted(best)]
    if not rows:
        print("no usable rows: refusing to write a CSV with no measurements")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    rejected.write_text("\n".join(rejects) + "\n" if rejects else "")
    print(f"wrote {out} with {len(rows)} measured row(s): "
          f"{', '.join(r['candidate'] for r in rows)}")
    if rejects:
        print(f"{len(rejects)} rejected, listed in {rejected}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
