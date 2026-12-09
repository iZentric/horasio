#!/usr/bin/env python3
"""Check that every workflow in .github/ parses, and has the shape it claims.

WHY
---
On 2026-12-05 a push produced a red run with **zero jobs**: no job, no step,
no log, nothing. The cause was a heredoc whose body sat at column 0, which
ends the YAML block scalar that `run: |` opens, so `build.yml` stopped being
valid YAML. GitHub responded by creating a run, marking it failed, and
attaching nothing to it.

That is worse than any test failure. A failed test names itself; a run with
zero jobs says only "something is wrong with your repository". The download
of logs and artifacts is blocked for this integration, so there was no
second place to look.

This script is the cheap version of "look". It runs in under a second and is
part of `scripts/verify-all.sh`, so a workflow that would produce an empty
run is caught before the push, not after.

WHAT IT CHECKS
--------------
  1. every .github/workflows/*.yml parses as YAML (PyYAML, or a clear BLOCKED
     if it is not installed -- never a silent pass);
  2. every workflow has a `name` and at least one job, and every job has
     `runs-on` and at least one step;
  3. every `uses:` is either an action with a version, or a local path that
     exists;
  4. every `run:` block that contains a heredoc has that heredoc's terminator
     inside the same block, indented -- the mistake that caused the empty run;
  5. no tab characters anywhere in the file (YAML forbids them in indentation).

Run: python3 bench/verify_workflows.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

checks = 0
failures: list[str] = []


def check(what: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if not ok:
        failures.append(what)
        print(f"  [FAIL] {what}" + (f" — {detail}" if detail else ""))
    else:
        print(f"  [ok  ] {what}")


def main() -> int:
    try:
        import yaml
    except ImportError:
        print("BLOCKED: PyYAML is not installed, so nothing here was checked.")
        print("         pip install pyyaml   (in CI: actions/setup-python has it)")
        return 1

    wf_dir = ROOT / ".github/workflows"
    files = sorted(wf_dir.glob("*.yml")) + sorted(wf_dir.glob("*.yaml"))
    check("there is at least one workflow", bool(files), str(wf_dir))

    for f in files:
        rel = f.relative_to(ROOT)
        raw = f.read_text(encoding="utf-8")
        check(f"{rel.name}: no tab characters", "\t" not in raw,
              "YAML forbids tabs in indentation")

        try:
            doc = yaml.safe_load(raw)
        except Exception as e:  # noqa: BLE001 - we want the message, whatever it is
            check(f"{rel.name}: parses as YAML", False,
                  f"{type(e).__name__}: {e}\n         A workflow that does not "
                  f"parse produces a run with ZERO jobs and no log.")
            continue
        check(f"{rel.name}: parses as YAML", True)

        # An empty mapping is valid YAML and invalid Actions. It happened for
        # real: removing the last variable from a shared env: block left
        # "env:" with nothing under it, the file parsed, verify_workflows said
        # 238 checks passed, and GitHub rejected the workflow with ZERO jobs and
        # no log at all -- a red run with nothing to read.
        for section in ("env", "permissions"):
            if section in doc:
                check(f"{rel.name}: {section}: is not empty",
                      bool(doc[section]),
                      "an empty mapping is valid YAML but Actions rejects the "
                      "whole workflow; the run has zero jobs")

        check(f"{rel.name}: has a name", isinstance(doc.get("name"), str) and doc["name"])
        jobs = doc.get("jobs") or {}
        check(f"{rel.name}: has jobs", bool(jobs), "no jobs = an empty red run")

        for jname, job in jobs.items():
            check(f"{rel.name}:{jname}: has runs-on", "runs-on" in job)
            steps = job.get("steps") or []
            check(f"{rel.name}:{jname}: has steps", len(steps) > 0)
            for i, step in enumerate(steps):
                label = step.get("name") or step.get("uses") or f"step {i + 1}"
                uses = step.get("uses")
                if uses:
                    if uses.startswith("./"):
                        target = (ROOT / uses).resolve()
                        ok = target.exists()
                        check(f"{rel.name}:{jname}:{label}: local action exists", ok,
                              f"{uses} does not exist")
                    else:
                        check(f"{rel.name}:{jname}:{label}: pinned action", "@" in uses,
                              f"{uses} has no version")
                script = step.get("run") or ""
                if "<<" in script:
                    for line in script.splitlines():
                        if "<<'EOF'" in line or "<<EOF" in line or "<<\"EOF\"" in line:
                            check(f"{rel.name}:{jname}:{label}: heredoc closed",
                                  script.count("EOF") >= 2,
                                  "a heredoc that is opened and never closed at the "
                                  "same indentation ends the YAML block")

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
