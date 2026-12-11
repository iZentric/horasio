#!/usr/bin/env bash
# ZIUA. CIFRELE. ACEEAȘI SCARĂ.
# =============================
# Întrebarea nu e "cum a mers azi", e "merge mai bine decât ieri?".
# Un soak de 24h îți spune cum s-a comportat o rulare. Nu-ți spune nimic dacă
# nu ai cu ce o compara -- și dacă scara se schimbă de la o rulare la alta
# (boți 60 azi, 20 mâine), comparația minte: scăderea vine din încărcare, nu
# din cod, și te feliciți pentru o regresie.
#
# Ce face:
#   1. ia bench/live/SOAK-LAST.tsv (ce a măsurat soak.sh) -- ultima rulare
#   2. calculează o singură linie de sinteză
#   3. o adaugă la bench/history/runs.tsv -- și NU rescrie ce s-a scris ieri
#   4. tipărește ziua de azi lângă ziua de ieri, pe aceeași scară
#
# Ce NU face: nu compară rulări fără să spună pe ce scară au rulat. Când scara
# diferă, o spune și refuză verdictul, în loc să dea un procent care sună bine.
#
# Rulare:
#   bash tools/ci/soak_ledger.sh            # adaugă rularea de acum
#   bash tools/ci/soak_ledger.sh --show     # doar arată jurnalul
#   bash tools/ci/soak_ledger.sh --verify   # verifică ce a scris, fără să scrie
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HIST="$ROOT/bench/history"
LEDGER="$HIST/runs.tsv"
SRC="$ROOT/bench/live/SOAK-LAST.tsv"

mkdir -p "$HIST"

# Coloanele. Ordinea de aici E ordinea scrisă de extract_run() și citită de
# show_ledger(). Numărul lor se verifică mai jos, în --verify, pentru că o
# defazare de o coloană nu se vede pe ecran -- doar în cifre.
header='data_utc	commit	ore	esantioane	tick_prim_ms	tick_ultim_ms	tick_max_ms	panta_pct	rss_prim_mb	rss_ult_mb	rss_panta_pct	gc_pauze	gc_ms	gc_pct_timp	scara'

say(){ printf '%s\n' "$*"; }

# ---------------------------------------------------------------- citirea
# O rulare fără eșantioane valide nu e o rulare: nu inventez zerouri.
extract_run() {
  [ -s "$SRC" ] || { say "  lipseste $SRC -- nu am ce inregistra"; return 1; }
  python3 - "$SRC" <<'PY'
import sys
rows = [l.split("\t") for l in open(sys.argv[1]).read().strip().split("\n")[1:] if l.strip()]
def num(x):
    try: return float(x)
    except: return None
rows = [r for r in rows if len(r) >= 7]
tick = [(r[2], num(r[2])) for r in rows]
tick = [(m, t) for m, t in tick if t is not None]
rss  = [num(r[3]) for r in rows]; rss  = [x for x in rss if x is not None]
gcms = [num(r[6]) for r in rows]; gcms = [x for x in gcms if x is not None]
gcp  = [num(r[5]) for r in rows]; gcp  = [x for x in gcp if x is not None]
if not tick:
    print("  niciun esantion de tick valid"); sys.exit(1)
span_min = max((num(r[0]) or 0) for r in rows)
first, last = tick[0][1], tick[-1][1]
hi = max(t for _, t in tick)
panta = 100.0 * (last - first) / first if first else 0.0
rss_p = 100.0 * (rss[-1] - rss[0]) / rss[0] if len(rss) > 1 and rss[0] else 0.0
gc_pct = 100.0 * gcms[-1] / (span_min * 60 * 1000) if gcms and span_min else 0.0
# ordinea, exact ca headerul dupa data_utc/commit:
# ore esantioane tick_prim tick_ultim tick_max panta rss_prim rss_ult
# rss_panta gc_pauze gc_ms gc_pct_timp scara
print("\t".join([
    f"{int(span_min / 60)}h",
    str(len(rows)),
    f"{first:.2f}", f"{last:.2f}", f"{hi:.2f}", f"{panta:+.1f}",
    f"{rss[0]:.0f}" if rss else "",
    f"{rss[-1]:.0f}" if len(rss) > 1 else "",
    f"{rss_p:+.1f}" if len(rss) > 1 else "",
    f"{int(gcp[-1])}" if gcp else "0",
    f"{gcms[-1]:.0f}" if gcms else "0",
    f"{gc_pct:.2f}",
    f"{len(rows)}esant",
]))
PY
}

# ---------------------------------------------------------------- scrierea
add_run() {
  line="$(extract_run)" || return 1
  [ -n "$line" ] || { say "  rularea nu a produs o linie"; return 1; }
  if [ ! -s "$LEDGER" ]; then
    printf '%s\n' "$header" > "$LEDGER"
  fi
  sha="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo "?")"
  printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$sha" "$line" >> "$LEDGER"
  say "  inregistrat: $(date -u +%Y-%m-%d)  $sha  $line"
}

# ---------------------------------------------------------------- citirea înapoi
# Aici e rostul întregului fișier: ziua de azi, lângă ziua de ieri.
show_ledger() {
  [ -s "$LEDGER" ] || { say "  jurnalul e gol -- nicio rulare inca"; return 0; }
  python3 - "$LEDGER" <<'PY'
import sys
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip()]
head, data = rows[0], rows[1:]
cols = ["data", "commit", "ore", "tick_prim", "tick_ultim", "panta", "rss_ultim", "gc_%"]
print("  " + " ".join(f"{h:>12}" for h in cols))
for r in data[-10:]:
    d = dict(zip(head, r + [""] * (len(head) - len(r))))
    def g(k, suf=""):
        v = d.get(k, "")
        return (v + suf) if v else ""
    print("  " + " ".join(f"{v:>12}" for v in [
        (d.get("data_utc") or "")[:10], d.get("commit", ""), d.get("ore", ""),
        g("tick_prim_ms"), g("tick_ultim_ms"), g("panta_pct", "%"),
        g("rss_ult_mb", "M"), g("gc_pct_timp", "%"),
    ]))
if len(data) < 2:
    print("\n  o singura rulare: nu exista inca o zi cu care sa compari.")
    print("  cand apare a doua, comparatia e automata -- si numai daca scara e aceeasi.")
    sys.exit(0)

a, b = data[-2], data[-1]
da, db = dict(zip(head, a)), dict(zip(head, b))
if da.get("esantioane") != db.get("esantioane") or da.get("ore") != db.get("ore"):
    print(f"\n  SCARA DIFERITA: {da.get('ore')}/{da.get('esantioane')} esantioane"
          f"  vs  {db.get('ore')}/{db.get('esantioane')} esantioane.")
    print("  Nu dau verdict. O comparatie intre rulari de lungimi diferite masoara")
    print("  incarcarea, nu codul. Ruleaza din nou la aceeasi lungime.")
    sys.exit(0)

def f(d, k):
    try: return float(d.get(k) or 0)
    except: return 0.0
pt = f(db, "panta_pct") - f(da, "panta_pct")
pr = f(db, "rss_panta_pct") - f(da, "rss_panta_pct")
def verdict(x, tol=0.5):
    return "MAI BINE" if x < -tol else "MAI RAU" if x > tol else "la fel"
print("\n  fata de rularea dinainte:")
print(f"    panta tick: {f(da,'panta_pct'):+.1f}% -> {f(db,'panta_pct'):+.1f}%"
      f"  ({pt:+.1f} puncte, {verdict(pt)})")
print(f"    panta rss:  {f(da,'rss_panta_pct'):+.1f}% -> {f(db,'rss_panta_pct'):+.1f}%"
      f"  ({pr:+.1f} puncte, {verdict(pr)})")
PY
}

# ---------------------------------------------------------------- verificarea
# Un jurnal în care nu am încredere e mai rău decât niciunul.
verify_ledger() {
  fail=0
  [ -s "$LEDGER" ] || { say "  FAIL: jurnalul nu exista"; return 1; }
  python3 - "$LEDGER" <<'PY' || fail=1
import sys
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip()]
head = rows[0]
bad = [(i + 2, len(r), len(head)) for i, r in enumerate(rows[1:]) if len(r) != len(head)]
if bad:
    for i, got, want in bad[:5]:
        print(f"  FAIL: randul {i} are {got} coloane, headerul are {want}")
    sys.exit(1)
print(f"  OK: {len(rows)-1} rulari, {len(head)} coloane fiecare")
PY
  if grep -qE '\t[+-]?(nan|inf|None)' "$LEDGER" 2>/dev/null; then
    say "  FAIL: panta nan/inf/None in jurnal"; fail=1
  fi
  # fiecare rulare trebuie sa aiba un commit, altfel nu stii ce cod a produs cifrele
  python3 - "$LEDGER" <<'PY' || fail=1
import sys
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip()]
head = rows[0]
ci = head.index("commit")
missing = [i + 2 for i, r in enumerate(rows[1:]) if len(r) > ci and not r[ci]]
if missing:
    print(f"  FAIL: randuri fara commit: {missing[:5]}")
    sys.exit(1)
print("  OK: fiecare rulare are commit")
PY
  say "  verificat: $LEDGER"
  return "$fail"
}

case "${1:-}" in
  --show)   show_ledger ;;
  --verify) verify_ledger ;;
  "")       add_run && say "" && show_ledger ;;
  *)        say "  folosire: $0 [--show|--verify]"; exit 2 ;;
esac
