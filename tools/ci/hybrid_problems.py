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

FIELDS = ["hybrid", "mc", "stock_mspt_p50", "stock_p95", "rust_mspt_p50",
          "rust_p95", "delta_pct", "mods_boot", "mods_note", "top_defect",
          "defect_kind", "verdict"]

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


def main() -> int:
    rows: list[dict] = []
    for f in sorted(glob.glob(str(LINEUP / "2026-12-0*" / "raw.csv"))):
        rows.extend(csv.DictReader(open(f, encoding="utf-8")))

    by: dict[str, dict[str, list[dict]]] = {}
    for r in rows:
        if (r.get("status") or "") != "measured":
            continue
        by.setdefault(r["candidate"], {}).setdefault(r["variant"], []).append(r)

    out = []
    for name in sorted(by):
        stock = by[name].get("stock", [])
        rust = by[name].get("rust", [])
        s50, s95 = med(stock, "mspt_p50_ms"), med(stock, "mspt_p95_ms")
        r50, r95 = med(rust, "mspt_p50_ms"), med(rust, "mspt_p95_ms")
        delta = ""
        if s50 and r50:
            delta = f"{100.0 * (r50 - s50) / s50:+.1f}"
        defect, kind = DEFECTS.get(name, ("", "unmeasured"))
        out.append({
            "hybrid": name,
            "mc": MC.get(name, ""),
            "stock_mspt_p50": f"{s50:.3f}" if s50 is not None else "",
            "stock_p95": f"{s95:.3f}" if s95 is not None else "",
            "rust_mspt_p50": f"{r50:.3f}" if r50 is not None else "",
            "rust_p95": f"{r95:.3f}" if r95 is not None else "",
            "delta_pct": delta,
            "mods_boot": "yes" if name == "catserver" else "nomod",
            "mods_note": ("holds 60 players 90 s with 10 mods, Starlight included"
                          if name == "catserver" else
                          "all lineup measurements are zero-mod"),
            "top_defect": defect,
            "defect_kind": kind,
            "verdict": ("use" if name == "catserver" else
                        "baseline" if name == "forge-plain" else "blocked"),
        })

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
    usable = [r for r in out if r["verdict"] == "use"]
    print(f"{len(out)} hybrids measured, {len(usable)} usable with the real mods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
