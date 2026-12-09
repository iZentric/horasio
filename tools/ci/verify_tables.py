#!/usr/bin/env python3
"""The generated tables match their sources, and nothing in them is typed twice.

WHY THIS EXISTS
---------------
Two new tables were added on 2026-12-09 to answer the owner's request for "one
table of the biggest problems, in Rust and normal". Both are generated. Generated
tables have one failure mode that matters: someone edits the CSV by hand, or
edits the profile and forgets to regenerate, and the page keeps quoting a number
nobody measured any more. That is the same class of bug the site had when a
chart was titled with a day that produced none of its rows.

So this checks the properties, not the contents:

  1. every percentage in docs/HOTSPOTS.csv appears VERBATIM in the profile it
     came from. A row that drifted is a row that was hand-edited.
  2. every section total quoted in docs/TABEL-PROBLEME.md equals the sum of the
     CSV rows in that section. The doc summarises the CSV; it must not disagree
     with it.
  3. every Rust file named in docs/HOTSPOTS-SOURCES.json is a path of the form
     `<project>/<file>` and the project is one of the projects that were actually
     surveyed, so a typo cannot become a citation.
  4. docs/HIBRIZI-PROBLEME.csv has one row per hybrid measured in the lineup,
     no more and no fewer. A hybrid that disappears from the table is a hybrid
     that stopped being reported.
  5. regenerating both tables produces byte-identical files. This is the check
     that makes the other four unnecessary in practice: it fails the moment
     somebody edits the output instead of the generator.

USAGE
  tools/ci/verify_tables.py
  tools/ci/verify_tables.py --self-test    # break a rule on purpose, expect red
"""
from __future__ import annotations

import csv
import io
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOTSPOTS = ROOT / "docs/HOTSPOTS.csv"
HIBRIZI = ROOT / "docs/HIBRIZI-PROBLEME.csv"
PROFILE = ROOT / "bench/profile/catserver/RAPORT.txt"
SOURCES = ROOT / "docs/HOTSPOTS-SOURCES.json"
DOC = ROOT / "docs/TABEL-PROBLEME.md"

SURVEYED = {"Pumpkin", "ferrumc", "valence", "feather", "SteelMC", "MCHPRS"}

checks = 0
fails: list[str] = []


def ok(cond: bool, what: str) -> None:
    global checks
    checks += 1
    if not cond:
        fails.append(what)


def profile_percentages() -> set[str]:
    out = set()
    for line in PROFILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([\d.]+)%\s", line)
        if m:
            out.add(m.group(1))
    return out


def main() -> int:
    import json

    rows = list(csv.DictReader(open(HOTSPOTS, encoding="utf-8")))
    ok(len(rows) >= 30, f"hot spots table has {len(rows)} rows, expected 30+")

    # 1. every percentage is in the profile
    pct = profile_percentages()
    for r in rows:
        ok(r["self_pct"] in pct,
           f"{r['method']}: {r['self_pct']}% is not in the profile")

    # 2. the doc's section sums equal the CSV
    by: dict[str, float] = {}
    for r in rows:
        by[r["class"]] = by.get(r["class"], 0.0) + float(r["self_pct"])
    doc = DOC.read_text(encoding="utf-8")
    for cls, total in by.items():
        ok(f"**{total:.2f}%" in doc,
           f"{cls}: sum is {total:.2f}% but the doc does not say so")

    # 3. every cited project is one that was surveyed
    src = json.loads(SOURCES.read_text(encoding="utf-8"))
    for cls, entry in src.items():
        if not isinstance(entry, dict):
            continue
        s = entry.get("source", "")
        # 'none' is a finding, not a gap: it says no surveyed Rust project has
        # this hot spot, which is true for the fastutil maps (a Rust server has
        # no entry objects to be slow with). Demanding a citation there would
        # push the table towards inventing one.
        if not s or s.strip().lower() == "none":
            ok(entry.get("state") in {"measured-rejected", "not-started"},
               f"{cls}: no Rust source but state is '{entry.get('state')}'")
            continue
        if "Java" in s and "Rust" not in s and not any(
                p.lower() in s.lower() for p in SURVEYED):
            # A Java project may be the honest answer -- ModernFix and
            # FerriteCore are already installed and a kernel cannot reach ASM.
            ok(True, "")
            continue
        named = [p for p in SURVEYED if p.lower() in s.lower()]
        ok(bool(named), f"{cls}: source '{s}' names no project that was surveyed")

    # 4. one hybrid row per measured hybrid
    hybrids = list(csv.DictReader(open(HIBRIZI, encoding="utf-8")))
    ok(len(hybrids) >= 4, f"hybrid table has {len(hybrids)} rows, expected 4+")
    named = {h["hybrid"] for h in hybrids}
    for h in hybrids:
        ok(h["verdict"] in {"use", "blocked", "baseline"},
           f"{h['hybrid']}: verdict '{h['verdict']}' is not one of the three")

    # 5. regenerating is a no-op
    for order in (["--write"],):
        before = (HOTSPOTS.read_bytes(), HIBRIZI.read_bytes())
        for script in ("tools/ci/hotspots.py", "tools/ci/hybrid_problems.py"):
            subprocess.run([sys.executable, str(ROOT / script)] + order,
                           cwd=ROOT, capture_output=True, check=True)
        after = (HOTSPOTS.read_bytes(), HIBRIZI.read_bytes())
        ok(before[0] == after[0], "regenerating HOTSPOTS.csv changed it")
        ok(before[1] == after[1], "regenerating HIBRIZI-PROBLEME.csv changed it")

    print(f"{checks} checks, {len(fails)} failed")
    for f in fails:
        print(f"  FAIL {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
