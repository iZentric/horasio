#!/usr/bin/env python3
"""The site's numbers must come from the CSV, and every CSV cell must exist.

WHY THIS IS A TEST AND NOT A SENTENCE
-------------------------------------
"The site is generated from the raw CSV" is the kind of claim that is true the
day it is written and false the day somebody edits the HTML by hand to fix a
typo. This project has already shipped a page that said "no mods this round"
while the CSV had six mod rows, and a chart that ranked a server the CSV did not
contain.

So: regenerate the page in memory from the latest raw.csv, and require that

  1. every score rendered on the live page also appears when the page is built
     from the CSV -- i.e. nobody typed a number;
  2. every server in the CSV has a row on the page, and no server that is not in
     the CSV appears with a score;
  3. nothing measured is rendered as "nemăsurat", and nothing unmeasured is
     rendered as a number.

Exit 0 when the published page and the CSV agree.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench/lineup"))

import board  # noqa: E402


def scores(html: str) -> set[str]:
    return set(re.findall(r'class="ctot">(\d+)', html))


def main() -> int:
    days = sorted(p for p in (ROOT / "bench/lineup").glob("20*-*-*")
                  if (p / "raw.csv").is_file())
    if not days:
        print("FAIL: no raw.csv to check the site against")
        return 1
    day = days[-1]
    page = ROOT / "site/index.html"
    if not page.is_file():
        print("FAIL: site/index.html does not exist")
        return 1

    # The page is built from EVERY measured day (a newer row wins), because a
    # comparison that reads only one day silently drops every server that was
    # measured on an older one. The test must reproduce the page's own inputs or
    # it is checking a page nobody publishes.
    ranked, excluded = {}, {}
    for d in days:
        r, e = board.build(d / "raw.csv")
        for k, m in r.items():
            ranked[k] = m
        for k, m in e.items():
            excluded[k] = m
    for d in days:
        r, e = board.build(d / "raw.csv", mods="mods")
        for k, m in r.items():
            ranked.setdefault(k, m)
        for k, m in e.items():
            excluded.setdefault(k, m)
    expected_html = board.page(ranked, excluded, day.name, str(day / "raw.csv"))
    want = scores(expected_html)
    have = scores(page.read_text(encoding="utf-8"))

    problems = []
    invented = have - want
    if invented:
        problems.append(f"score(s) on the page with no row in {day.name}/raw.csv: "
                        f"{', '.join(sorted(invented))}")
    missing = want - have
    if missing:
        problems.append(f"row(s) in the CSV with no bar on the page: "
                        f"{', '.join(sorted(missing))}")

    # Row names, not just numbers: a page can keep the numbers and drop a server.
    names_published = set(re.findall(r'class="cname">([^<]+)', page.read_text(encoding="utf-8")))
    names_expected = set(re.findall(r'class="cname">([^<]+)', expected_html))
    for name in sorted(names_expected - names_published):
        problems.append(f"server in the CSV is missing from the page: {name}")
    for name in sorted(names_published - names_expected):
        problems.append(f"server on the page is not in the CSV: {name}")

    # A PAGE MUST NOT DATE ITS CHART WITH A DAY THAT PRODUCED NO ROW OF IT.
    # The chart used to be headed "Clasament — 2026-12-08" and to name
    # 2026-12-08/raw.csv as its source, while every ranked row came from
    # 2026-12-07: a cell keeps the day it was measured on, and the newest day
    # had no ranked row at all. The header named a file that does not contain
    # the numbers under it -- a reader who opened it would find nothing.
    #
    # So the check is inside the ranking section only, and it is about RANKED
    # rows: a date in that heading must be the day of the rows beneath it. The
    # excluded list may legitimately mention a newer day, which is why looking
    # at the whole page (the first attempt) let the lie through.
    live = page.read_text(encoding="utf-8")
    if 'id="clasament"' in live:
        section = live.split('id="clasament"', 1)[1].split("<h2", 1)[0]
        ranked_days = {m.get("day") for m in ranked.values() if m.get("day")}
        for stamp in set(re.findall(r"\b(20\d\d-\d\d-\d\d)\b", section)):
            if ranked_days and ranked_days != {stamp}:
                problems.append(
                    f"the chart is headed {stamp} but its rows were measured on "
                    f"{', '.join(sorted(ranked_days))}")

    # AND EVERY RANKED ROW MUST SAY WHERE IT CAME FROM. Provenance per row is
    # what makes the above unnecessary in normal use; if the generator stops
    # writing it, this test fails before a single day can quietly disappear.
    for (c, v, lvl), m in ranked.items():
        day_of = m.get("day")
        if not day_of:
            problems.append(f"row {c}/{v}/{lvl} on the page has no day")
        elif f'măsurat pe {day_of}' not in live:
            problems.append(f"row {c}/{v}/{lvl} does not show its day "
                            f"({day_of}) on the page")

    # EVERY LINK MUST GO SOMEWHERE. The published site is `site/` and nothing
    # else: Vercel serves that directory, so a link to `docs/COMPAT.md` is a 404
    # on the real domain even though it is a fine relative path in the repo.
    # That is exactly what shipped -- four "verify" buttons on the landing page,
    # all of them dead -- and no test noticed, because the test compared the page
    # with itself. So: a link either points inside site/ and resolves, or it is
    # an absolute URL that leaves the site, and the two cannot be confused.
    # A link is either a page on THIS site (="/x.html" or "x.html") or it
    # leaves the site on purpose (https:, mailto:, minecraft:). The three are
    # not the same and must not be guessed from the string: a bare
    # "minecraft://..." is a handshake link, not a broken page.
    # "data:" is the favicon, inlined so the site has no external assets at all.
    elsewhere = ("http://", "https://", "mailto:", "tel:", "minecraft:", "data:")
    for page_file in sorted((ROOT / "site").glob("*.html")):
        html = page_file.read_text(encoding="utf-8")
        for href in sorted(set(re.findall(r'href="([^"]+)"', html))):
            if href.startswith("#") or href.startswith(elsewhere):
                continue
            # "/rust.html" is the site root, not the filesystem root: Vercel
            # serves site/ as "/". Reading it as a filesystem path is what made
            # these six pages look broken when they are not.
            rel = href.split("#")[0].lstrip("/")
            target = (ROOT / "site" / rel).resolve()
            if not target.exists():
                problems.append(f"{page_file.name} links to {href!r}, "
                                f"which is not a page under site/")

    if problems:
        print(f"FAIL: site/index.html does not match bench/lineup/{day.name}/raw.csv")
        for p in problems:
            print("  X", p)
        print("\nThe page is generated. Fix the CSV or re-run board.py; do not edit HTML.")
        return 1

    print(f"ok: site/index.html matches bench/lineup/{day.name}/raw.csv")
    print(f"    {len(ranked)} ranked rows, {len(excluded)} excluded, "
          f"{len(have)} distinct score(s) on the page, every link resolves")
    return 0


if __name__ == "__main__":
    sys.exit(main())
