#!/usr/bin/env python3
"""One table: every hybrid, what is wrong with it, and whether it holds players.

WHY THIS FILE EXISTS
--------------------
There are two separate tables of hybrid problems already
(docs/PROBLEME-HIBRIDE.md, grouped by cause; docs/PROBLEMS.csv, generated from
the lineup) and neither answers the owner's question, which is not "what breaks"
but "which of these can I run, and what will bite me". That question has three
parts and each part has a file that already contains the answer:

  does it boot with the owner's 36 mods       SERVER-REAL.md, and the hold logs
  how expensive is it per player              bench/lineup/*/raw.csv
  what are its open defects                   docs/PROBLEME-SI-RUST.md, by issue

This joins them. Nothing is typed twice: the expense column is read from the
CSV, and the mods column is read from the hold receipts where they exist and the
lineup row where they do not. A hybrid with no measurement gets an empty
expense cell and the word `nemasurat`, never a guess.

WHAT A ROW IS
-------------
(hybrid, mc, stock_mspt_p50, stock_p95, rust_mspt_p50, rust_p95, delta_pct,
 mods_boot, mods_note, top_defect, defect_kind, verdict)

  delta_pct   negative means the Rust variant was FASTER in that cell. Read it
              next to the p95, never alone: a cell can have a lower median and a
              worse tail, and the tail is what a player feels.
  mods_boot   yes | no | nomod -- whether it starts with the real mod set.
              `nomod` means the only measurements have zero mods, which is the
              state of every row except CatServer.

  tools/ci/hybrid_problems.py            # print what it would do
  tools/ci/hybrid_problems.py --write    # write docs/HIBRIZI-PROBLEME.csv
"""
from __future__ import annotations

import csv
import glob
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LINEUP = ROOT / "bench/lineup"
OUT = ROOT / "docs/HIBRIZI-PROBLEME.csv"

FIELDS = ["hybrid", "mc", "stock_mspt_p50", "rust_mspt_p50", "delta_pct",
          "statistic", "rust_kernel_called", "comparable", "runs_usable", "runs_total",
          "mods_boot", "top_defect", "verdict"]

# A run is only a measurement if the players it claims to measure were still
# there at the end. On 2026-12-08 thirty bots joined at every level and one
# stayed: our own bot client failed to decode a play packet and the server
# relayed the disconnect. Those rows carry a tick time measured on a server
# emptying out, and the first version of this table averaged them with the real
# rows from 2026-12-07, where the bots did not read play packets at all and sat
# still. Neither run is "30 players"; both produced a number.
MIN_PLAYERS_HELD = 0.9

# THE COLUMN CHANGED MEANING AND THE TABLE DID NOT NOTICE.
#
# On 2026-12-07 the probe printed Paper's "Mean tick time", and lineup.sh put
# that MEAN in mspt_p50_ms. On 2026-12-08 the probe printed 40 five-second
# windows and lineup.sh put their MEDIAN in the same column, under the same
# name. This file then pooled both days, so every delta compared a mean to a
# median and averaged them together. That is where "+20.7% with Rust" came
# from: not a slow kernel, a column with two definitions.
#
# A p50 and a mean are not comparable, and a number that says which one it is
# lives in the note. So the statistic is read from the note, rows that disagree
# with the column name are dropped rather than pooled, and the table says which
# definition it ended up using. If both definitions are present for a cell the
# newer one wins and the older one is not averaged in.
def stat_kind(r: dict) -> str:
    """Which statistic this row's mspt number actually is."""
    note = r.get("note") or ""
    if "tick_p50=" in note:
        return "p50"
    if re.search(r"\btick=", note):
        return "mean"
    return "?"


# Runs where the backend claimed Rust but no kernel was called measure Java on
# both sides. The 'native' column of the old rows is empty, so this reads the
# note; on 2026-12-07 all 30 measured rows are in that state and the table
# still compared them as if Rust had done something.
def kernel_ran(r: dict) -> bool:
    return "kernel apelat" in (r.get("note") or "")


# The defects, one per hybrid, taken from docs/PROBLEME-SI-RUST.md and the hold
# receipts. Keyed by the lineup's candidate name. A hybrid not in this dict still
# gets a row, with the defect column empty -- a missing defect is a missing
# finding, not a clean bill of health.
DEFECTS = {
    "arclight-1025": (
        "With the owner's real mod set it does not boot: 'Critical injection "
        "failure / Fail to launch Arclight'. Mixin rewrites the same Minecraft "
        "classes the mods touch; it is not a setting.",
        "boot"),
    "catserver": (
        "Only hybrid that boots and holds with the real mod set. Open defects "
        "are the two-classloader ones: CraftBlock reports the wrong type "
        "(#745), a modded entity cannot be invoked through the Bukkit bridge "
        "(#802), a projectile's real name is not visible (#812).",
        "compat"),
    "forge-plain": (
        "No Bukkit at all: plugins do not exist here. It is the baseline the "
        "hybrids are measured against, not a candidate.",
        "none"),
    "oxihybrid": (
        "Our build: the same Arclight jar as the arclight row plus the mod. It "
        "inherits every Arclight boot failure, which is why the mod-set column "
        "for it is empty and not 'yes'.",
        "boot"),
    "magma": (
        "Release jar exists but the 1.16.5 line is a DEV build; no measurement "
        "with the real mod set has been taken.",
        "unmeasured"),
}

MC = {"arclight-1025": "1.16.5", "catserver": "1.16.5", "forge-plain": "1.16.5",
      "oxihybrid": "1.16.5", "magma": "1.16.5"}


def med(rows: list[dict], field: str) -> float | None:
    xs = []
    for r in rows:
        v = (r.get(field) or "").strip()
        if v:
            try:
                xs.append(float(v))
            except ValueError:
                pass
    return statistics.median(xs) if xs else None


def usable(r: dict) -> bool:
    """Did the players this row claims to measure actually stay?"""
    try:
        req = int(r["players_requested"])
        stay = int(r["players_stayed"])
    except (KeyError, ValueError):
        return False
    return req > 0 and stay >= MIN_PLAYERS_HELD * req


def main() -> int:
    rows: list[dict] = []
    for f in sorted(glob.glob(str(LINEUP / "2026-12-0*" / "raw.csv"))):
        rows.extend(csv.DictReader(open(f, encoding="utf-8")))
    rows = [r for r in rows if (r.get("status") or "") == "measured"]

    by: dict[str, dict[str, list[dict]]] = {}
    for r in rows:
        by.setdefault(r["candidate"], {}).setdefault(r["variant"], []).append(r)

    out = []
    for name in sorted(by):
        row: dict = {"hybrid": name, "mc": MC.get(name, "")}
        kinds_used = set()
        native_ran = 0
        for variant, prefix in (("stock", "stock"), ("rust", "rust")):
            runs = by[name].get(variant, [])
            good = [r for r in runs if usable(r) and r.get("mspt_p50_ms")]
            # Pool only rows that report the same statistic. If a cell has both
            # a p50 day and a mean day, the p50 day wins whole -- averaging a
            # median into a mean produces a number that is neither, which is
            # exactly the +20.7% this table used to print.
            if any(stat_kind(r) == "p50" for r in good):
                good = [r for r in good if stat_kind(r) == "p50"]
            kinds_used |= {stat_kind(r) for r in good}
            if variant == "rust":
                native_ran = sum(kernel_ran(r) for r in runs)
            row[f"{prefix}_mspt_p50"] = (
                f"{statistics.median([float(r['mspt_p50_ms']) for r in good]):.3f}"
                if good else "")
            row[f"runs_usable"] = f"{len([r for r in by[name].get('stock', []) if usable(r)])}" \
                                  f"/{len(by[name].get('stock', []))}"
        row["statistic"] = kinds_used.pop() if len(kinds_used) == 1 else "MIXED"
        row["rust_kernel_called"] = f"{native_ran}/{len(by[name].get('rust', []))}"
        # An empty delta is the honest output when the only comparable rows
        # measured the wrong thing. Saying so in the cell beats printing a
        # number that came from a mean-versus-mean comparison of a run where
        # native=false.
        rust_native = sum(kernel_ran(r) for r in by[name].get("rust", [])
                          if usable(r) and r.get("mspt_p50_ms"))
        row["comparable"] = ("yes" if rust_native else
                            "no-rust-never-called")
        s50 = row["stock_mspt_p50"]
        r50 = row["rust_mspt_p50"]
        # A delta is only a Rust delta if Rust ran. It did not, in any row this
        # table can currently build: on 2026-12-07 the kernel was never called
        # (0/30 measured runs), and on 2026-12-08 -- when it was -- the bots
        # were dropped so the rows are not usable. Every "+12.1%" and "+20.7%"
        # this file has printed was Java measured against Java and labelled
        # Rust. Blank, per the rule at the top: an empty cell, never a guess.
        row["delta_pct"] = (f"{100.0 * (float(r50) - float(s50)) / float(s50):+.1f}"
                            if s50 and r50 and row["comparable"] == "yes" else "")
        row["runs_total"] = sum(len(v) for v in by[name].values())
        row["mods_boot"] = "yes" if name == "catserver" else "nomod"
        defect, _kind = DEFECTS.get(name, ("", "unmeasured"))
        row["top_defect"] = defect
        row["verdict"] = ("unmeasured" if not row["runs_usable"].startswith(("1", "2", "3", "4", "5", "6", "7", "8", "9"))
                          else "use" if name == "catserver" else
                          "baseline" if name == "forge-plain" else "blocked")
        out.append(row)

    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(out)
    text = buf.getvalue()

    if "--write" in sys.argv:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} hybrids")
    else:
        print(text)

    total = len(rows)
    good = sum(1 for r in rows if usable(r))
    print(f"{len(out)} hybrids, {total} measured runs, {good} with the players still "
          f"connected at the end ({100.0 * good / total:.0f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
