#!/usr/bin/env python3
"""The home page (/), checked against the CSV and against its own generator.

WHY THIS IS SEPARATE FROM verify_site_matches_csv.py
---------------------------------------------------
There are two generated pages over the same raw.csv, and they answer different
questions:

  site/index.html     the chart, from bench/lineup/chart.py -- cost per player
                      per cell, the rule, boot time, RAM, the table. This is
                      what a player opens first.
  site/detalii.html   the proof, from bench/lineup/board.py -- every pair side
                      by side, what was excluded and why.

A file can only be checked against the generator that writes it. So the detail
page is checked by verify_site_matches_csv.py, and this file checks the chart.

WHAT IS CHECKED HERE
--------------------
  1. the committed page is byte-identical to a fresh run of chart.py on the
     newest raw.csv -- so no number on it was typed;
  2. every cell the page says it ranked exists in the CSV, and no server is
     invented;
  3. the "Nu sunt pe grafic" box names a real reason file, and the reason file
     exists;
  4. the page does not claim a newer measurement than the CSV it was built from.

Exit 0 when `/` and the CSV agree.
"""
from __future__ import annotations

import csv
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "site/index.html"


def newest_csv() -> pathlib.Path:
    days = sorted(p for p in (ROOT / "bench/lineup").glob("20*-*-*")
                  if (p / "raw.csv").is_file())
    if not days:
        raise SystemExit("FAIL: no raw.csv under bench/lineup/")
    return days[-1] / "raw.csv"


def regenerate(csv_path: pathlib.Path) -> str:
    """chart.py's output for one CSV, as text.

    NOT NamedTemporaryFile: on the platform this runs on, a temp file handles
    newlines its own way, and comparing that to a file written normally gives a
    difference on every single line -- a byte-for-byte check that fails on
    identical content. The generator was fine; the harness was not. So the
    output goes to a plain path we chose, and is removed afterwards.
    """
    # THE CSV PATH IS PART OF THE PAGE.
    # chart.py prints the path it was given into the footer ("Generat din
    # <code>bench/lineup/<day>/raw.csv</code>"), so running it with an absolute
    # path produces a page that differs from the committed one on exactly that
    # line -- a byte-for-byte check that fails on identical numbers. The test
    # therefore runs from the repo root with the SAME relative path CI uses,
    # and compares the result. Passing an absolute path here would make this
    # check red forever, which is how a real regression gets ignored.
    out = pathlib.Path(tempfile.mkdtemp()) / "index.html"
    rel_csv = csv_path.relative_to(ROOT).as_posix()
    r = subprocess.run([sys.executable, "bench/lineup/chart.py", rel_csv, str(out)],
                       cwd=str(ROOT), capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"FAIL: chart.py exited {r.returncode}\n{r.stderr}")
    text = out.read_text(encoding="utf-8")
    shutil.rmtree(out.parent, ignore_errors=True)
    return text


def served_cells(html: str) -> list[str]:
    """The server names the chart draws a bar for.

    chart.py wraps each candidate in <div class="gnm">name</div> and puts the
    two variants ("cu Rust" / "fără Rust") in <div class="nm"> beneath it.
    This reads the group names -- the servers -- not the variant labels:
    reading the markup rather than the prose is deliberate, because the prose
    is allowed to change and the structure is not.

    The first version of this function looked for class="cell-name", a name I
    had invented from memory instead of reading the generator. It matched
    nothing, so the "the chart draws no cells at all" branch would have fired
    on a perfectly good page -- a test that fails on correct input is a test
    that gets deleted.
    """
    return re.findall(r'class="gnm">([^<]+)<', html)


def main() -> int:
    problems: list[str] = []
    if not PAGE.is_file():
        print("FAIL: site/index.html does not exist")
        return 1

    csv_path = newest_csv()
    live = PAGE.read_text(encoding="utf-8")
    fresh = regenerate(csv_path)

    # 1. generated, byte for byte
    if live != fresh:
        problems.append(
            f"site/index.html is not what chart.py produces from "
            f"{csv_path.relative_to(ROOT)} -- somebody edited the HTML by hand")

    # 2. every cell on the page is a row in the CSV
    rows = list(csv.DictReader(open(csv_path, newline="", encoding="utf-8")))
    candidates = {(r.get("candidate") or "").strip() for r in rows}
    drawn = served_cells(live)
    if not drawn:
        problems.append("the chart draws no cells at all")
    # chart.py labels a cell with the candidate id and the variant; a label is
    # valid if its candidate part is a candidate the CSV has.
    for label in drawn:
        head = label.split()[0].split("·")[0].strip().lower()
        if head and not any(head in c.lower() or c.lower() in head
                            for c in candidates if c):
            problems.append(f"cell {label!r} is drawn but no CSV row matches it")

    # 3. the "not on the chart" reasons point at a file that exists
    for href in re.findall(r'href="([^"]*HIBRIZI[^"]*)"', live):
        if href.startswith("http"):
            continue
        target = ROOT / href.lstrip("/")
        if not target.is_file():
            problems.append(f"the 'not on the chart' box links {href!r}, "
                            f"which does not exist in the repo")

    # 4. the page may not name a day newer than the CSV it came from
    day = csv_path.parent.name
    named = set(re.findall(r"\b(20\d\d-\d\d-\d\d)\b", live))
    for stamp in sorted(named):
        if stamp > day:
            problems.append(f"the page mentions {stamp} but was built from "
                            f"{day} -- it claims a measurement it does not have")

    if problems:
        print(f"FAIL: site/index.html does not match {csv_path.relative_to(ROOT)}")
        for p in problems:
            print("  X", p)
        print("\nThe page is generated. Re-run bench/lineup/chart.py; "
              "do not edit HTML.")
        return 1

    print(f"ok: site/index.html is chart.py's output for "
          f"{csv_path.relative_to(ROOT)}, {len(drawn)} cells drawn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
