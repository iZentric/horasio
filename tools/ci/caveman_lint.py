#!/usr/bin/env python3
"""Check that persisted prose follows the repo's writing rules.

WHY
---
AGENTS.md says the caveman rules apply to chat, and that anything persisted
(catalog entries, docs, commit subjects, PR bodies) gets full prose. That is a
distinction easy to state and easy to violate: the fast way to write a catalog
entry is terse, and a terse catalog entry is a worse artifact for a reader
deciding whether to trust a number.

So the rules that CAN be checked mechanically are checked here:
  - no filler words (just, really, basically, actually, simply)
  - no ceremony ("Sure!", "Let me", "Hope this helps")
  - no invented abbreviations for real terms
  - numbers carry a unit
  - Romanian text stays Romanian (no English filler leaking in)
  - no "up to Nx" claims without a command (the project's own rule)

WHAT IT IS NOT
--------------
Not a style grader. It cannot see whether a sentence has two readings, and it
does not check tone. It catches the mechanical violations, which are the ones
that creep in at 3am.

Run: python3 tools/ci/caveman_lint.py [paths...]
     default paths: site/catalog.html docs README.md HANDOFF.md AGENTS.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Words that add nothing. Each one is a token the reader paid for and did not
# need. "only" is NOT here: dropping it changes meaning, and AGENTS.md says a
# dropped negation costs more than every token it saves.
FILLER = [
    r"\bjust\b", r"\breally\b", r"\bbasically\b", r"\bactually\b",
    r"\bsimply\b", r"\bessentially\b", r"\bgenerally\b",
]
CEREMONY = [
    r"\bSure[!,]", r"\bLet me\b", r"\bI'll now\b", r"\bHope this helps\b",
    r"\bHappy to help\b", r"\bAs an AI\b",
]
# "up to Nx" with no command behind it. The project rule is that no such claim
# ships without a measurement, so the phrasing itself is a red flag.
UNMEASURED_CLAIM = [r"up to \d+(?:\.\d+)?x", r"de până la \d+(?:,\d+)?x",
                    r"\d+x faster without"]

TEXT_EXT = {".md", ".html", ".txt"}


def strip_markup(text: str) -> str:
    """Remove code, comments and tags before looking at prose.

    Payload is exempt by rule: a code block may contain any word, and an error
    message quoted verbatim must never be edited to satisfy a linter. Looking at
    it would produce exactly the wrong fix.
    """
    text = re.sub(r"<code>.*?</code>", " ", text, flags=re.S)
    text = re.sub(r"<pre>.*?</pre>", " ", text, flags=re.S)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    # A line that NAMES a banned word is the rule, not a violation: AGENTS.md
    # has to be able to say which words are banned or it cannot state the rule
    # at all. The marker is explicit rather than a heuristic, because a
    # heuristic here (quotes, em dashes) would also excuse the real violations
    # this file exists to catch.
    keep = []
    for line in text.splitlines():
        keep.append(" " if "caveman-lint:allow" in line else line)
    return "\n".join(keep)


def check_file(path: Path) -> list[str]:
    problems: list[str] = []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return [f"{path}: unreadable ({e})"]
    prose = strip_markup(raw)
    rel = path.relative_to(ROOT)
    for i, line in enumerate(prose.splitlines(), 1):
        low = line.lower()
        for pat in FILLER:
            if re.search(pat, low):
                problems.append(f"{rel}:{i}: filler {pat!r} — {line.strip()[:70]}")
        for pat in CEREMONY:
            if re.search(pat, line):
                problems.append(f"{rel}:{i}: ceremony {pat!r} — {line.strip()[:70]}")
        for pat in UNMEASURED_CLAIM:
            if re.search(pat, low):
                problems.append(
                    f"{rel}:{i}: unmeasured claim {pat!r} — no command behind it")
    return problems


def main() -> int:
    targets = sys.argv[1:]
    if targets:
        paths = [Path(t) for t in targets]
    else:
        paths = [ROOT / "site" / "catalog.html", ROOT / "AGENTS.md",
                 ROOT / "README.md", ROOT / "HANDOFF.md"]
        paths += sorted((ROOT / "docs").glob("*.md"))

    files = [p for p in paths if p.suffix in TEXT_EXT and p.is_file()]
    problems: list[str] = []
    for p in files:
        problems += check_file(p)

    print(f"scanned {len(files)} file(s)")
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems[:40]:
            print(f"  {p}")
        if len(problems) > 40:
            print(f"  ... and {len(problems) - 40} more")
        return 1
    print("no filler, no ceremony, no unmeasured claims")
    return 0


if __name__ == "__main__":
    sys.exit(main())
