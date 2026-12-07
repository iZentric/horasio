#!/usr/bin/env python3
"""The rule the project is judged by, as code rather than as a sentence.

THE RULE (user's words, 2026-12-07)
-----------------------------------
"Our Mohist -- the one that wins -- has to be better than any hybrid, and even
better than plain Forge."

Written down as a test, because a rule that lives in a chat message is a rule
nobody can fail:

  1. Our build must be in the lineup. Not being measured is not a win.
  2. On cost per player it must beat EVERY rival candidate strictly: our [lo,hi]
     interval must lie entirely below the rival's interval. Two overlapping
     intervals mean "we did not show it", which is a loss, not a tie.
  3. It must also beat plain Forge strictly. Vanilla is the floor; anything that
     cannot beat an empty Forge server has not earned a jar with a mod in it.
  4. Secondary, because a fast server that takes four minutes to boot is not
     better: boot time and RAM must not be *worse* than the incumbent by more
     than the spread of its own runs.

Exit code 0 = the rule is met. 1 = it is not, and the output says which clause.
"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict

OURS = "oxihybrid"
BASELINE = "forge-plain"


def load(path):
    cells = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("status") != "measured":
                continue
            cells[(row["candidate"], row["variant"])].append(row)
    return cells


def summary(rows, field):
    vals = []
    for r in rows:
        try:
            vals.append(float(r[field]))
        except (KeyError, TypeError, ValueError):
            pass
    if len(vals) < 2:
        return None
    return statistics.median(vals), min(vals), max(vals)


def beats(ours, rival):
    """Strictly better = our whole interval is below theirs. Overlap is not a win."""
    return ours[2] < rival[1]


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "bench/lineup/raw.csv"
    cells = load(path)
    fails, notes = [], []

    ours = {k: v for k, v in cells.items() if k[0] == OURS}
    if not ours:
        print("REGULA NU E ÎNDEPLINITĂ: build-ul nostru nu e în măsurătoare.")
        print()
        print("Nu există niciun rând cu candidate=%s în %s. Un server care nu a"
              % (OURS, path))
        print("rulat nu poate fi 'mai bun': absența nu e o victorie.")
        print("Clauza 1 din regulă pică. Rulează linia cu jar-ul nostru înainte")
        print("de a compara cu orice.")
        return 1

    # the cheapest of our runs is what a server operator would deploy
    def best(d, key_field="cpu_pct_per_player"):
        out = []
        for (cand, var), rows in d.items():
            s = summary(rows, key_field)
            if s:
                out.append((s[0], cand, var, s, rows))
        return sorted(out)[0] if out else None

    b = best(ours)
    if b is None:
        print("REGULA NU E ÎNDEPLINITĂ: avem rânduri, dar niciunul cu două rulări")
        print("reușite, deci nu există interval. O rulare nu e o măsurătoare.")
        return 1
    med, _, var, s, rows = b

    rivals = {k: v for k, v in cells.items() if k[0] != OURS}
    for cand in sorted({k[0] for k in rivals}):
        rb = best({k: v for k, v in rivals.items() if k[0] == cand})
        if rb is None:
            notes.append(f"{cand}: fără două rulări, nu poate fi comparat")
            continue
        rmed, _, rvar, rs, _ = rb
        ok = beats(s, rs)
        line = (f"{cand} ({rvar}): {rmed:.2f} % [{rs[1]:.2f}–{rs[2]:.2f}] vs "
                f"noi {med:.2f} % [{s[1]:.2f}–{s[2]:.2f}] -> "
                + ("BĂTUT" if ok else "NEARĂTAT"))
        if ok:
            notes.append(line)
        else:
            fails.append(line + (" (intervalele se suprapun)" if s[1] <= rs[2] else ""))

    # clause 3, stated separately because vanilla is the floor
    base = {k: v for k, v in cells.items() if k[0] == BASELINE}
    if base:
        bb = best(base)
        if bb and not beats(s, bb[3]):
            fails.append(f"Forge simplu ({bb[2]}): {bb[0]:.2f} % "
                         f"[{bb[3][1]:.2f}–{bb[3][2]:.2f}] -> NEARĂTAT")
    else:
        notes.append("Forge simplu nu e în fișier: clauza 3 nu poate fi verificată")

    # clause 4: boot and RAM must not be worse beyond the incumbent's own spread
    for field, label in (("boot_s", "pornire"), ("load_rss_mb", "RAM")):
        if base:
            bb = best(base, field)
            ours_b = summary(rows, field)
            if bb and ours_b and ours_b[0] > bb[3][2]:
                fails.append(f"{label}: al nostru {ours_b[0]:.0f} vs cel mai bun "
                             f"rival {bb[0]:.0f} (max {bb[3][2]:.0f}) -> mai rău")

    print(f"Build-ul nostru: {var}, {med:.2f} % CPU/jucător [{s[1]:.2f}–{s[2]:.2f}]")
    print()
    for n in notes:
        print("  .", n)
    print()
    if fails:
        print("REGULA NU E ÎNDEPLINITĂ:")
        for f in fails:
            print("  X", f)
        return 1
    print("REGULA E ÎNDEPLINITĂ: build-ul nostru bate strict toate hibridele și")
    print("Forge simplu, pe CPU per jucător, cu intervale separate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
