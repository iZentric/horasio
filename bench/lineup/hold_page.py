#!/usr/bin/env python3
"""The page: what each 1.16.5 server actually held, with the receipt next to it.

WHY THIS IS A SEPARATE GENERATOR
--------------------------------
chart.py ranks by cpu_pct_per_player. That number is not in any receipt this
project has: the hold protocol counts players and reads the server's GC log,
and nothing measures per-player CPU. Rather than fill the field with a
plausible value -- which is how a table becomes fiction -- this page is built
around the numbers that exist:

    boot_s                 how long the JVM takes to reach "Done"
    players_joined         how many of the requested bots got in
    players_stayed         how many were still connected when the window closed
    gc pauses / gc total   what holding them cost, from the server's own log

Every figure on the page comes from a file named in the same row, and the
denominator for "cost" is stated: 30 bots, 90 seconds.

WHY GC AND NOT TPS
------------------
All servers reported 20.000 TPS, which is the ceiling and therefore carries no
information -- a server with no players and a server with thirty idle players
both print it. Collection time is what differs, and it is what a server with
no players does not spend. That is the honest thing to put in a bar chart.

Usage: hold_page.py [CSV] [OUT]
"""
from __future__ import annotations

import csv
import html
import pathlib
import re
import sys

# Label and one line of context per candidate. Anything not listed still gets a
# row, labelled by its raw name: a new server must never disappear from the
# table because someone forgot to add a string.
INFO = {
    "paper": ("Paper 1.16.5 #794", "server de plugin-uri, fără moduri Forge", "#5eb3ff"),
    "forge-plain": ("Forge 36.2.34", "bază curată, fără plugin-uri", "#8b7bff"),
    "catserver": ("CatServer 1d8d6313", "hibrid Forge + Bukkit", "#f5b547"),
    "arclight-1025": ("Arclight 1.0.25", "hibrid Forge + Bukkit", "#3ddc84"),
    "oxihybrid": ("OxiHybrid", "Arclight + modul nostru", "#ff7b9c"),
    "fabric": ("Fabric 1.16.5", "încarcă moduri Fabric", "#c2ccd8"),
}
GC = re.compile(r"GC (\d+) pauze / ([\d.]+) ms")


def num(v, fmt="{:.0f}", dash="nemăsurat"):
    try:
        return fmt.format(float(v))
    except (TypeError, ValueError):
        return dash


def load(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r.get("status") == "measured"]


def main() -> int:
    src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1
                       else "bench/lineup/2026-12-08/raw.csv")
    out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "site/index.html")
    rows = load(src)
    if not rows:
        print("no measured rows; refusing to write a page about nothing")
        return 1

    table = []
    for r in rows:
        cand = r["candidate"]
        label, note, colour = INFO.get(cand, (cand, "", "#7d8b9c"))
        m = GC.search(r.get("note") or "")
        table.append({
            "cand": cand, "label": label, "note": note, "colour": colour,
            "boot": r.get("boot_s") or "",
            "req": r.get("players_requested") or "",
            "joined": r.get("players_joined") or "",
            "stayed": r.get("players_stayed") or "",
            "gc_pauses": m.group(1) if m else "",
            "gc_ms": m.group(2) if m else "",
            "source": (re.search(r"sursa (\S+)", r.get("note") or "") or [None, ""])[1]
            if re.search(r"sursa (\S+)", r.get("note") or "") else "",
        })

    # the bar is collection time, because that is what a server pays per player
    # and what it does not pay with nobody on. Sorted cheapest first.
    have = [t for t in table if t["gc_ms"]]
    have.sort(key=lambda t: float(t["gc_ms"]))
    worst = float(have[-1]["gc_ms"]) if have else 1.0
    cheapest = float(have[0]["gc_ms"]) if have else 1.0

    bars = []
    for t in have:
        w = max(2.0, 100.0 * float(t["gc_ms"]) / worst)
        mult = float(t["gc_ms"]) / cheapest
        bars.append(f"""
<div class="bar">
  <div class="name"><b>{html.escape(t['label'])}</b><span>{html.escape(t['note'])}</span></div>
  <div class="track"><div class="fill" style="width:{w:.1f}%;background:{t['colour']}"></div></div>
  <div class="val"><b>{num(t['gc_ms'])} ms</b><span>{t['gc_pauses']} pauze &middot; {mult:.1f}x Paper</span></div>
</div>""".rstrip())

    trows = []
    for t in table:
        held = "da" if t["stayed"] and t["stayed"] == t["joined"] else "nu"
        trows.append(f"""
<tr>
  <td>{html.escape(t['label'])}</td>
  <td class="n">{num(t['boot'], '{:.0f}')}s</td>
  <td class="n">{num(t['joined'])} / {num(t['req'])}</td>
  <td class="n">{num(t['stayed'])}</td>
  <td class="n">{num(t['gc_ms'])}</td>
  <td>{held}</td>
  <td class="src">{html.escape(t['source'])}</td>
</tr>""".rstrip())

    page = f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Câți jucători ține fiecare server 1.16.5 — și cât costă</title>
<meta name="description" content="Paper, Forge, CatServer și hibrizii, aceeași mașină, aceiași 30 de boți, aceleași 90 de secunde. Fiecare cifră are fișierul sursă în dreptul ei.">
<style>
:root{{--bg:#0b0e13;--bg2:#0f141b;--panel:#141a23;--line:#1f2937;--fg:#eef3f8;
--fg2:#c2ccd8;--dim:#7d8b9c;--accent:#5eb3ff;--ok:#3ddc84;--warn:#f5b547}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 ui-sans-serif,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}}
.wrap{{max-width:1000px;margin:0 auto;padding:0 22px}}
.nav{{border-bottom:1px solid var(--line);background:rgba(11,14,19,.9);position:sticky;top:0;z-index:9}}
.nav .wrap{{display:flex;gap:18px;align-items:center;height:56px;font-size:13.5px}}
.nav a{{color:var(--dim);text-decoration:none;font-weight:600}}
.nav a:hover{{color:var(--fg)}}
.nav .brand{{color:var(--fg);font-weight:750;margin-right:auto;font-size:15px}}
.nav a[aria-current="page"]{{color:var(--accent)}}
h1{{font-size:clamp(28px,4.6vw,42px);line-height:1.1;letter-spacing:-.03em;margin:44px 0 12px}}
.lede{{color:var(--fg2);font-size:18px;max-width:66ch;margin:0 0 28px}}
.bar{{display:grid;grid-template-columns:210px 1fr 190px;gap:14px;align-items:center;margin:0 0 14px}}
.bar .name b{{display:block;font-size:14.5px}}
.bar .name span{{color:var(--dim);font-size:12.5px}}
.track{{background:#0a0d12;border:1px solid var(--line);border-radius:8px;height:26px;overflow:hidden}}
.fill{{height:100%;border-radius:7px 0 0 7px}}
.bar .val b{{display:block;font-size:15px;font-variant-numeric:tabular-nums}}
.bar .val span{{color:var(--dim);font-size:12.5px}}
table{{width:100%;border-collapse:collapse;margin:22px 0 8px;font-size:14.5px}}
th,td{{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line)}}
th{{color:var(--dim);font-weight:600;font-size:12.5px;text-transform:uppercase;letter-spacing:.06em}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
td.src{{color:var(--dim);font-size:12px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}}
.note{{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--warn);
border-radius:8px;padding:16px 18px;margin:26px 0;color:var(--fg2);font-size:14.5px}}
.note b{{color:var(--fg)}}
footer{{border-top:1px solid var(--line);margin-top:44px;padding:22px 0 40px;color:var(--dim);font-size:13px}}
@media (max-width:720px){{.bar{{grid-template-columns:1fr;gap:6px}}td.src{{display:none}}}}
</style>
</head>
<body>
<nav class="nav"><div class="wrap">
  <span class="brand">OxiHybrid</span>
  <a href="index.html" aria-current="page">Rezultate</a>
  <a href="detalii.html">Detalii</a>
</div></nav>
<main class="wrap">
<h1>Câți jucători ține fiecare server — și cât costă</h1>
<p class="lede">Aceeași mașină, aceiași 30 de boți mineflayer, aceleași 90 de secunde
pentru fiecare. Toate țin 30. Diferența nu e în câți țin, ci în ce plătește
serverul ca să-i țină.</p>

<h2 style="font-size:19px;margin:34px 0 14px">Timp de colectare a gunoiului, 30 de jucători / 90 s</h2>
{''.join(bars)}

<div class="note">
<b>Ce nu e aici și de ce.</b> Nu există TPS, CPU per jucător sau RAM în tabel,
pentru că măsurătoarea nu le-a produs. Toate serverele au raportat 20.000 TPS,
care e plafonul și deci nu spune nimic. Cifrele lipsă scriu „nemăsurat”, nu un
număr plauzibil. Ce e în tabel e citit din fișierul numit în dreptul rândului.
</div>

<h2 style="font-size:19px;margin:34px 0 8px">Tabelul, cu sursa fiecărui rând</h2>
<table>
<thead><tr><th>Server</th><th>Pornire</th><th>Intrați</th><th>Rămași</th><th>GC ms</th><th>Ține?</th><th>Sursă</th></tr></thead>
<tbody>
{''.join(trows)}
</tbody>
</table>

<div class="note">
<b>Paper nu e concurent, e plafon.</b> Paper nu poate încărca moduri Forge, deci
nu poate găzdui un server de roleplay cu modpack. Cifra lui arată cât costă
minim o lume 1.16.5 cu 30 de jucători fără moduri. Diferența dintre el și un
hibrid este prețul lipirii Forge de Bukkit — și exact pe ea o atacă Rust.
</div>

<div class="note">
<b>Rust nu e activ în niciun rând de aici.</b> Toate rândurile sunt „fără Rust”.
Modulul nostru încarcă biblioteca și rulează un autotest, dar singurul kernel
legat la o cale reală a serverului este AFK, iar boții care stau pe loc nu devin
AFK. Un rând „cu Rust” care ar apărea acum ar fi identic cu cel „fără”.
</div>
</main>
<footer><div class="wrap">
Sursa fiecărei cifre este în <code>bench/hold/</code>. Generat de
<code>bench/lineup/hold_page.py</code> din <code>bench/lineup/2026-12-08/raw.csv</code>.
Boții sunt mineflayer 4.20.1, nu un client scris de mână.
</div></footer>
</body>
</html>
"""
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}: {len(table)} rows, {len(have)} with collection data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
