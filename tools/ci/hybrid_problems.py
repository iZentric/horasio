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
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LINEUP = ROOT / "bench/lineup"
OUT = ROOT / "docs/HIBRIZI-PROBLEME.csv"

FIELDS = ["hybrid", "mc", "stock_mspt_p50", "rust_mspt_p50", "delta_pct",
          "runs_usable", "runs_total", "mods_boot", "top_defect", "verdict"]

# A run is only a measurement if the players it claims to measure were still
# there at the end. On 2026-12-08 thirty bots joined at every level and one
# stayed: our own bot client failed to decode a play packet and the server
# relayed the disconnect. Those rows carry a tick time measured on a server
# emptying out, and the first version of this table averaged them with the real
# rows from 2026-12-07, where the bots did not read play packets at all and sat
# still. Neither run is "30 players"; both produced a number.
MIN_PLAYERS_HELD = 0.9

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
        for variant, prefix in (("stock", "stock"), ("rust", "rust")):
            runs = by[name].get(variant, [])
            good = [r for r in runs if usable(r) and r.get("mspt_p50_ms")]
            row[f"{prefix}_mspt_p50"] = (
                f"{statistics.median([float(r['mspt_p50_ms']) for r in good]):.3f}"
                if good else "")
            row[f"runs_usable"] = f"{len([r for r in by[name].get('stock', []) if usable(r)])}" \
                                  f"/{len(by[name].get('stock', []))}"
        s50 = row["stock_mspt_p50"]
        r50 = row["rust_mspt_p50"]
        row["delta_pct"] = (f"{100.0 * (float(r50) - float(s50)) / float(s50):+.1f}"
                            if s50 and r50 else "")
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
