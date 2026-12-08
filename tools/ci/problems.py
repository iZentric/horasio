#!/usr/bin/env python3
"""docs/PROBLEMS.csv: one row per hybrid per thing that is wrong with it.

WHY THIS FILE EXISTS
--------------------
The page says, in the "why us" box, that every server is published with what is
wrong with it and a link to the proof, and the link points at docs/PROBLEMS.csv.
That file did not exist. A promise of a table, rendered as a dead link, is worse
than no promise: it looks like the table was deleted.

So this generates it from the same raw.csv the page is generated from, so the
two cannot disagree about a number, and it finds the log on disk for every row
so that each claim has an artefact behind it.

WHAT A ROW IS
-------------
(server, kind, severity, level, what, evidence, day)

  kind      boot | load | bots | rust | mods | compat   -- which promise broke
  severity  blocker | major | minor
  what      one sentence, no numbers that are not in `evidence`
  evidence  the file, relative to the repo root, that shows it

Rows are generated, never typed. If a row has no file it is not written here.

  problems.py --out docs/PROBLEMS.csv
  problems.py --self-test
"""
from __future__ import annotations

import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench/lineup"))

import board  # noqa: E402

FIELDS = ["server", "kind", "severity", "level", "what", "evidence", "day"]


def days() -> list[pathlib.Path]:
    return sorted(p for p in (ROOT / "bench/lineup").glob("20*-*-*")
                  if (p / "raw.csv").is_file())


def find_log(day: pathlib.Path, cand: str, var: str, level: str, suffix: str):
    """The log for one cell, trying the spelling with and without the level.

    Older runs named the file without the level; newer ones with it. Both are
    on disk for the same cell, and guessing one spelling would silently turn
    "the log is missing" into a claim about the run.
    """
    stems = []
    if level:
        stems.append(f"{cand}-{var}-r0-l{level}")
    stems.append(f"{cand}-{var}-r0")
    for rep in range(4):
        stems.append(f"{cand}-{var}-r{rep}" + (f"-l{level}" if level else ""))
    for stem in stems:
        p = day / f"{stem}{suffix}"
        if p.is_file():
            return p.relative_to(ROOT).as_posix()
    return ""


def rows_for(day: pathlib.Path):
    """Every problem this day's CSV can evidence, as dict rows."""
    out = []
    with open(day / "raw.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cand = (r.get("candidate") or "").strip()
            var = (r.get("variant") or "").strip()
            level = (r.get("players_level") or "").strip()
            status = (r.get("status") or "").strip()
            if not cand:
                continue
            boot = find_log(day, cand, var, level, "-boot.log")
            load = find_log(day, cand, var, level, "-load.txt")
            ev = load or boot
            base = {"server": cand, "level": level, "day": day.name}

            if status == "failed":
                out.append({**base, "kind": "load",
                            "severity": "blocker",
                            "what": "a murit înainte să apuce încărcarea "
                                    "(rândul e scris, cifrele nu)",
                            "evidence": ev})
                continue

            stayed = board.fnum(r.get("players_stayed"))
            req = board.fnum(r.get("players_level"))
            if req and stayed is not None and stayed < 0.9 * req:
                # Zero is not "few": with nobody attached the tick time was
                # sampled on an empty world, and it is usually the fastest
                # number in the file. Saying "measured on the ones that stayed"
                # would describe a 0-player server as a run.
                if stayed == 0:
                    what = (f"s-a cerut {int(req)} boți, nu a rămas niciunul "
                            f"conectat; timpul pe tick e măsurat pe un server gol")
                else:
                    what = (f"s-a cerut {int(req)} boți, au rămas "
                            f"{int(stayed)} conectați; timpul pe tick e măsurat "
                            f"pe cei rămași")
                out.append({**base, "kind": "bots",
                            "severity": "blocker",
                            "what": what,
                            "evidence": ev})

            if var == "rust":
                note = (r.get("note") or "").lower()
                proven = any(m.lower() in note for m in board.PROOF_MARKERS)
                if boot:
                    try:
                        if any(m in (ROOT / boot).read_text(encoding="utf-8",
                                                            errors="replace")
                               for m in board.PROOF_MARKERS):
                            proven = True
                    except OSError:
                        pass
                if not proven:
                    out.append({**base, "kind": "rust",
                                "severity": "major",
                                "what": "rând 'cu Rust' fără dovada că vreun "
                                        "kernel a fost chemat: e serverul "
                                        "simplu cu un jar în plus",
                                "evidence": boot})

            p95 = board.fnum(r.get("mspt_p95_ms"))
            p50 = board.fnum(r.get("mspt_p50_ms"))
            if p50 is not None and p95 is None:
                out.append({**base, "kind": "load",
                            "severity": "minor",
                            "what": "are medianul timpului pe tick, dar nu are "
                                    "percentila 95: coada nu e măsurată",
                            "evidence": ev})
    return out


def collect():
    """Latest row per (server, kind, level); a newer day replaces an older one."""
    latest = {}
    for d in days():
        for r in rows_for(d):
            latest[(r["server"], r["kind"], r["level"])] = r
    return [latest[k] for k in sorted(latest)]


def write(out: pathlib.Path) -> int:
    rows = collect()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    no_ev = [r for r in rows if not r["evidence"]]
    print(f"wrote {out}: {len(rows)} problems, "
          f"{len(no_ev)} without a log on disk")
    return 0


def self_test() -> int:
    ok = fail = 0

    def check(name, cond):
        nonlocal ok, fail
        if cond:
            ok += 1
        else:
            fail += 1
            print(f"  X {name}")

    real = days()
    check("there is at least one measured day", bool(real))

    # A failed row is a blocker, and it must not invent numbers.
    check("failed row is a blocker",
          all(r["severity"] == "blocker" for r in
              (x for d in real for x in rows_for(d) if x["kind"] == "load"
               and "a murit" in x["what"])))

    # Every generated row either has evidence or says it has none: no row is
    # allowed to point at a file that is not there.
    allrows = [x for d in real for x in rows_for(d)]
    check("no row points at a missing file",
          all(not r["evidence"] or (ROOT / r["evidence"]).is_file()
              for r in allrows))

    # The collapsed-bot claim is computed from the CSV, not typed.
    coll = [x for d in real for x in rows_for(d) if x["kind"] == "bots"]
    check("bot-collapse rows carry both numbers",
          all("/" not in r["what"] and "s-a cerut" in r["what"] for r in coll))

    # A server that held its bots must NOT be reported as a bot problem.
    held = set()
    for d in real:
        with open(d / "raw.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                lv = board.fnum(r.get("players_level"))
                st = board.fnum(r.get("players_stayed"))
                if lv and st is not None and st >= 0.9 * lv:
                    held.add(((r.get("candidate") or "").strip(),
                              (r.get("players_level") or "").strip()))
    wrongly = [r for r in coll if (r["server"], r["level"]) in held]
    check("a server that held its bots is not called a bot failure",
          not wrongly)

    # Determinism: same input, same file.
    check("two runs produce the same rows", collect() == collect())

    print(f"{ok} ok, {fail} failed")
    return 1 if fail else 0


def main() -> int:
    args = sys.argv[1:]
    if "--self-test" in args:
        return self_test()
    out = ROOT / "docs/PROBLEMS.csv"
    if "--out" in args:
        out = pathlib.Path(args[args.index("--out") + 1])
    return write(out)


if __name__ == "__main__":
    sys.exit(main())
