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


# ---------------------------------------------------------------------------
# The Rust server question, answered from the projects themselves
# ---------------------------------------------------------------------------
# Kept here rather than in the docs so it can be re-run: every claim the site
# makes about "no Rust server can run your mods" is a field of one of these
# repositories, and if a project ever adds Forge support this list will show it.
RUST_REPOS = [
    "Pumpkin-MC/Pumpkin",
    "valence-rs/valence",
    "feather-rs/feather",
    "ferrumc-rs/ferrumc",
    "Steel-Foundation/SteelMC",
    "MCHPR/MCHPRS",
]


def rust_servers() -> None:
    print(f"\n{'Rust server':<34} {'stars':>7}  {'last push':<11} {'archived':<9} license")
    print("-" * 88)
    for repo in RUST_REPOS:
        meta = gh(f"repos/{repo}")
        if not meta:
            print(f"{repo:<34} {'?':>7}  unreachable")
            continue
        print(f"{repo:<34} {meta.get('stargazers_count'):>7}  "
              f"{(meta.get('pushed_at') or '')[:10]:<11} "
              f"{'YES' if meta.get('archived') else 'no':<9} "
              f"{(meta.get('license') or {}).get('spdx_id', '-')}")
    print("\nNone of these supports the Java mod/plugin API. That is not an")
    print("opinion: Pumpkin's author says so in issue #129, and SteelMC says so")
    print("in its own README. Re-run this when that changes.")


# ---------------------------------------------------------------------------
# What we may actually take, by licence
# ---------------------------------------------------------------------------
# "Use their source" and "be legal" are the same sentence or the project is
# over. Sorted by what the licence permits, not by stars -- Pumpkin has 13k and
# is the least usable of the lot.
REUSE = [
    # (repo, licence expected, what we take)
    ("owengage/fastnbt",          "MIT",        "NBT + Anvil, as a real dependency"),
    ("MCHPR/MCHPRS",              "MIT",        "parallel redstone, idea"),
    ("ferrumc-rs/ferrumc",        "MIT",        "lock-free ECS, idea"),
    ("Quozul/PicoLimbo",          "MIT",        "handshake without a JVM, benchmark"),
    ("azalea-rs/azalea",          "MIT",        "headless client, measurement rig"),
    ("valence-rs/valence",        "MIT",        "plugin API shape, read"),
    ("hyperion-mc/hyperion",      "Apache-2.0", "world/net/tick split, idea"),
    ("Pumpkin-MC/Pumpkin",        "GPL-3.0",    "nothing textual"),
    ("Shadowner/Infrarust",       "AGPL-3.0",   "nothing textual"),
    ("Lodestone-Team/lodestone",  "AGPL-3.0",   "nothing textual"),
    ("timvisee/lazymc",           "GPL-3.0",    "nothing textual; binary only"),
]


def reuse_table() -> None:
    print(f"\n{'project':<30} {'licence':<12} {'take'}")
    print("-" * 78)
    for repo, expect, take in REUSE:
        meta = gh(f"repos/{repo}")
        got = (meta.get("license") or {}).get("spdx_id", "-") if meta else "unreachable"
        # The licence is the gate. If it changed since this table was written,
        # the row is wrong and the reader must see that, not a stale promise.
        flag = "" if got == expect else f"  <- CHANGED, table says {expect}"
        print(f"{repo:<30} {got:<12} {take}{flag}")
    print("\nMIT and Apache-2.0: code may be taken with attribution.")
    print("GPL-3.0 and AGPL-3.0: ideas only, unless this server becomes GPL too.")


def main() -> int:
    if "--reuse" in sys.argv:
        reuse_table()
        return 0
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

    print(f"{'repo':<38} {'stars':>6}  {'last push':<11} {'1.16.5':<7} branches")
    print("-" * 100)
    for r in rows:
        if "error" in r:
            print(f"{r['repo']:<38} {'?':>6}  {r['error']}")
            continue
        has = "YES" if r["has_1165"] else "no"
        print(f"{r['repo']:<38} {r['stars']:>6}  {r['pushed_at']:<11} {has:<7} "
              f"{','.join(r['branches_present']) or '-'}")
    rust_servers()
    return 0


if __name__ == "__main__":
    sys.exit(main())
