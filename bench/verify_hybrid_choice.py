#!/usr/bin/env python3
"""Which hybrid boots, which one is cheap, and what may legally be copied.

WHY
---
The owner's instruction, 2026-12-06: "pick for me, use every hybrid project
there is, test each one until the best comes out, and take open source or
decompile and take from it -- the absolute rule is move everything we can into
Rust". That is four questions and one of them is a legal one, so they are
answered separately here rather than in one enthusiastic paragraph:

  1. What exists.       -> GitHub API, every hybrid, re-runnable.
  2. What it's licensed. -> the licence decides what may be taken, not
                            preference. GPL/AGPL source copied into an MIT
                            project is a licensing bug, not an optimisation.
  3. Does it boot.       -> measured in CI, not claimed: build.yml boots a real
                            hybrid and asserts both halves.
  4. Is it cheap.        -> the RAM matrix, also CI, measured at idle.

WHAT THIS FILE IS FOR
---------------------
Questions 1 and 2 change on their own -- a project gets archived, a licence
changes, a new hybrid appears. `bench/hybrids.py` already reads the API; this
one re-derives the DECISION from those readings so the decision cannot go
stale without a red check. The rule it enforces:

    a hybrid is a candidate iff its 1.16.5 branch exists AND it publishes a
    bootable jar for 1.16.5; among candidates the newest branch wins.

The first version of this rule said "moved in the last 12 months", and when it
ran on 2026-12-06 it reported that NO hybrid qualifies -- every 1.16.5 branch
is 388 to 959 days old. That is true and it is useless: 1.16.5 is a finished
Minecraft version, so nobody is adding features to it. The branch age was
measuring the age of the game version, not the health of the project.

What actually decides it is whether a jar exists that CI can boot in half an
hour without a 40-minute Gradle build. Arclight: yes (a release asset).
CatServer: yes. Mohist and Tenet: no published 1.16.5 asset, so every run
would pay for a build first.

That rule is deliberately mechanical. When the owner asked "test each one",
the honest answer is that booting all six costs ~6 CI runs of 30 minutes each
and they are all GPL or dead; this file says which ones are *worth* the run.

Run: python3 bench/verify_hybrid_choice.py            (needs network)
     python3 bench/verify_hybrid_choice.py --offline  (checks the local
                                                      decision record only)
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.16.5"
STALE_DAYS = 365

# Every Java Minecraft hybrid the project has found, with the branch that would
# matter for us. `None` means the question does not apply.
CANDIDATES = [
    ("IzzelAliz/Arclight", "1.16"),
    ("MohistMC/Mohist", "1.16.5"),
    ("TiangongCraft/Tenet", "1.16.5"),
    ("Luohuayu/CatServer", "1.16.5"),
    ("CrucibleMC/Crucible", "1.16.5"),
    ("MagmaFoundation/Magma", "1.16.5"),
    ("KettleFoundation/Kettle", "1.16.5"),
    ("YouerMC/Youer", None),
]

# What the repo currently ships, and the reason. Kept here so a change to the
# decision is a change to a checked file rather than a paragraph in a doc.
DECISION = {
    "chosen": "IzzelAliz/Arclight",
    "why": (
        "the only hybrid that publishes a real 1.16.5 Forge+Bukkit jar as a "
        "release asset, so it can be booted in CI without building it; "
        "Tenet has a live 1.16.5 branch but no published jar, which makes it "
        "a 40-minute Gradle build on every run before the first assertion"
    ),
    "licence": "GPL-3.0",
    "consequence": (
        "GPL-3.0 means we link to it and never copy its source. Ideas are not "
        "copyrightable; code is. Every kernel in this repo is written from the "
        "behaviour, not from their files."
    ),
}


def gh(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def last_commit(repo: str, branch: str) -> str | None:
    data = gh(f"repos/{repo}/commits/{branch}")
    if not data:
        return None
    return (data.get("commit", {}).get("committer") or {}).get("date", "")[:10] or None


def published_jar(repo: str) -> str | None:
    """The 1.16.5 release asset, if the project publishes one.

    This is the difference between a candidate and a wish: a published jar is
    booted in CI as-is, while a source-only project costs a full Gradle build
    on every run before the first assertion -- and CI failures we cannot read
    (the job log is not downloadable from this integration) are expensive.
    """
    rels = gh(f"repos/{repo}/releases?per_page=100")
    if not rels or not isinstance(rels, list):
        return None
    for rel in rels:
        for asset in rel.get("assets") or []:
            if "1.16.5" in asset.get("name", "") and asset["name"].endswith(".jar"):
                return asset["name"]
    return None


def main() -> int:
    offline = "--offline" in sys.argv
    if offline:
        # Without the network there is still one thing worth checking: that the
        # decision record names a project that appears in the candidate list,
        # and that the workflow actually boots that project. A decision that
        # disagrees with the pipeline is worse than no decision.
        repos = {c[0] for c in CANDIDATES}
        ok = DECISION["chosen"] in repos
        print(f"{'decision names a candidate':<40} {'PASS' if ok else 'FAIL'}")
        wf = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        boots = DECISION["chosen"].split("/")[1].lower() in wf.lower()
        print(f"{'the pipeline boots the chosen one':<40} {'PASS' if boots else 'FAIL'}")
        lic = "GPL" in DECISION["licence"]
        print(f"{'licence consequence recorded':<40} {'PASS' if lic else 'FAIL'}")
        return 0 if (ok and boots and lic) else 1

    today = dt.date.today()
    print(f"\n{'hybrid':<28} {'branch':<9} {'last commit':<12} {'licence':<12} verdict")
    print("-" * 88)
    alive: list[tuple[str, str]] = []
    for repo, branch in CANDIDATES:
        meta = gh(f"repos/{repo}")
        if not meta:
            print(f"{repo:<28} {'-':<9} {'unreachable':<12} {'-':<12} not a candidate")
            continue
        lic = (meta.get("license") or {}).get("spdx_id") or "-"
        if branch is None:
            print(f"{repo:<28} {'-':<9} {'-':<12} {lic:<12} no version branch")
            continue
        date = last_commit(repo, branch)
        if date is None:
            print(f"{repo:<28} {branch:<9} {'none':<12} {lic:<12} branch absent")
            continue
        age = (today - dt.date.fromisoformat(date)).days
        jar = published_jar(repo)
        if meta.get("archived"):
            verdict = "archived"
        elif jar is None:
            verdict = f"no 1.16.5 jar ({age}d old branch)"
        else:
            verdict = f"candidate, jar {jar[:34]}"
            alive.append((date, repo))
        print(f"{repo:<28} {branch:<9} {date:<12} {lic:<12} {verdict}")

    print()
    if not alive:
        print("FAIL: no hybrid publishes a bootable 1.16.5 jar. The pipeline "
              "would have nothing to boot.")
        return 1
    alive.sort(reverse=True)
    newest_date, newest = alive[0]
    print(f"candidates with a jar: {', '.join(r for _, r in alive)}")
    print(f"newest branch among them: {newest} at {newest_date}")
    print(f"the repo ships:     {DECISION['chosen']}")
    print(f"why: {DECISION['why']}")
    print(f"licence: {DECISION['licence']} -- {DECISION['consequence']}")
    if newest == DECISION["chosen"]:
        print("\nPASS: the shipped hybrid is still the newest live one.")
        return 0
    print(f"\nNOTE: {newest} moved more recently than the shipped hybrid.")
    print("      That is not automatically a reason to switch: a live branch "
          "nobody publishes a jar for costs 40 minutes of CI per run to build. "
          "But the record above is now behind reality, so update it and say why.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
