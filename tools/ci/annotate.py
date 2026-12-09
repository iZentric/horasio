#!/usr/bin/env python3
"""Run a command and, if it fails, publish the interesting lines as annotations.

WHY
---
For this repository the Actions log download is blocked: `gh run view --log-failed`
and both the job-log and artifact endpoints return EOF from
`*.blob.core.windows.net`. So a red build is a red build with no message, and
the only way to fix it is to guess, push, wait, guess again. That is how the
previous `ci.yml` stayed broken for two rounds.

Annotations are the one channel that works (`check-runs/<id>/annotations`
returns real text). So every step that can fail runs through here: the output
is still printed for anyone reading the log, and the diagnostic lines are also
written as `::error::` annotations, which are readable from the API.

WHAT IT DOES NOT DO
-------------------
It does not swallow the exit code, and it does not summarise in a way that
hides the command: the first annotation is the command line itself, so a
reader knows exactly what failed without the log.

Usage:
    python3 tools/ci/annotate.py -- cargo test --manifest-path native/Cargo.toml
    python3 tools/ci/annotate.py --label "javac" -- javac -d out @srcs
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

# Lines worth promoting to an annotation. Ordered by how loud they are.
PATTERNS = [
    (re.compile(r"^error(\[E\d+\])?:", re.I), 10),
    (re.compile(r"^error\b", re.I), 9),
    (re.compile(r"^\S+\.(java|rs|c|py):\d+:.*error", re.I), 9),
    (re.compile(r"^\s*FAILED\b"), 8),
    # a test name followed by its own failure line: "  - release v0.2: commit exists"
    (re.compile(r"^- \S.*$"), 8),   # lines are stripped before matching
    (re.compile(r"\bFAIL\b"), 7),
    (re.compile(r"panicked at"), 8),
    (re.compile(r"cannot find|not found|No such file", re.I), 7),
    (re.compile(r"\bwarning: unused"), 1),
]
# JUnit's console summary is the loudest thing a failed test run prints, and
# its status lines ("0 containers failed") read like success. These patterns
# outrank everything: the number of FAILED tests, and the assertion messages.
JUNIT = [
    (re.compile(r"\[?\s*\d+ tests failed\s*\]?", re.I), 20),
    (re.compile(r"\(\d+ tests failed\)", re.I), 20),   # verbose tree form
    (re.compile(r"\[\s*\d+ tests successful\s*\]", re.I), 11),
    (re.compile(r"(expected:|AssertionFailedError|MultipleFailuresError)"
                r"|java\.lang\.\w+Exception|MethodSource|JUnit Jupiter:\w+"), 19),
]
MAX_ANNOTATIONS = 12
MAX_CHARS = 800


def mark(level: str, message: str) -> None:
    # The runner parses these lines out of stdout. Newlines would end the
    # command, so they are escaped as %0A, which is GitHub's own encoding.
    message = message.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::{level}::{message}", flush=True)


ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def interesting(output: str) -> list[str]:
    scored: list[tuple[int, int, str]] = []
    for i, line in enumerate(output.splitlines()):
        s = ANSI.sub("", line).strip()
        # rustc spends a line on every box-drawing character. Promoting those
        # filled the annotations with "|" and "------" and hid the one line
        # that mattered (`&self.last_activity[..n]` vs a `Batch`).
        # `----` is a rustc underline, but it is ALSO how this repository's
        # verifiers draw a divider under a FAIL line. Only drop short runs.
        if re.fullmatch(r"[|^+\s]*", s) or re.fullmatch(r"-{1,6}", s):
            continue
        if not s or len(s) > MAX_CHARS:
            continue
        for pat, weight in PATTERNS:
            if pat.search(s):
                scored.append((weight, i, s))
                break
    scored.sort(key=lambda t: (-t[0], t[1]))
    out, seen = [], set()
    for _, _, s in scored:
        if s in seen:
            continue
        seen.add(s)
        out.append(s)
        if len(out) >= MAX_ANNOTATIONS:
            break
    return out


def dump(path: str, label: str) -> None:
    """Publish a file as ONE annotation, escaped and truncated.

    A per-line notice hit the step's annotation cap: the run that needed to
    say WHICH test failed published three annotations about nothing and not
    one about the test. One annotation with %0A-escaped newlines is within the
    4 KB limit and cannot be dropped for being the fourth.
    """
    text = open(path, encoding="utf-8", errors="replace").read()
    text = ANSI.sub("", text)
    body = text[-3000:] if len(text) > 3000 else text
    body = body.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    mark("error", f"{label}: last {len(body)} chars of {path}: {body}")
    # And the lines that name a test, on their own, in case the tail missed it.
    names = [l.strip() for l in text.splitlines()
             if re.search(r"✘|MethodSource|tests failed|=> ", l)][:12]
    if names:
        mark("error", f"{label}: names -- " + " | ".join(names)[:3000])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="")
    ap.add_argument("--dump", help="publish this file as one annotation")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()

    if args.dump:
        dump(args.dump, args.label or args.dump)
        return 1

    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        ap.error("no command")

    display = args.label or " ".join(cmd)
    print(f"$ {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)

    combined = r.stdout + r.stderr
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    sys.stdout.flush()

    if r.returncode != 0:
        lines = [l.strip() for l in interesting(combined)]
        mark("error", f"{display} failed with exit {r.returncode}"
                      + (f" -- {len(lines)} diagnostic line(s)" if lines else ""))
        for s in lines:
            mark("error", f"{display}: {s}")
        # Always append the tail, even when patterns matched. A JUnit run that
        # printed "0 tests failed" and still exited 1 had its real reason in
        # the lines after that, and twelve high-priority matches pushed them
        # out. The tail is cheap; not seeing the reason costs a whole push.
        clean = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
        tail = [clean.sub("", l).strip() for l in combined.splitlines()]
        tail = [l for l in tail if l and l not in lines]
        for s in tail[-10:]:
            mark("error", f"{display} (tail): {s[:MAX_CHARS]}")
    else:
        mark("notice", f"{display} passed")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
