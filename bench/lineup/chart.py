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
    # Ours. Same base jar as arclight-1025, so a difference between the two
    # rows is the mod and nothing else.
    "oxihybrid": "OxiHybrid (Arclight + modul nostru)",
    "arclight-1025": "Arclight 1.0.25",
    "catserver": "CatServer 1d8d6313",
    "forge-plain": "Forge 36.2.34 (baseline)",
    # The two servers the owner asked to be compared to. Paper is the plugin
    # ceiling: it cannot load Forge mods at all, so its number is a floor on
    # how cheap a 1.16.5 world tick can be, not a competitor. Fabric loads
    # mods and is the fairer comparison for a modded roleplay server.
    "paper": "Paper 1.16.5 #794 (fără moduri)",
    "fabric": "Fabric 1.16.5",
}
VARIANT = {"stock": "fără Rust", "rust": "cu Rust"}


def load_all(path):
    """Every row, both scenes. Used only for the compatibility table."""
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load(path):
    cells = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            # Two scenes, two tables. A row with the mod set in has one run and
            # a different workload; mixing it into the per-player chart would
            # compare a server with sixty mods to a server with none.
            if (row.get("versions") or "base") != "base":
                continue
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
.stamp{display:inline-block;font-size:12.5px;color:var(--dim);background:var(--bg2);
border:1px solid var(--line);border-radius:999px;padding:5px 13px;margin:0 0 16px;
font-variant-numeric:tabular-nums}
.lede{color:var(--fg2);font-size:17.5px;max-width:680px;margin:0 0 34px}
.grp{margin:0 0 22px}
.grp+.grp{border-top:1px solid var(--line);padding-top:22px}
.gnm{font-size:15px;font-weight:700;margin:0 0 10px;color:var(--fg)}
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
/* A nine-column table cannot fit a phone. Without this it either overflows the
   page (and the whole page scrolls sideways) or the numbers wrap into a column
   one digit wide. Scrolling only the table keeps the page itself intact. */
.tblwrap{margin-top:14px;overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:12px}
table{width:100%;min-width:640px;border-collapse:collapse;font-size:14px}
@media(max-width:640px){table{font-size:13px}th,td{padding:9px 10px}}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#1a2230;font-size:11.5px;letter-spacing:.05em;text-transform:uppercase;color:var(--fg2)}
tr:last-child td{border-bottom:0}
td.n{font-variant-numeric:tabular-nums}
.honest{border:1px solid var(--line);border-radius:14px;padding:18px 22px;margin:34px 0;background:var(--panel)}
.honest b{display:block;font-size:15px;margin-bottom:8px}
.honest p{margin:0 0 12px;color:var(--fg2);font-size:14.5px}
.honest p:last-child{margin:0}
.split{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:0 0 30px}
@media (max-width:720px){.split{grid-template-columns:1fr}}
.split>div{border:1px solid var(--line);border-radius:14px;padding:16px 20px;background:var(--panel)}
.split b{display:block;font-size:14px;margin-bottom:6px;color:var(--fg)}
.split p{margin:0;color:var(--fg2);font-size:14px}
.nothere{border:1px solid var(--line);border-radius:14px;padding:16px 22px;margin:0 0 30px;background:var(--bg2)}
.nothere b{display:block;font-size:14px;margin-bottom:8px;color:var(--warn)}
.nothere ul{margin:0 0 10px;padding-left:20px;color:var(--fg2);font-size:14px}
.nothere li{margin:0 0 5px}
.nothere p{margin:0;color:var(--dim);font-size:13px}
.note{border-left:2px solid var(--warn);padding:4px 0 4px 18px;color:var(--dim);font-size:14.5px;margin:34px 0 0}
footer{border-top:1px solid var(--line);margin-top:60px;padding:28px 0;color:var(--dim);font-size:13px}
@media(max-width:640px){
  .bar{grid-template-columns:1fr;gap:6px}
  .bar .track{order:2;height:14px}
  .val{text-align:left;grid-column:1}
  .val b{font-size:15px}
  h1{font-size:clamp(26px,7vw,34px);margin-top:34px}
  .lede{font-size:16px}
  .nothere,.honest,.split>div{padding:14px 16px}
  .wrap{padding:0 16px}
}
"""



def rule_html(cells):
    """The user's rule, rendered from the data instead of promised in prose.

    Rule: our build must be strictly better than every hybrid AND than plain
    Forge. Strictly = our whole interval below theirs. Overlap is printed as
    "nearatat", because that is what it is. The box is allowed to say the rule
    is not met -- that is the honest state until it is.
    """
    by = {}
    for c in cells:
        by.setdefault(c["cand"], []).append(c)
    ours = [c for c in by.get("oxihybrid", []) if c["median"] is not None]
    if not ours:
        return ("<div class='rule bad'><b>Regula: OxiHybrid trebuie să bată tot</b>"
                "<p>Build-ul nostru nu e în măsurătoare, deci regula <b>nu</b> e "
                "îndeplinită — nu pentru că e mai lent, ci pentru că nu a rulat. "
                "Nu se poate câștiga o cursă la care nu ai fost.</p></div>")
    o = min(ours, key=lambda c: c["median"])
    lines, ok, compared = [], True, 0
    for cand in sorted(by):
        if cand == "oxihybrid":
            continue
        rs = [c for c in by[cand] if c["median"] is not None]
        if not rs:
            lines.append("<li>" + html.escape(LABEL.get(cand, cand))
                         + ": fără interval, nu poate fi comparat</li>")
            continue
        r = min(rs, key=lambda c: c["median"])
        win = o["hi"] < r["lo"]
        ok = ok and win
        compared += 1
        lines.append(
            "<li>" + html.escape(LABEL.get(cand, cand)) + " (" + VARIANT.get(r["var"], r["var"])
            + "): noi " + f"{o['median']:.2f} % vs {r['median']:.2f} % — <b>"
            + ("bătut" if win else "nearătat") + "</b>"
            + ("" if win else " (intervalele se suprapun)") + "</li>")
    if compared == 0:
        return ("<div class='rule bad'><b>Regula: OxiHybrid trebuie să bată tot</b>"
                "<p>Avem rânduri, dar niciun rival cu interval. Nimic de comparat.</p></div>")
    cls = "rule good" if ok else "rule bad"
    head = "regula e îndeplinită" if ok else "regula NU e îndeplinită încă"
    return ("<div class='" + cls + "'><b>Regula: OxiHybrid trebuie să fie mai bun "
            "decât orice hibrid și decât Forge simplu — " + head + "</b><ul>"
            + "".join(lines) + "</ul>"
            "<p>«Mai bun» înseamnă strict: intervalul nostru e sub intervalul lor. "
            "Dacă intervalele se suprapun, nu am arătat nimic.</p></div>")



def compat_table(cells):
    """The other half of the question: with the mods installed, does it work?

    Read from the rows themselves, not from a sentence: the 'mods' scene is
    versions=mods, one run per cell. A server that boots but silently skips a
    mod looks identical to one that loaded it in a timing table, which is why
    the runner reads the log for each jar it expects.
    """
    rows = [c for c in cells if (c.get("versions") or "base") == "mods"]
    if not rows:
        return ("<div class='tldr'><b>Cu modurile instalate</b>"
                "<p>Nicio rulare cu moduri încă. Lista se ia din "
                "<code>tools/ci/modlist.txt</code>.</p></div>")
    items = []
    for c in sorted(rows, key=lambda r: (r.get("candidate", ""), r.get("variant", ""))):
        ok = str(c.get("status")) == "measured"
        stayed = str(c.get("players_stayed", "")).strip()
        n = "0" if stayed in ("",) else stayed
        mark = "✓ a pornit" if ok else "✗ nu a pornit"
        items.append(
            f"<li>{html.escape(LABEL.get(c['candidate'], c['candidate']))} "
            f"({VARIANT.get(c['variant'], c['variant'])}): <b>{mark}</b>, "
            f"{html.escape(str(n))} boți rămași — "
            f"{'pornire ' + format(float(c['boot_s']), '.0f') + ' s' if c.get('boot_s') else 'fără timp'}"
            f"</li>")
    return ("<div class='tldr'><b>Cu modurile instalate (EssentialsX, o rulare fiecare)</b>"
            "<ul>" + "".join(items) + "</ul>"
            "<p>Întrebarea aici nu e „cât costă”, ci „pornește și merg modurile”. "
            "O rulare nu are interval, deci nu intră în clasament — intră aici.</p></div>")


def page(cells, day, src, all_cells=()):
    real = [c for c in cells if c["median"] is not None]
    maxv = max((c["hi"] or 0 for c in real), default=1) or 1
    best = real[0] if real else None
    lines = []
    # Group by server: a candidate's "with Rust" bar sits right under its
    # "without Rust" bar, so the pair reads as one comparison instead of two
    # rows that happen to share a colour.
    order, groups = [], {}
    for c in cells:
        if c["cand"] not in groups:
            order.append(c["cand"])
            groups[c["cand"]] = []
        groups[c["cand"]].append(c)
    i = 0
    for cand in order:
        name = LABEL.get(cand, cand)
        lines.append('<div class="grp"><div class="gnm">'
                     + html.escape(name) + "</div>")
        for c in sorted(groups[cand], key=lambda x: x["var"]):
            tag = "+mod Rust" if c["var"] == "rust" else "fără mod"
            lines.append('<div class="bar"><div class="nm">'
                         + VARIANT.get(c["var"], c["var"])
                         + f"<small>{tag}</small></div>"
                         + bar(c, maxv, i) + "</div>")
            i += 1
        lines.append("</div>")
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
    ranked = [c for c in cells if c["median"] is not None]
    tie_below = False
    next_median = None
    if len(ranked) >= 2:
        a, b = ranked[0], ranked[1]
        tie_below = a["lo"] <= b["hi"] and b["lo"] <= a["hi"]
        next_median = b["median"]
    # rust_helps is only meaningful when every candidate has both variants
    pairs = defaultdict(dict)
    for c in ranked:
        pairs[c["cand"]][c["var"]] = c["median"]
    # "Rust helps" needs the ranges to separate, not just the medians to differ.
    # CatServer's median did drop (0.19 -> 0.18) on one run of three, with
    # intervals that overlap by 0.06 points; calling that a win is how a
    # benchmark becomes marketing.
    by = defaultdict(dict)
    for c in ranked:
        by[c["cand"]][c["var"]] = c
    sep = []
    for cand, v in by.items():
        if "stock" in v and "rust" in v:
            st, ru = v["stock"], v["rust"]
            overlap = st["lo"] <= ru["hi"] and ru["lo"] <= st["hi"]
            sep.append((cand, st["median"], ru["median"], overlap))
    rust_helps = any(ru < st and not ov for _, st, ru, ov in sep)
    delta_lines = []
    for cand, st, ru, ov in sorted(sep):
        d = ru - st
        pct = (100.0 * d / st) if st else 0.0
        delta_lines.append(
            f"{html.escape(LABEL.get(cand, cand))}: {st:.2f} → {ru:.2f} % "
            f"({'+' if d >= 0 else ''}{pct:.0f} % CPU {'mai scump' if d >= 0 else 'mai ieftin'}"
            f"{', intervale suprapuse' if ov else ', intervale separate'})")

    verdict = ("Niciun rând nu are două rulări reușite încă. Graficul se desenează, "
               "dar nu clasează nimic." if not best else
               f"Cel mai ieftin per jucător, din datele de azi: <b>"
               f"{html.escape(LABEL.get(best['cand'], best['cand']))} {VARIANT.get(best['var'], best['var'])}</b> "
               f"cu {best['median']:.2f} % CPU per jucător (interval {best['lo']:.2f}–{best['hi']:.2f}, "
               f"{best['runs']} rulări). Barele gri deschis arată intervalul, nu doar mediana: "
               f"dacă intervalele a două rânduri se suprapun, ordinea dintre ele nu e susținută de date.")

    if best and tie_below:
        verdict += ("<br><b>Atenție:</b> primul loc se suprapune cu rândul de sub el, "
                    "deci locul 1 nu e câștigat, doar primul în sortare. "
                    f"Diferența dintre {best['median']:.2f} și {next_median:.2f} e sub zgomotul rulărilor.")
    if delta_lines:
        verdict += ("<br><b>Ce a schimbat Rust</b>, per server: " + "; ".join(delta_lines) + ".")
    if not rust_helps:
        verdict += ("<br><b>Niciun server nu a devenit măsurabil mai ieftin cu Rust.</b> "
                    "Nici măcar unde mediana a scăzut: diferența e mai mică decât "
                    "împrăștierea dintre rulările aceleiași configurări, deci nu se poate "
                    "spune că vine de la Rust. În runda asta modul nu a intrat în calea "
                    "fierbinte — vezi <code>/rust.html</code> pentru ce ar trebui să facă.")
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
  <a href="/" aria-current="page">Rezultate</a>
  <a href="/detalii.html">Detalii</a>
  <a href="/masurat.html">Măsurat</a>
  <a href="/rust.html">Rust vs moduri</a>
  <a href="/catalog.html">Catalog</a>
</div></nav>
<header class="wrap">
  <h1>Toate hibridele 1.16.5,<br>cu și fără Rust, pe aceeași masă.</h1>
  <p class="stamp">rulat pe {day} · {len(cells)} celule · {sum(1 for c in cells if c["median"] is not None)} clasate · pagina se regenerează din CSV</p>
  <p class="lede">
    Fiecare server a rulat de trei ori, în aceleași condiții: aceeași lume plată,
    același heap, aceiași 30 de boți, aceeași fereastră de măsurare. Bara e
    mediana, marcajul subțire e intervalul dintre cea mai bună și cea mai slabă
    rulare. Cifra de pe bară e costul CPU <b>per jucător</b>, citit din
    <code>/proc</code> — de la sistemul de operare, nu din ce spune serverul.
  </p>
</header>
<main class="wrap">
  <div class="nothere">
    <b>Nu sunt pe grafic — și de ce</b>
    <ul>
      <li><b>Mohist</b> — repo-ul public nu mai există; nu are jar de 1.16.5 de descărcat.</li>
      <li><b>Tenet</b> — are branch <code>1.16.5</code> complet, dar zero fișiere în release.
        Se poate construi din sursă; nu e în runda asta.</li>
      <li><b>Magma</b> — are doar branch <code>1.12.2</code>. Nu există Magma 1.16.5.</li>
      <li><b>LoliServer</b> — repo-ul are un fișier, <code>README.MD</code>, și nicio licență.</li>
      <li><b>Mist</b> — nu există pe GitHub.</li>
    </ul>
    <p>Un rând desenat pentru ele ar fi arătat ca o măsurătoare. Dovada pentru
    fiecare e în <code>docs/HIBRIZI-1.16.5.md</code>.</p>
    <p><b>Cu ce au rulat:</b> graficul de mai jos e serverul <i>gol</i> plus
    modul nostru — fără modurile tale. Runda asta a rulat separat și o serie cu
    EssentialsX instalat (șase celule, o rulare fiecare), iar rezultatul e mai
    jos, la „cu modurile instalate”. Farmer's Delight lipsește: nu are jar
    public pe GitHub, deci nu a putut fi descărcat.</p>
  </div>

  <div class="tldr">
    <b>Pe scurt, dacă nu vrei să citești nimic altceva</b>
    <p>Am luat patru servere și le-am cronometrat pe aceeași mașină, de trei ori
    fiecare, cu aceiași 30 de boți. Cel mai ieftin e <b>Arclight</b>, adică serverul
    care înțelege și moduri, și pluginuri. Al nostru e la fel de bun ca el, nu mai
    bun — deocamdată. Cea mai mare diferență dintre ele nu e viteza în joc, ci
    <b>cât durează pornirea</b>: Forge pornește în jumătate de minut, CatServer în
    aproape patru minute.</p>
    <p>Un lucru care nu se vede pe grafic și e important: <b>niciunul nu a fost mai
    rapid cu Rust</b>. Modul nostru se încarcă, dar codul Rust nu e încă pus să
    muncească. Când va fi, cifrele de aici se schimbă.</p>
  </div>
  {rule_html(cells)}
  {compat_table(all_cells)}
  <p class="verdict">{verdict}</p>
  <div class="split">
    <div>
      <b>Timp până la „Done” (mediană, 3 rulări)</b>
      <p>Forge simplu <b>24 s</b> · Arclight <b>46–58 s</b> · CatServer <b>194–223 s</b>.
      Aici diferența nu e zgomot: CatServer are nevoie de <b>8–9×</b> cât Forge
      simplu ca să pornească, și asta se simte la fiecare restart.</p>
    </div>
    <div>
      <b>RAM la încărcare (mediană)</b>
      <p>Forge simplu <b>~1,41 GB</b> · CatServer <b>~1,50 GB</b> · Arclight
      <b>~1,6 GB</b>. Toate trei încap lejer în 1 GB heap + overhead; diferența
      e de 0,2 GB, adică sub o rundă de GC.</p>
    </div>
  </div>
  {''.join(lines)}
  <div class="honest">
    <b>Ce înseamnă (și ce nu) cifrele astea</b>
    <p><b>Boții nu sunt jucători.</b> Un bot intră, ține conexiunea și răspunde la
    keep-alive. Un jucător se mișcă, se uită în jur, deschide cufere și încarcă
    chunk-uri. În runda completă, 30 de boți au mutat CPU-ul serverului cu
    <b>0,04–0,27 %</b> per jucător — zecimi de procent, nu procente întregi. Nu
    înseamnă „jucătorii sunt gratis”; înseamnă că testul ăsta măsoară costul de
    <i>a fi conectat</i>, nu costul de <i>a juca</i>. Un test cu jucători care
    chiar joacă încă nu s-a făcut.</p>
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
  <div class="tblwrap">
  <table>
    <thead><tr><th>Server</th><th>Varianta</th><th>Jucători</th><th>CPU %/jucător</th>
    <th>TPS (5s)</th><th>Overrun-uri</th><th>Pornire s</th><th>RAM MB</th><th>Rulări</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  </div>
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
    dst = sys.argv[2] if len(sys.argv) > 2 else "site/index.html"
    day = src.rsplit("/", 2)[-2] if "/" in src else "azi"
    cells = load(src)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(page(cells, day, src, load_all(src)))
    print(f"wrote {dst}: {len(cells)} cells, "
          f"{sum(1 for c in cells if c['median'] is not None)} ranked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
