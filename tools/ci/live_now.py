#!/usr/bin/env python3
"""Start a live server run, then read its state from the branch.

Two halves of one problem. GitHub's dispatch API needs a `contents` scope this
integration does not have, and the step summary needs the same. So:
  - START: touch the request file and push. A push is a trigger.
  - READ:  `git fetch` and read `.live/status.json`, which the job commits.
Both go through the one channel that always works here: git.

Usage:
  python3 tools/ci/live_now.py start --minutes 90 --port 41999
  python3 tools/ci/live_now.py status
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQ = ROOT / ".github" / "live-server-request.json"
STATUS = ROOT / ".live" / "status.json"


def git(*a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def start(minutes: int, port: int, heap: str) -> int:
    req = json.loads(REQ.read_text())
    req.update(minutes=minutes, port=port, heap=heap)
    REQ.write_text(json.dumps(req, indent=2) + "\n")
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if git("add", "-A").returncode or \
       git("commit", "-q", "-m",
           f"live: request {minutes} min on port {port}").returncode or \
       git("push", "-q", "origin", branch).returncode:
        print("could not commit/push the request")
        return 1
    print(f"requested {minutes} min on port {port}; the run appears under "
          f"Actions -> 'live server (join it, watch it)'")
    return 0


def status() -> int:
    git("fetch", "-q", "origin")
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    r = git("show", f"origin/{branch}:.live/status.json")
    if r.returncode != 0:
        print("no .live/status.json on the branch yet. Either no run has "
              "started, or it has not reached the boot marker.")
        return 1
    d = json.loads(r.stdout)
    print(f"state      : {d.get('state')}")
    print(f"join       : {d.get('join') or '-'}")
    print(f"boot       : {d.get('boot_seconds') or '-'}s")
    print(f"heap       : {d.get('heap') or '-'}")
    last = d.get("samples") or []
    if last:
        print(f"\n{'t':>6} {'RSS':>7} {'peak':>7} {'threads':>8}")
        for s in last[-8:]:
            print(f"{s['t']:>5}s {s['rss_mb']:>6}M {s['peak_mb']:>6}M "
                  f"{s['threads']:>8}")
    if d.get("state") == "done":
        print(f"\nidle {d.get('idle_mb')} MB, peak {d.get('peak_mb')} MB, "
              f"{d.get('joins')} join(s)")
    return 0


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("start", "status"):
        print(__doc__)
        return 2
    if sys.argv[1] == "status":
        return status()
    minutes, port, heap = 90, 41999, "1500M"
    args = sys.argv[2:]
    for i, a in enumerate(args):
        if a == "--minutes":
            minutes = int(args[i + 1])
        elif a == "--port":
            port = int(args[i + 1])
        elif a == "--heap":
            heap = args[i + 1]
    return start(minutes, port, heap)


if __name__ == "__main__":
    sys.exit(main())
