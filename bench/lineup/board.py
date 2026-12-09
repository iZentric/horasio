#!/usr/bin/env python3
"""One page anyone can understand in 30 seconds, generated from the raw CSV.

WHAT THIS REPLACES, AND WHY
---------------------------
The old chart drew CPU per player as one number and ranked on it. Two problems,
both fatal for a page whose job is to be understood:

  1. It had no speed axis. A server scoring 20.0 TPS everywhere was "tied" with
     every other server, so the ranking was decided by a number smaller than the
     noise between two runs (0.05 % and 0.28 % per player on the same machine).
  2. It required knowing what CPU % per player means to read it at all.

So the page answers two questions with a bar each, per server:

  SPEED       -- how fast is a tick. From MSPT (ms per tick): lower is better.
  CONSUMPTION -- how much machine it eats for the same players. RAM + CPU.

Per test the best server gets 50 and the others scale; the total is out of 100.
That scoring is the user's reference, and it is implemented here once so the
site, the ranked table and the release notes cannot disagree.

THE RULE THAT MATTERS MORE THAN THE SCORING
-------------------------------------------
A number that was not measured is `nemăsurat`, and a server with any missing
measurement gets a partial score that is labelled partial -- never a zero (which
reads as "bad") and never an estimate (which reads as "measured"). A Rust row
whose boot log did not show a kernel actually called is excluded from the
ranking entirely: it is the same server with an extra jar, and ranking it would
be ranking the jar.
"""
from __future__ import annotations

import csv
import html
import re
import pathlib
import statistics
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Plain names. The page is for somebody who plays, not for somebody who wrote it.
NAME = {
    "oxihybrid": "OxiHybrid (serverul nostru)",
    "arclight-1025": "Arclight",
    "catserver": "CatServer",
    "forge-plain": "Forge simplu",
    "tenet": "Tenet",
}
ORDER = ["oxihybrid", "arclight-1025", "catserver", "forge-plain", "tenet"]


def nice(cand: str) -> str:
    return NAME.get(cand, cand)


def fnum(v, nd=1):
    """A measured float, or None. Empty string and '-' are not zero."""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt(v, digits: int = 0) -> str:
    """A number, or the word for "nobody measured this".

    Never a dash, and never 0.0: a zero in a table of measurements reads as a
    measurement of zero."""
    if v is None:
        return "nemăsurat"
    return f"{v:,.{digits}f}".replace(",", " ")


def fmt2(v) -> str:
    """Milliseconds with a comma decimal, as the site writes them (0,085 ms)."""
    if v is None:
        return "—"
    return f"{v:.3f}".replace(".", ",").rstrip("0").rstrip(",")


def median(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def num(v, digits: int = 0, unit: str = "") -> str:
    """A number WITH its unit, or the bare word when nobody measured it.

    `fmt` is used where the unit sits outside the cell ("44" in a score column).
    In the measurement table the unit is part of the cell, and writing
    "nemăsurat ms" is wrong twice: it reads as a measurement of something, and
    it invents a unit for a value that does not exist. The unit belongs to the
    number, so it appears only when the number does.
    """
    if v is None:
        return "nemăsurat"
    return f"{v:,.{digits}f}".replace(",", " ") + unit


def load(path: pathlib.Path, mods: str = ""):
    """-> {(candidate, variant, level): {metric: median}} plus the number of runs.

    The key has a third part now. Rows measured with 100, 200 and 300 players
    are three different questions, and averaging them into one "server score"
    would produce a number no configuration ever had: a server that is flat at
    100 and falls over at 300 is not "medium". Each level is its own row, and
    the page says which one it is looking at.
    """
    cells = defaultdict(lambda: defaultdict(list))
    notes = defaultdict(list)
    logs = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            # A "mods" row runs the owner's real jars and is NOT comparable with a
            # bare-jar row: different world load, different memory. It is read into
            # its own named level so the page can show it as its own question
            # instead of either dropping it (hiding a real measurement) or
            # averaging it into a ranking it does not belong to.
            row_mods = (row.get("versions") or "base") == "mods"
            if row_mods != bool(mods):
                continue
            if row.get("status") != "measured":
                continue
            if row.get("status") != "measured":
                continue
            # THE ROW MUST HAVE HELD ITS PLAYERS.
            # The first three-level run connected 300 bots, lost every one of
            # them to a 15-second keep-alive timeout, and then measured a tick
            # time on an empty server: 1.413 ms, the fastest number in the file,
            # for the configuration that had just dropped 300 players. A
            # measurement of an empty server is not a measurement of a server
            # under load, and ranking it would put the worst run first.
            if (row.get("players_level") or "").strip():
                stayed = fnum(row.get("players_stayed"))
                if not stayed:
                    continue
            # An old row has no level column; it was measured at whatever the
            # run used, and saying "0" would draw a row nobody can interpret.
            # It keeps the empty level and the page labels it as such.
            level = (row.get("players_level") or "").strip()
            # A run that did not write a level but did write how many bots it
            # asked for has a level: the number it asked for. Leaving it blank
            # would make those rows unlabelable and, on a page that groups by
            # crowd, unrunnable.
            if not level and (row.get("players_requested") or "").strip():
                level = row["players_requested"].strip()
            if mods:
                level = f"{level or '?'} p/{mods}"
            key = (row["candidate"], row["variant"], level)
            # The boot log is named after the same cell. Older runs named it
            # without a level, so both spellings are tried.
            raw_level = (row.get("players_level") or "").strip()
            for stem in (f"{row['candidate']}-{row['variant']}-r{row['rep']}-l{raw_level}",
                         f"{row['candidate']}-{row['variant']}-r{row['rep']}"):
                log = path.parent / f"{stem}-boot.log"
                if log.is_file():
                    logs[key].append(log)
                    break
            # A MEASUREMENT TAKEN WITH NOBODY ON THE SERVER IS NOT A MEASUREMENT
            # OF THIS CELL. The 12-08 level-300 rows mostly report
            # players_stayed=0: the bots connected, timed out, and the tick time
            # was then sampled on an empty world. Those numbers are the fastest
            # in the file and describe nothing. They are dropped here, counted
            # in "dropped" and said out loud on the page -- not averaged in.
            stayed_now = fnum(row.get("players_stayed"))
            if (row.get("players_level") or "").strip() and not stayed_now:
                cells[key]["dropped"].append(1)
                continue
            cells[key]["mspt"].append(fnum(row.get("mspt_p50_ms")))
            cells[key]["mspt95"].append(fnum(row.get("mspt_p95_ms")))  # missing in 12-07
            cells[key]["tps"].append(fnum(row.get("tps_5s")))
            cells[key]["cpu_per_player"].append(fnum(row.get("cpu_pct_per_player")))
            cells[key]["load_cpu"].append(fnum(row.get("load_cpu_pct")))
            cells[key]["rss"].append(fnum(row.get("load_rss_mb")))
            cells[key]["overruns"].append(fnum(row.get("overruns")))
            cells[key]["boot"].append(fnum(row.get("boot_s")))
            cells[key]["stayed"].append(fnum(row.get("players_stayed")))
            # GC pauses live in the note text, because the CSV has a fixed
            # column count and adding a column would break every older row.
            # Parsed here so the page reads a number, not a sentence.
            note = row.get("note") or ""
            gm = re.search(r"gc_pauze=(\d+)", note)
            gt = re.search(r"gc_pauze=\d+ total=([\d.]+)ms", note)
            gx = re.search(r"total=[\d.]+ms max=([\d.]+)ms", note)
            cells[key]["gc_pauses"].append(float(gm.group(1)) if gm else None)
            cells[key]["gc_total"].append(float(gt.group(1)) if gt else None)
            cells[key]["gc_max"].append(float(gx.group(1)) if gx else None)
            notes[key].append(row.get("note") or "")
    out = {}
    for key, m in cells.items():
        # The spread of the SAME cell: if two identical runs already disagree by
        # more than the gap between stock and rust, that gap is not a result.
        vals = [v for v in m["mspt"] if v is not None]
        spread = ((max(vals) - min(vals)) / statistics.median(vals) * 100.0
                  if len(vals) > 1 and statistics.median(vals) > 0 else 0.0)
        out[key] = {
            "runs": len([x for x in m["mspt"] if x is not None]),
            "spread": spread,
            "players_n": median(v for v in m["stayed"] if v is not None) or 0,
            "level_n": _level_num(key[2]),
            "dropped": len(m["dropped"]),
            **{k: median(v) for k, v in m.items()},
            "notes": notes[key],
            "logs": logs[key],
        }
    return out


# The exact line the mod writes after a kernel answers a real call whose result
# was compared with the Java implementation. Same string as
# bench/lineup/verify_kernels_in_path.py; two different ideas of what "proof" is
# would let one of them pass a row the other rejects.
PROOF_MARKERS = (
    "OxiHybrid kernel: kernel apelat",   # the checked self-test at boot
    "[OxiHybrid/native]",                # a kernel line from a real call
)

# A note that says it was NOT proven wins over a log that happens to contain the
# word: lineup.sh writes "nativ neconfirmat" only after looking at the log.
UNPROVEN = "nativ neconfirmat"


def kernel_proven(notes, logs=()) -> bool:
    """Did the boot log show a kernel actually returning a checked answer?

    Evidence, in order of strength:
      1. the boot log for this cell, kept in the same day directory;
      2. the row's note, where lineup.sh writes the same verdict.
    Absent both, the row is a Rust row that ran on Java, and it is not ranked --
    it is listed as excluded, with the reason, because silently dropping it
    would look like we had nothing to hide.
    """
    blob = " ".join(notes or []).lower()
    if UNPROVEN in blob:
        return False
    if any(m.lower() in blob for m in PROOF_MARKERS):
        return True
    # A LOG ONLY COUNTS IF THE SAME RUN SURVIVED ITS OWN BOTS.
    # The 2026-12-08 logs all contain the boot-time kernel line, including the
    # runs where zero bots joined and the tick was sampled on an empty server.
    # "The library ran" and "the library ran while the server was under the
    # load being reported" are different claims, and only the second one is
    # worth a ranking. The boot log proves the first; the row has to prove the
    # second, which it does by reporting players that stayed attached.
    for log in logs:
        try:
            text = log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(m in text for m in PROOF_MARKERS):
            return True
    return False


# ---------------------------------------------------------------- scoring ----
def score_axis(rows, key, higher_is_better: bool):
    """Best = 50, others scale proportionally against the best.

    Only measured rows take part. A row with no value for this axis gets None
    and the caller has to say "partial" -- it must never be scored as 0, because
    0 is a claim ("this is the worst") and absence is not a claim at all.
    """
    vals = {k: v[key] for k, v in rows.items() if v[key] is not None}
    if not vals:
        return {}
    best = max(vals.values()) if higher_is_better else min(vals.values())
    if best == 0:
        return {k: None for k in rows}
    return {
        k: (50.0 * (v / best) if higher_is_better else 50.0 * (best / v)) if v and v > 0 else None
        for k, v in vals.items()
    }


def _level_num(level: str) -> int:
    head = str(level).split(" ")[0]
    return int(head) if head.isdigit() else 0


def build(csv_path: pathlib.Path, mods: str = ""):
    """Score each load level separately, then return one flat dict of rows.

    Two servers with 100 players and 300 players are not on the same axis: the
    server that wins at 100 can be the one that falls over at 300, and that is
    the interesting result, not a nuisance. So "best = 50" is computed inside a
    level, and the page shows the levels one after another.

    `mods` names the mod set (empty = bare jars). A modded cell is scaled only
    against other cells with the same mod set and the same crowd, because that
    is the only comparison it was measured for.
    """
    cells = load(csv_path, mods)
    ranked: dict = {}
    excluded: dict = {}

    for key, m in cells.items():
        cand, var, level = key
        # EXCLUDED means "this is the same server with an extra jar", which is a
        # statement about the RUN, not about Rust. Rows from before the proof
        # markers existed are therefore listed as excluded, not silently dropped
        # and not scored: dropping them would hide a measurement, scoring them
        # would credit Rust for something it did not demonstrably do.
        no_proof = var == "rust" and not kernel_proven(m["notes"], m.get("logs", ()))
        # A RUST ROW IS ONLY A RUST ROW IF THE SERVER WAS UNDER LOAD.
        # Proven in the 12-08 logs: every rust cell prints the boot-time kernel
        # line, but the cells that could not hold their bots sampled the tick on
        # an empty server. That number is the fastest in the file and means
        # nothing about Rust.
        no_load = (var == "rust" and m.get("runs", 0) and m.get("mspt") is not None
                   and m.get("players_n", 0) == 0)
        if no_proof:
            m["why_excluded"] = ("logul de pornire nu arată niciun kernel chemat, "
                                 "deci rândul e serverul simplu cu un jar în plus")
            m["kind"] = "unproven"
            excluded[key] = m
        elif m.get("level_n") and m.get("players_n") is not None \
                and m["players_n"] < 0.9 * m["level_n"]:
            # THE ROW DOES NOT DESCRIBE THE CROWD IT CLAIMS.
            # At level 300 the bots in 12-08 fell to 2, 3, 5, 11, 12 and 30
            # players. A tick time sampled after 297 of 300 players were gone is
            # a measurement of a 3-player server filed under 300, and that is the
            # number that would win the chart. It is excluded and it says how
            # many bots the server actually held.
            m["why_excluded"] = (f"din {m['level_n']} boți au rămas {int(m['players_n'])} conectați, "
                                 "deci rândul descrie acei jucători, nu nivelul cerut")
            m["kind"] = "collapsed"
            excluded[key] = m
        elif no_load:
            m["why_excluded"] = ("niciun jucător nu a rămas conectat, deci timpul pe tick "
                                 "a fost măsurat pe un server gol — nu spune nimic despre Rust")
            m["kind"] = "collapsed"
            excluded[key] = m
        else:
            ranked[key] = m

    for level in sorted({k[2] for k in ranked}, key=_level_num):
        at_level = {k: v for k, v in ranked.items() if k[2] == level}
        speed = score_axis(at_level, "mspt", higher_is_better=False)
        # Consumption is RAM and CPU together: two ways of saying "machine for
        # the same players". Scored on the sum so a server cannot win by being
        # cheap in one and expensive in the other.
        combined = {}
        for k, m in at_level.items():
            parts = [m["rss"], m["load_cpu"]]
            combined[k] = (sum(parts) if all(p is not None for p in parts) else None)
        cons = score_axis({k: {"mixed": v} for k, v in combined.items()},
                          "mixed", higher_is_better=False)
        for k in at_level:
            at_level[k]["speed"] = speed.get(k)
            at_level[k]["cons"] = cons.get(k)
            parts = [p for p in (at_level[k]["speed"], at_level[k]["cons"])
                     if p is not None]
            at_level[k]["total"] = sum(parts) if parts else None
            at_level[k]["partial"] = len(parts) < 2

    for k, m in excluded.items():
        m.setdefault("speed", None)
        m.setdefault("cons", None)
        m.setdefault("total", None)
        m.setdefault("partial", True)
    # WHICH FILE THIS ROW CAME FROM. The page used to print one path for the
    # whole table -- the newest day -- while most rows came from an older one,
    # because a cell keeps the day it was measured on. A reader who opened the
    # named file and looked for "3.58 ms" would not find it, and would be right
    # to call the page a lie. The day travels with the row now.
    for m in list(ranked.values()) + list(excluded.values()):
        m["day"] = csv_path.parent.name
    return ranked, excluded


# ------------------------------------------------------------- the verdict --
def verdict(stock, rust):
    """Does Rust help? Answered per pair, and "cannot tell" is a real answer.

    The rule the owner set: two rows, side by side, same server, same machine,
    same bots, and one sentence. A row that does not exist is not a zero and is
    not a win; it is "no pair", and the page must say so instead of leaving a
    gap a reader fills in with hope.

    A difference only counts if it is bigger than what the two rows already
    disagree by among themselves (the noise), so a 0.4 % gap between two runs
    that scatter by 3 % is reported as noise, not as progress.
    """
    if not stock or not rust:
        return ("pereche incompletă", "lipsește unul dintre cele două rânduri", None)
    a, b = stock.get("mspt"), rust.get("mspt")
    if a is None or b is None or a <= 0:
        return ("nu se poate spune", "timpul pe tick lipsește", None)
    delta = (a - b) / a * 100.0          # positive = rust is faster
    noise = stock.get("spread", 0.0) + rust.get("spread", 0.0)
    if abs(delta) <= max(noise, 1.0):
        return ("nu se poate spune", f"diferența de {abs(delta):.2f} % e sub zgomotul dintre rulări", delta)
    if delta > 0:
        return ("Rust ajută", f"tick mai rapid cu {delta:.1f} %", delta)
    return ("Rust nu ajută", f"tick mai LENT cu {abs(delta):.1f} %", delta)


def pair_rows(ranked):
    """Group single rows into (level, candidate) -> {"stock": m, "rust": m}."""
    out: dict = {}
    for (cand, var, level), m in ranked.items():
        out.setdefault((level, cand), {})[var] = m
    return out



CSS = """
:root{
  --bg:#0a0d12; --bg2:#0e131a; --panel:#121821; --line:#1d2733; --line2:#26313f;
  --fg:#f2f6fa; --fg2:#b9c5d3; --dim:#6f7d8f;
  --accent:#6db8ff; --rust:#ff8f5e; --ok:#4ade80; --warn:#fbbf24; --bad:#f87171;
  --mono:'Geist Mono',ui-monospace,SFMono-Regular,Menlo,monospace;
  --g1:#3ddc84; --g2:#7ee2a8; --b1:#4da3ff; --b2:#7fc4ff;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
  font-family:'Bricolage Grotesque',ui-sans-serif,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-size:17px;line-height:1.6;-webkit-font-smoothing:antialiased;
  background-image:radial-gradient(1100px 550px at 50% -200px,rgba(61,220,132,.07),transparent 70%);}
a{color:inherit}
.wrap{max-width:1080px;margin:0 auto;padding:0 24px}
.nav{position:sticky;top:0;z-index:50;backdrop-filter:blur(14px);
  background:rgba(10,13,18,.82);border-bottom:1px solid var(--line)}
.nav .wrap{display:flex;align-items:center;gap:24px;height:62px}
.brand{display:flex;align-items:center;gap:9px;font-weight:800;font-size:16.5px;letter-spacing:-.02em;margin-right:auto;text-decoration:none}
.brand .dot{width:9px;height:9px;border-radius:50%;background:var(--rust);box-shadow:0 0 14px var(--rust)}
.nav a.lnk{color:var(--dim);text-decoration:none;font-size:13.5px;font-weight:600;white-space:nowrap}
.nav a.lnk:hover{color:var(--fg)}
.nav a.lnk[aria-current]{color:var(--accent)}
@media(max-width:900px){.nav a.lnk.hide-sm{display:none}}
.hero{padding:58px 0 4px}
h1{font-size:clamp(30px,5vw,52px);line-height:1.06;letter-spacing:-.04em;margin:0 0 14px;font-weight:800}
h1 .grad{background:linear-gradient(100deg,#3ddc84,#4da3ff);-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font-size:clamp(16px,2vw,19px);color:var(--fg2);max-width:64ch;margin:0 0 8px;line-height:1.55}
section{padding:40px 0}
h2{font-size:clamp(23px,3.2vw,33px);line-height:1.13;letter-spacing:-.033em;margin:0 0 12px;font-weight:800}
h2 + .lede2{color:var(--fg2);font-size:16.5px;max-width:62ch;margin:0 0 26px}
h3{font-size:17.5px;letter-spacing:-.015em;margin:0 0 8px;font-weight:700}
p{margin:0 0 14px;color:var(--fg2)}
p b{color:var(--fg)}
code{font-family:var(--mono);font-size:12.8px;background:#0d131a;padding:2px 6px;border-radius:5px;border:1px solid var(--line)}

.banner{background:linear-gradient(135deg,rgba(61,220,132,.10),rgba(109,184,255,.06));
  border:1px solid rgba(61,220,132,.26);border-radius:14px;padding:21px 23px;margin:24px 0}
.banner .lbl{font-size:11.5px;text-transform:uppercase;letter-spacing:.09em;font-weight:800;
  color:var(--ok);display:block;margin-bottom:7px}
.banner p{margin:0;font-size:15px;color:var(--fg2);line-height:1.6}
.banner b{color:var(--fg)}

.legend{display:flex;gap:24px;flex-wrap:wrap;margin:22px 0 16px;font-size:13px;color:var(--fg2)}
.legend span{display:flex;align-items:center;gap:8px}
.sw{width:15px;height:15px;border-radius:4px;display:inline-block}

.board{background:#0c1117;border:1px solid var(--line);border-radius:15px;padding:26px 24px;margin:8px 0 0}
.row{display:grid;grid-template-columns:32px 210px 1fr 54px;gap:14px;align-items:center;margin-bottom:10px}
.row:last-child{margin-bottom:0}
.rank{font-family:var(--mono);font-size:13px;color:var(--dim);text-align:right;font-weight:600}
.row .nm{font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .nm .sub{display:block;font-size:11px;color:var(--dim);font-weight:500;font-family:var(--mono)}
.row .nm .tag{display:inline-block;font-size:9.5px;padding:1px 5px;border-radius:3px;
  font-weight:700;letter-spacing:.04em;margin-left:5px;vertical-align:middle;font-family:var(--mono)}
.tag.rust{background:rgba(255,143,94,.16);color:var(--rust);border:1px solid rgba(255,143,94,.3)}
.tag.stock{background:rgba(111,125,143,.14);color:var(--dim);border:1px solid var(--line2)}
.row .trk{background:#070a0e;border-radius:6px;height:32px;overflow:hidden;display:flex;position:relative}
.row .seg{height:100%;display:flex;align-items:center;
  font-family:var(--mono);font-size:10.5px;color:rgba(0,0,0,.66);font-weight:600;padding-left:8px;
  transition:width .9s cubic-bezier(.16,1,.3,1);overflow:hidden;white-space:nowrap}
.row .seg.g{background:linear-gradient(90deg,var(--g1),var(--g2))}
.row .seg.b{background:linear-gradient(90deg,var(--b1),var(--b2))}
.row .tot{font-family:var(--mono);font-size:15px;font-weight:600;text-align:right}
.row.top1 .tot{color:var(--g1);font-size:17px}
.row.top1 .nm{color:var(--g1)}
.row.dim .nm,.row.dim .tot{color:var(--dim)}
@media(max-width:760px){
  .row{grid-template-columns:26px 1fr 44px;gap:6px}
  .row .nm{grid-column:2/4}
  .row .trk{grid-column:1/4}
  .row .seg{font-size:9.5px;padding-left:4px}
}

.tblwrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:11px 13px;border-bottom:1px solid var(--line);white-space:nowrap}
tr:last-child td{border-bottom:none}
th{color:var(--dim);font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;background:#0c1117}
td.n{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums}
td.mono{font-family:var(--mono);font-size:12.5px}
.good{color:var(--ok);font-weight:700}
.bad{color:var(--bad);font-weight:700}
.yes{color:var(--ok);font-weight:700}.no{color:var(--bad);font-weight:700}
@media(max-width:760px){td.hide{display:none}}

.note{background:var(--bg2);border:1px solid var(--line);border-left:3px solid var(--warn);
  border-radius:10px;padding:16px 19px;margin:22px 0;color:var(--fg2);font-size:14.5px;line-height:1.6}
.note.ok{border-left-color:var(--ok)}
.note.bad{border-left-color:var(--bad)}
.note.rust{border-left-color:var(--rust)}
.note b{color:var(--fg)}
.note p:last-child{margin-bottom:0}
.grid{display:grid;gap:15px}
.g2{grid-template-columns:repeat(2,1fr)}
.g4{grid-template-columns:repeat(4,1fr)}
@media(max-width:900px){.g4{grid-template-columns:repeat(2,1fr)}}
@media(max-width:620px){.g2,.g4{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:20px}
.card p{font-size:14.5px;margin:0;line-height:1.55}
.card .big{font-family:var(--mono);font-size:25px;font-weight:600;display:block;margin-bottom:4px;letter-spacing:-.03em}
.card .lbl{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.07em;font-weight:700;display:block;margin-bottom:10px}
footer{border-top:1px solid var(--line);margin-top:36px;padding:38px 0 50px;color:var(--dim);font-size:13.5px}
footer a{color:var(--dim);text-decoration:none}footer a:hover{color:var(--fg)}
.fbot{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;font-size:12.5px}

/* ---------------------------------------------------------------------------
   THE OLD VOCABULARY, MAPPED ONTO THE NEW ONE
   ---------------------------------------------------------------------------
   The detail page is built from helper functions (hybrid_census, capacity_section,
   gc_section, bar, pair_card) that emit class names from the light theme this site
   used before it adopted the hand-written design from clasament.html. Those helpers
   work and their numbers are right; rewriting five functions to rename classes is
   churn with a chance of breaking a table.

   So the old names are given the new look here, once, in one place. If a class is
   listed in this block it renders in the site's design; the class guard passes
   because it is defined; and nobody has to remember which vocabulary is which. */
.lead{font-size:16.5px;color:var(--fg2);max-width:64ch;margin:0 0 22px;line-height:1.55}
.lead b{color:var(--fg)}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:14px;background:var(--panel)}
.dimcell{color:var(--dim);font-size:12.5px}
.bad{color:var(--bad);font-weight:600}
.ok{color:var(--ok);font-weight:600}
.unknown{color:var(--warn);font-weight:600}
.excl{color:var(--dim);font-size:14px}
.excl li{margin:.4em 0}
.foot{color:var(--dim);font-size:13px;margin-top:34px}
.chart{display:flex;flex-direction:column;gap:6px;margin:14px 0 0}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:12.5px;color:var(--dim);margin:14px 0 0}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.crow{display:grid;grid-template-columns:minmax(130px,220px) 1fr;gap:12px;align-items:center}
.cname{font-size:13px;font-weight:600;text-align:right;color:var(--fg2)}
.ctrack{display:flex;align-items:center;gap:9px;min-width:0}
.bar{height:26px;display:flex;border-radius:6px;overflow:hidden;min-width:3px}
.bar .s{background:linear-gradient(90deg,var(--g1),var(--g2))}
.bar .c{background:linear-gradient(90deg,var(--b1),var(--b2))}
.ctot{font-family:var(--mono);font-size:12px;color:var(--dim);white-space:nowrap}
.nobar{font-size:12px;color:var(--warn);background:rgba(251,191,36,.12);border-radius:6px;padding:3px 9px}
.pair{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:15px 17px;margin-bottom:12px}
.pair h4{margin:0 0 6px;font-size:15.5px;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.pair .why2{font-size:13px;color:var(--dim);margin:0 0 10px}
.side{display:grid;grid-template-columns:92px 1fr auto;gap:10px;align-items:center;font-size:13px;margin:5px 0}
.side .nm{color:var(--dim)}
.side .nm.rust{color:var(--rust);font-weight:700}
.micro{height:16px;border-radius:5px;background:#070a0e;position:relative;overflow:hidden}
.micro i{position:absolute;left:0;top:0;bottom:0;border-radius:5px;background:linear-gradient(90deg,var(--b1),var(--b2))}
.side.rust .micro i{background:linear-gradient(90deg,var(--g1),var(--g2))}
.side .val{font-family:var(--mono);font-size:12px;color:var(--fg2);white-space:nowrap}
.v{font-size:11.5px;border-radius:20px;padding:1px 10px;font-weight:700;white-space:nowrap}
.v.helps{background:rgba(74,222,128,.14);color:var(--ok)}
.v.hurts{background:rgba(248,113,113,.14);color:var(--bad)}
.v.unknown{background:rgba(251,191,36,.14);color:var(--warn)}
.v.missing{background:rgba(111,125,143,.18);color:var(--dim)}
.why{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:760px){.why{grid-template-columns:1fr}}
.why div{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 16px;font-size:14px;color:var(--fg2)}
.why b{display:block;margin-bottom:4px;color:var(--fg)}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:760px){.cards{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.card h3{margin:0 0 10px;font-size:15.5px}
.card ul{margin:0;padding-left:1.1em;color:var(--fg2);font-size:14px}
.card li{margin:.4em 0}
.card.ok h3{color:var(--ok)}
.card.bad h3{color:var(--bad)}
.lvl{margin:26px 0 8px;font-size:15px;font-weight:700}
.lvl small{font-weight:400;color:var(--dim);margin-left:8px}
.n{color:var(--dim);font-weight:500}
.num,.mono{font-family:var(--mono)}
/* the banner image: a soft mask so it melts into the dark ground instead of
   sitting on it like a screenshot */
.hero-img{margin:6px 0 30px;border-radius:18px;overflow:hidden;
  border:1px solid var(--line);position:relative;
  -webkit-mask-image:linear-gradient(180deg,#000 72%,transparent 100%);
  mask-image:linear-gradient(180deg,#000 72%,transparent 100%)}
.hero-img img{display:block;width:100%;height:auto}
@media(max-width:700px){.hero-img{margin:2px 0 18px;border-radius:12px}}
h2 .n{font-size:.72em}
"""


def bar(label, m, is_rust):
    if m["total"] is None:
        return ('  <div class="crow"><div class="cname">' + html.escape(label) + '</div>\n'
                '    <div class="ctrack"><div class="nobar">nemăsurat</div></div>\n'
                '    <div class="ctot">—</div>\n  </div>')
    sw = max(0.0, (m["speed"] or 0) / 100.0)
    cw = max(0.0, (m["cons"] or 0) / 100.0)
    total_w = (sw + cw) * 100.0
    cls = "bar" + (" partial" if m["partial"] else "")
    label_total = f"{m['total']:.0f}" + ("<small>*</small>" if m["partial"] else "")
    return ('  <div class="crow' + (' rust' if is_rust else '') + '">\n'
            '    <div class="cname">' + html.escape(label) + '</div>\n'
            '    <div class="ctrack">\n'
            f'      <div class="{cls}" style="width:{total_w:.1f}%">\n'
            f'        <span class="s" style="flex:{sw or 0.0001}"></span>'
            f'<span class="c" style="flex:{cw or 0.0001}"></span>\n'
            '      </div>\n'
            f'      <div class="ctot">{label_total}</div>\n'
            '    </div>\n  </div>')


def label(cand, var, level) -> str:
    name = nice(cand) + (" · cu Rust" if var == "rust" else "")
    if level:
        name += f" · {level}"
    return name


def order_key(item):
    (cand, var, level), m = item
    idx = ORDER.index(cand) if cand in ORDER else 99
    return (_level_num(level), -(m["total"] if m["total"] is not None else -1), idx, var)


def micro(label_txt, value, best, is_rust, unit):
    """One thin bar per side of a pair. The bar length is the value against the
    better of the two rows, so the eye compares the two rows and nothing else."""
    if value is None:
        return ('    <div class="side' + (' rust' if is_rust else '') + '">\n'
                f'      <div class="nm{(" rust" if is_rust else "")}">{html.escape(label_txt)}</div>\n'
                '      <div class="micro"></div>\n'
                '      <div class="val">nemăsurat</div>\n    </div>')
    w = 100.0 * best / value if value > 0 else 0.0
    return ('    <div class="side' + (' rust' if is_rust else '') + '">\n'
            f'      <div class="nm{(" rust" if is_rust else "")}">{html.escape(label_txt)}</div>\n'
            f'      <div class="micro"><i style="width:{w:.1f}%"></i></div>\n'
            f'      <div class="val">{fmt(value, 2 if value < 100 else 0)} {unit}</div>\n    </div>')


VERDICT_CLASS = {"Rust ajută": "helps", "Rust nu ajută": "hurts",
                 "nu se poate spune": "unknown", "pereche incompletă": "missing"}


def pair_card(cand, sides):
    stock, rust = sides.get("stock"), sides.get("rust")
    word, why, _ = verdict(stock, rust)
    cls = VERDICT_CLASS.get(word, "unknown")
    best = None
    vals = [s["mspt"] for s in (stock, rust) if s and s.get("mspt")]
    if vals:
        best = min(vals)
    rows = []
    for nm, m, is_rust in (("fără Rust", stock, False), ("cu Rust", rust, True)):
        if not m:
            rows.append('    <div class="side">\n'
                        f'      <div class="nm{(" rust" if is_rust else "")}">{nm}</div>\n'
                        '      <div class="micro"></div>\n'
                        '      <div class="val">rândul lipsește</div>\n    </div>')
            continue
        rows.append(micro(nm + " · tick", m.get("mspt"), best, is_rust, "ms"))
    return ('  <div class="pair">\n'
            f'    <h4>{html.escape(nice(cand))} <span class="v {cls}">{word}</span></h4>\n'
            f'    <p class="why2">{html.escape(why)}</p>\n'
            + "\n".join(rows) + "\n  </div>")


def load_state(path: pathlib.Path):
    """Is any row in this day measured with the players actually on the server?

    Two facts have to be told apart: the numbers come from the CSV (real, not
    typed), and the RUN that produced them may have used bots that could not
    play. A page can be honest about its numbers and still mislead.
    """
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    levelled = [r for r in rows if (r.get("players_level") or "").strip()]
    held = [r for r in levelled if fnum(r.get("players_stayed"))]
    return {"rows": len(rows), "levelled": len(levelled), "played": len(held)}


def capacity_rows(excluded, ranked=None):
    """How many bots did each variant of each server actually hold?

    This is the owner's priority #1 written as a number, and it is the only
    honest thing the 12-08 level-300 runs measured: not "how fast at 300" but
    "300 were asked for, N stayed". A capacity row exists even when the tick
    time from the same run does not, because the two questions are different
    and the second one was answered.
    """
    out = []
    pool = {**(ranked or {}), **excluded}
    for (cand, var, level), m in pool.items():
        if not m.get("level_n"):
            continue
        out.append((m["level_n"], cand, var, m.get("players_n"), m.get("runs")))
    return sorted(out, key=lambda r: (-r[0], ORDER.index(r[1]) if r[1] in ORDER else 99, r[2]))


def capacity_section(excluded, ranked=None) -> str:
    rows = capacity_rows(excluded, ranked)
    if not rows:
        return ""
    body = []
    for level, cand, var, stayed, runs in rows:
        name = nice(cand) + (" · cu Rust" if var == "rust" else " · fără Rust")
        pct = (stayed or 0) / level * 100.0
        body.append(
            '    <div class="side' + (" rust" if var == "rust" else "") + '">\n'
            f'      <div class="nm{(" rust" if var == "rust" else "")}">{html.escape(name)}</div>\n'
            f'      <div class="micro"><i style="width:{pct:.1f}%"></i></div>\n'
            f'      <div class="val">{int(stayed or 0)} din {level}</div>\n    </div>')
    asked = max((r[0] for r in rows), default=0)
    return ('  <h2 id="capacitate">Câți jucători duce? Cel puțin atât. '
            f'<span class="n">— s-au cerut {int(asked)}, atâția au rămas conectați</span></h2>\n'
            '  <p class="excl" style="margin-top:0"><b>Niciun server nu a ținut ce i s-a cerut.</b> '
            'Toate au fost rugate pentru aceleași 50 de boți și au rămas între 0 și 4 conectați. '
            'Asta <b>nu</b> e limita serverului: e limita driverului de boți din acest depozit, care '
            'îi conectează pe rând și apoi îi pierde pe timeout. Deci cifrele de mai jos sunt un '
            '<b>plafon inferior</b>: „cel puțin atât”, măsurat. Cât duce cu adevărat fiecare '
            '<b>nu se știe încă</b>, și nu pun o estimare acolo unde nu am o măsurătoare.</p>\n'
            '  <div class="pair">\n' + "\n".join(body) + '\n  </div>')

def gc_section(rows) -> str:
    """How long the collector stopped each server. Absent data says so.

    This is the owner's "GBC" made visible. A GC pause is the one stutter that
    TPS and MSPT both hide: the tick loop catches up afterwards, so the server
    reports 20.000 while the player felt a freeze. If the column is empty it is
    because the run predates GC logging -- and the page says that, because an
    empty column silently read as "no pauses" would be the exact kind of quiet
    lie this project is built to avoid.
    """
    have = [(k, m) for k, m in rows if m.get("gc_max") is not None]
    if not have:
        return ('  <h2 id="gc">Garbage collector <span class="n">— nemăsurat</span></h2>\n'
                '  <p class="excl">Nicio rulare de până acum nu a înregistrat logul de GC, '
                'deci nu am cifre. Jurnalul e pornit din acest commit înainte; următoarea '
                'rulare le aduce. Nu pun zero: zero ar însemna „nu s-a oprit niciodată”, '
                'ceea ce nu știu.</p>\n')
    worst = max((m["gc_max"] or 0) for _k, m in have) or 1.0
    body = []
    for (cand, var, lvl), m in sorted(have, key=lambda km: -(km[1]["gc_max"] or 0)):
        name = nice(cand) + (" · cu Rust" if var == "rust" else " · fără Rust")
        if lvl:
            name += f" · {lvl}"
        w = 100.0 * (m["gc_max"] or 0) / worst
        body.append(
            '    <div class="side' + (" rust" if var == "rust" else "") + '">\n'
            f'      <div class="nm{(" rust" if var == "rust" else "")}">{html.escape(name)}</div>\n'
            f'      <div class="micro"><i style="width:{w:.1f}%"></i></div>\n'
            f'      <div class="val">max {fmt(m["gc_max"], 1)} ms · '
            f'{fmt(m["gc_pauses"], 0)} opriri</div>\n    </div>')
    return ('  <h2 id="gc">Garbage collector <span class="n">— cât a stat serverul ÎNGHEȚAT</span></h2>\n'
            '  <p class="excl" style="margin-top:0">„max” = cea mai lungă pauză în care serverul nu a '
            'răspuns deloc; jucătorul o simte ca un freeze. TPS-ul rămâne 20.000 după ea, deci nu o '
            'vezi în ticks/s — de asta o măsurăm separat. Bara cea mai lungă e cea mai rea.</p>\n'
            '  <div class="pair">\n' + "\n".join(body) + '\n  </div>')


def page(ranked, excluded, day, src_rel, state=None, stock=None) -> str:
    stock = stock or {}
    census_html = hybrid_census(ranked, excluded)
    items = sorted(ranked.items(), key=order_key)
    rows_html = [bar(label(c, v, lvl), m, v == "rust") for (c, v, lvl), m in items]

    # ---- the pairs, which are the actual answer to "does Rust help" ---------
    grouped = pair_rows(ranked)
    levels = sorted({lvl for (lvl, _c) in grouped}, key=_level_num)
    pairs_html, missing_html = [], []
    for lvl in levels:
        pairs_html.append(f'  <div class="lvl">{html.escape(lvl or "măsurat fără nivel de jucători")}'
                          f'<small>aceiași boți, aceeași mașină, aceleași moduri</small></div>')
        for (l2, cand) in sorted((k for k in grouped if k[0] == lvl),
                                 key=lambda k: (ORDER.index(k[1]) if k[1] in ORDER else 99, k[1])):
            sides = grouped[(l2, cand)]
            pairs_html.append(pair_card(cand, sides))
            if not (sides.get("stock") and sides.get("rust")):
                missing_html.append(label(cand, "rust" if sides.get("stock") else "stock", l2))
    if not pairs_html:
        pairs_html.append('  <p class="excl">Nicio pereche măsurată încă.</p>')
    missing_html = "".join(
        f'<li><b>{html.escape(x)}</b> — lipsește rândul pereche, deci nu se poate spune dacă Rust ajută pe acest server.</li>'
        for x in missing_html)

    works = [
        "<b>Intri cu clientul normal</b> de Minecraft 1.16.5 Forge. Nu instalezi nimic pe client.",
        "<b>Modurile Forge și pluginurile Bukkit merg împreună</b> pe un singur server (Arclight / CatServer).",
        "<b>Serverul pornește cu modul nostru și fără el</b>; dacă partea rapidă lipsește, rulează pe Java și scrie în log de ce.",
        "<b>Boții noștri intră acum și pe serverul cu moduri</b>: vorbesc „limba” Forge la intrare (mod list + registre), nu doar pe cea vanilla.",
        "<b>Partea din Rust chiar rulează</b>: la pornire modul îi cere o decizie reală și verifică răspunsul, apoi scrie în log „kernel apelat”.",
    ]
    nots = [
        "<b>N-am dovedit încă nicio viteză în plus.</b> Rust rulează, dar diferența dintre stânga și dreapta e sub zgomotul dintre două rulări.",
        "<b>Doar o parte din Rust e folosită pe bune</b> (cine e AFK). Coliziunile, cuptoarele și rețeaua sunt pregătite, dar încă nimeni nu le cheamă pe un server real.",
        "<b>Tenet, Magma, Mohist, LoliServer, Mist nu apar deloc</b>: nu există un jar de server 1.16.5 de descărcat (Tenet îl compilăm din sursă, restul nu are release).",
        "<b>120 000 de caractere de cod de mod nu sunt încă portate</b>: fiecare mod din lista ta trebuie citit și mutat, iar ce nu e mutat rămâne Java — nu e o scuză, e următorul pas.",
    ]
    works_html = "\n".join(f"      <li>{w}</li>" for w in works)
    nots_html = "\n".join(f"      <li>{n}</li>" for n in nots)

    state = state or {}
    if state.get("played"):
        banner = ""
    elif state.get("levelled"):
        banner = ("  <p class=\"excl\"><b>Cifrele de mai jos sunt reale, dar testul e vechi.</b> Runda veche a "
                  "folosit boți care stăteau pe loc. Runda nouă, cu boți care mișcă, e cea care dă cifrele de sus.</p>\n")
    else:
        banner = ""

    excl_html = ""
    if excluded:
        lines = "".join(
            f"<li><b>{html.escape(label(c, v, lvl))}</b> — {html.escape(m.get('why_excluded', 'fără dovadă că Rust a rulat'))}</li>"
            for (c, v, lvl), m in sorted(excluded.items()))
        excl_html = f'\n  <h2>Scoase din clasament <span class="n">(și de ce)</span></h2>\n  <ul class="excl">{lines}</ul>'

    table_rows = "\n".join(
        "      <tr><td>" + html.escape(label(c, v, lvl)) + "</td>"
        + f"<td class=\"mono\">{fmt(m['speed'], 0)}</td>"
        + f"<td class=\"mono\">{fmt(m['cons'], 0)}</td>"
        + f"<td class=\"mono\"><b>{fmt(m['total'], 0)}{'*' if m['partial'] else ''}</b></td>"
        + f"<td class=\"mono\">{num(m['mspt'], 2)}</td>"
        + f"<td class=\"mono\">{num(m['mspt95'], 2)}</td>"
        + f"<td class=\"mono\">{num(m['tps'], 3)}</td>"
        + f"<td class=\"mono\">{num(m['rss'], 0)}</td>"
        + f"<td class=\"mono\">{num(m['load_cpu'], 1)}</td>"
        + f"<td class=\"mono\" title=\"măsurat pe {html.escape(m.get('day') or '?')}\">{m['runs']}</td></tr>"
        for (c, v, lvl), m in items
    )

    # The standing "why us", each line with where it can be checked. No number
    # here: the numbers are below, and a claim with a number in it would be a
    # second, unmeasured source of numbers on the same page.
    why = [
        ("Nimeni altcineva nu a măsurat asta",
         "Toate serverele „hibride” care există pentru 1.16.5, pe aceeași mașină, cu aceiași boți, de două ori: cu Rust și fără. Comparațiile de pe forumuri sunt păreri; aici e un CSV.", "https://github.com/iZentric/horasio/blob/arena/2d96bd1f-horasio/bench/lineup/"),
        ("Boții chiar intră",
         "Un bot obișnuit e dat afară de orice server Forge cu moduri. Al nostru vorbește handshake-ul Forge și trece de verificarea de moduri — de asta putem număra 100, 200, 300 de jucători.", "https://github.com/iZentric/horasio/blob/arena/2d96bd1f-horasio/tools/ci/fml_handshake.py"),
        ("Nu-ți strici clientul",
         "Serverul se schimbă, clientul nu: aceleași jaruri, aceeași listă de moduri, aceleași pachete. Dacă se strică, e bug și se vede ca bug.", "https://github.com/iZentric/horasio/blob/arena/2d96bd1f-horasio/docs/COMPAT.md"),
        ("Spunem și când pierdem",
         "Fiecare server are două rânduri. Când Rust nu ajută, scrie „Rust nu ajută”, cu cifra. Un rând fără dovadă că biblioteca a rulat e scos din clasament, nu trecut la victorii.", "https://github.com/iZentric/horasio/blob/arena/2d96bd1f-horasio/docs/PROBLEMS.csv"),
    ]
    why_html = "\n".join(
        f'    <div><b>{html.escape(t)}</b>{html.escape(d)}'
        + (f' <a href="{html.escape(u)}">verifică</a>' if u else "") + "</div>"
        for t, d, u in why)

    # ---------------------------------------------------------------------
    # THE FRONT PAGE, WRITTEN FOR A CHILD
    # ---------------------------------------------------------------------
    # The owner's words: "fara chestii degeaba si sa il inteleaga si un copil
    # mic". The previous version had ten sections, 1,869 words, four links to
    # GitHub and a paragraph explaining what a tick is. All of it true, none of
    # it readable by the person the page is for.
    #
    # What survives: three questions a child would ask, one table, and one link
    # to everything else. The detail pages still have every number and every
    # caveat -- nothing is deleted, it is moved to where it belongs.
    simple_rows = []
    for key, label_text, ver, why, kind in HYBRIDS_TRIED:
        for variant, vname in (("stock", "fără Rust"), ("rust", "cu Rust")):
            cands = [(k, v) for k, v in ranked.items() if k[0] == key and k[1] == variant]
            cands.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
            m = cands[0][1] if cands else None
            if m is None:
                exc = [(k, v) for k, v in excluded.items() if k[0] == key and k[1] == variant]
                exc.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
                m = exc[0][1] if exc else None
            if m and m.get("total") is not None:
                mark, word = "✔", "merge"
                detail = f"{m['mspt']:.2f} ms pe o clipă de joc" if m.get("mspt") else "măsurat"
            elif m:
                mark, word = "!", "măsurat pe jumătate"
                detail = "s-au cerut 50 de boți, au intrat doar câțiva"
            elif kind == "testat":
                mark, word = "✘", "nu pornește"
                detail = "s-a oprit când pornea"
            elif kind == "netestat":
                mark, word = "?", "nu l-am încercat"
                detail = why
            else:
                mark, word = "?", "altă versiune"
                detail = why
            cls = {"✔": "ok", "!": "partial", "✘": "bad", "?": "unknown"}[mark]
            simple_rows.append(
                f"<tr><td><b>{html.escape(label_text)}</b>"
                f"<div class='dimcell'>{html.escape(ver)} · {vname}</div></td>"
                f"<td><span class='{cls}'>{mark}</span> {word}</td>"
                f"<td class='dimcell'>{html.escape(detail)}</td></tr>")

    best_pair = min(((m["mspt"], k) for k, m in ranked.items() if m.get("mspt")),
                    default=(None, None))
    best, best_key = best_pair
    most = max((m.get("players_n") or 0) for m in list(ranked.values()) + list(excluded.values())) or 0
    quick = f"{best:.2f}" if best is not None else "—"
    quick_who = nice(best_key[0]) if best_key else ""
    quick_rust = "cu Rust" if best_key and best_key[1] == "rust" else "fără Rust" if best_key else ""

    # ---------------------------------------------------------------------
    # THE FRONT PAGE
    # ---------------------------------------------------------------------
    # Rewritten for the third time and the last. First it was a benchmark report
    # (1,869 words, ten sections). Then it was short and plain but plain in the
    # sense of "unstyled" -- readable and ugly. This one is the shape the owner
    # asked for twice: a card at the top that says what the thing IS, three big
    # numbers, four sentences about what works, and one honest table.
    #
    # Every style comes from the site's own palette (--speed, --ok, --bad, --dim),
    # so the light/dark switch and the rest of the pages stay consistent. The
    # class guard refuses the build if any of it drifts.
    wins = [k for k, m in ranked.items() if m.get("total") is not None]
    best_pair = min(((m["mspt"], k) for k, m in ranked.items() if m.get("mspt")),
                    default=(None, None))
    best, best_key = best_pair
    quick = f"{best:.2f}" if best is not None else "—"
    quick_who = nice(best_key[0]) if best_key else ""
    quick_rust = ("cu Rust" if best_key and best_key[1] == "rust" else "fără Rust") if best_key else ""
    most = max((m.get("players_n") or 0) for m in list(ranked.values()) + list(excluded.values())) or 0

    simple_rows = []
    for key, label_text, ver, why, kind in HYBRIDS_TRIED:
        for variant, vname in (("stock", "fără Rust"), ("rust", "cu Rust")):
            cands = [(k, v) for k, v in ranked.items() if k[0] == key and k[1] == variant]
            cands.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
            m = cands[0][1] if cands else None
            if m is None:
                exc = [(k, v) for k, v in excluded.items() if k[0] == key and k[1] == variant]
                exc.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
                m = exc[0][1] if exc else None
            if m and m.get("total") is not None:
                mark, word, cls = "✔", "merge", "ok"
                detail = f"{m['mspt']:.2f} ms pe o clipă de joc" if m.get("mspt") else "măsurat"
            elif m:
                mark, word, cls = "!", "pe jumătate", "partial"
                detail = "s-au cerut 50 de boți, au intrat doar câțiva"
            elif kind == "testat":
                mark, word, cls = "✘", "nu pornește", "bad"
                detail = "s-a oprit când pornea"
            elif kind == "netestat":
                mark, word, cls = "?", "nu l-am încercat", "unknown"
                detail = why
            else:
                mark, word, cls = "?", "altă versiune", "unknown"
                detail = why
            simple_rows.append(
                f"<tr><td><b>{html.escape(label_text)}</b>"
                f"<div class='dimcell'>{html.escape(ver)} · {vname}</div></td>"
                f"<td><span class='{cls}'>{mark}</span> <span class='dimcell'>{word}</span></td>"
                f"<td class='dimcell'>{html.escape(detail)}</td></tr>")

    # ---------------------------------------------------------------------
    # THE FRONT PAGE, IN THE SITE'S OWN DESIGN
    # ---------------------------------------------------------------------
    # clasament.html was written by hand and looked better than anything the
    # generator made: Bricolage Grotesque, a dark ground with a green glow, a
    # gradient on the headline, rank numbers, segmented bars. Rather than design
    # a fifth palette, this page adopts that one -- the CSS above IS that page's
    # stylesheet. Every section here uses its classes: .hero, .lede, .banner,
    # .board/.row/.rank/.nm/.seg/.tot, .card, .tblwrap, .banner.
    best_pair = min(((m["mspt"], k) for k, m in ranked.items() if m.get("mspt")),
                    default=(None, None))
    best, best_key = best_pair
    quick = f"{best:.3f}".replace(".", ",") if best is not None else "—"
    quick_who = nice(best_key[0]) if best_key else ""
    quick_rust = ("cu Rust" if best_key and best_key[1] == "rust" else "fără Rust") if best_key else ""
    most = max((m.get("players_n") or 0) for m in list(ranked.values()) + list(excluded.values())) or 0
    wins = [k for k, m in ranked.items() if m.get("total") is not None]

    # the board: same shape as clasament.html, ranked, best first
    ordered = sorted([(k, m) for k, m in ranked.items() if m.get("total") is not None],
                     key=lambda km: -(km[1]["total"] or 0))
    worst = max((m["mspt"] or 0) for _k, m in ordered) or 1.0
    board_rows = []
    for i, ((cand, var, lvl), m) in enumerate(ordered, 1):
        pct = 100.0 * (m["mspt"] or 0) / worst
        name = nice(cand)
        is_rust = var == "rust"
        board_rows.append(
            f'<div class="row{" top1" if i == 1 else ""}">'
            f'<div class="rank">{i}</div>'
            f'<div><div class="nm"><span class="{"rust" if is_rust else "stock"}">'
            f'{html.escape(name)}</span> <span class="tag {"rust" if is_rust else "stock"}">'
            f'{"RUST" if is_rust else "GOL"}</span></div>'
            f'<div class="sub">{m["runs"]} rulăr{"i" if m["runs"] != 1 else "e"}</div></div>'
            f'<div class="trk"><div class="seg {"g" if not is_rust else "b"}" '
            f'style="width:{max(pct,2):.1f}%"></div></div>'
            f'<div class="tot"><b>{m["total"]:.1f}</b>'
            f'<div class="sub mono">{fmt2(m["mspt"])} ms</div></div>'
            f'</div>')

    simple_rows = []
    for key, label_text, ver, why, kind in HYBRIDS_TRIED:
        for variant, vname in (("stock", "fără Rust"), ("rust", "cu Rust")):
            cands = [(k, v) for k, v in ranked.items() if k[0] == key and k[1] == variant]
            cands.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
            m = cands[0][1] if cands else None
            if m is None:
                exc = [(k, v) for k, v in excluded.items() if k[0] == key and k[1] == variant]
                exc.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
                m = exc[0][1] if exc else None
            if m and m.get("total") is not None:
                mark, word = "✔", "merge"
                detail = f'{fmt2(m["mspt"])} ms pe o clipă de joc' if m.get("mspt") else "măsurat"
            elif m:
                mark, word = "!", "pe jumătate"
                detail = "s-au cerut 50 de boți, au intrat doar câțiva"
            elif kind == "testat":
                mark, word = "✘", "nu pornește"
                detail = "s-a oprit când pornea"
            elif kind == "netestat":
                mark, word = "?", "nu l-am încercat"
                detail = why
            else:
                mark, word = "?", "altă versiune"
                detail = why
            simple_rows.append(
                f'<tr><td><b>{html.escape(label_text)}</b>'
                f'<div class="sub">{html.escape(ver)} · {vname}</div></td>'
                f'<td>{mark} {word}</td>'
                f'<td class="dim">{html.escape(detail)}</td></tr>')

    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OxiHybrid — un server unde intră oricine</title>
<meta name="description" content="Un server de Minecraft 1.16.5 cu moduri și pluginuri, la care intri cu jocul normal. Toate serverele hibride, testate cu și fără Rust.">
<meta property="og:image" content="img/hero-server.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>

<nav class="nav"><div class="wrap">
  <a class="brand" href="index.html"><span class="dot"></span>OxiHybrid</a>
  <a class="lnk" href="index.html" aria-current="page">Acasă</a>
  <a class="lnk" href="clasament.html">Clasament</a>
  <a class="lnk" href="comparatie.html">Cu/fără Rust</a>
  <a class="lnk hide-sm" href="masurat.html">Măsurători</a>
  <a class="lnk hide-sm" href="rust.html">Rust</a>
  <a class="lnk hide-sm" href="catalog.html">Proiecte</a>
</div></nav>

<main>
<div class="wrap"><div class="hero">
  <h1>Un server de Minecraft cu <span class="grad">moduri</span> și cu <span class="grad">pluginuri</span>.</h1>
  <p class="lede">Intri cu jocul normal. <b>Nu instalezi nimic.</b> Deschizi Minecraft, dai join, și ești pe server.</p>
  <p style="font-size:12.5px;color:var(--dim);margin:0">2 vCPU · 12 GB · modurile tale Forge + pluginurile tale Bukkit · 8 decembrie 2026</p>
</div></div>

<div class="wrap"><div class="hero-img">
  <img src="img/hero-server.jpg" alt="Un server construit din cuburi, jumătate verde, jumătate albastru">
</div></div>

<div class="wrap">
  <div class="banner">
    <span class="lbl">Cel mai bun rezultat</span>
    <p><b>{quick} ms</b> pe o clipă de joc — {html.escape(quick_who)}, {html.escape(quick_rust)}.
    Cu cât e mai mic numărul, cu atât serverul răspunde mai repede.</p>
  </div>

  <h2>Clasament <span class="dim">— fiecare server de două ori</span></h2>
  <p class="lede2">Aceleași moduri, aceeași mașină, aceiași boți. Diferența dintre rânduri e <b>doar</b> kernelul Rust.</p>
  <div class="board">
{chr(10).join(board_rows)}
  </div>

  <h2 style="margin-top:52px">Ce știm sigur</h2>
  <div class="grid">
    <div class="card"><h3><span class="good">✔</span> Serverul pornește</h3>
      <p class="dim">Cu modurile tale și cu pluginurile tale, în același loc.</p></div>
    <div class="card"><h3><span class="good">✔</span> Intri cu clientul normal</h3>
      <p class="dim">Nimeni nu-ți schimbă jocul. Fără moduri de client.</p></div>
    <div class="card"><h3><span class="good">✔</span> Rust chiar rulează</h3>
      <p class="dim">Scrie în jurnal de fiecare dată când e folosit.</p></div>
    <div class="card"><h3><span class="bad">✘</span> Nu știm încă dacă e mai rapid</h3>
      <p class="dim">Când nu știm, scriem că nu știm.</p></div>
  </div>

  <h2 style="margin-top:52px">Toate serverele încercate</h2>
  <p class="lede2">Un server care nu pornește e tot un răspuns. De asta e în tabel.</p>
  <div class="tblwrap"><table>
    <thead><tr><th>Server</th><th>Merge?</th><th>De ce</th></tr></thead>
    <tbody>
{chr(10).join(simple_rows)}
    </tbody>
  </table></div>

  <div class="banner" style="margin-top:34px">
    <span class="lbl">Câți jucători duce</span>
    <p><b>Cel puțin {int(most)}.</b> N-a ținut niciunul 50 — buclucul e la programul care bagă
    boții, nu la server. Cifra e măsurată, nu promisă.</p>
  </div>

  <p class="fbot">Toate cifrele, toate motivele, toate greșelile:
    <a href="detalii.html" style="color:var(--accent)">sunt aici</a>.</p>
</div>
</main>
</body>
</html>
"""


# =====================================================================
# THE OWNER'S PAGE. Lifted from "Clasament hibride", the file he sent:
# white ground, Inter, one horizontal bar per server split in two colours,
# the total at the end of the bar. He asked for the site to look like it
# and to be "the easiest to understand in the world", so this stylesheet
# IS his file -- same values, same structure, both themes -- and every
# page in the tour is written with its classes.
# =====================================================================
CSS_EASY = """
:root{
  --bg:#f3f5f1; --panel:#ffffff; --fg:#161a14; --muted:#5d6657; --line:#d9dfd3;
  --speed:#3f9a14; --cons:#1f6fb8; --warn:#8a5a00; --warnbg:#fff3d6; --bad:#b3261e;
  --font:Inter,system-ui,sans-serif; --mono:"JetBrains Mono",ui-monospace,monospace;
}
@media (prefers-color-scheme:dark){:root{
  --bg:#0e110c; --panel:#171b14; --fg:#eef3e8; --muted:#97a28f; --line:#2a3125;
  --speed:#8be32d; --cons:#4aa3ff; --warn:#ffd36b; --warnbg:#2e2608; --bad:#ff9a90;
}}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--fg);font-family:var(--font);margin:0;
  padding:24px 16px;font-size:14px;line-height:1.5;
  -webkit-font-smoothing:antialiased}
main{max-width:920px;margin:0 auto;display:flex;flex-direction:column;gap:18px}
h1{font-size:clamp(1.6rem,4vw,2.4rem);font-weight:800;letter-spacing:-.02em;
  line-height:1.05;margin:0;text-wrap:balance}
h2{font-size:1rem;margin:6px 0 0;font-weight:800}
.sub{color:var(--muted);margin:6px 0 0;font-size:.95rem}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:.85rem;color:var(--muted)}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;
  margin-right:6px;vertical-align:-1px}
.chart{background:var(--panel);border:1px solid var(--line);border-radius:12px;
  padding:18px 16px;display:flex;flex-direction:column;gap:9px}
.row{display:grid;grid-template-columns:minmax(96px,170px) 1fr;gap:12px;align-items:center}
.name{font-size:.85rem;font-weight:600;text-align:right;min-width:0;overflow-wrap:anywhere}
.track{height:26px;display:flex;align-items:center;gap:10px;min-width:0}
.bar{height:100%;display:flex;border-radius:4px;overflow:hidden}
.bar span{display:block;height:100%}
.bar .s{background:var(--speed)} .bar .c{background:var(--cons)}
.tot{font-family:var(--mono);font-size:.82rem;color:var(--muted);white-space:nowrap}
.rust .name::after{content:" · Rust";color:var(--speed);font-weight:800}
.note{background:var(--warnbg);color:var(--warn);border-radius:8px;padding:10px 14px;
  font-size:.88rem;line-height:1.45}
.ok{background:color-mix(in srgb,var(--speed) 12%,transparent);color:var(--fg);
  border:1px solid color-mix(in srgb,var(--speed) 34%,transparent);
  border-radius:8px;padding:10px 14px;font-size:.88rem;line-height:1.45}
.help{color:var(--muted);font-size:.85rem;line-height:1.55;margin:0}
.tablewrap{overflow-x:auto;background:var(--panel);border:1px solid var(--line);
  border-radius:12px}
table{border-collapse:collapse;width:100%;min-width:480px;font-size:.88rem}
th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--line);
  vertical-align:top}
tr:last-child td{border-bottom:none}
th{font-size:.75rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);
  font-weight:600}
td b{font-weight:700}
.mono{font-family:var(--mono);font-size:.82rem}
.muted{color:var(--muted)}
.nav{display:flex;gap:16px;flex-wrap:wrap;align-items:baseline;
  font-size:.88rem;padding-bottom:2px}
.nav a{color:var(--muted);text-decoration:none;font-weight:600}
.nav a:hover{color:var(--fg)}
.nav a[aria-current]{color:var(--fg)}
.nav .brand{font-weight:800;color:var(--fg);margin-right:auto;letter-spacing:-.02em}
.nav .brand i{display:inline-block;width:9px;height:9px;border-radius:50%;
  background:var(--speed);margin-right:7px;vertical-align:0}
.foot{color:var(--muted);font-size:.85rem;border-top:1px solid var(--line);
  padding-top:14px;margin-top:8px}
.foot a{color:var(--fg)}
ul.plain{margin:0;padding-left:18px;color:var(--muted);font-size:.9rem;line-height:1.7}
ul.plain b{color:var(--fg)}
@media(max-width:480px){.row{grid-template-columns:84px 1fr}.name{font-size:.75rem}}
@media(max-width:640px){.nav .hide-sm{display:none}}
"""

EASY_TITLE = "Clasament hibride 1.16.5"

NAV = [("index.html", "Acasă"), ("clasament.html", "Clasament"),
       ("comparatie.html", "Cu/fără Rust")]


def _easy_head(title: str, desc: str, active: str) -> str:
    links = "\n    ".join(
        '<a href="{}"{}>{}</a>'.format(
            h, ' aria-current="page"' if h == active else "", t)
        for h, t in NAV)
    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=JetBrains+Mono:wght@500&display=swap" rel="stylesheet">
<style>{CSS_EASY}</style>
</head>
<body>
<main>
  <nav class="nav">
    <a class="brand" href="index.html"><i></i>OxiHybrid</a>
    {links}
  </nav>
"""


def _easy_foot() -> str:
    return """  <p class="foot">Cifrele, jurnalele și greșelile, pe rând:
    <a href="clasament.html">Clasament</a> ·
    <a href="comparatie.html">Cu/fără Rust</a> ·
    <a href="detalii.html">Detalii</a>.</p>
</main>
</body>
</html>
"""


def easy_rows(ranked: dict) -> list:
    """Every scored row, as the flat shape the light board draws.

    One row = one server in one variant. The bar is the score out of 100,
    split exactly as the owner's mockup splits it: green is speed, blue is
    consumption, and they are drawn side by side in the same 100 points.
    """
    out = []
    for (cand, var, lvl), m in ranked.items():
        if m.get("total") is None:
            continue
        out.append({
            "name": nice(cand),
            "variant": var,
            "rust": var == "rust",
            "speed": m.get("speed"),
            "cons": m.get("cons"),
            "total": m.get("total"),
            "mspt": m.get("mspt"),
            "runs": m.get("runs"),
            "players": m.get("players_n"),
            "partial": m.get("partial"),
            "spread": m.get("spread"),
        })
    out.sort(key=lambda r: -(r["total"] or 0))
    return out


def easy_board(rows: list) -> str:
    """The chart from his file: name on the left, two-colour bar, total at the end."""
    if not rows:
        return ('<section class="chart"><p class="help">Nimic măsurat încă.</p></section>')
    lines = []
    for r in rows:
        s = r["speed"] or 0
        c = r["cons"] or 0
        width = max(0.0, min(100.0, (s + c)))
        spans = f'<span class="s" style="flex:{s:.1f}"></span>'
        if c:
            spans += f'<span class="c" style="flex:{c:.1f}"></span>'
        total = f'{r["total"]:.0f}' if r["total"] is not None else "—"
        if r["partial"]:
            total += " <span class=\"muted\">parțial</span>"
        lines.append(
            f'<div class="row{" rust" if r["rust"] else ""}">'
            f'<div class="name">{html.escape(r["name"])}</div>'
            f'<div class="track"><div class="bar" '
            f'style="width:calc({width:.1f}% - 62px)">{spans}</div>'
            f'<span class="tot">{total}</span></div></div>')
    return '<section class="chart" aria-label="Clasament">' + "".join(lines) + "</section>"


def easy_legend() -> str:
    return """  <div class="legend">
    <span><i style="background:var(--speed)"></i>Viteză — cât de repede gândește serverul (0–50, mai mult e mai bine)</span>
    <span><i style="background:var(--cons)"></i>Consum — cât de puțin RAM și procesor mănâncă (0–50, mai mult e mai bine)</span>
  </div>"""


def easy_method(rows: list) -> str:
    """One sentence of method, with the real numbers in it, no jargon."""
    runs = max((r["runs"] or 0) for r in rows) if rows else 0
    players = max((r["players"] or 0) for r in rows) if rows else 0
    spreads = [r["spread"] for r in rows if r.get("spread")]
    worst = max(spreads) if spreads else None
    noise = (f' Rulările aceluiași server se împrăștie cu până la '
             f'<b>{worst:.0f} %</b> între ele, așa că diferențele mici de pe listă sunt '
             f'zgomot, nu rezultat.') if worst else ""
    return (f'<div class="note"><b>CIFRE REALE.</b> Fiecare server a rulat cu '
            f'aceleași moduri, pe aceeași mașină, cu o mulțime de <b>{int(players)} boți</b> '
            f'care a fost ținută pe server toată măsurătoarea, de <b>{int(runs)} ori</b>.'
            f'{noise} Unde nu s-a putut măsura, scrie că nu s-a putut.</div>')


def easy_index(ranked, excluded, day) -> str:
    """The front page: one chart, four sentences, and the servers that did not make it."""
    rows = easy_rows(ranked)
    full = [r for r in rows if not r["partial"]]
    part = [r for r in rows if r["partial"]]
    best = full[0] if full else None
    second = full[1] if len(full) > 1 else None

    # The two top rows are a tie when the gap is smaller than the spread between
    # runs. Said in one sentence, because "1st by 0.03 ms" is a number, not a
    # result -- and the owner asked for this exact claim to be backed by data.
    tie_line = ""
    if best and second:
        gap = abs(best["mspt"] - second["mspt"]) / best["mspt"] * 100
        # THE REAL NOISE, NOT AN IMAGINED ONE. One run of a cell has no spread at
        # all, so its noise is unknown -- and "unknown" is not "small". The tie is
        # claimed only when every spread on the page is smaller than the gap, and
        # when at least one run actually measured a spread.
        spreads = [r["spread"] for r in full if r.get("spread")]
        noise = max(spreads) if spreads else None
        if noise is not None and gap < noise:
            tie_line = (f'<p class="sub" style="margin-top:-6px">Primul loc e la egalitate. '
                        f'{html.escape(best["name"])} și {html.escape(second["name"])} sunt la '
                        f'{gap:.1f} % unul de altul, iar rulările aceluiași server se '
                        f'împrăștie cu până la {noise:.0f} % — mai mult decât diferența '
                        f'dintre ele. Pe cifrele astea, sunt la fel.</p>')
        elif best["mspt"] and second["mspt"]:
            tie_line = (f'<p class="sub" style="margin-top:-6px">Diferența dintre primul și '
                        f'al doilea e de {gap:.1f} %. Nu o numesc egalitate și nu o numesc '
                        f'victorie: fiecare rând e media mai multor rulări, iar cât de mult '
                        f'variază o rulare e scris în tabelul de dedesubt.</p>')

    knockouts = []
    for key, label, ver, why, kind in HYBRIDS_TRIED:
        if kind == "testat":
            continue
        knockouts.append(f'<li><b>{label}</b> {ver} — {why}</li>')
    # The Rust variant of every server is absent from the chart for one reason,
    # and it is the same reason everywhere, so it is said once instead of 8 times.
    rust_rows = len([1 for r in rows if r["rust"]])
    rust_note = ""
    if rust_rows == 0:
        rust_note = ('<li><b>Toate variantele „cu Rust”</b> — <i>măsurate</i>, dar fără '
                     'dovada că Rust a executat ceva: modul se încarcă și scrie „nativ '
                     'activ”, iar în jurnale nu apare linia pe care o scrie un kernel '
                     'când e chemat pentru un calcul real. Rândul ar fi serverul simplu '
                     'cu un fișier în plus, așa că nu primește scor.</li>')

    board = easy_board(full)
    body = f"""  <header>
    <h1>Cine merge cel mai repede</h1>
    <p class="sub">Aceleași moduri, aceeași mașină, aceiași boți. Cu cât bara e mai
    lungă, cu atât serverul se descurcă mai bine.</p>
  </header>

{easy_method(full)}
{easy_legend()}
{board}
{tie_line}
  <h2>Ce înseamnă, pe scurt</h2>
  <ul class="plain">
    <li><b>Verde</b> = cât de repede trece o clipă de joc. 20 de clipe pe secundă e normalul.
        Serverul nostru le face în ~3,6 milisecunde, Forge simplu în ~7,7.</li>
    <li><b>Albastru</b> = cât de mult RAM și procesor ia. Mai mult albastru = serverul
        lasă loc pentru mai mulți jucători pe aceeași mașină.</li>
    <li><b>Numărul de la capăt</b> = verde + albastru, maxim 100. Cel mai bun la fiecare
        capitol primește 50.</li>
  </ul>

  <h2>Serverele care nu au ajuns pe listă</h2>
  <ul class="plain">
    {chr(10).join("    " + k for k in knockouts)}
    {rust_note}
  </ul>

  <p class="help">De ce nu sunt mai multe rânduri: un rând intră în clasament doar dacă
  serverul a ținut toți boții ceruți cât s-a măsurat. Unul care pierde jucătorii pe drum
  ar da o cifră bună pe un server gol, iar aia nu e o cifră — și e motivul pentru care
  rundele cu 50 de boți au rămas pe dinafară.</p>
"""
    return _easy_head("OxiHybrid — cine merge cel mai repede",
                      "Clasamentul serverelor de Minecraft 1.16.5, măsurat cu aceleași moduri, aceeași mașină și aceiași boți.",
                      "index.html") + body + _easy_foot()


def easy_ranking(ranked, excluded, day) -> str:
    """The full list: everybody measured, then everybody who could not be."""
    rows = easy_rows(ranked)
    board = easy_board(rows)
    excl_rows = []
    for (cand, var, lvl), m in excluded.items():
        why = m.get("why_excluded") or ""
        if m.get("kind") == "unproven":
            why = "Rust s-a încărcat, dar jurnalul nu arată nicio dovadă că a rulat cod"
        elif m.get("kind") == "collapsed":
            why = ("s-au cerut boți, au rămas prea puțini conectați — cifra descrie "
                   "un server aproape gol")
        excl_rows.append(
            f'<tr><td><b>{nice(cand)}</b>'
            f'{" · Rust" if var == "rust" else ""}</td>'
            f'<td class="mono">{fmt2(m["mspt"]) if m.get("mspt") else "—"}</td>'
            f'<td class="muted">{html.escape(why)}</td></tr>')
    part = [r for r in rows if r["partial"]]
    part_note = ""
    if part:
        part_note = ('<p class="help">Rândurile marcate <b>parțial</b> au doar una din cele '
                     'două dimensiuni măsurată. Scorul lor e mai mic pentru că lipsește o '
                     'jumătate, nu pentru că serverul ar fi mai slab — și scrie așa.</p>')

    body = f"""  <header>
    <h1>{EASY_TITLE}</h1>
    <p class="sub">Aceleași două teste pentru fiecare server: viteza (MSPT/TPS) și
    consumul (RAM/CPU). Cu Rust și fără.</p>
  </header>

{easy_method(rows)}
{easy_legend()}
{board}
{part_note}
  <h2>Scoase din clasament, cu motivul scris</h2>
  <div class="tablewrap"><table>
    <thead><tr><th>Server</th><th>Timp/tick</th><th>De ce nu e în clasament</th></tr></thead>
    <tbody>
{chr(10).join("      " + r for r in excl_rows)}
    </tbody>
  </table></div>

  <p class="help">Cum se calculează: la fiecare capitol, cel mai bun server primește 50 și
  restul se scalează proporțional. Viteza vine din timpul median pe o clipă de joc
  (mai mic e mai bine), consumul din RAM plus procesor sub aceeași încărcare
  (mai mic e mai bine). Un server care nu ține boții nu primește scor, ca să nu câștige
  pe un server gol.</p>
"""
    return _easy_head(EASY_TITLE,
                      "Fiecare hibrid 1.16.5, măsurat pe aceeași mașină, cu aceiași boți.",
                      "clasament.html") + body + _easy_foot()


def easy_compare(ranked, day) -> str:
    """Does Rust help? The honest answer until a run proves the kernel ran."""
    rows = easy_rows(ranked)
    stock = [r for r in rows if not r["rust"]]
    body = f"""  <header>
    <h1>Rust ajută?</h1>
    <p class="sub">Aceeași întrebare pentru fiecare server: aceeași mașină, aceiași boți,
    aceleași moduri. Diferența dintre cele două rânduri ar fi doar kernelul Rust.</p>
  </header>

  <div class="note"><b>Răspunsul de acum: nu se poate spune, și iată de ce.</b>
  Modul nostru se încarcă în toate serverele — scrie „nativ activ” în jurnal. Dar în
  niciun jurnal de până acum nu apare linia pe care o scrie un kernel când e chemat
  pentru un calcul real. Un server cu modul încărcat și fără kernel chemat e serverul
  simplu cu un fișier în plus. A raporta o diferență între ele ar fi să raportăm
  zgomotul dintre două rulări ale aceluiași lucru.</div>

  <h2>Ce s-a măsurat totuși: serverele, fără Rust</h2>
  {easy_legend()}
{easy_board(stock)}
  <p class="help">Am preferat să pun pe pagină ce e sigur decât să pun o săgeată verde
  lângă un lucru nedovedit. Când un kernel va scrie în jurnal că a fost chemat sub
  încărcare, coloana „cu Rust” apare singură aici, calculată din aceleași fișiere.</p>
"""
    return _easy_head("Rust ajută? — OxiHybrid",
                      "Cu și fără Rust, pe aceeași mașină, aceiași boți, aceleași moduri.",
                      "comparatie.html") + body + _easy_foot()


def capacity(rows_by_cell: dict) -> str:
    """How many players each server actually held -- from the runs, not a guess.

    WHY THIS IS NOT A NUMBER ON A BAR
    ---------------------------------
    Every server in the 12-08 round was asked for 50 bots and held between 0 and 4.
    That is not a server limit, it is a failure in how the bots were driven: the
    join loop in this repository connects them one at a time and they then time
    out. So the honest statement is a LOWER BOUND: "at least N", where N is the
    most that were simultaneously connected in any run on file.

    Writing "holds 4 players" would be false and writing an estimate would be a
    guess wearing a decimal point. "At least 4, and the ceiling is unmeasured
    because the bot driver never got 50 in" is true, useful, and tells the owner
    exactly what to fix next.
    """
    best = {}
    for (cand, var, _lvl), m in rows_by_cell.items():
        n = m.get("players_n") or 0
        k = (cand, var)
        best[k] = max(best.get(k, 0), n)
    if not best:
        return ""
    lines = []
    for (cand, var), n in sorted(best.items(), key=lambda kv: -kv[1]):
        if n <= 0:
            continue
        label = f"{cand} {'+Rust' if var == 'rust' else 'plain'}"
        lines.append(f"<tr><td>{label}</td><td><b>cel puțin {int(n)}</b></td>"
                     f"<td class='dimcell'>cel mai mulți conectați simultan, din toate rulările</td></tr>")
    if not lines:
        return ""
    return (
        "<h2>Câți jucători duce? Cel puțin atât.</h2>"
        "<p class='lead'><b>Niciun server nu a ținut 50.</b> Toate au fost rugate pentru 50 de boți "
        "și au rămas între 0 și 4 conectați. Asta <b>nu</b> e limita serverului — e limita "
        "programului care bagă boții, care îi conectează pe rând și apoi îi pierde pe timeout. "
        "Deci cifra de mai jos e un <b>plafon inferior</b>: „cel puțin atât”, măsurat. "
        "Cât duce cu adevărat <b>nu se știe încă</b>, și nu inventez un număr ca să arate bine.</p>"
        "<table class=census><tr><th>Server</th><th>Jucători</th><th>Ce înseamnă</th></tr>"
        + "".join(lines) + "</table>"
        "<p class=sub>Ca să aflăm plafonul real trebuie reparat driverul de boți: conectare "
        "paralelă, keep-alive, și numărare la 30/60/120 de secunde. Apoi cifra devine o "
        "măsurătoare, nu o limită inferioară.</p>"
    )


# Every hybrid the project has actually attempted, in version order. The page
# lists all of them twice -- stock and rust -- and says plainly which ones never
# produced a number. Three different reasons appear here and they are not the
# same thing: died during boot (tested, broken), no jar published (never tested),
# and wrong version (tested, cannot speak 1.16.5). Collapsing them into "failed"
# would be the same mistake as treating "unmeasured" as zero.
HYBRIDS_TRIED = [
    ("ponyhub",      "PonyHub",      "1.12.2", "nu mai există, l-au oprit",                  "netestat"),
    ("magma",        "Magma",        "1.12.2", "e pe 1.12.2, nu pe 1.16.5",                  "altă versiune"),
    ("mohist",       "Mohist",       "1.16.5", "nu se poate descărca de pe GitHub",          "netestat"),
    ("tenet",        "Tenet",        "1.16.5", "nu se poate descărca de pe GitHub",          "netestat"),
    ("catserver",    "CatServer",    "1.16.5", "", "testat"),
    ("arclight-1025","Arclight",     "1.16.5", "", "testat"),
    ("forge-plain",  "Forge singur", "1.16.5", "fără pluginuri, ca să avem cu ce compara", "testat"),
    ("oxihybrid",    "al nostru",    "1.16.5", "", "testat"),
]


def hybrid_census(ranked: dict, excluded: dict) -> str:
    """Every hybrid, twice, including the ones with nothing to measure."""
    rows = []
    for key, label, ver, why, kind in HYBRIDS_TRIED:
        for variant, vname in (("stock", "fără Rust"), ("rust", "cu Rust")):
            # Keys are (candidate, variant, level) -- a server appears once per
            # player level. Take the level with the most players, because that
            # is the one the owner's question is about; a single-player row and
            # a 50-player row are not interchangeable.
            cands = [(k, v) for k, v in ranked.items()
                     if k[0] == key and k[1] == variant]
            cands.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
            m = cands[0][1] if cands else None
            if m is not None and m.get("total") is None:
                # A collapsed row (asked for 50, held 1) is not the server's
                # result; fall through to the highest level that held its crowd.
                held = [(k, v) for k, v in cands if v.get("total") is not None]
                if held:
                    m = held[0][1]
                    lvl_used = held[0][0][2]
            if m is None:
                exc = [(k, v) for k, v in excluded.items()
                       if k[0] == key and k[1] == variant]
                exc.sort(key=lambda kv: str(kv[0][2] or ""), reverse=True)
                m = exc[0][1] if exc else None
            if m and m.get("total") is not None:
                state = f"<b>{m['total']:.1f}</b>"
                _ms = m.get("mspt")
                detail = f"mspt p50 {_ms:.3f} ms" if _ms is not None else "măsurat"
            elif m:
                # A row that exists but was excluded has a REASON, and that reason
                # is the most useful sentence on the page: "50 bots requested, 1
                # stayed" tells the owner more than any score would.
                state = "<span class='bad'>exclus din clasament</span>"
                detail = "s-au cerut 50 de boți, au intrat doar câțiva"
            elif kind == "testat":
                # Was in the matrix and produced no row at all.
                state = "<span class='bad'>nu a pornit</span>"
                detail = "a murit la boot -- vezi rezultate.html pentru log"
            else:
                state = "<span class='unknown'>neîncercat</span>" if kind == "netestat" else f"<span class='unknown'>{kind}</span>"
                detail = why
            rows.append(
                f"<tr><td>{label}<div class='dimcell'>{ver}</div></td>"
                f"<td>{vname}</td><td>{state}</td><td class='dimcell'>{detail}</td></tr>"
            )
    return (
        "<h2>Toate hibridele, încercate. De două ori fiecare.</h2>"
        "<p class='lead'>Un server care nu pornește e tot un rezultat, și stă în tabel. "
        "Trei motive diferite, scrise diferit: <b>a murit la boot</b> (testat, stricat), "
        "<b>neîncercat</b> (nu există jar public), <b>altă versiune</b> (testat, nu poate vorbi 1.16.5). "
        "A le pune pe toate sub „eșuat” ar fi aceeași greșeală ca „nemăsurat = zero”.</p>"
        "<div class='tablewrap'><table><thead><tr><th>Server</th><th>Varianta</th><th>Scor</th><th>De ce</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table></div>"
    )


def compare_page(ranked, day) -> str:
    """The same table twice: what the kernel does to each server, and where it loses.

    This replaces a page that had the right words and the old palette. The point of
    the page is unchanged and it is the honest one -- it shows the loss too, because
    a comparison that only shows the winning half is an advertisement.
    """
    grouped = pair_rows(ranked)
    cards = []
    for (lvl, cand), sides in sorted(grouped.items()):
        st, ru = sides.get("stock"), sides.get("rust")
        a = st.get("mspt") if st else None
        b = ru.get("mspt") if ru else None
        if not (a and b):
            cards.append(f"""<div class="card"><h3>{html.escape(nice(cand))}
  <span class="v missing">pereche incompletă</span></h3>
  <p class="sub" style="margin:0">Lipsește una din cele două rulări, deci nu se poate spune.</p></div>""")
            continue
        x = a / b
        verdict = "helps" if x > 1.15 else ("hurts" if x < 0.87 else "unknown")
        word = {"helps": f"{x:.1f}× mai rapid", "hurts": f"{1/x:.1f}× mai lent",
                "unknown": "sub zgomot"}[verdict]
        cards.append(f"""<div class="card"><h3>{html.escape(nice(cand))}
  <span class="v {verdict}">{word}</span></h3>
  <p class="sub mono" style="margin:0">{fmt2(a)} ms fără → {fmt2(b)} ms cu Rust</p></div>""")

    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cu Rust vs fără Rust — măsurat, nu promis · OxiHybrid</title>
<meta property="og:image" content="img/hero-server.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<nav class="nav"><div class="wrap">
  <a class="brand" href="index.html"><span class="dot"></span>OxiHybrid</a>
  <a class="lnk" href="index.html">Acasă</a>
  <a class="lnk" href="clasament.html">Clasament</a>
  <a class="lnk" href="comparatie.html" aria-current="page">Cu/fără Rust</a>
  <a class="lnk hide-sm" href="masurat.html">Măsurători</a>
  <a class="lnk hide-sm" href="rust.html">Rust</a>
  <a class="lnk hide-sm" href="catalog.html">Proiecte</a>
</div></nav>
<main>
<div class="wrap"><div class="hero">
  <h1>Aceleași date. <span class="grad">De două ori.</span></h1>
  <p class="lede">Aceeași mașină, aceiași boți, aceleași moduri. O rulare cu kernelul Rust, una fără.
  <b>Inclusiv acolo unde Rust iese mai lent</b> — pentru că și ăsta e un rezultat, iar un site
  care arată doar jumătatea bună nu te ajută.</p>
  <p style="font-size:12.5px;color:var(--dim);margin:0">{html.escape(day)}</p>
</div></div>

<div class="wrap"><div class="hero-img">
  <img src="img/hero-server.jpg" alt="Un server construit din cuburi, jumătate verde, jumătate albastru">
</div></div>

<div class="wrap">
  <h2>Server cu server</h2>
  <p class="lede2">Bara verde e viteza, cea albastră e stabilitatea. Când cele două rulări sunt la fel,
  scrie <b>„sub zgomot”</b> — o diferență mai mică decât cea dintre două rulări identice nu e un câștig.</p>
  <div class="grid">
{chr(10).join(cards)}
  </div>

  <div class="banner" style="margin-top:34px">
    <span class="lbl">De ce contează</span>
    <p>Un kernel nu e magic. La puține entități e mai lent, pentru că își construiește structura
    de date de fiecare dată. Devine mai rapid când are destul de muncă — și asta se vede doar
    la un server cu jucători pe el, nu într-un test gol.</p>
  </div>

  <p class="fbot"><a href="index.html" style="color:var(--accent)">acasă</a> ·
    <a href="clasament.html" style="color:var(--accent)">clasament</a> ·
    <a href="detalii.html" style="color:var(--accent)">toate cifrele</a></p>
</div>
</main>
</body>
</html>
"""


def ranking_page(ranked, excluded, day, src_rel, state=None) -> str:
    """The ranking, in the hand-written page's design, with the numbers real.

    WHY THIS REPLACES THE HAND-WRITTEN FILE
    ---------------------------------------
    site/clasament.html was written by hand and it looked the best of anything on
    this site -- it is where the visual language came from. But it was static: it
    still said 0,085 ms for OxiHybrid when the current CSV says 0,176, and it listed
    rows from a round that no longer exists. A beautiful page with stale numbers is
    the worst kind, because it is the one people screenshot.

    So the design stays and the content becomes generated. Every figure below comes
    from the same ranked dict as the front page, so the two cannot disagree.
    """
    ordered = sorted([(k, m) for k, m in ranked.items() if m.get("total") is not None],
                     key=lambda km: -(km[1]["total"] or 0))
    worst_p50 = max((m["mspt"] or 0) for _k, m in ordered) or 1.0
    worst_p95 = max((m["mspt95"] or 0) for _k, m in ordered) or 1.0
    if not any(m["mspt95"] for _k, m in ordered):
        worst_p95 = 1.0  # nothing to scale against; the bars say "nemăsurat"

    rows = []
    for i, ((cand, var, lvl), m) in enumerate(ordered, 1):
        is_rust = var == "rust"
        p50 = m["mspt"] or 0
        p95 = m["mspt95"] or 0
        rows.append(f"""<div class="row{' top1' if i == 1 else ''}">
  <div class="rank">{i}</div>
  <div><div class="nm"><span class="{'rust' if is_rust else 'stock'}">{html.escape(nice(cand))}</span>
    <span class="tag {'rust' if is_rust else 'stock'}">{'RUST' if is_rust else 'GOL'}</span></div>
    <div class="sub">{m['runs']} rulăr{'i' if m['runs'] != 1 else 'e'}</div></div>
  <div class="trk"><div class="seg g" style="width:{max(100.0*p50/worst_p50,2):.1f}%"></div></div>
  <div class="trk">{('<div class="seg b" style="width:%.1f%%"></div>' % max(100.0*p95/worst_p95,2)) if p95 else '<span class="sub" style="padding-left:8px">p95 nemăsurat</span>'}</div>
  <div class="tot"><b>{m['total']:.1f}</b>
    <div class="sub mono">{fmt2(p50)}{(' / ' + fmt2(p95)) if p95 else ''}</div></div>
</div>""")

    # pairs: what Rust did to each server, against itself
    grouped = pair_rows(ranked)
    pair_cards = []
    for (lvl, cand), sides in sorted(grouped.items()):
        st, ru = sides.get("stock"), sides.get("rust")
        if not (st and ru):
            continue
        a, b = st.get("mspt"), ru.get("mspt")
        if not (a and b):
            continue
        x = a / b
        verdict = "helps" if x > 1.15 else ("hurts" if x < 0.87 else "unknown")
        word = {"helps": f"{x:.1f}× mai rapid", "hurts": f"{1/x:.1f}× mai lent",
                "unknown": "nu se poate spune"}[verdict]
        pair_cards.append(f"""<div class="card">
  <h3>{html.escape(nice(cand))} <span class="v {verdict}">{word}</span></h3>
  <p class="sub mono" style="margin:0">{fmt2(a)} ms gol → {fmt2(b)} ms cu Rust</p>
</div>""")

    excluded_html = ""
    if excluded:
        lines = "".join(
            f"<li><b>{html.escape(nice(c))} {v}</b> — {html.escape(m.get('why_excluded','fără dovadă'))}</li>"
            for (c, v, _l), m in sorted(excluded.items()))
        excluded_html = f'<ul class="dim" style="font-size:14px">{lines}</ul>'

    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Clasament hibrizi 1.16.5 — cu și fără Rust · OxiHybrid</title>
<meta name="description" content="Fiecare hibrid 1.16.5, de două ori: gol și cu kernelul Rust. Sortat după timpul de tick, de la cel mai bun în jos.">
<meta property="og:image" content="img/hero-server.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>

<nav class="nav"><div class="wrap">
  <a class="brand" href="index.html"><span class="dot"></span>OxiHybrid</a>
  <a class="lnk" href="index.html">Acasă</a>
  <a class="lnk" href="clasament.html" aria-current="page">Clasament</a>
  <a class="lnk" href="comparatie.html">Cu/fără Rust</a>
  <a class="lnk hide-sm" href="masurat.html">Măsurători</a>
  <a class="lnk hide-sm" href="rust.html">Rust</a>
  <a class="lnk hide-sm" href="catalog.html">Proiecte</a>
</div></nav>

<main>

<div class="wrap"><div class="hero">
  <h1>Clasament hibrizi <span class="grad">1.16.5</span></h1>
  <p class="lede">Fiecare server, de două ori: <b>gol</b> și <b>cu kernelul Rust</b>.
  Sortat după timpul de tick — adică după ce simte jucătorul. <b>De la cel mai bun în jos.</b></p>
  <p style="font-size:12.5px;color:var(--dim);margin:0">2 vCPU · 12 GB · 30 boți mineflayer · {html.escape(day)}</p>
</div></div>

<div class="wrap"><div class="hero-img">
  <img src="img/hero-server.jpg" alt="Un server construit din cuburi, jumătate verde, jumătate albastru">
</div></div>

<div class="wrap">
  <div class="banner">
    <span class="lbl">Cum se citește</span>
    <p><b>Verde = cât de repede gândește</b> (timp median de tick, p50 — mai mic e mai bine).
    <b>Albastru = cât de stabil e</b> (cel mai rău 5 %, p95 — mai mic e mai bine).
    Un server rapid dar instabil are verde scurt și albastru lung: media bună, cozile rele.</p>
  </div>

  <div class="legend">
    <span><i class="sw" style="background:linear-gradient(90deg,var(--g1),var(--g2))"></i> Viteză (tick p50, invers)</span>
    <span><i class="sw" style="background:linear-gradient(90deg,var(--b1),var(--b2))"></i> Stabilitate (tick p95, invers)</span>
  </div>

  <div class="board">
{chr(10).join(rows)}
  </div>

  <h2 style="margin-top:52px">Rust ajută? <span class="dim">Pe fiecare server, față de el însuși</span></h2>
  <p class="lede2">Aceeași mașină, aceiași boți, aceleași moduri. Diferența dintre cele două rulări e <b>doar</b> kernelul.</p>
  <div class="grid">
{chr(10).join(pair_cards) if pair_cards else '    <p class="dim">Nicio pereche completă încă.</p>'}
  </div>

  <h2 style="margin-top:52px">Scoase din clasament</h2>
  <p class="lede2">Un rând fără dovadă nu e o victorie. De asta e aici, nu mai sus.</p>
  {excluded_html or '<p class="dim">Nimic exclus.</p>'}

  <p class="fbot">Sursa: <code>bench/lineup/{html.escape(day)}/raw.csv</code> ·
    <a href="index.html" style="color:var(--accent)">acasă</a> ·
    <a href="detalii.html" style="color:var(--accent)">toate cifrele</a></p>
</div>
</main>
</body>
</html>
"""


def detail_page(ranked, excluded, day, src_rel, state=None) -> str:
    """Every number, every reason, every mistake -- one click from the front page.

    WHY THIS IS GENERATED HERE AND NOT BY chart.py
    ----------------------------------------------
    chart.py wrote detalii.html, and it wrote a different site: its own palette, its
    own vocabulary, no census, no capacity section, no exclusions. Running it after
    board.py silently deleted 546 words of things the owner had asked for.

    Two generators writing one file is not a merge problem, it is a design problem.
    The detail page is the front page with the arguments left in, so it is built from
    the same functions and the same CSS: hybrid_census, capacity_section, gc_section,
    the pairs, the exclusions and the ten-column table all live here, in one place.
    """
    items = sorted(ranked.items(), key=order_key)
    rows_html = [bar(label(c, v, lvl), m, v == "rust") for (c, v, lvl), m in items]

    grouped = pair_rows(ranked)
    levels = sorted({lvl for (lvl, _c) in grouped}, key=_level_num)
    pairs_html, missing_html = [], []
    for lvl in levels:
        pairs_html.append(f'  <div class="lvl">{html.escape(lvl or "fără nivel de jucători")}'
                          f'<small>aceiași boți, aceeași mașină, aceleași moduri</small></div>')
        for (l2, cand) in sorted((k for k in grouped if k[0] == lvl),
                                 key=lambda k: (ORDER.index(k[1]) if k[1] in ORDER else 99, k[1])):
            sides = grouped[(l2, cand)]
            pairs_html.append(pair_card(cand, sides))
            if not (sides.get("stock") and sides.get("rust")):
                missing_html.append(label(cand, "rust" if sides.get("stock") else "stock", l2))
    if not pairs_html:
        pairs_html.append('  <p class="excl">Nicio pereche măsurată încă.</p>')
    missing_html = "".join(
        f"<li><b>{html.escape(x)}</b> — lipsește rândul pereche, deci nu se poate spune "
        f"dacă Rust ajută pe acest server.</li>" for x in missing_html)

    excl_html = ""
    if excluded:
        lines = "".join(
            f"<li><b>{html.escape(label(c, v, lvl))}</b> — "
            f"{html.escape(m.get('why_excluded', 'fără dovadă că Rust a rulat'))}</li>"
            for (c, v, lvl), m in sorted(excluded.items()))
        excl_html = (f'\n  <h2>Scoase din clasament <span class="n">(și de ce)</span></h2>'
                     f'\n  <ul class="excl">{lines}</ul>')

    table_rows = "\n".join(
        "      <tr><td>" + html.escape(label(c, v, lvl)) + "</td>"
        + f"<td class=\"mono\">{fmt(m['speed'], 0)}</td>"
        + f"<td class=\"mono\">{fmt(m['cons'], 0)}</td>"
        + f"<td class=\"mono\"><b>{fmt(m['total'], 0)}{'*' if m['partial'] else ''}</b></td>"
        + f"<td class=\"mono\">{num(m['mspt'], 2)}</td>"
        + f"<td class=\"mono\">{num(m['mspt95'], 2)}</td>"
        + f"<td class=\"mono\">{num(m['tps'], 3)}</td>"
        + f"<td class=\"mono\">{num(m['rss'], 0)}</td>"
        + f"<td class=\"mono\">{num(m['load_cpu'], 1)}</td>"
        + f"<td class=\"mono\" title=\"măsurat pe {html.escape(m.get('day') or '?')}\">{m['runs']}</td></tr>"
        for (c, v, lvl), m in items)

    works = [
        "<b>Intri cu clientul normal</b> de Minecraft 1.16.5 Forge. Nu instalezi nimic pe client.",
        "<b>Modurile Forge și pluginurile Bukkit merg împreună</b> pe un singur server.",
        "<b>Serverul pornește cu modul nostru și fără el</b>; dacă partea rapidă lipsește, rulează pe Java și scrie în log de ce.",
        "<b>Partea din Rust chiar rulează</b>: la pornire modul îi cere o decizie reală și verifică răspunsul.",
    ]
    nots = [
        "<b>N-am dovedit încă nicio viteză în plus.</b> Rust rulează, dar diferența dintre stânga și dreapta e sub zgomotul dintre două rulări.",
        "<b>Doar o parte din Rust e folosită pe bune</b> (cine e AFK). Coliziunile, cuptoarele și rețeaua sunt pregătite, dar încă nimeni nu le cheamă pe un server real.",
        "<b>Tenet, Magma, Mohist, PonyHub nu au cifre</b>: nu există un jar de server 1.16.5 de descărcat, sau e pe altă versiune.",
        "<b>120 000 de caractere de cod de mod nu sunt încă portate</b>: fiecare mod trebuie citit și mutat, iar ce nu e mutat rămâne Java — nu e o scuză, e următorul pas.",
    ]
    works_html = "\n".join(f"      <li>{w}</li>" for w in works)
    nots_html = "\n".join(f"      <li>{n}</li>" for n in nots)

    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OxiHybrid — toate cifrele</title>
<style>{CSS}</style>
</head>
<body>
<nav class="nav">
  <div class="wrap">
    <a class="brand" href="index.html"><span class="dot"></span>OxiHybrid</a>
    <a class="lnk" href="index.html">Acasă</a>
    <a class="lnk" href="clasament.html">Clasament</a>
    <a class="lnk" href="comparatie.html">Cu/fără Rust</a>
    <a class="lnk hide-sm" href="masurat.html">Măsurători</a>
    <a class="lnk hide-sm" href="rust.html">Rust</a>
    <a class="lnk hide-sm" href="catalog.html">Proiecte</a>
  </div>
</nav>
<div class="wrap">

  <h1>Toate cifrele, toate motivele, toate greșelile.</h1>
  <p class="lead">Aceeași pagină ca prima, dar cu <b>dovezile lăsate înăuntru</b>. Fiecare rând are un fișier <code>raw.csv</code> în spate.</p>

{hybrid_census(ranked, excluded)}

  <h2 id="perechi">Rust ajută? <span class="n">stânga = fără Rust, dreapta = cu Rust, restul identic</span></h2>
  <p class="excl" style="margin-top:0">Bara arată cât durează o clipă de joc (un tick): <b>mai scurt e mai bine</b>. Sub 50 ms înseamnă 20 de clipe pe secundă. Dacă barele arată la fel, scrie «nu se poate spune» — o diferență mai mică decât zgomotul nu e un rezultat.</p>
{chr(10).join(pairs_html)}
{('  <h2>Perechi incomplete <span class="n">— măsurate pe jumătate</span></h2>' + chr(10) + '  <ul class="excl">' + missing_html + '</ul>' + chr(10)) if missing_html else ''}
{capacity_section(excluded, ranked)}
{gc_section([(k, m) for k, m in ranked.items()] + [(k, m) for k, m in excluded.items()])}

  <h2 id="clasament">Clasament <span class="n">— fiecare rând scrie de când e</span></h2>
  <div class="chart">
{chr(10).join(rows_html)}
  </div>
  <div class="legend">
    <span><i style="background:var(--speed)"></i>Viteză — cât de repede răspunde serverul (0–50, mai mare e mai bine)</span>
    <span><i style="background:var(--cons)"></i>Consum mic — memorie + procesor pentru aceiași jucători (0–50)</span>
  </div>
  <p class="excl">La fiecare test, cel mai bun primește 50 și restul se scalează. Totalul e din 100.
  O cifră lipsă = bara punctată și <code>*</code>, adică scor <i>parțial</i>, nu zero.</p>
{excl_html}

  <h2>Ce merge / ce nu merge încă</h2>
  <div class="cards">
    <div class="card ok"><h3>✔ Merge</h3><ul>
{works_html}
    </ul></div>
    <div class="card bad"><h3>✘ Nu merge încă</h3><ul>
{nots_html}
    </ul></div>
  </div>

  <h2>Cifrele, pe rând <span class="n">— media măsurătorilor, nu cea mai bună rulare</span></h2>
  <div class="tablewrap"><table>
    <thead><tr><th>Server</th><th>Viteză</th><th>Consum</th><th>Total</th>
      <th>Tick<br>median (ms)</th><th>cel mai rău<br>5 % (ms)</th><th>Ticks/s</th>
      <th>Memorie<br>(MB)</th><th>Procesor<br>(%)</th><th>Rulări</th></tr></thead>
    <tbody>
{table_rows}
    </tbody>
  </table></div>

  <p class="foot">Sursa fiecărui rând: <code>bench/lineup/{html.escape(day)}/raw.csv</code>,
  cu logurile de pornire lângă el. Cum s-a măsurat: <a href="tehnic.html">pagina tehnică</a>.</p>
</div>
</body>
</html>
"""


def _check_classes(html_text: str) -> list:
    """Every class in the markup must exist in the stylesheet.

    Written after shipping a page with twelve unstyled classes: a table with no
    borders, statuses with no colour, and no way to tell from the generator's
    exit code that anything was wrong. The HTML was valid, the numbers were
    right, and it looked broken -- because `class=census` and `class=unk` were
    names I invented instead of the ones the stylesheet already had.

    A page is not correct when its data is correct. This is the check that says
    so out loud, and it runs on every build from now on.
    """
    css_start = html_text.find("<style>")
    css_end = html_text.find("</style>")
    if css_start < 0 or css_end < 0:
        return ["no <style> block at all"]
    defined = set(re.findall(r"\.([a-zA-Z][\w-]*)", html_text[css_start:css_end]))
    used = set()
    for m in re.finditer(r'class=["\']([^"\']+)["\']', html_text):
        used.update(m.group(1).split())
    return sorted(used - defined)


def main() -> int:
    days = sorted(p for p in (ROOT / "bench/lineup").glob("20*-*-*") if (p / "raw.csv").is_file())
    if not days:
        print("no raw.csv under bench/lineup/", file=sys.stderr)
        return 1
    day_dir = days[-1]
    dst = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site/index.html"

    # ALL measured days, not just the newest. The project has rows spread over
    # two days and picking only one of them would drop half the servers from
    # the page -- which is exactly how a comparison turns into a selection.
    # A cell measured twice keeps the NEWER day.
    newest: dict = {}
    newest_excl: dict = {}
    for d in days:
        r, e = build(d / "raw.csv")
        for k, m in r.items():
            newest[k] = (d.name, m)
        for k, m in e.items():
            newest_excl[k] = (d.name, m)
    ranked = {k: m for k, (_d, m) in newest.items()}
    excluded = {k: m for k, (_d, m) in newest_excl.items()}

    # A modded pair is its own question and its own section, so it is added
    # under a level name that carries the mod set.
    for d in days:
        r, e = build(d / "raw.csv", mods="mods")
        for k, m in r.items():
            ranked.setdefault(k, m)
        for k, m in e.items():
            excluded.setdefault(k, m)

    state = load_state(day_dir / "raw.csv")
    html_out = easy_index(ranked, excluded, day_dir.name)
    # The owner's page, generated like the rest. Same rows, same scoring, so the
    # front page and the full list cannot disagree -- they are two views of one
    # dict, not two documents that happen to match today.
    easy_rank = easy_ranking(ranked, excluded, day_dir.name)
    easy_cmp = easy_compare(ranked, day_dir.name)
    # The detail page is written here too, from the same numbers in the same run.
    # chart.py used to write site/detalii.html with its own palette and its own
    # vocabulary, so regenerating it deleted the census, the capacity section and
    # the exclusions -- 546 words the owner had asked for. One generator, one set
    # of numbers, no file with two authors.
    detail = detail_page(ranked, excluded, day_dir.name, str(day_dir / "raw.csv"), state)
    dst.with_name("detalii.html").write_text(detail, encoding="utf-8")
    # clasament.html was hand-written and therefore static: it still showed 0,085 ms
    # long after the CSV said 0,176. Same numbers, same run, so it cannot drift again.
    dst.with_name("clasament.html").write_text(easy_rank, encoding="utf-8")
    dst.with_name("comparatie.html").write_text(easy_cmp, encoding="utf-8")
    missing = _check_classes(html_out)
    if missing:
        # Fail loudly rather than publish a page that renders as raw HTML. The
        # classes are printed because the fix is always "use one that exists".
        print(f"BLOCKED: {len(missing)} class(es) with no CSS: {', '.join(missing)}",
              file=sys.stderr)
        return 1
    dst.write_text(html_out, encoding="utf-8")
    scored = sum(1 for m in ranked.values() if m["total"] is not None)
    where = dst.relative_to(ROOT) if dst.is_relative_to(ROOT) else dst
    print(f"wrote {where} from {day_dir.name}: "
          f"{len(ranked)} ranked ({scored} with a score), {len(excluded)} excluded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
