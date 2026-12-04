#!/usr/bin/env python3
"""Read the state of every Java-Minecraft hybrid from the GitHub API.

WHY THIS EXISTS
---------------
The site claims, for each hybrid, whether it has a 1.16.5 branch and when it
last moved. Those are exactly the kind of numbers that rot. This script is the
command behind them: re-run it and the claims either still hold or they are
wrong on the site.

It also settles a question the round-13 brief asked directly: "why not just
use Arclight". The answer is not opinion — Arclight has no 1.16.5 branch. That
is checked here, not remembered.

WHAT IT DOES NOT DO
-------------------
It does not judge code quality, mod compatibility, or whether a jar boots. It
reads the metadata GitHub publishes. A project can be alive and still be
unusable, and this says nothing about that.

Usage: python3 bench/hybrids.py [--json]
Needs: `gh` authenticated, or GITHUB_TOKEN. Network access is required.
"""

from __future__ import annotations

import json
import subprocess
import sys

# (repo, the branches worth asking about for this project)
REPOS = [
    ("MohistMC/Mohist", ["1.16.5", "1.12.2", "1.20.1"]),
    ("IzzelAliz/Arclight", ["1.16.5", "1.20.1", "1.21"]),
    ("CrucibleMC/Crucible", ["1.16.5", "1.7.10", "main", "master"]),
    ("MagmaFoundation/Magma", ["1.16.5", "1.12.2", "main", "master"]),
    ("PaperMC/Paper", ["main", "master"]),
    ("MinecraftForge/MinecraftForge", ["1.16.x", "1.16.5", "main"]),
]


def gh(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def main() -> int:
    as_json = "--json" in sys.argv
    rows = []
    for repo, branches in REPOS:
        meta = gh(f"repos/{repo}")
        if not meta:
            rows.append({"repo": repo, "error": "unreachable"})
            continue
        found = [b for b in branches if gh(f"repos/{repo}/branches/{b}")]
        rows.append({
            "repo": repo,
            "stars": meta.get("stargazers_count"),
            "archived": meta.get("archived"),
            "pushed_at": (meta.get("pushed_at") or "")[:10],
            "description": (meta.get("description") or "")[:120],
            "branches_present": found,
            "has_1165": "1.16.5" in found,
        })

    if as_json:
        print(json.dumps(rows, indent=2))
        return 0

    print(f"{'repo':<38} {'★':>6}  {'last push':<11} {'1.16.5':<7} branches")
    print("-" * 100)
    for r in rows:
        if "error" in r:
            print(f"{r['repo']:<38} {'?':>6}  {r['error']}")
            continue
        has = "YES" if r["has_1165"] else "no"
        print(f"{r['repo']:<38} {r['stars']:>6}  {r['pushed_at']:<11} {has:<7} "
              f"{','.join(r['branches_present']) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
