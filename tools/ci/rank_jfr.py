#!/usr/bin/env python3
"""Rank a JFR recording's methods by self time, the way fast-anything does.

WHY NOT JUST RUN fast-anything
------------------------------
Because it wants Java 17+ and the server is Java 11. But the measurement it
performs is two steps, and only the second needs the new JVM:

  record  -- Java 11, on the server, `-XX:StartFlightRecording`    (jfr_profile.sh)
  read    -- any JVM with `jfr`, `jfr print --json`                (here)

This does the read. Same event (`jdk.ExecutionSample`), same notion of self time
(the top frame of each stack), same output shape (method, self %, port-it or
not), so the numbers can be compared with a fast-anything run on any other
project without a conversion step.

THE ONE THING THAT MATTERS FOR CORRECTNESS
------------------------------------------
Self time is counted on the **top frame only**. A method that appears everywhere
in stacks but is never on top is a caller, not a cost: counting the whole stack
would rank `Server.tick` above everything, which is true and useless.

Usage:
  rank_jfr.py <recording.jfr> [--top N] [--json out.json]

Requires a JDK whose `jfr` tool can read the file. A Java 11 recording read by a
Java 21 `jfr` works: the format is forward-compatible on purpose.
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import subprocess
import sys


def jfr_tool() -> str:
    """The `jfr` binary, preferring the one beside `java` if JAVA_HOME is set."""
    if shutil.which("jfr"):
        return "jfr"
    raise SystemExit(
        "no `jfr` on PATH. It ships with the JDK, not the JRE: install a JDK "
        "(17 or newer reads a Java 11 recording) and run again."
    )


def print_json(recording: str) -> dict:
    """`jfr print --json`, with the event filter kept to samples only.

    Without `--events` the file is every event the profile settings enable --
    GC, thread parks, class loads -- and the JSON is tens of megabytes for a
    two-minute run. Filtering at the source keeps this script's memory flat.
    """
    cmd = [
        jfr_tool(), "print",
        "--events", "jdk.ExecutionSample",
        # fast-anything uses the same depth: five frames loses every caller that
        # would explain why a hot method is hot.
        "--stack-depth", "64",
        "--json", recording,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"jfr print failed:\n{proc.stderr[-2000:]}")
    return json.loads(proc.stdout)


def rank(recording: str) -> tuple[collections.Counter, int]:
    """Method name -> self samples, and the total sample count."""
    data = print_json(recording)
    events = (data.get("recording") or {}).get("events") or []

    self_samples: collections.Counter = collections.Counter()
    total = 0

    for event in events:
        values = event.get("values") or {}
        stack = values.get("stackTrace") or {}
        frames = stack.get("frames") or []
        if not frames:
            # A sample with no stack is a sample of nothing we can attribute.
            # Counting it would dilute every percentage by an unknown amount.
            continue
        total += 1
        top = frames[0]
        method = top.get("method") or {}
        cls = (method.get("type") or {}).get("name") or "?"
        name = method.get("name") or "?"
        self_samples[f"{cls}.{name}"] += 1

    return self_samples, total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("recording")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--json", dest="json_out", default="")
    ap.add_argument("--min-pct", type=float, default=2.0,
                    help="below this a port cannot show a difference (fast-anything uses 2%%)")
    args = ap.parse_args()

    self_samples, total = rank(args.recording)
    if total == 0:
        raise SystemExit(
            "the recording has no ExecutionSample with a stack. Either the JVM "
            "was not asked for the profile settings, or the run was too short."
        )

    rows = []
    for method, count in self_samples.most_common(args.top):
        pct = 100.0 * count / total
        rows.append({
            "method": method,
            "self_samples": count,
            "self_pct": round(pct, 2),
            # fast-anything's own threshold, applied here so the two tools agree
            # on what is worth porting.
            "worth_porting": pct >= args.min_pct,
        })

    print(f"{'self %':>7}  {'port':5}  method")
    print("-" * 78)
    for r in rows:
        mark = "PORT " if r["worth_porting"] else "  -  "
        print(f"{r['self_pct']:>6.2f}%  {mark}  {r['method'][:64]}")

    porting = [r for r in rows if r["worth_porting"]]
    print()
    print(f"samples: {total}   methods: {len(self_samples)}   "
          f"above the 2% bar: {len(porting)}")
    if not porting:
        print("Nothing clears 2%. A port here would be unmeasurable -- that is a "
              "result, not a failure, and it is why this runs before any Rust.")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump({"recording": args.recording, "samples": total, "rows": rows}, fh, indent=1)
        print(f"wrote {args.json_out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
