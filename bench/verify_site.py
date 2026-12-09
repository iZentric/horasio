#!/usr/bin/env python3
"""The site is several pages now. Check they stay a site and not a pile.

WHY THIS EXISTS
---------------
One 110 KB HTML file is one file to edit and no way to know where you are in
it. Splitting it into pages fixes that and creates four new failure modes,
all of which are silent:

  1. a nav link that points at a page that does not exist;
  2. an in-page anchor that points at an id that was moved to another page;
  3. the same content left behind on two pages, so they drift apart;
  4. unclosed tags, because half the file was moved by a script.

None of those break the build. All of them make the site look fine to whoever
wrote it and broken to whoever reads it.

WHAT IS CHECKED
---------------
  * every page in site/ parses as balanced (div/section counts equal);
  * every href that starts with "/" points at a file that exists;
  * every href that starts with "#" points at an id on THAT page;
  * every page carries the nav, and exactly one link in it is marked current;
  * no section id appears on two pages (content lives in one place);
  * index.html is smaller than it was -- the split did something.

WHAT IS NOT CHECKED
-------------------
  That the prose is any good. Also not checked: whether Vercel is serving the
  whole folder. `site/README.md` records why serving directory `site/` with
  outputDirectory "." is what makes `/masurat.html` resolve at all.

Run: python3 bench/verify_site.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

checks = 0
failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [ok  ] {label}" if ok else f"  [FAIL] {label} — {detail}")
    if not ok:
        failures.append(label)


def pages() -> dict[str, str]:
    out = {}
    for f in sorted(SITE.glob("*.html")):
        out[f.name] = f.read_text()
    return out


def main() -> int:
    P = pages()
    print("\n== the site is several pages, and stays one site ==")
    check("there is more than one page", len(P) >= 4, f"found {list(P)}")
    if len(P) < 4:
        return report()

    # 1. balanced tags
    for name, html in P.items():
        d_open = len(re.findall(r"<div\b", html))
        d_close = len(re.findall(r"</div>", html))
        s_open = len(re.findall(r"<section\b", html))
        s_close = len(re.findall(r"</section>", html))
        check(f"{name}: div and section tags balance",
              d_open == d_close and s_open == s_close,
              f"div {d_open}/{d_close}, section {s_open}/{s_close}")

    # 1b. no CSS leaked outside <style>. The split pasted the nav stylesheet
    # AFTER </style> on all four pages, so every page rendered 1770 characters
    # of CSS as body text. Balanced divs, working links, and still visibly
    # broken -- which is exactly the class of failure a tag counter misses.
    for name, html in P.items():
        outside = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
        leaked = len(re.findall(r"\{[a-z-]+:(?:[^}]|\n){0,200}\}", outside))
        check(f"{name}: no CSS leaked outside <style>", leaked == 0,
              f"{leaked} rule-shaped blocks are being printed as text")

    # 2. cross-page links
    names = set(P)
    for name, html in P.items():
        for href in set(re.findall(r'href="(/[^"#?]*)"', html)):
            target = href.lstrip("/") or "index.html"
            check(f"{name}: {href} exists", target in names,
                  f"{target} is not in site/")

    # 3. anchors land on their own page
    for name, html in P.items():
        ids = set(re.findall(r'id="([^"]+)"', html))
        for a in sorted(set(re.findall(r'href="#([^"]+)"', html))):
            check(f"{name}: #{a} exists on this page", a in ids,
                  "the id moved to another page; use /page.html#id")

    # 4. nav present, exactly one current
    for name, html in P.items():
        # A PAGE THAT ONLY REDIRECTS HAS NO NAV, ON PURPOSE. rezultate.html was
        # the chart until the chart became the home page; it is now a canonical
        # redirect so that links already in the wild still land somewhere. A
        # redirect with a nav in it would be a page pretending to be two.
        redirects = ('http-equiv="refresh"' in html
                     and 'rel="canonical"' in html)
        if redirects:
            check(f"{name}: redirects to another page and says so",
                  'href="/"' in html, "a redirect must name its target")
            continue
        nav = re.search(r'<nav class="nav">.*?</nav>', html, re.S)
        check(f"{name}: has the nav", nav is not None, "no <nav class=\"nav\">")
        if not nav:
            continue
        current = re.findall(r'aria-current="page"', nav.group(0))
        # EXACTLY ONE PAGE IN THE NAV IS THE ONE YOU ARE ON. This used to exempt
        # index.html on the grounds that the home page has nothing to mark --
        # true while index.html was a landing page with no nav entry of its
        # own. It is now the results chart and "Rezultate" links to it, so the
        # exemption would have allowed a nav where nothing is current, which is
        # how a reader loses track of where they are.
        check(f"{name}: marks exactly one current link", len(current) == 1,
              f"{len(current)} marked")

    # 5. no section id on two pages
    seen: dict[str, str] = {}
    for name, html in P.items():
        for sid in re.findall(r'<section[^>]*id="([^"]+)"', html):
            check(f"section #{sid} lives on one page", sid not in seen,
                  f"{name} and {seen.get(sid)}")
            seen[sid] = name

    # 6. the split actually shrank the home page
    idx = len(P["index.html"])
    check("index.html is smaller than the 110 KB single file", idx < 110_000,
          f"{idx} bytes")

    return report()


def report() -> int:
    print()
    if failures:
        print(f"FAILED {len(failures)} of {checks}:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"all {checks} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
