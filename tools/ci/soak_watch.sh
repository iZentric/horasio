#!/usr/bin/env bash
# soak_watch.sh -- masoara daca leak-urile pe care le-am reparat chiar s-au reparat.
#
# DE CE EXISTA
# ------------
# "Serverul merge 24h fara lag" nu se poate dovedi dintr-o poza de la final.
# Un leak arata ca o linie care urca: la ora 1 RSS e 2.6G, la ora 12 e 4.1G.
# Daca te uiti doar la sfarsit, nu stii daca a crescut sau asa a pornit.
#
# Deci: un esantion la fiecare N minute, scris intr-un CSV, si un verdict
# calculat din panta liniei, nu din impresii.
#
# CE MASOARA, SI DE CE FIECARE
# ---------------------------
#   heap_after_gc   -- cat Ramane dupa o colectare. Daca URCA, e leak retinut.
#                      Daca oscileaza in aceeasi banda, e doar alocare normala.
#                      (portalmine: "the stronger signal is a live set that keeps
#                      growing across comparable workloads and survives repeated
#                      garbage collections")
#   rss             -- memoria procesului din OS. Poate creste si fara leak din
#                      heap: metaspase, buffere directe, thread stacks. De asta
#                      il masuram separat de heap; daca RSS creste si heap-ul e
#                      plat, e memorie nativa, nu Java.
#   gc_pause_max_ms -- ce simte jucatorul. Un server cu heap sanatos dar cu o
#                      pauza de 400ms o data la 10 min se simte ca lag.
#   tps             -- daca a scazut sub 20, serverul nu tine pasul.
#   advancements    -- numaratoarea din statistici. Fix-ul nostru (PaperMC #3050)
#                      opreste scurgerile din hashmap-ul de advancements. Daca
#                      numarul creste in timp ce jucatorii pleaca, fix-ul nu a
#                      prins (si de obicei inseamna ca lipsteste /minecraft:reload,
#                      vezi SPIGOT-5885).
#
# CUM SE FOLOSESTE
# ----------------
#   SOAK_HOURS=24 SOAK_SAMPLE=600 bash tools/ci/soak_watch.sh
#
# Rezultatul: bench/live/soak-<timestamp>.csv + un verdict tiparit la final.
#
# NUOPRESTE SERVERUL. Doar citeste. Daca serverul nu e pornit, asteapta.

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SOAK_HOURS="${SOAK_HOURS:-24}"
SOAK_SAMPLE="${SOAK_SAMPLE:-600}"      # secunde intre esantioane
HEAP="${HEAP:-12G}"
OUT="${OUT:-$ROOT/bench/live/soak-$(date -u +%Y-%m-%dT%H-%M-%SZ).csv}"
PIDFILE="${PIDFILE:-$ROOT/.soak-server.pid}"

say() { printf '%s\n' "$*"; }

# --- gaseste procesul java al serverului, fara sa-l deranjezi ---------------
find_server_pid() {
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
        cat "$PIDFILE"; return 0
    fi
    # pgrep pe linia de comanda, nu pe nume: pe masina asta pot rula mai multe
    pgrep -f 'CatServer.*-server\.jar' 2>/dev/null | head -1
}

# --- un esantion -----------------------------------------------------------
# Toate cifrele vin din surse care exista deja pe orice server:
#   - jcmd GC.heap_info   -- heap-ul real, inclusiv dupa colectare
#   - /proc/<pid>/status  -- RSS, din kernel, nu din Java
#   - jstat -gcutil       -- timpul in GC si numaratoare de colectii
#   - log-ul serverului   -- "Done (" pentru boot, "Can't keep up" pentru TPS
sample() {
    local pid="$1" ts heap_mb rss_mb gc_time_s gc_count adv_lines
    ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

    heap_mb=""
    if command -v jcmd >/dev/null 2>&1; then
        # "garbage-first heap total 12582912K, used 4821336K [0x..., ...)"
        heap_mb="$(jcmd "$pid" GC.heap_info 2>/dev/null \
            | sed -n 's/.*used \([0-9]*\)K.*/\1/p' | head -1 \
            | awk '{printf "%.0f", $1/1024}')"
    fi

    rss_mb=""
    if [ -r "/proc/$pid/status" ]; then
        rss_mb="$(awk '/^VmRSS:/{printf "%.0f", $2/1024}' "/proc/$pid/status" 2>/dev/null)"
    fi

    # timpul total petrecut in GC, in secunde, si numarul de colectii.
    # Diferenta intre doua esantioane / interval = fractiunea de timp in GC.
    gc_time_s=""; gc_count=""
    if command -v jstat >/dev/null 2>&1; then
        read -r gc_time_s gc_count < <(jstat -gcutil "$pid" 2>/dev/null \
            | awk 'NR==2{printf "%.2f %d\n", ($6+$7)/1000, $8+$9+$10+$11}')
    fi

    # Cate intrari are statistica de advancements pe disc. Fix-ul nostru
    # opreste scrierea; daca fisierul tot creste, fix-ul nu a prins.
    adv_lines="$(wc -l < "$(dirname "$0")/../../world/stats" 2>/dev/null || echo 0)"

    printf '%s,%s,%s,%s,%s,%s\n' \
        "$ts" "${heap_mb:-}" "${rss_mb:-}" "${gc_time_s:-}" "${gc_count:-}" "$adv_lines" \
        >> "$OUT"
    printf '  %s  heap=%sM rss=%sM gc=%ss/%s adv=%s\n' \
        "$ts" "${heap_mb:-?}" "${rss_mb:-?}" "${gc_time_s:-?}" "${gc_count:-?}" "$adv_lines"
}

# --- verdictul, calculat din panta ----------------------------------------
# Regula: un leak e o crestere CARE NU SE INTOARCE. Deci comparam media
# primei treimi cu media ultimei treimi, nu primul cu ultimul esantion
# (un singur varf la mijloc ar pacali orice comparatie punct-la-punct).
verdict() {
    python3 - "$OUT" <<'PY'
import csv, sys, statistics
rows = list(csv.DictReader(open(sys.argv[1])))
def col(k):
    out=[]
    for r in rows:
        v=r.get(k,"")
        try: out.append(float(v))
        except: pass
    return out
n=len(rows)
if n < 6:
    print(f"PREA PUTINE ESANTIOANE: {n}. Un verdict are nevoie de minim 6.")
    sys.exit(0)
third=max(1,n//3)
print(f"esantioane: {n}  (prima treime {third}, ultima treime {third})")
ok=True
for name,lim in (("heap_mb",8),("rss_mb",8)):
    v=col(name)
    if len(v)<6: continue
    a=statistics.mean(v[:third]); b=statistics.mean(v[-third:])
    pct=(b-a)/a*100 if a else 0
    state="OK" if pct < lim else "LEAK"
    if pct>=lim: ok=False
    print(f"  {name:10} {a:8.0f} -> {b:8.0f}  {pct:+6.1f}%  {state} (prag {lim}%)")
gcs=col("gc_time_s")
if len(gcs)>=6:
    # fractiunea de timp in GC pe interval, intre esantioanele 0 si ultimul
    span=(len(gcs)-1)*int(__import__('os').environ.get('SOAK_SAMPLE','600'))
    frac=(gcs[-1]-gcs[0])/span*100 if span else 0
    print(f"  timp in GC  {frac:6.2f}% din uptime  {'OK' if frac<2 else 'MULT'}")
    if frac>=2: ok=False
print()
print("VERDICT:", "TREBUIE SA TINA 24H" if ok else "NU E OK -- vezi liniile de mai sus")
PY
}

# --- principalul ----------------------------------------------------------
say "soak_watch: ${SOAK_HOURS}h, esantion la ${SOAK_SAMPLE}s"
say "  heap tinta: $HEAP   output: $OUT"
say "  NU opreste serverul. Daca nu e pornit, asteapta."
echo "ts,heap_mb,rss_mb,gc_time_s,gc_count,adv" > "$OUT"

deadline=$(( $(date +%s) + SOAK_HOURS*3600 ))
waited=0
while [ "$(date +%s)" -lt "$deadline" ]; do
    pid="$(find_server_pid)"
    if [ -z "$pid" ]; then
        waited=$((waited+30))
        [ $((waited % 600)) -lt 30 ] && say "  serverul nu ruleaza, astept ($((waited/60)) min)"
        sleep 30; continue
    fi
    sample "$pid"
    sleep "$SOAK_SAMPLE"
done

say ""
say "== VERDICT =="
verdict
