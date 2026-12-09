#!/usr/bin/env python3
"""
Find the fifth workflow that cannot be tested by editing it.

Four workflows in this repository have now had the same bug: a `on.push.paths`
filter that lists the files the workflow *consumes* but not the files that
define *how it runs*. The symptom is identical and expensive every time -- you
edit the workflow or the script it calls, push, and nothing starts. Then you read
the last run's log, which is from before the edit, and conclude the edit did not
work.

The specific form it took:

    rust-build.yml    ran `cargo test` without `cd native`, and its filter did
                      not include itself, and its test step could not publish
                      its own log
    kernels-matrix    n/a (new), but its matrix named crates that do not exist
    mod-jar.yml       built the jar with tools/ci/build_mod.sh, and watched
                      neither tools/ci/ nor itself
    probe.yml         watched only itself, answered once, then went stale

This script does not fix anything. It reports, for every workflow, the paths it
watches and the files its steps actually touch, and flags the ones where a
consumed file is not watched. It is deliberately approximate: it greps step
bodies for paths rather than parsing shell, because parsing shell is how a
linter grows into a project. A path it misses is a path a human still sees in
the list it prints.

Exit code is 0 always. This is a report, not a gate -- a gate that fails on a
heuristic nobody trusts gets disabled, and then it is not a report either.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"

# Paths a step touching them means the workflow should probably watch them.
# Ordered longest-first so that `tools/ci/build_mod.sh` is not reported as
# `tools/` alone.
# WHAT A WORKFLOW CONSUMES. `bench/results/` is deliberately NOT in this list:
# it is what these workflows WRITE, and a workflow that triggers on its own
# output re-runs itself after every run. That is a loop, not a test.
INTERESTING = [
    "tools/ci/",
    "bench/java/",
    "mods/oxihybrid-core/",
    "native/",
    ".github/actions/",
]


def load(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def watched_paths(text: str) -> list[str]:
    """The on.push.paths entries, as written."""
    m = re.search(r"^on:\s*$(.*?)(?=^\S|\Z)", text, re.M | re.S)
    if not m:
        m = re.search(r"^on:\s*\n((?:\s+.*\n)+)", text, re.M)
    block = m.group(1) if m else ""
    paths = []
    # Everything under a `paths:` key, at any indentation, until the next key.
    #
    # COMMENTS AND BLANK LINES DO NOT END THE LIST. The first version of this
    # regex required every following line to be a `- entry`, so a filter with a
    # comment between two entries matched nothing -- and mod-jar.yml, which has
    # a paragraph of comment above its list, was reported as watching zero paths
    # while sitting there with four. A path checker that cannot read the paths
    # is worse than no path checker, because it looks like an answer.
    pm = re.search(r"paths:\s*\n((?:[ \t]*(?:#.*|-\s*\S.*)?\n)+)", block)
    if pm:
        for line in pm.group(1).splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            entry = stripped.lstrip("- ").strip().strip("'\"")
            if entry:
                paths.append(entry)
    return paths


def consumed_paths(text: str) -> set[str]:
    """Directories this workflow's steps actually reference."""
    found = set()
    for prefix in INTERESTING:
        # A step body mentioning tools/ci/build_mod.sh counts as consuming
        # tools/ci/. The `paths` filter needs a glob; the prefix is enough.
        if re.search(re.escape(prefix.rstrip("/")), text):
            found.add(prefix)
    return found


def main() -> int:
    names = sorted(p.name for p in WORKFLOWS.glob("*.yml"))
    print(f"{len(names)} workflows\n")
    problems = 0
    for name in names:
        text = load(name)
        watched = watched_paths(text)
        consumed = consumed_paths(text)
        self_watched = any(w.endswith(name) or w == f".github/workflows/{name}" for w in watched)
        # A workflow on `push` with no paths filter watches everything; nothing
        # to report.
        no_filter = "paths:" not in text

        missing = []
        if not no_filter:
            for c in sorted(consumed):
                # A consumed prefix `tools/ci/` is watched if some filter entry
                # covers it: `tools/ci/**`, `tools/**`, and `tools/ci/x.sh` all
                # do. Strip globs and trailing slashes from the entry and ask
                # whether the prefix starts with what is left.
                hit = False
                for w in watched:
                    base = w.rstrip("*").rstrip("/")
                    if not base:
                        continue
                    if c.rstrip("/") == base or c.startswith(base + "/") or base.startswith(c.rstrip("/")):
                        hit = True
                        break
                if not hit:
                    missing.append(c)
            if not self_watched:
                missing.append("(its own file)")

        flag = ""
        if missing:
            flag = "  <-- watches neither"
            problems += 1
        print(f"{name:26} {'no paths filter' if no_filter else f'{len(watched)} paths'}{flag}")
        if missing:
            for m in missing:
                print(f"{'':28}- {m}")
    print()
    if problems:
        print(f"{problems} workflow(s) consume something they do not watch.")
        print("Editing that something will start nothing, and the last run's log")
        print("will be from before the edit.")
    else:
        print("every workflow watches what it consumes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
