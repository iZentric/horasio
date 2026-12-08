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


def median(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def load(path: pathlib.Path):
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
            if (row.get("versions") or "base") != "base":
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
            key = (row["candidate"], row["variant"], level)
            # The boot log is named after the same cell. Older runs named it
            # without a level, so both spellings are tried.
            for stem in (f"{row['candidate']}-{row['variant']}-r{row['rep']}-l{level}",
                         f"{row['candidate']}-{row['variant']}-r{row['rep']}"):
                log = path.parent / f"{stem}-boot.log"
                if log.is_file():
                    logs[key].append(log)
                    break
            cells[key]["mspt"].append(fnum(row.get("mspt_p50_ms")))
            cells[key]["mspt95"].append(fnum(row.get("mspt_p95_ms")))
            cells[key]["tps"].append(fnum(row.get("tps_5s")))
            cells[key]["cpu_per_player"].append(fnum(row.get("cpu_pct_per_player")))
            cells[key]["load_cpu"].append(fnum(row.get("load_cpu_pct")))
            cells[key]["rss"].append(fnum(row.get("load_rss_mb")))
            cells[key]["overruns"].append(fnum(row.get("overruns")))
            cells[key]["boot"].append(fnum(row.get("boot_s")))
            notes[key].append(row.get("note") or "")
    out = {}
    for key, m in cells.items():
        out[key] = {
            "runs": len([x for x in m["cpu_per_player"] if x is not None]
                        or m["load_cpu"]),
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


def build(csv_path: pathlib.Path):
    """Score each load level separately, then return one flat dict of rows.

    Two servers with 100 players and 300 players are not on the same axis: the
    server that wins at 100 can be the one that falls over at 300, and that is
    the interesting result, not a nuisance. So "best = 50" is computed inside a
    level, and the page shows the levels one after another.
    """
    cells = load(csv_path)
    ranked: dict = {}
    excluded: dict = {}

    for key, m in cells.items():
        cand, var, level = key
        if var == "rust" and not kernel_proven(m["notes"], m.get("logs", ())):
            excluded[key] = m
        else:
            ranked[key] = m

    for level in sorted({k[2] for k in ranked}, key=lambda x: int(x) if str(x).isdigit() else 0):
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
    return ranked, excluded


def bar(label, m, is_rust):
    if m["total"] is None:
        return f"""  <div class="crow{' rust' if is_rust else ''}">
    <div class="cname">{html.escape(label)}</div>
    <div class="ctrack"><div class="nobar">nemăsurat</div></div>
    <div class="ctot">—</div>
  </div>"""

    sw = max(0.0, (m["speed"] or 0) / 100.0)
    cw = max(0.0, (m["cons"] or 0) / 100.0)
    total_w = (sw + cw) * 100.0
    # A partial score gets a dashed outline and its number said as "din ce s-a
    # măsurat", so a missing axis cannot be read as a bad one.
    cls = "bar" + (" partial" if m["partial"] else "")
    label_total = f"{m['total']:.0f}"
    if m["partial"]:
        label_total += "<small>*</small>"
    return f"""  <div class="crow{' rust' if is_rust else ''}">
    <div class="cname">{html.escape(label)}</div>
    <div class="ctrack">
      <div class="{cls}" style="width:{total_w:.1f}%">
        <span class="s" style="flex:{sw or 0.0001}"></span><span class="c" style="flex:{cw or 0.0001}"></span>
      </div>
      <div class="ctot">{label_total}</div>
    </div>
  </div>"""


def label(cand, var, level) -> str:
    """The name a person sees, including how many players were on the server.

    Without the level, "OxiHybrid 94" and "OxiHybrid 61" would be two bars with
    the same name and a reader would have no way to tell which crowd they
    describe."""
    name = nice(cand) + (" · cu Rust" if var == "rust" else "")
    if level:
        name += f" · {level} jucători"
    return name


def order_key(item):
    (cand, var, level), m = item
    idx = ORDER.index(cand) if cand in ORDER else 99
    lvl = int(level) if str(level).isdigit() else 0
    # Ranking is within a level: comparing 300 players against 100 is not a
    # comparison. Levels ascending, then best score first.
    return (lvl, -(m["total"] if m["total"] is not None else -1), idx, var)


def load_state(path: pathlib.Path):
    """Is any row in this day measured with the players actually on the server?

    Two facts have to be told apart on the page:
      - the numbers come from the CSV (they are real, not typed);
      - the RUN that produced them may have used the old bots.
    A page can be honest about its numbers and still mislead, if it does not say
    that the test behind them was the one that could not tell servers apart.
    """
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    levelled = [r for r in rows if (r.get("players_level") or "").strip()]
    held = [r for r in levelled if fnum(r.get("players_stayed"))]
    return {
        "rows": len(rows),
        "levelled": len(levelled),
        # THE ONLY THING THAT PROVES THE NEW TEST.
        # Not "the note mentions a level": the three-level run wrote that too,
        # while every bot was dead. A row counts as played only if players were
        # still connected when the tick time was sampled.
        "played": len(held),
    }


def page(ranked, excluded, day, src_rel, state=None) -> str:
    items = sorted(ranked.items(), key=order_key)
    rows_html = []
    for (cand, var, level), m in items:
        rows_html.append(bar(label(cand, var, level), m, var == "rust"))

    # The plain "what works / what does not" list. Hand-written, because a
    # generated sentence about Rust's own progress would be a claim about the
    # project that the CSV cannot support. Every line below is checkable in the
    # repo, and the technical page links to where.
    works = [
        "<b>Intri cu clientul normal</b> de Minecraft 1.16.5 Forge. Nu instalezi nimic pe client.",
        "<b>Modurile Forge și pluginurile Bukkit merg împreună</b> pe un singur server (Arclight / CatServer).",
        "<b>Serverul pornește cu modul nostru și fără el</b>, iar dacă partea rapidă lipsește, rulează pe Java și scrie în log de ce.",
        "<b>Partea din Rust chiar rulează</b> pe serverele măsurate: la pornire modul îi cere o decizie reală și verifică dacă răspunsul e corect, apoi scrie în log „kernel apelat”.",
    ]
    nots = [
        "<b>N-am dovedit încă nicio viteză în plus.</b> Rust rulează, dar niciun rând de mai jos nu arată o diferență mai mare decât zgomotul dintre două rulări.",
        "<b>Doar o parte din Rust e folosită pe bune</b> (cine e AFK). Coliziunile, cuptoarele și rețeaua sunt pregătite, dar încă nimeni nu le cheamă pe un server real.",
        "<b>Tenet nu e măsurat</b>: nu există un jar de server 1.16.5 de descărcat.",
        "<b>Testul s-a schimbat, cifrele vechi nu.</b> Rândurile de mai jos sunt încă din runda cu boți nemișcați; la următoarea rulare boții mișcă, sparg și pun blocuri.",
    ]
    works_html = "\n".join(f"      <li>{w}</li>" for w in works)
    nots_html = "\n".join(f"      <li>{n}</li>" for n in nots)

    # The banner. One of three sentences, each derived from the CSV, never
    # written by hand for a particular day.
    state = state or {}
    if state.get("played"):
        banner = ""
    elif state.get("levelled"):
        banner = (
            "  <p class=\"excl\"><b>Cifrele de mai jos sunt reale, dar testul e vechi.</b>\n"
            "  Rulează cu boți care stau pe loc, așa că toate serverele ating 20 de tick-uri\n"
            "  pe secundă și diferențele dintre ele sunt mici. Runda cu boți care mișcă,\n"
            "  sparg și pun blocuri a pornit, dar toți boții au căzut la timeout; bugul e\n"
            "  reparat și următoarea rulare o să dea cifrele noi.</p>\n")
    else:
        banner = (
            "  <p class=\"excl\"><b>Testul vechi.</b> Boții doar stăteau conectați.\n"
            "  Diferențele dintre servere sunt reale, dar mici; nu le citi ca pe o\n"
            "  ierarhie.</p>\n")

    excl_html = ""
    if excluded:
        names = sorted({label(c, v, lvl) for (c, v, lvl) in excluded})
        excl_html = f"""
  <p class="excl"><b>Scoase din clasament:</b> {html.escape(", ".join(names))} —
  pe acel server biblioteca nativă nu s-a dovedit activă, deci rândul e același
  server cu un jar în plus. Un astfel de rând nu e o măsurătoare despre Rust.</p>"""

    table_rows = "\n".join(
        "      <tr><td>" + html.escape(label(c, v, lvl)) + "</td>"
        + f"<td class=\"num\">{fmt(m['speed'], 0)}</td>"
        + f"<td class=\"num\">{fmt(m['cons'], 0)}</td>"
        + f"<td class=\"num\"><b>{fmt(m['total'], 0)}{'*' if m['partial'] else ''}</b></td>"
        + f"<td class=\"num\">{fmt(m['mspt'], 2)} ms</td>"
        + f"<td class=\"num\">{fmt(m['mspt95'], 2)} ms</td>"
        + f"<td class=\"num\">{fmt(m['tps'], 2)}</td>"
        + f"<td class=\"num\">{fmt(m['rss'], 0)} MB</td>"
        + f"<td class=\"num\">{fmt(m['load_cpu'], 1)} %</td>"
        + f"<td class=\"num\">{m['runs']}</td></tr>"
        for (c, v, lvl), m in items
    )

    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OxiHybrid — ce server e mai bun, pe scurt</title>
<meta name="description" content="Server Minecraft 1.16.5 cu moduri Forge și pluginuri, cu părți scrise în Rust. Clasament pe viteză și consum, din măsurători reale.">
<style>
  :root{{
    --bg:#f4f6f2; --panel:#fff; --fg:#151a13; --dim:#5c6558; --line:#dde3d7;
    --speed:#3f9a14; --cons:#1f6fb8; --warn:#8a5a00; --warnbg:#fff4d9;
    --ok:#1f7a3f; --bad:#a33a1f; --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
  }}
  @media (prefers-color-scheme:dark){{
    :root{{ --bg:#0e110c; --panel:#171b14; --fg:#eef3e8; --dim:#97a28f; --line:#2a3125;
      --speed:#8be32d; --cons:#4aa3ff; --warn:#ffd36b; --warnbg:#2e2608;
      --ok:#63d38b; --bad:#ff8b6b; }}
  }}
  *{{box-sizing:border-box}}
  body{{margin:0;background:var(--bg);color:var(--fg);
    font:16px/1.6 ui-sans-serif,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}}
  .wrap{{max-width:820px;margin:0 auto;padding:26px 20px 60px}}
  h1{{font-size:clamp(1.5rem,4.4vw,2.2rem);line-height:1.15;letter-spacing:-.02em;margin:0 0 10px}}
  p.lead{{font-size:1.06rem;margin:0 0 22px;color:var(--fg)}}
  p.lead b{{background:linear-gradient(transparent 62%, color-mix(in srgb,var(--speed) 30%,transparent) 0)}}
  h2{{font-size:1.02rem;margin:34px 0 10px;letter-spacing:.01em}}
  .cards{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
  @media(max-width:620px){{.cards{{grid-template-columns:1fr}}}}
  .card{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
  .card h3{{margin:0 0 8px;font-size:.95rem;display:flex;align-items:center;gap:8px}}
  .card ul{{margin:0;padding-left:1.1em}}
  .card li{{margin:.35em 0;font-size:.93rem}}
  .card.ok h3{{color:var(--ok)}} .card.bad h3{{color:var(--bad)}}
  .chart{{background:var(--panel);border:1px solid var(--line);border-radius:12px;
    padding:16px 14px;display:flex;flex-direction:column;gap:7px}}
  .crow{{display:grid;grid-template-columns:minmax(110px,190px) 1fr;gap:10px;align-items:center}}
  .cname{{font-size:.86rem;font-weight:650;text-align:right;overflow-wrap:anywhere}}
  .rust .cname::after{{content:" ⟵ Rust";color:var(--speed);font-weight:800}}
  .ctrack{{display:flex;align-items:center;gap:8px;min-width:0}}
  .bar{{height:24px;display:flex;border-radius:5px;overflow:hidden;min-width:3px}}
  .bar.partial{{outline:2px dashed var(--warn);outline-offset:1px}}
  .bar .s{{background:var(--speed)}} .bar .c{{background:var(--cons)}}
  .ctot{{font-family:var(--mono);font-size:.84rem;color:var(--dim);white-space:nowrap}}
  .nobar{{font-size:.82rem;color:var(--warn);background:var(--warnbg);
    border-radius:5px;padding:3px 9px}}
  .nr{{color:var(--warn)}}
  .legend{{display:flex;gap:16px;flex-wrap:wrap;font-size:.84rem;color:var(--dim);margin:10px 0 0}}
  .legend i{{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px}}
  .excl{{font-size:.86rem;color:var(--dim);margin:12px 0 0}}
  .tablewrap{{overflow-x:auto;background:var(--panel);border:1px solid var(--line);border-radius:12px}}
  table{{border-collapse:collapse;width:100%;font-size:.88rem}}
  th,td{{padding:8px 11px;text-align:left;border-bottom:1px solid var(--line)}}
  th{{font-size:.72rem;text-transform:uppercase;letter-spacing:.05em;color:var(--dim)}}
  td.num{{font-family:var(--mono)}}
  .foot{{margin-top:34px;font-size:.84rem;color:var(--dim)}}
  a{{color:var(--cons)}}
</style>
</head>
<body>
<nav class="nav">
  <div class="nav-in">
    <span class="brand">OxiHybrid</span>
    <a href="index.html">Clasament</a>
    <a href="tehnic.html">Cum s-a măsurat</a>
  </div>
</nav>
<div class="wrap">

  <h1>Server Minecraft 1.16.5 care rulează moduri Forge și pluginuri, cu părți accelerate în Rust — la care intri cu clientul normal.</h1>
{banner}  <p class="lead">Nu instalezi nimic pe client: intri ca pe orice server. Mai jos e cine e mai rapid și cine mănâncă mai puțină memorie — <b>măsurat, nu povestit</b>. Fiecare server a primit aceiași boți, aceeași lume și aceleași setări.</p>

  <h2>Clasament: {html.escape(day)}</h2>
  <div class="chart">
{chr(10).join(rows_html)}
  </div>
  <div class="legend">
    <span><i style="background:var(--speed)"></i>Viteză — cât de repede răspunde serverul jucătorilor (0–50, mai mare e mai bine)</span>
    <span><i style="background:var(--cons)"></i>Consum mic — câtă memorie și procesor ia pentru aceiași jucători (0–50)</span>
  </div>
  <p class="excl">Scorul: la fiecare test, cel mai bun primește 50 și restul se scalează.
  Totalul e din 100. Un server cu o cifră lipsă are bara punctată și <code>*</code> —
  e un scor <i>parțial</i>, nu un zero. Ce nu s-a măsurat scrie <b>nemăsurat</b>.</p>
{excl_html}

  <h2>Ce merge / ce nu merge încă</h2>
  <div class="cards">
    <div class="card ok">
      <h3>✔ Merge</h3>
      <ul>
{works_html}
      </ul>
    </div>
    <div class="card bad">
      <h3>✘ Nu merge încă</h3>
      <ul>
{nots_html}
      </ul>
    </div>
  </div>

  <h2>Cifrele, pe rând</h2>
  <p class="excl" style="margin-top:-4px">Media măsurătorilor, nu cea mai bună rulare. „nemăsurat” înseamnă că serverul nu a răspuns la întrebare — nu că a răspuns prost.</p>
  <div class="tablewrap"><table>
    <thead><tr><th>Server</th><th>Viteză</th><th>Consum</th><th>Total</th>
      <th>Timp pe tick<br>median</th><th>cel mai rău<br>5 %</th><th>Ticks/s</th><th>Memorie</th><th>Procesor</th><th>Măsurători</th></tr></thead>
    <tbody>
{table_rows}
      <tr><td colspan="10" style="color:var(--dim);font-size:.82rem">
        „Procesor” e cât la sută dintr-un nucleu ia tot serverul, cu boții conectați.
        „Timp pe tick” spune cât îi trebuie serverului pentru o „clipă” de joc; la 20 de
        clipe pe secundă, sub 50 ms înseamnă că nu rămâne în urmă. „Ticks/s” 20.000 e
        plafonul jocului: când toate serverele îl ating, diferența se vede în timpul pe
        tick, nu în ticks/s.</td></tr>
    </tbody>
  </table></div>

  <p class="foot">
    Detalii tehnice, cum s-a măsurat, ce e un kernel și ce lipsește:
    <a href="tehnic.html">pagina tehnică</a>. Sursa cifrelor:
    <code>{html.escape(src_rel)}</code>.
  </p>
</div>
</body>
</html>
"""


def main() -> int:
    days = sorted(p for p in (ROOT / "bench/lineup").glob("20*-*-*") if (p / "raw.csv").is_file())
    if not days:
        print("no raw.csv under bench/lineup/", file=sys.stderr)
        return 1
    day_dir = days[-1]
    dst = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site/index.html"
    ranked, excluded = build(day_dir / "raw.csv")
    state = load_state(day_dir / "raw.csv")
    dst.write_text(page(ranked, excluded, day_dir.name, str(day_dir / "raw.csv"), state), encoding="utf-8")
    scored = sum(1 for m in ranked.values() if m["total"] is not None)
    where = dst.relative_to(ROOT) if dst.is_relative_to(ROOT) else dst
    print(f"wrote {where} from {day_dir.name}: "
          f"{len(ranked)} ranked ({scored} with a score), {len(excluded)} excluded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
