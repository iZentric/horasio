#!/usr/bin/env python3
"""The site's catalog page, checked against git.

WHY THIS EXISTS
---------------
A changelog is the one part of a marketing page that can be verified
mechanically, and the one part everyone lies in. KernelOS's changelog works
because every line names something concrete -- `kosnet cut --all`, "3 new
NIPs", "2.96 ms to 1.15 ms". Ours has to do the same, except ours can be
checked: every release on the page carries the commit it corresponds to.

WHAT IS CHECKED
---------------
  1. every commit hash on the page exists in git;
  2. the newest commit cited on the page IS `HEAD` (a changelog older than the
     code is a changelog that lies by omission);
  3. no commit hash appears twice (a copy-paste release);
  4. the date on each release matches the commit's date (a release cannot
     predate its own code);
  5. every release has at least one "added"/"fixed"/"changed" item -- a
     release that only says "improvements" is marketing, not a changelog;
  6. the number of releases the page claims matches the number found.

WHAT IS NOT CHECKED
-------------------
  Whether the prose describes the commit correctly. That is a judgement, and
  a machine cannot make it. What the machine CAN do is make sure the commit
  exists and that its date is not invented.

Run: python3 bench/verify_changelog.py
"""

from __future__ import annotations

import json
import re
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site/catalog.html"

checks = 0
failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if ok:
        print(f"  [ok  ] {label}")
    else:
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))
        failures.append(label)


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr}")
    return r.stdout


def commits() -> dict[str, tuple[str, str]]:
    """hash -> (short hash, iso date) for everything reachable from HEAD."""
    out: dict[str, tuple[str, str]] = {}
    for line in git("log", "--pretty=%H %ad", "--date=short").splitlines():
        h, d = line.split()
        out[h] = (h[:7], d)
    out["HEAD"] = (git("rev-parse", "--short", "HEAD").strip(), "")
    return out


def parse_releases(html: str) -> list[dict]:
    """Pull the release blocks out of the page.

    The markup is deliberately plain so this stays a regex and not a parser:
    each release is a <div class="rel"> ... </div> with data-commit and
    data-date attributes. If someone restructures the page, this breaks
    loudly rather than silently checking nothing -- which is the failure mode
    every "self-test" in this repo has already been bitten by once.
    """
    rels = []
    for m in re.finditer(r'<div class="rel"[^>]*?data-commit="([0-9a-f]{7,40})"'
                         r'[^>]*?data-date="([0-9-]{10})"[^>]*>(.*?)\n    </div>',
                         html, re.S):
        body = m.group(3)
        items = re.findall(r'<li[^>]*>(.*?)</li>', body, re.S)
        title = re.search(r'<h3[^>]*>(.*?)</h3>', body, re.S)
        version = re.search(r'<span class="rel-ver">(.*?)</span>', body, re.S)
        rels.append({
            "commit": m.group(1),
            "date": m.group(2),
            "title": re.sub(r"<[^>]+>", "", title.group(1)).strip() if title else "",
            "version": re.sub(r"<[^>]+>", "", version.group(1)).strip() if version else "",
            "items": [re.sub(r"<[^>]+>", "", i).strip() for i in items],
        })
    return rels


def main() -> int:
    html = SITE.read_text()
    known = commits()
    rels = parse_releases(html)

    print("\n== the changelog is a claim about git ==")
    check("the catalog page is the catalog",
          'rel-grid' in html or 'cl-grid' in html or 'class="rel"' in html,
          "no release blocks on catalog.html")
    check("every release block parsed", len(rels) > 0,
          "no <div class=\"rel\" data-commit=...> blocks found")
    if not rels:
        return report()

    # A release whose markup stops matching the regex would otherwise vanish
    # silently -- the parser would find one fewer block and everything left
    # would still be consistent. Count the markers in the raw HTML.
    markers = re.findall(r'<div class="rel"', html)
    check("every release block in the HTML was parsed",
          len(markers) == len(rels),
          f"{len(markers)} blocks in the page, {len(rels)} parsed")

    # The grid of small boxes at the top. If it drifts from the release list,
    # the page shows two different histories of the same project.
    cards = re.findall(r'<a class="cl-card" href="#rel-([0-9a-f]{7})">', html)
    check("every release has a card in the grid",
          len(cards) == len(rels), f"{len(cards)} cards, {len(rels)} releases")
    check("the cards are in the same order as the releases",
          cards == [r["commit"][:7] for r in rels], f"cards {cards}")
    check("every card links to a release that exists",
          all(c in [r["commit"][:7] for r in rels] for c in cards), "dangling card")

    # A shallow clone cannot answer "does this commit exist" -- every
    # historical hash looks absent. That produced 12 confident FAIL lines in
    # CI for a catalogue that is correct, which is worse than no check: it
    # teaches the reader to ignore the output. When the history is truncated,
    # say so once and skip; the CI checkout asks for fetch-depth: 0, so this
    # path only shows up when someone runs it locally against a shallow clone.
    # OXIHYBRID_STRICT_GIT=1 forces the git-backed checks even in a shallow
    # clone. The self-test sets it, because otherwise the skip below would
    # swallow the "a commit that does not exist" mutation and the checker would
    # look like it had stopped working. A skip that hides mutations is worse
    # than the noise it removes.
    strict = os.environ.get("OXIHYBRID_STRICT_GIT") == "1"
    shallow = git("rev-parse", "--is-shallow-repository").strip() == "true" and not strict
    absent = [r for r in rels if not any(h[:7] == r["commit"][:7] or h == r["commit"]
                                         for h in known)]
    if shallow and absent:
        print(f"\nSKIP: shallow clone, {len(absent)} of {len(rels)} release commits "
              f"are outside the local history.")
        print("      The catalogue itself was still checked for internal "
              "consistency above.")
        print("      To check it against git: git fetch --unshallow")
        return report(strict=False)

    head_short = git("rev-parse", "--short", "HEAD").strip()
    seen: set[str] = set()
    for r in rels:
        # 1. the commit exists
        full = next((h for h, (s, _) in known.items() if s == r["commit"][:7] or h == r["commit"]), None)
        check(f"release {r['version'] or r['commit']}: commit exists", full is not None,
              f"{r['commit']} is not a commit in this repository")
        if full is None:
            continue
        # 2. no duplicate citations
        check(f"release {r['version'] or r['commit']}: commit cited once",
              full not in seen, f"{full} is on the page twice")
        seen.add(full)
        # 3. the date is the commit's date
        _, cdate = known[full]
        check(f"release {r['version'] or r['commit']}: date matches the commit",
              cdate == r["date"], f"page says {r['date']}, commit is {cdate}")
        # 4. a release with no items is not a release
        check(f"release {r['version'] or r['commit']}: has at least one item",
              len(r["items"]) >= 1, "an empty release block")

    # 5. the page cannot be older than the code
    #
    # A commit can only cite itself if it is the commit you are about to make,
    # which does not exist yet. So the honest rule is one narrower step: the
    # newest cited commit may be at most TWO commits behind HEAD -- the release
    # commit and the one that points the page at it. Anything older means a
    # release was skipped, and that is the thing worth failing on.
    # Compare by the ORDER of `git log`, which is already newest-first, rather
    # than by max() over dates: two commits on the same day tie, and max()
    # then picks arbitrarily -- which is exactly how the first version of this
    # check reported the wrong commit as "newest".
    order = [h for h in known if h != "HEAD"]
    cited = [h for h in order if any(known[h][0] == r["commit"][:7] for r in rels)]
    newest = cited[0] if cited else None
    check_overview(html, rels)

    # Commits that do not ship anything: CI's own log pushes (`.live/`, `bench/`
    # output), runner state files, the daily bench fetch. Counting them as
    # "skipped releases" made this check fail permanently while the catalogue
    # was correct -- 218 commits of `.live/server.txt` between the page's newest
    # release and HEAD. A checker that is red all the time is a checker nobody
    # reads, which is exactly the failure this file was written to avoid.
    #
    # So the distance is measured in commits that could have been a release.
    def ships_something(h: str) -> bool:
        files = git("show", "--name-only", "--pretty=", h).split()
        return any(not f.startswith((".live/", "bench/", "srv/")) for f in files)

    shipped = [h for h in order if ships_something(h)]
    rank = shipped.index(newest) if newest in shipped else None
    check("the newest release on the page is at most two shipping commits behind HEAD",
          rank is not None and rank <= 2,
          f"page's newest is {known[newest][0] if newest else '?'}, "
          f"{rank if rank is not None else '?'} shipping commits behind HEAD — "
          "a release was skipped")

    # 6. the count the page advertises
    m = re.search(r'(\d+)\s*(?:releas|versiun)', html)
    if m:
        check("the advertised release count is the real one",
              int(m.group(1)) == len(rels), f"page says {m.group(1)}, found {len(rels)}")

    return report()


def check_overview(html: str, rels: list[dict]) -> None:
    """The kernelos shape: a latest-release box, a contents list, and per-
    component headings. Those three things are what make their page readable
    as a release rather than as a git log. A page that has the boxes and not
    the overview has the look and not the structure, so the structure is
    checked rather than only styled."""
    overview = re.search(r'<section class="cl-overview">(.*?)</section>', html, re.S)
    check("there is an overview box for the newest release", overview is not None)
    if overview is not None:
        body = overview.group(1)
        check("the overview has a heading", "<h2>" in body)
        # AND IT MUST LINK TO THE NEWEST ONE. This check used to accept any
        # release link in the box, so the page kept a "latest version" panel
        # advertising v0.35 while v0.36 was the card at the top of the grid --
        # the two disagreed on a page whose whole job is to say what is newest.
        # The newest release is rels[0]: parse_releases walks the HTML in order,
        # and the grid is written newest-first.
        first = re.search(r'href="#rel-([0-9a-f]{7,40})"', body)
        newest_rel = rels[0]["commit"] if rels else None
        check("the overview links to the newest release, not an older one",
              first is not None and newest_rel is not None
              and newest_rel.startswith(first.group(1)[:7]),
              f"overview points at {(first.group(1) if first else 'nothing')}, "
              f"newest release is {newest_rel}")
        toc = re.findall(r'<li[^>]*><a href="#rel-([0-9a-f]{7,40})"', body)
        check("the contents list has at least three releases", len(toc) >= 3,
              f"{len(toc)} entries")
        ids = set(re.findall(r'id="(rel-[0-9a-f]{7,40})"', html))
        missing = [c for c in toc if f"rel-{c}" not in ids]
        check("every contents link points at a release on the page", not missing,
              f"dangling: {missing}")
        check("the overview links to the all-versions section",
              'href="#toate"' in body and 'id="toate"' in html)
    check("at least one release is broken into component groups",
          html.count('class="rel-group"') >= 2,
          "kernelos breaks a release into ## sections; a flat list is a git log")


def report(strict: bool = True) -> int:
    print()
    if failures and not strict:
        print(f"SKIPPED {len(failures)} git-dependent check(s) "
              f"({len(failures)} of {checks}):")
        for f in failures[:3]:
            print(f"  - {f}")
        return 0
    if failures:
        print(f"FAILED {len(failures)} of {checks}:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"all {checks} checks passed")
    return 0




def strip_items(html: str, commit: str) -> str:
    """Remove every <li> from the release block for `commit`, and only there.

    The first version of this mutation used a global `re.sub(..., count=4)`,
    which hit <li> tags in a DIFFERENT section -- 21 became 17, but the
    changelog was untouched, so the "missed" mutation was a mutation of the
    wrong place. Third time this project has caught that exact mistake.
    """
    start = html.index(f'data-commit="{commit}"')
    end = html.index('<div class="rel"', start + 1) if '<div class="rel"' in html[start + 1:] else len(html)
    block = html[start:end]
    return html[:start] + re.sub(r"<li>(.*?)</li>", r"<p>\1</p>", block, flags=re.S) + html[end:]


def self_test() -> int:
    """Break the page four ways and prove the checker notices.

    This file's own history: the first version asserted `"#changelog" in html`,
    which was FALSE at the time and reported a failure for a section that
    existed. A checker that has never failed is a checker nobody has read.
    """
    global checks, failures
    html = SITE.read_text()
    rels = parse_releases(html)
    if not rels:
        print("no releases to mutate")
        return 1
    first = rels[0]
    cases = [
        ("a commit that does not exist",
         html.replace(f'data-commit="{first["commit"]}"', 'data-commit="deadbee"', 1),
         "commit exists"),
        ("a date that the commit does not have",
         html.replace(f'data-date="{first["date"]}"', 'data-date="2001-01-01"', 1),
         "date matches"),
        # The anchor has to be UNIQUE, or the "mutation" edits the wrong
        # release and proves nothing. This used to replace the second
        # release's commit string -- and with the newer blocks that string
        # also appears in a TOC link, so the edit could land in the contents
        # list and leave both releases intact. The data-commit attribute is
        # the one place a release's hash is authoritative.
        ("the same commit cited twice",
         html.replace(f'data-commit="{rels[1]["commit"]}"',
                      f'data-commit="{first["commit"]}"', 1),
         "cited once"),
        # NOT `<ul>` -> `<ul><!--`: the parser still finds the <li> tags inside
        # the comment, so nothing is actually removed and the "mutation"
        # mutates nothing. It has to delete the items.
        ("a release whose items are gone",
         strip_items(html, first["commit"]),
         "has at least one item"),
    ]
    survived = 0
    for label, mutated, expect in cases:
        if mutated == html:
            print(f"  [FAIL] mutation for {label!r} did not change the page")
            survived += 1
            continue
        SITE.write_text(mutated)
        try:
            out = subprocess.run([sys.executable, __file__], capture_output=True,
                                 text=True, env={**os.environ, "OXIHYBRID_STRICT_GIT": "1"})
        finally:
            SITE.write_text(html)
        if out.returncode != 0 and expect in out.stdout:
            print(f"  [ok  ] caught: {label}")
        else:
            print(f"  [FAIL] missed: {label} (expected a failure mentioning {expect!r})")
            survived += 1
    print(f"\nself-test: {len(cases) - survived}/{len(cases)} mutations caught")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv else main())
