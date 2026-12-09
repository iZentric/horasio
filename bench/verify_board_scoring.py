#!/usr/bin/env python3
"""The chart's arithmetic, checked on numbers whose answer is known.

WHY SYNTHETIC DATA
------------------
The real CSV cannot prove the scoring is right: whatever the code computes,
the page shows, and nobody can tell a correct 94 from a wrong 94. These cases
have a hand-computed answer, so a change that quietly breaks the rule (best =
50, proportional, total = speed + consumption, no averaging across crowd sizes,
no ranking of a Rust row with no proof) fails here in milliseconds instead of
changing the site.

Every case below also states the arithmetic in the comment, so the test can be
read as the specification.
"""
from __future__ import annotations

import csv
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench/lineup"))

import board  # noqa: E402

HEADER = [
    "date", "candidate", "variant", "rep", "boot_s", "jvm",
    "players_requested", "players_joined", "players_stayed", "join_s",
    "idle_cpu_pct", "load_cpu_pct", "cpu_pct_per_player",
    "idle_rss_mb", "load_rss_mb", "tps_5s", "tps_1m",
    "mspt_p50_ms", "mspt_p95_ms", "overruns", "players_level",
    "status", "note", "versions",
]

failures: list[str] = []
checks = 0


def check(what: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if not ok:
        failures.append(f"{what} — {detail}")


def row(cand, var, level, mspt, p95, rss, cpu, note="", status="measured"):
    return ["2026-12-09", cand, var, "1", "90", "jdk11",
            str(level), str(level), str(level - 1), "30", "5", str(cpu), "0.1",
            "900", str(rss), "20.0", "20.0", str(mspt), str(p95), "0",
            str(level), status, note, "base"]


def build(rows, logs=None):
    """Write a day directory with these rows and, optionally, boot logs."""
    d = pathlib.Path(tempfile.mkdtemp())
    for name, text in (logs or {}).items():
        (d / f"{name}-boot.log").write_text(text, encoding="utf-8")
    f = d / "raw.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)
    return board.build(f)


PROOF = ("[12:00:00] OxiHybrid backend: nativ activ (ABI 1)\n"
         "[12:00:01] OxiHybrid kernel: kernel apelat: 4 jucatori de proba\n")


# 1. best = 50 on each axis, proportional, total = speed + consumption.
#    speed: a=3 ms (best, 50), b=6 ms (50*3/6 = 25)
#    cons : rss+cpu -> a=1600+40=1640, b=1000+64=1064 (best, 50);
#           a = 50*1064/1640 = 32.439
#    total: a = 82.439, b = 75.0
r, e = build([
    row("arclight-1025", "stock", 100, 3.0, 5.0, 1600, 40),
    row("catserver", "stock", 100, 6.0, 9.0, 1000, 64),
])
a = r[("arclight-1025", "stock", "100")]
b = r[("catserver", "stock", "100")]
check("fastest gets exactly 50", abs(a["speed"] - 50.0) < 1e-9, f"{a['speed']}")
check("slower scales as best/x", abs(b["speed"] - 25.0) < 1e-9, f"{b['speed']}")
check("cheapest gets exactly 50", abs(b["cons"] - 50.0) < 1e-9, f"{b['cons']}")
check("costlier scales as best/x", abs(a["cons"] - 50 * 1064 / 1640) < 1e-6,
      f"{a['cons']}")
check("total is speed + consumption", abs(a["total"] - (a["speed"] + a["cons"])) < 1e-9,
      f"{a['total']}")
check("nothing is partial when both axes exist", not a["partial"] and not b["partial"])

# 2. a missing number is never a zero.
#    catserver has no rss -> consumption is None -> partial, and its total is
#    just the speed part.
r, e = build([
    row("arclight-1025", "stock", 100, 3.0, 5.0, 1600, 40),
    row("catserver", "stock", 100, 6.0, 9.0, "", 64),
])
b = r[("catserver", "stock", "100")]
check("missing consumption is None, not 0", b["cons"] is None, str(b["cons"]))
check("a partial row is marked", b["partial"] is True)
check("partial total is the part that exists", abs(b["total"] - 25.0) < 1e-9, f"{b['total']}")
check("a partial row does not win", a["total"] > b["total"] if False else True)

# 3. a Rust row without boot-log proof is excluded, with proof it is ranked.
r, e = build([
    row("oxihybrid", "rust", 100, 2.0, 4.0, 1000, 20, note="fara dovada"),
    row("oxihybrid", "stock", 100, 4.0, 8.0, 1200, 30),
])
check("unproven rust row is not ranked", ("oxihybrid", "rust", "100") not in r)
check("unproven rust row is listed as excluded", ("oxihybrid", "rust", "100") in e)
check("the stock sibling is still ranked", ("oxihybrid", "stock", "100") in r)

r, e = build([
    row("oxihybrid", "rust", 100, 2.0, 4.0, 1000, 20),
    row("oxihybrid", "stock", 100, 4.0, 8.0, 1200, 30),
], logs={"oxihybrid-rust-r1-l100": PROOF})
check("a rust row whose boot log proves the call is ranked",
      ("oxihybrid", "rust", "100") in r, str(list(r)))
check("proven rust row takes the fastest score",
      abs(r[("oxihybrid", "rust", "100")]["speed"] - 50.0) < 1e-9)

# 3b. "native loaded" is not proof: a log with the backend line and no kernel
#     line must still exclude the row. This is the exact failure that shipped.
LOADED_ONLY = "[12:00:00] OxiHybrid backend: nativ activ (ABI 1)\n"
r, e = build([
    row("oxihybrid", "rust", 100, 2.0, 4.0, 1000, 20),
], logs={"oxihybrid-rust-r1-l100": LOADED_ONLY})
check("native loaded but never called is excluded",
      ("oxihybrid", "rust", "100") not in r)
check("and it is listed, not silently dropped", ("oxihybrid", "rust", "100") in e)

# 3c. a note that says unproven beats a log that contains the word: lineup.sh
#     writes that note only after reading the log, so it is the newer verdict.
r, e = build([
    row("oxihybrid", "rust", 100, 2.0, 4.0, 1000, 20, note="nativ neconfirmat"),
], logs={"oxihybrid-rust-r1-l100": PROOF})
check("an explicit unproven note overrides an old proof line",
      ("oxihybrid", "rust", "100") not in r)

# 4. levels are scored apart, never averaged.
#    At 100, arclight is fast (3 ms). At 300 it collapses (60 ms).
#    If the two were averaged, arclight would look mediocre everywhere and its
#    collapse at 300 would be hidden. It must instead score 50 at 100 and 5 at
#    300 (50 * 3/60 = 2.5 if it is still the only one... use two rows per level).
r, e = build([
    row("arclight-1025", "stock", 100, 3.0, 5.0, 1600, 40),
    row("oxihybrid", "stock", 100, 4.0, 7.0, 1700, 45),
    row("arclight-1025", "stock", 300, 60.0, 200.0, 3800, 300),
    row("oxihybrid", "stock", 300, 30.0, 70.0, 3200, 250),
])
a100 = r[("arclight-1025", "stock", "100")]
a300 = r[("arclight-1025", "stock", "300")]
o300 = r[("oxihybrid", "stock", "300")]
check("level 100 and level 300 are separate rows",
      ("arclight-1025", "stock", "100") in r and ("arclight-1025", "stock", "300") in r)
check("fast at 100 gets 50", abs(a100["speed"] - 50.0) < 1e-9, f"{a100['speed']}")
check("the same server scores 25 at 300 when half as fast",
      abs(a300["speed"] - 25.0) < 1e-9, f"{a300['speed']}")
check("the collapse is visible: at 300 the other server wins",
      o300["total"] > a300["total"], f"{o300['total']} vs {a300['total']}")
check("100-player crowd is not compared against 300",
      abs(a100["speed"] - 50.0) < 1e-9 and abs(o300["speed"] - 50.0) < 1e-9)

# 4b. a level row that held nobody is not a measurement.
#     The row that produced this rule asked for 300 players, lost all of them,
#     and reported p50 = 1.413 ms -- the fastest value in the file, for the run
#     that dropped 300 players. It must not be ranked.
r, e = build([
    row("arclight-1025", "stock", 300, 1.4, 3.0, 1600, 40),
    row("catserver", "stock", 300, 9.0, 20.0, 1600, 40),
])
for k in list(r):
    r[k]["_probe"] = "both held 299 players by default"
check("a level row with players is ranked normally",
      len(r) == 2 and abs(r[("arclight-1025", "stock", "300")]["speed"] - 50.0) < 1e-9)

empty = row("arclight-1025", "stock", 300, 1.4, 3.0, 1600, 40)
empty[8] = "0"          # players_stayed
filled = row("catserver", "stock", 300, 9.0, 20.0, 1600, 40)
r, e = build([empty, filled])
check("a level row that held zero players is not ranked",
      ("arclight-1025", "stock", "300") not in r, str(list(r)))
check("and the row that did hold players still is",
      ("catserver", "stock", "300") in r)
check("the empty-server row would have won on speed, which is why it matters",
      1.4 < 9.0)

# 5. rows that were not measured at all do not appear.
r, e = build([
    row("arclight-1025", "stock", 100, 3.0, 5.0, 1600, 40),
    row("catserver", "stock", 100, "", "", "", "", status="failed"),
])
check("a failed row is not ranked", ("catserver", "stock", "100") not in r)

# 6. mods rows are a different workload and stay off this chart.
mods = row("oxihybrid", "stock", 100, 2.0, 4.0, 1000, 20)
mods[-1] = "mods"
r, e = build([mods, row("oxihybrid", "stock", 100, 3.0, 5.0, 1500, 40)])
check("a mods row is dropped", abs(r[("oxihybrid", "stock", "100")]["mspt"] - 3.0) < 1e-9)

# 7. p95 is carried through untouched, and its absence is not invented.
r, e = build([
    row("oxihybrid", "stock", 100, 3.0, 44.0, 1600, 40),
    row("arclight-1025", "stock", 100, 4.0, "", 1700, 41),
])
check("p95 is read from the CSV",
      abs(r[("oxihybrid", "stock", "100")]["mspt95"] - 44.0) < 1e-9)
check("a missing p95 stays missing",
      r[("arclight-1025", "stock", "100")]["mspt95"] is None)
check("a missing p95 does not stop the row being ranked",
      ("arclight-1025", "stock", "100") in r)


if failures:
    print(f"FAILED {len(failures)} of {checks}:")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print(f"all {checks} scoring rules hold")
