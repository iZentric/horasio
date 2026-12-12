#!/usr/bin/env bash
# 24 DE ORE FĂRĂ RESTART.
# =======================
# Întrebarea nu e "cât de rapid bootează", e "cât de rapid e după 20 de ore".
# Un server care pornește în 140 s și are tick 10 ms la ora unu, dar 40 ms la ora
# douăzeci, nu e optimizat -- e amânat.
#
# Ce face:
#   1. pornește CatServer cu flag-urile câștigătoare (fără AlwaysPreTouch) și
#      -Xlog:gc ca fiecare pauză să fie scrisă
#   2. forceload pe 49 de chunk-uri, ca să fie load real fără jucători
#   3. la fiecare 10 minute: /forge tps + RSS + CPU + numărul de pauze GC
#   4. la sfârșit: o linie per eșantion, ca degradarea să se vadă în tabel
#
# Ce NU face: nu repornește serverul. Asta e tot testul.
#
# Oprirea: SOAK_HOURS=24. Pe runnerul self-hosted, un job de 24h are nevoie de
# timeout-minutes 1500 în workflow, altfel GitHub îl taie la 6 ore.
#
# DE CE ARE DOI BRAȚI — și asta e reparația care conta.
# ---------------------------------------------
# Prima versiune măsura un singur server: "tick 18 ms la ora 20". Cifra asta nu
# spune nimic, pentru că nu se compară cu nimic. Dacă vanilla face 19 ms la ora
# 20, atunci 18 e o îmbunătățire; dacă vanilla face 8, 18 e o regresie pe care
# un soak cu un singur braț ar fi raportat-o ca "funcționează".
#
# Regula proiectului e ca modul să fie mai ușor sau la fel de ușor ca vanilla
# fără el. Un soak nu poate verifica asta cu un braț. Așa că:
#   SOAK_ARM=mod      — cu modurile pe disc (implicit, comportamentul de dinainte)
#   SOAK_ARM=vanilla  — fără jarul nostru, cu același seed și același forceload
#
# Cele două rulări scriu în fișiere diferite și se compară cu
# tools/ci/soak_compare.py, care refuză să dea un verdict dacă eșantioanele nu
# acoperă aceleași ore. O comparație între ora 1 și ora 20 nu e o comparație.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# ARM is resolved BEFORE the filenames that use it -- $ARM expands at
# assignment time, so defining it later would have named both runs SOAK-.txt.
ARM="${SOAK_ARM:-mod}"
case "$ARM" in
  mod|vanilla) ;;
  *) echo "SOAK_ARM trebuie să fie 'mod' sau 'vanilla', nu '$ARM'" >&2; exit 4 ;;
esac

# Per-arm filenames. A shared SOAK-LAST.txt meant the second run silently
# overwrote the first, which is how a one-armed "comparison" gets published.
OUT="$ROOT/bench/live/SOAK-$ARM.txt"
TSV="$ROOT/bench/live/SOAK-$ARM.tsv"
HOURS="${SOAK_HOURS:-24}"
# A smoke run cannot ask for 0.05 hours: bash arithmetic is integer-only, and
# `$(( 0.05*3600 ))` is a syntax error, not 180 seconds. SOAK_SECONDS exists so
# a short run can be expressed in the unit that actually works, and a fractional
# HOURS is rejected with a message instead of dying at the deadline arithmetic
# three hundred lines later.
SECS="${SOAK_SECONDS:-}"
if [ -z "$SECS" ]; then
  case "$HOURS" in
    *.*|*,*)
      echo "SOAK_HOURS=$HOURS nu e intreg; foloseste SOAK_SECONDS=180 pentru o rulare scurta" >&2
      exit 4 ;;
  esac
  SECS=$(( HOURS * 3600 ))
fi
case "$SECS" in
  ''|*[!0-9]*) echo "SOAK_SECONDS trebuie sa fie un numar de secunde, nu '$SECS'" >&2; exit 4 ;;
esac
SAMPLE="${SOAK_SAMPLE:-600}"   # secunde între eșantioane
HEAP="${HEAP:-4G}"
PORT=25670
RCON=25580

say(){ echo "$@" | tee -a "$OUT"; }
: > "$OUT"; : > "$TSV"
say "== soak: ${HOURS}h fara restart, cu optimizarile noastre"
say "   $STAMP  heap $HEAP  esantion la ${SAMPLE}s  port $PORT"
say "   flag-uri: G1, fara AlwaysPreTouch, -Xlog:gc"

# --- java
JAVA_BIN="${JAVA_BIN:-}"
[ -z "$JAVA_BIN" ] && JAVA_BIN="$(command -v java 2>/dev/null)"
if [ -z "$JAVA_BIN" ]; then
  for c in "$HOME/.oxi-tools/jdk/bin/java" "$HOME"/.oxi-tools/jdk*/bin/java /usr/lib/jvm/*/bin/java; do
    [ -x "$c" ] && { JAVA_BIN="$c"; break; }
  done
fi
if [ -z "$JAVA_BIN" ] || [ ! -x "$JAVA_BIN" ]; then
  say "ESEC: java lipseste. Cautat: PATH, ~/.oxi-tools/jdk*/bin, /usr/lib/jvm/*/bin"
  say "  PATH=$PATH"
  say "  HOME=$HOME"
  exit 3
fi
say "   java: $JAVA_BIN"

# --- jar
JAR="$ROOT/bench/lineup/srv-live/CatServer-1.16.5-1d8d6313-server.jar"
if [ ! -f "$JAR" ]; then
  # bench/lineup/srv-live/ is gitignored, so on a clean runner the jar is not
  # there and has to be fetched. The fetch used to be silent (`>/dev/null
  # 2>&1`) and its failure used to surface as "ESEC: lipseste CatServer", which
  # reads like a missing file rather than a failed download.
  say "   jarul nu e pe disc, il aduc (fetch_servers catserver-1d8d6313)..."
  FETCH_LOG="$ROOT/bench/live/fetch-servers.log"
  mkdir -p "$(dirname "$FETCH_LOG")"
  OUT_TO="$ROOT/srv/jars" timeout 420 bash "$ROOT/tools/ci/fetch_servers.sh" catserver-1d8d6313 \
    > "$FETCH_LOG" 2>&1
  FRC=$?
  f="$(find "$ROOT/srv/jars" -maxdepth 1 -iname 'catserver*.jar' 2>/dev/null|head -1)"
  if [ -n "$f" ]; then
    mkdir -p "$(dirname "$JAR")"; cp -f "$f" "$JAR"
    say "   adus: $(basename "$f") ($(du -h "$JAR"|cut -f1))"
  else
    say "ESEC: nu am putut aduce CatServer (fetch rc=$FRC)."
    say "  Ultimele linii din $FETCH_LOG:"
    tail -8 "$FETCH_LOG" 2>/dev/null | sed 's/^/    /'
    say "  Fara jar nu exista boot, deci nu exista soak. Nu raportez cifre."
    exit 2
  fi
fi
[ -f "$JAR" ] || { say "ESEC: lipseste CatServer"; exit 2; }

D="$ROOT/bench/live/soak-run"
rm -rf "$D"; mkdir -p "$D/mods" "$D/plugins"
cp "$JAR" "$D/server.jar"
# modurile, daca sunt pe disc: testul e despre serverul owner-ului, nu despre unul gol
MODS=$(find "$ROOT/bench/lineup/srv-live/mods" -name '*.jar' 2>/dev/null | wc -l)
if [ "$MODS" -gt 0 ]; then
  cp "$ROOT"/bench/lineup/srv-live/mods/*.jar "$D/mods/" 2>/dev/null
  cp "$ROOT"/bench/lineup/srv-live/plugins/*.jar "$D/plugins/" 2>/dev/null
fi

# The vanilla arm removes ONLY our jar. Everything else -- the other mods, the
# plugins, the world, the seed, the forceload -- stays identical, because the
# question is "does OUR code cost anything", not "is a bare server faster than
# a modded one". Removing the whole lineup would answer a different question
# and would flatter us by comparison.
# THE MOD ARM WITHOUT THE MOD IS NOT THE MOD ARM.
# -----------------------------------------------
# Run 48970674709 printed "bratul MOD: 0 moduri, inclusiv al nostru" and then
# booted a server with no mod in it. Whatever that run measured, it was not
# "with our code". Building the jar here is the only way the arm means what its
# name says, and a failure to build is a finding, not a reason to continue.
if [ "$ARM" = "mod" ]; then
  if ! ls -1 "$D"/mods/oxihybrid*.jar >/dev/null 2>&1; then
    say "   jarul nostru nu e in lineup, il construiesc..."
    BUILD_LOG="$ROOT/bench/live/build-mod.log"
    mkdir -p "$(dirname "$BUILD_LOG")"
    if bash "$ROOT/tools/ci/build_mod.sh" > "$BUILD_LOG" 2>&1; then
      NEWJAR="$(find "$ROOT/mods/oxihybrid-core/build/libs" -name '*.jar' \
                ! -name '*sources*' ! -name '*javadoc*' 2>/dev/null | head -1)"
      if [ -n "$NEWJAR" ]; then
        cp -f "$NEWJAR" "$D/mods/"; say "   construit: $(basename "$NEWJAR")"
      else
        say "ESEC: build_mod.sh a reusit dar nu a produs niciun jar."
        exit 7
      fi
    else
      say "ESEC: build_mod.sh a esuat. Bratul 'mod' fara mod nu e bratul mod."
      tail -10 "$BUILD_LOG" 2>/dev/null | sed 's/^/    /'
      say "  (nici bratul vanilla nu poate rula fara jar de scos, deci comparatia"
      say "   nu exista. Ies fara cifre.)"
      exit 7
    fi
  fi
  say "   bratul MOD: $(ls -1 "$D/mods"/*.jar 2>/dev/null|wc -l) jar(uri), inclusiv al nostru"
fi

if [ "$ARM" = "vanilla" ]; then
  BEFORE=$(ls -1 "$D/mods" 2>/dev/null | wc -l)
  rm -f "$D"/mods/oxihybrid*.jar "$D"/mods/oxihybrid-core*.jar 2>/dev/null
  AFTER=$(ls -1 "$D/mods" 2>/dev/null | wc -l)
  if [ "$BEFORE" = "$AFTER" ]; then
    say "ESEC: bratul vanilla nu a gasit jarul nostru in $D/mods --"
    say "  un 'vanilla' fara jar de scos ar fi de fapt tot bratul mod, si"
    say "  comparatia ar iesi 0.00 ms diferenta, adica exact rezultatul care"
    say "  nu spune nimic. Fisiere prezente: $(ls -1 "$D/mods" 2>/dev/null|tr '\n' ' ')"
    exit 5
  fi
  say "   bratul VANILLA: scos $(ls -1 "$ROOT"/bench/lineup/srv-live/mods/oxihybrid*.jar 2>/dev/null|wc -l) jar(uri) de-al nostru, $AFTER moduri straine ramase"
fi
say "   moduri: $(ls -1 "$D/mods" | wc -l)   pluginuri: $(ls -1 "$D/plugins" | wc -l)"

cat > "$D/server.properties" <<EOF
online-mode=false
server-port=$PORT
enable-rcon=true
rcon.port=$RCON
rcon.password=soak
broadcast-rcon-to-ops=false
level-seed=1234567890
level-type=default
view-distance=8
simulation-distance=6
network-compression-threshold=256
sync-chunk-writes=false
max-tick-time=-1
spawn-protection=0
max-players=100
EOF
echo "eula=true" > "$D/eula.txt"

cd "$D" || exit 1
# THE JVM NEVER STARTED.
# ----------------------
# The first run of this script on a real machine exited with:
#
#   Error: VM option 'G1NewSizePercent' is experimental and must be enabled
#          via -XX:+UnlockExperimentalVMOptions.
#   Error: The unlock option must precede 'G1NewSizePercent'.
#   Could not create the Java Virtual Machine.
#
# So: zero samples, on every run, forever -- and the line "could not boot" was
# being read as a server problem rather than as flags that no JVM accepts.
# G1NewSizePercent / G1MaxNewSizePercent are experimental; without the unlock
# flag they are not "ignored", they abort the JVM before main().
#
# The unlock goes FIRST, because the JVM requires it to precede anything it
# unlocks ("The unlock option must precede ..."), and the flag list is checked
# after boot by grepping boot.log for the two known fatal lines -- a soak that
# cannot start must say so in one line, not after 400 retries.
JVM_FLAGS=(
  -XX:+UnlockExperimentalVMOptions
  -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200
  -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M
  -XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15
  -XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC
  -Xlog:gc*:file=gc.log:time,uptime,level,tags
)
# A flag set that is not accepted by this JVM is a finding, not an environment
# detail: the whole soak is invalid if the server was not running under the
# flags the A/B was supposed to hold constant.
if ! "$JAVA_BIN" "${JVM_FLAGS[@]}" -version >/dev/null 2>flagcheck.txt; then
  say "ESEC: JVM-ul refuza flag-urile de mai jos. Soak-ul nu poate rula."
  sed -n '1,6p' flagcheck.txt | sed 's/^/    /'
  say "  Flag-uri: ${JVM_FLAGS[*]}"
  exit 6
fi
say "   flag-uri acceptate de JVM (verificate inainte de boot)"

nohup "$JAVA_BIN" -Xms"$HEAP" -Xmx"$HEAP" "${JVM_FLAGS[@]}" \
  -jar server.jar nogui > boot.log 2>&1 &
SRV=$!
echo "$SRV" > pid.txt
cd - >/dev/null

say "   pid $SRV, bootez..."
for _ in $(seq 1 400); do
  grep -qa 'Done (' "$D/boot.log" 2>/dev/null && break
  kill -0 "$SRV" 2>/dev/null || { say "ESEC: nu a bootat"; tail -6 "$D/boot.log"|sed 's/^/    /'|tee -a "$OUT"; exit 1; }
  sleep 1
done
BOOT=$(grep -ao 'Done ([^)]*)' "$D/boot.log"|head -1)
say "   boot: $BOOT"

python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON" soak "forceload add -48 -48 48 48" >/dev/null 2>&1
say "   49 chunk-uri forceload. Incep esantioanele."

END=$(( $(date +%s) + SECS ))
N=0
FAILED=0
printf "min\tuptime_s\ttick_ms\trss_mb\tcpu_pct\tgc_pauses\tgc_ms\n" >> "$TSV"

while [ "$(date +%s)" -lt "$END" ]; do
  if ! kill -0 "$SRV" 2>/dev/null; then
    say "  MURIT dupa $((N*SAMPLE/60)) minute. Ultimele linii:"
    tail -8 "$D/boot.log" | sed 's/^/    /' | tee -a "$OUT"
    FAILED=1
    break
  fi
  N=$((N+1))
  UP=$(( $(date +%s) - END + SECS ))
  TICK=$(python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON" soak "forge tps" 2>/dev/null \
         | grep -oE "Mean tick time: [0-9.]+" | grep -oE "[0-9.]+" | head -1)
  RSS=$(awk '/VmRSS/{print int($2/1024)}' "/proc/$SRV/status" 2>/dev/null)
  CPU=$(ps -o %cpu= -p "$SRV" 2>/dev/null | tr -d ' ')
  # pauzele GC pana acum, din log
  GC=$(python3 "$ROOT/tools/ci/gc_parse.py" "$D/gc.log" --json 2>/dev/null)
  GP=$(echo "$GC" | grep -oE '"pauses": *[0-9]+' | grep -oE '[0-9]+')
  GM=$(echo "$GC" | grep -oE '"total_ms": *[0-9.]+' | grep -oE '[0-9.]+')
  printf "%d\t%s\t%s\t%s\t%s\t%s\t%s\n" $((N*SAMPLE/60)) "${UP}" "${TICK:-?}" "${RSS:-?}" "${CPU:-?}" "${GP:-0}" "${GM:-0}" >> "$TSV"
  say "  ora $((UP/3600))h$(( (UP%3600)/60 ))m  tick ${TICK:-?}ms  rss ${RSS:-?}MB  cpu ${CPU:-?}%  gc ${GP:-0} pauze/${GM:-0}ms"
  sleep "$SAMPLE"
done

# --- raportul final
say ""
say "================ SOAK ================"
say "  durata: $((N*SAMPLE/60)) minute, $(wc -l < "$TSV") esantioane"
python3 - "$TSV" "$OUT" <<'PY'
import sys
tsv, out = sys.argv[1], sys.argv[2]
rows = [l.split("\t") for l in open(tsv).read().strip().split("\n")[1:] if l.strip()]
rows = [r for r in rows if len(r) >= 7 and r[2] not in ("", "?")]
if not rows:
    print("  niciun esantion valid"); sys.exit(0)
def f(x):
    try: return float(x)
    except: return None
tick = [f(r[2]) for r in rows]; tick = [t for t in tick if t]
rss  = [f(r[3]) for r in rows]; rss  = [t for t in rss if t]
gcms = [f(r[6]) for r in rows]; gcms = [t for t in gcms if t]
lines = []
if tick:
    first, last = tick[0], tick[-1]
    lo, hi = min(tick), max(tick)
    lines.append(f"  tick: primul {first:.2f}ms  ultimul {last:.2f}ms  min {lo:.2f}  max {hi:.2f}")
    lines.append(f"  degradare: {100*(last-first)/first:+.1f}% fata de primul esantion")
if rss:
    lines.append(f"  rss: primul {rss[0]:.0f}MB  ultimul {rss[-1]:.0f}MB  max {max(rss):.0f}MB")
    if rss[0] > 0:
        lines.append(f"  crestere memorie: {100*(rss[-1]-rss[0])/rss[0]:+.1f}%")
if gcms:
    span = int(rows[-1][1]) if rows[-1][1].isdigit() else 0
    lines.append(f"  gc: {int(gcms[-1])} pauze, {gcms[-1]:.0f}ms total")
    if span > 0:
        lines.append(f"  fractiune din timp: {100*gcms[-1]/(span*1000):.2f}%")
for l in lines:
    print(l); open(out, "a").write(l + "\n")
PY
say ""
say "  esantioane: bench/live/SOAK-LAST.tsv"
# Si acum ziua: fara linia asta, rularea de 24h moare odata cu jobul si nu ai
# cu ce compara maine. Jurnalul nu rescrie nimic -- adauga.
say ""
say "-- jurnalul (ziua de azi langa ziua de ieri) --"
bash "$ROOT/tools/ci/soak_ledger.sh" 2>&1 | tee -a "$OUT" || true
say "  gc log:     bench/live/SOAK-GC.log"
cp "$D/gc.log" "$ROOT/bench/live/SOAK-GC.log" 2>/dev/null

kill -9 "$SRV" 2>/dev/null
# THE EXIT IS THE LAST STATEMENT AND NOTHING FOLLOWS IT.
# The first version ended with 'say' after a failed guard, and say returns 0 --
# so a script that could not find a JVM reported success to the runner, twice.
save=$?
[ -n "${FAILED:-}" ] && save=$FAILED
exit "$save"
