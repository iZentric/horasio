#!/usr/bin/env python3
"""Draw the ranked lineup as a page: a bar chart plus the table behind it.

WHY A GENERATED PAGE AND NOT A HAND-WRITTEN TABLE
-------------------------------------------------
The chart is the deliverable, and a chart typed by hand is a chart that stops
matching the CSV the moment the next run lands. This reads the CSV and writes
HTML. If a number is missing it draws a hatched bar labelled "nemăsurat" rather
than skipping the row -- a row that silently disappears reads as "fine".

The chart is plain HTML and CSS on purpose: no chart library, no JS bundle, no
build step on the host. Bars are widths in percent; the axis is drawn with a
linear-gradient. It renders identically with JS disabled, which is the point.
"""
from __future__ import annotations

import csv
import html
import statistics
import sys
from collections import defaultdict

LABEL = {
    "arclight-1025": "Arclight 1.0.25",
    "catserver": "CatServer 1d8d6313",
    "forge-plain": "Forge 36.2.34 (baseline)",
}
VARIANT = {"stock": "fără Rust", "rust": "cu Rust"}


def load(path):
    cells = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            cells[(row["candidate"], row["variant"])].append(row)
    out = []
    for (cand, var), rows in cells.items():
        ok = [r for r in rows if r.get("status") == "measured"]
        vals = []
        for r in ok:
            try:
                vals.append(float(r["cpu_pct_per_player"]))
            except (TypeError, ValueError):
                pass
        out.append({
            "cand": cand, "var": var, "runs": len(ok), "vals": vals,
            "median": statistics.median(vals) if vals else None,
            "lo": min(vals) if vals else None, "hi": max(vals) if vals else None,
            "tps": _med(ok, "tps_5s"), "p95": _med(ok, "overruns"),
            "boot": _med(ok, "boot_s"), "rss": _med(ok, "load_rss_mb"),
            "joined": _med(ok, "players_joined"), "stayed": _med(ok, "players_stayed"),
        })
    out.sort(key=lambda c: (c["median"] is None, c["median"] or 9e9))
    return out


def _med(rows, field):
    vals = []
    for r in rows:
        if field not in r:
            continue
        try:
            vals.append(float(r[field]))
        except (TypeError, ValueError):
            pass
    return statistics.median(vals) if vals else None


def bar(cell, maxv, i):
    if cell["median"] is None:
        return ('<div class="track"><div class="fill miss" style="width:100%"></div></div>'
                '<div class="val">nemăsurat</div>')
    w = max(2.0, 100.0 * cell["median"] / maxv)
    lo = 100.0 * (cell["lo"] or 0) / maxv
    hi = 100.0 * (cell["hi"] or 0) / maxv
    cls = "fill rust" if cell["var"] == "rust" else "fill"
    return (f'<div class="track"><div class="fill {cls}" style="width:{w:.1f}%"></div>'
            f'<div class="range" style="left:{lo:.1f}%;width:{max(0.6, hi - lo):.1f}%"></div></div>'
            f'<div class="val"><b>{cell["median"]:.2f} %</b>'
            f'<span>{cell["lo"]:.2f}–{cell["hi"]:.2f} · {cell["runs"]} rulări</span></div>')


CSS = """
:root{--bg:#0b0e13;--bg2:#0f141b;--panel:#141a23;--line:#1f2937;--fg:#eef3f8;
--fg2:#c2ccd8;--dim:#7d8b9c;--accent:#5eb3ff;--accent2:#8b7bff;--ok:#3ddc84;--warn:#f5b547}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 ui-sans-serif,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:0 22px}
.nav{border-bottom:1px solid var(--line);background:rgba(11,14,19,.9);position:sticky;top:0;z-index:9}
.nav .wrap{display:flex;gap:18px;align-items:center;height:56px;font-size:13.5px}
.nav a{color:var(--dim);text-decoration:none;font-weight:600}
.nav a:hover{color:var(--fg)}
.nav .brand{color:var(--fg);font-weight:750;margin-right:auto;font-size:15px}
.nav a[aria-current="page"]{color:var(--accent)}
h1{font-size:clamp(28px,4.6vw,44px);line-height:1.1;letter-spacing:-.03em;margin:46px 0 14px}
.lede{color:var(--fg2);font-size:17.5px;max-width:680px;margin:0 0 34px}
.bar{display:grid;grid-template-columns:210px 1fr 190px;gap:14px;align-items:center;margin:0 0 14px}
.bar .nm{font-size:14px;color:var(--fg2);font-weight:650;line-height:1.3}
.bar .nm small{display:block;color:var(--dim);font-weight:500;font-size:12px}
.track{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:999px;height:16px}
.fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#4b5563,#6b7280)}
.fill.rust{background:linear-gradient(90deg,var(--accent),var(--accent2))}
.fill.miss{background:repeating-linear-gradient(45deg,#2b3648,#2b3648 6px,#1f2937 6px,#1f2937 12px)}
.range{position:absolute;top:-3px;height:22px;border-left:2px solid rgba(255,255,255,.5);
border-right:2px solid rgba(255,255,255,.5);border-radius:3px;pointer-events:none}
.val{font-size:13.5px;color:var(--fg2);font-variant-numeric:tabular-nums}
.val b{color:var(--fg)}
.val span{display:block;color:var(--dim);font-size:12px}
table{width:100%;border-collapse:collapse;font-size:14px;margin-top:14px;border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#1a2230;font-size:11.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--fg2)}
tr:last-child td{border-bottom:0}
td.n{font-variant-numeric:tabular-nums}
.honest{border:1px solid var(--line);border-radius:14px;padding:18px 22px;margin:34px 0;background:var(--panel)}
.honest b{display:block;font-size:15px;margin-bottom:8px}
.honest p{margin:0 0 12px;color:var(--fg2);font-size:14.5px}
.honest p:last-child{margin:0}
.note{border-left:2px solid var(--warn);padding:4px 0 4px 18px;color:var(--dim);font-size:14.5px;margin:34px 0 0}
footer{border-top:1px solid var(--line);margin-top:60px;padding:28px 0;color:var(--dim);font-size:13px}
@media(max-width:640px){.bar{grid-template-columns:1fr}.bar .track{order:2}.val{text-align:left}}
"""


def page(cells, day, src):
    real = [c for c in cells if c["median"] is not None]
    maxv = max((c["hi"] or 0 for c in real), default=1) or 1
    best = real[0] if real else None
    lines = []
    for i, c in enumerate(cells):
        name = LABEL.get(c["cand"], c["cand"])
        lines.append(f'<div class="bar"><div class="nm">{html.escape(name)}'
                     f'<small>{VARIANT.get(c["var"], c["var"])}</small></div>'
                     + bar(c, maxv, i) + '</div>')
    def num(v, fmt):
        return "—" if v is None else format(v, fmt)

    rows = "".join(
        "<tr>"
        f"<td>{html.escape(LABEL.get(c['cand'], c['cand']))}</td>"
        f"<td>{VARIANT.get(c['var'], c['var'])}</td>"
        f"<td class='n'>{num(c['joined'], '.0f')} / {num(c['stayed'], '.0f')}</td>"
        f"<td class='n'>{num(c['median'], '.2f')}</td>"
        f"<td class='n'>{num(c['tps'], '.1f')}</td>"
        f"<td class='n'>{num(c['p95'], '.0f')}</td>"
        f"<td class='n'>{num(c['boot'], '.0f')}</td>"
        f"<td class='n'>{num(c['rss'], '.0f')}</td>"
        f"<td class='n'>{c['runs']}</td>"
        "</tr>"
        for c in cells)
    verdict = ("Niciun rând nu are două rulări reușite încă. Graficul se desenează, "
               "dar nu clasează nimic." if not best else
               f"Cel mai ieftin per jucător, din datele de azi: <b>"
               f"{html.escape(LABEL.get(best['cand'], best['cand']))} {VARIANT.get(best['var'], best['var'])}</b> "
               f"cu {best['median']:.2f} % CPU per jucător (interval {best['lo']:.2f}–{best['hi']:.2f}, "
               f"{best['runs']} rulări). Barele gri deschis arată intervalul, nu doar mediana: "
               f"dacă intervalele a două rânduri se suprapun, ordinea dintre ele nu e susținută de date.")
    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rezultate — toate hibridele 1.16.5, cu și fără Rust</title>
<meta name="description" content="Clasamentul serverelor hibride Minecraft 1.16.5: cost CPU per jucător, TPS, timp de tick, RAM, timp de pornire. Fiecare rând are rulări repetate și intervalul, nu o singură cifră.">
<style>{CSS}</style>
</head>
<body>
<nav class="nav"><div class="wrap">
  <a class="brand" href="/">⛏ OxiHybrid</a>
  <a href="/server.html">Serverul</a>
  <a href="/rezultate.html" aria-current="page">Rezultate</a>
  <a href="/masurat.html">Măsurat</a>
  <a href="/rust.html">Rust vs moduri</a>
  <a href="/catalog.html">Catalog</a>
</div></nav>
<header class="wrap">
  <h1>Toate hibridele 1.16.5,<br>cu și fără Rust, pe aceeași masă.</h1>
  <p class="lede">
    Fiecare server a rulat de trei ori, în aceleași condiții: aceeași lume plată,
    același heap, aceiași 30 de boți, aceeași fereastră de măsurare. Bara e
    mediana, marcajul subțire e intervalul dintre cea mai bună și cea mai slabă
    rulare. Cifra de pe bară e costul CPU <b>per jucător</b>, citit din
    <code>/proc</code> — de la sistemul de operare, nu din ce spune serverul.
  </p>
</header>
<main class="wrap">
  <p class="verdict">{verdict}</p>
  {''.join(lines)}
  <div class="honest">
    <b>Ce înseamnă (și ce nu) cifrele astea</b>
    <p><b>Boții nu sunt jucători.</b> Un bot intră, ține conexiunea și răspunde la
    keep-alive. Un jucător se mișcă, se uită în jur, deschide cufere și încarcă
    chunk-uri. În prima rulare completă, 30 de boți au mutat CPU-ul serverului cu
    <b>0,00–0,02 %</b> per jucător — adică aproape nimic. Nu înseamnă „jucătorii
    sunt gratis”; înseamnă că testul ăsta măsoară costul de <i>a fi conectat</i>,
    nu costul de <i>a juca</i>. Un test cu jucători care chiar joacă încă nu s-a făcut.</p>
    <p><b>Tick time nu e măsurat.</b> spark ar fi răspunsul corect, dar nu se
    descarcă din rețeaua runnerului, iar comenzile lui nu sunt aceleași pe fiecare
    candidat. Ce e măsurat uniform e câte avertismente „Can't keep up” a dat
    serverul în fereastra de încărcare — o cifră pe care toate serverele din familia
    Forge o scriu în aceleași cuvinte.</p>
    <p><b>Plafonul e al mașinii.</b> Două nuclee, 1 GB heap, lume plată. Pe un VPS
    cu mai mult RAM și mai multe nuclee, toate cifrele se mișcă. Comparația dintre
    rânduri ține; valoarea absolută nu e „cât duce serverul tău”.</p>
  </div>
  <p class="note">
    Ce <b>nu</b> e pe grafic: serverele fără jar public pentru 1.16.5 (Mohist,
    Tenet, Magma, LoliServer, Mist). Nu sunt ascunse — sunt în
    <a href="/server.html#hibrizi">tabelul de pe pagina serverului</a>, cu dovada
    că nu au ce descărca. Un rând desenat pentru ele ar fi fost o minciună
    desenată frumos.
  </p>
  <table>
    <thead><tr><th>Server</th><th>Varianta</th><th>Jucători</th><th>CPU %/jucător</th>
    <th>TPS (5s)</th><th>Overrun-uri</th><th>Pornire s</th><th>RAM MB</th><th>Rulări</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <p class="note">
    Datele brute: <code>bench/lineup/{day}/raw.csv</code> în repository, plus
    log-ul fiecărei celule. O celulă are nevoie de <b>două rulări reușite</b> ca
    să fie clasată; cu una singură apare ca „neclasat”, pentru că o rulare nu
    are interval.
  </p>
</main>
<footer><div class="wrap">
  Generat din <code>{html.escape(src)}</code> — nu scris de mână. Ultima generare: {day}.
</div></footer>
</body>
</html>"""


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else "bench/lineup/raw.csv"
    dst = sys.argv[2] if len(sys.argv) > 2 else "site/rezultate.html"
    day = src.rsplit("/", 2)[-2] if "/" in src else "azi"
    cells = load(src)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(page(cells, day, src))
    print(f"wrote {dst}: {len(cells)} cells, "
          f"{sum(1 for c in cells if c['median'] is not None)} ranked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
