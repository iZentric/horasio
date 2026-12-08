#!/usr/bin/env python3
"""How long did the server stop to collect garbage?

WHY THIS IS A FIRST-CLASS NUMBER AND NOT A FOOTNOTE
---------------------------------------------------
The owner's words: "vreau sa renunt cat se poate de mult la GBC" -- garbage
collector. A GC pause is the one kind of lag a player feels as a stutter and no
TPS counter reports: the server is not slow, it is STOPPED, and it stops for
20 ms or 200 ms at a time, several times a minute, exactly when the heap fills
up, which is exactly when the server is busiest.

TPS stays 20.000 during a 40 ms pause because the tick loop catches up. MSPT
percentiles hide it too, because the pause is not inside a tick -- it is a wall
the tick runs into. So a benchmark that ranks on TPS and MSPT alone can rank a
server first whose players see a stutter every eight seconds. This project
already refuses to report "20 TPS everywhere" as a result for the same reason.

WHAT THIS PARSES
----------------
`-Xlog:gc*:file=gc.log:time,uptime,level,tags` (JDK 9+ unified logging), which
is what lineup.sh now passes. Lines that carry a pause look like

  [2026-12-08T11:20:31.412+0000][12345.678s][info][gc] GC(42) Pause Young
      (G1 Evacuation Pause) 512M->180M(1024M) 12.345ms

and every pause ends with a `NNN.NNNms` that is the STOP-THE-WORLD duration. The
total pause time is the sum of those; the max is the worst one a player felt.

WHAT IT REFUSES TO DO
---------------------
- It does not estimate pauses from heap size. A guessed number in a table of
  measured numbers is worse than a blank.
- It does not count concurrent phases (Remark, Cleanup, concurrent mark) as
  pauses when the log says they were concurrent. Only lines that a real JVM
  prints for a stop-the-world pause are counted, and the phase word is kept so
  the count can be audited.
- An absent gc.log returns None, never zero: "no pauses" and "we did not look"
  are different claims and the page must be able to tell them apart.

Usage:
  gc_parse.py gc.log                 -> human-readable summary
  gc_parse.py gc.log --json          -> {"pauses": 41, "total_ms": 512.3, ...}
  gc_parse.py --self-test            -> checks the parser on known lines
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# A pause line: ends with "<n>.<m>ms" and contains "Pause" in the message.
# The uptime stamp is what makes it a pause (all JVM unified-log lines have it).
_PAUSE = re.compile(
    r"\[(?P<up>[0-9.]+)s\]\[(?P<level>\w+)\]\[gc.*?"
    r"(?P<phase>Pause \w+[^)]*)\)?"
    r".*?(?P<ms>[0-9]+[.,][0-9]+)ms\s*$"
)
# Lines that end in "ms" but are NOT a stop-the-world pause.
_NOT_A_PAUSE = ("Concurrent", "Remark", "Cleanup", "Abort", "Concurrent Mark")


def parse(path: Path) -> dict | None:
    """-> {"pauses", "total_ms", "max_ms", "p50_ms", "by_phase", "lines"} or None.

    None means the file does not exist -- i.e. this run did not record GC --
    and the caller must render "nemăsurat", not 0.
    """
    if not path.is_file():
        return None
    durations: list[float] = []
    by_phase: dict[str, int] = {}
    lines = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        lines += 1
        if "Pause" not in line or not line.rstrip().endswith("ms"):
            continue
        m = _PAUSE.search(line)
        if not m:
            # A pause line in a shape the regex does not know. Counted as
            # unknown rather than dropped silently: an unparsed pause is a
            # measurement gap, and gaps are reported.
            by_phase["unparsed"] = by_phase.get("unparsed", 0) + 1
            continue
        ms = float(m.group("ms").replace(",", "."))
        durations.append(ms)
        phase = " ".join(m.group("phase").split())
        by_phase[phase] = by_phase.get(phase, 0) + 1
    if not durations:
        return {"pauses": 0, "total_ms": 0.0, "max_ms": 0.0, "p50_ms": 0.0,
                "by_phase": by_phase, "lines": lines}
    durations.sort()
    n = len(durations)
    return {
        "pauses": n,
        "total_ms": round(sum(durations), 3),
        "max_ms": round(durations[-1], 3),
        "p50_ms": round(durations[n // 2], 3),
        "p95_ms": round(durations[min(n - 1, int(n * 0.95))], 3),
        "by_phase": by_phase,
        "lines": lines,
    }


def self_test() -> int:
    """Known log lines, known answers. A parser nobody tests drifts."""
    import tempfile

    ok = 0
    bad = 0

    def case(name, text, expect):
        nonlocal ok, bad
        d = Path(tempfile.mkdtemp()) / "gc.log"
        d.write_text(text, encoding="utf-8")
        got = parse(d)
        want = {k: v for k, v in expect.items() if k != "by_phase"}
        have = {k: got.get(k) for k in want}
        if all(have[k] == want[k] for k in want):
            ok += 1
        else:
            bad += 1
            print(f"  FAIL {name}: want {want} got {have}")

    case("one young pause",
         "[2026-12-08T11:20:31.412+0000][12.345s][info][gc] GC(0) Pause Young "
         "(G1 Evacuation Pause) 512M->180M(1024M) 12.345ms\n",
         {"pauses": 1, "total_ms": 12.345, "max_ms": 12.345})
    case("two pauses, max is the second",
         "[t][1.000s][info][gc] GC(0) Pause Young (G1 Evacuation Pause) 51M->18M(1024M) 1.500ms\n"
         "[t][9.000s][info][gc] GC(1) Pause Full (G1 Compaction Pause) 900M->400M(1024M) 200.250ms\n",
         {"pauses": 2, "total_ms": 201.75, "max_ms": 200.25})
    case("a concurrent phase is not a pause",
         "[t][1.000s][info][gc] GC(0) Concurrent Mark Cycle 3.400ms\n"
         "[t][2.000s][info][gc] GC(1) Pause Young (G1 Evacuation Pause) 51M->18M(1024M) 4.000ms\n",
         {"pauses": 1, "total_ms": 4.0})
    case("comma decimal separator",
         "[t][1.000s][info][gc] GC(0) Pause Young (G1 Evacuation Pause) 5M->1M(1024M) 3,500ms\n",
         {"pauses": 1, "max_ms": 3.5})
    case("no pauses at all is a measured zero",
         "[t][0.100s][info][gc] Using G1\n",
         {"pauses": 0, "total_ms": 0.0})

    missing = parse(Path("/nonexistent/gc.log"))
    if missing is None:
        ok += 1
    else:
        bad += 1
        print("  FAIL missing file must be None, not a zero")

    print(f"{ok} ok, {bad} failed")
    return 1 if bad else 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    d = parse(Path(sys.argv[1]))
    if d is None:
        print(json.dumps({"error": "no gc log -- this run did not record GC"}))
        return 1
    if "--json" in sys.argv:
        print(json.dumps(d))
        return 0
    print(f"pauses     {d['pauses']}")
    print(f"total      {d['total_ms']} ms")
    print(f"worst      {d['max_ms']} ms")
    print(f"median     {d['p50_ms']} ms")
    for k, v in sorted(d["by_phase"].items()):
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
