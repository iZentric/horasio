#!/usr/bin/env bash
# One candidate, one variant (stock or +Rust), one repetition: boot it, load it
# with bots, and write a row of numbers that a chart can trust.
#
# WHAT MAKES A ROW COMPARABLE
# ---------------------------
# Every candidate gets the same world (flat, seed 0), the same view distance,
# the same heap, the same JVM flags, the same bot count, the same bot code, the
# same warm-up and the same sampling window. Anything that differs is written in
# the row, so a reader can see it instead of assuming it.
#
# WHAT IS MEASURED, AND WHERE IT COMES FROM
# -----------------------------------------
#   boot          -- wall clock from process start to "Done (" in the log
#   idle/load cpu -- /proc/<pid>/stat utime+stime, i.e. the kernel's number,
#                    not the server's opinion of itself
#   idle/load rss -- /proc/<pid>/status VmRSS
#   tick          -- spark's own report, polled through the server console:
#                    TPS and the tick duration spark measures. Absent spark,
#                    the row says "nemasurat" instead of inventing a number.
#   players       -- from the bots: requested, joined, still connected
#
# WHY SPARK AND NOT "Can't keep up"
# ---------------------------------
# Vanilla Forge never prints tick time, Paper forks print it only when behind,
# and "it did not complain" is not a measurement. spark is a mod that answers
# the same question on every one of these jars, in the same units.
#
# Usage: lineup.sh <jar> <name> <variant> <rep> <port> [modjar]
set -uo pipefail

JAR="${1:?jar}"; NAME="${2:?name}"; VARIANT="${3:?variant}"; REP="${4:?rep}"; PORT="${5:?port}"
MODJAR="${6:-}"
DAY="${DAY:-$(date -u +%Y-%m-%d)}"
OUT="bench/lineup/$DAY"
DIR="srv-lineup/$NAME-$VARIANT-$REP"
mkdir -p "$OUT" "$DIR/mods" "$DIR/plugins"

# One file per cell. Eighteen jobs in parallel cannot append to one CSV on one
# branch without losing rows to rebase conflicts; bench/lineup/merge_rows.py
# builds the CSV from these afterwards.
CSV="$OUT/$NAME-$VARIANT-r$REP.row.csv"
: > "$CSV"

emit() { # emit status note
  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
    "$DAY" "$NAME" "$VARIANT" "$REP" "${BOOT:-}" "${JVMNAME:-}" \
    "${P_REQ:-0}" "${P_JOIN:-0}" "${P_STAY:-0}" "${JOIN_S:-}" \
    "${IDLE_CPU:-}" "${LOAD_CPU:-}" "${PER:-}" "${IDLE_RSS:-}" "${LOAD_RSS:-}" \
    "${TPS5:-}" "${TPS1M:-}" "${P50:-}" "${P95:-}" "$1" "${2:-}" >> "$CSV"
}

fail() {
  echo "FAILED: $1"
  emit failed "$1"
  cp "$DIR/boot.log" "$OUT/$NAME-$VARIANT-r$REP-boot.log" 2>/dev/null || true
  exit 1
}

[ -f "$JAR" ] || fail "jar missing: $JAR"
cp "$JAR" "$DIR/server.jar"

# The same mod jar on every candidate that has a mods/ directory: that is the
# whole premise -- one optimisation, applied to every hybrid, measured by the
# same rule. `stock` means the same jar WITHOUT it, nothing else changes.
if [ "$VARIANT" = "rust" ]; then
  [ -n "$MODJAR" ] && [ -f "$MODJAR" ] || fail "no mod jar for the rust variant"
  cp "$MODJAR" "$DIR/mods/"
fi

printf 'eula=true\n' > "$DIR/eula.txt"
cat > "$DIR/server.properties" <<EOF
server-port=$PORT
server-ip=
online-mode=false
level-type=FLAT
level-seed=0
view-distance=6
max-players=60
spawn-protection=0
allow-nether=false
network-compression-threshold=256
enable-command-block=false
EOF

# spark: the only profiler that answers on all of these jars. Downloaded, not
# vendored -- it is GPL-3.0 and we run it as a tool, we do not ship it.
if [ -f "jars/spark.jar" ]; then
  cp jars/spark.jar "$DIR/mods/" 2>/dev/null || true
  cp jars/spark.jar "$DIR/plugins/" 2>/dev/null || true
fi

JVMODS="-XX:+UseG1GC -XX:+UnlockExperimentalVMOptions"
JVMNAME="G1,jdk11"

# Console through a FIFO, so spark can be asked a question mid-run and the
# answer lands in the same log as everything else.
mkfifo "$DIR/cmd" 2>/dev/null || true
( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC -jar server.jar nogui \
    < cmd > boot.log 2>&1 ) &
JPID=$!
exec 9> "$DIR/cmd"

boot_start=$(date +%s)
for _ in $(seq 1 240); do
  grep -q 'Done (' "$DIR/boot.log" 2>/dev/null && break
  kill -0 "$JPID" 2>/dev/null || fail "died during boot"
  sleep 2
done
grep -q 'Done (' "$DIR/boot.log" || fail "never reached Done"
BOOT=$(( $(date +%s) - boot_start ))
echo "boot: ${BOOT}s"

HZ=$(getconf CLK_TCK)
cpu_ticks() { awk '{print $14+$15}' "/proc/$JPID/stat" 2>/dev/null || echo 0; }
rss_mb() { local k; k=$(awk '/VmRSS/{print $2}' "/proc/$JPID/status" 2>/dev/null || echo 0); echo $(( k / 1024 )); }
sample() { local s="$1" c0 c1 r; c0=$(cpu_ticks); r=$(rss_mb); sleep "$s"; c1=$(cpu_ticks)
  awk -v d=$(( c1 - c0 )) -v h="$HZ" -v s="$s" -v m="$r" 'BEGIN{printf "%.2f %d", 100*d/h/s, m}'; }

echo "settling 90s"
sleep 90
read -r IDLE_CPU IDLE_RSS <<<"$(sample 30)"
echo "idle: cpu=${IDLE_CPU}% rss=${IDLE_RSS}MB"

BOTS="${BOTS:-30}"
python3 tools/ci/loadbot.py --port "$PORT" --count "$BOTS" --seconds 150 \
  --report "$OUT/$NAME-$VARIANT-r$REP-load.json" > "$OUT/$NAME-$VARIANT-r$REP-load.txt" 2>&1 &
BOTPID=$!
sleep 20

# Ask spark for tick numbers three times during the load, keep the last answer.
TPS_REPORT="$DIR/spark.txt"
: > "$TPS_REPORT"
for _ in 1 2 3; do
  echo "spark tps" >&9
  sleep 12
done
read -r LOAD_CPU LOAD_RSS <<<"$(sample 40)"
grep -aA6 -i 'TPS from last' "$DIR/boot.log" > "$TPS_REPORT" 2>/dev/null || true

P_REQ=$BOTS
wait $BOTPID 2>/dev/null
read -r P_JOIN P_STAY JOIN_S <<<"$(python3 - "$OUT/$NAME-$VARIANT-r$REP-load.json" <<'PY'
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    print(d.get("joined",0), d.get("still_connected",0), d.get("join_seconds",0))
except Exception:
    print("0 0 0")
PY
)"

# spark prints: "TPS from last 5s, 10s, 1m, 5m, 15m: 19.9, 19.9, 20.0, 20.0, 20.0"
TPS_LINE=$(grep -a 'TPS from last' "$DIR/boot.log" | tail -1)
TPS5=""; TPS1M=""
if [ -n "$TPS_LINE" ]; then
  TPS5=$(echo "$TPS_LINE" | sed -n 's/.*: *\([0-9.]*\).*/\1/p')
  TPS1M=$(echo "$TPS_LINE" | sed -n 's/.*: *[0-9.]*, *[0-9.]*, *\([0-9.]*\).*/\1/p')
fi

# Tick duration: spark reports per-tick times in its tps output on some
# versions, in "spark health" in others. If neither is present, say so.
P50=""; P95=""
MSPT_LINE=$(grep -a 'Tick durations' "$DIR/boot.log" | tail -1)
if [ -n "$MSPT_LINE" ]; then
  P50=$(echo "$MSPT_LINE" | sed -n 's/.*median *\([0-9.]*\).*/\1/p')
  P95=$(echo "$MSPT_LINE" | sed -n 's/.*95th percentile *\([0-9.]*\).*/\1/p')
fi

PER=$(awk -v a="$LOAD_CPU" -v b="$IDLE_CPU" -v n="$P_JOIN" 'BEGIN{ if (n>0) printf "%.2f", (a-b)/n; else print "" }')
if awk -v p="${PER:-0}" 'BEGIN{exit !(p+0 < 0)}'; then
  PER=""
  echo "WARNING: loaded CPU below idle CPU; window contaminated"
fi

kill "$JPID" 2>/dev/null; sleep 4; kill -9 "$JPID" 2>/dev/null
exec 9>&- 2>/dev/null || true

NOTE=""
[ -z "$TPS5" ] && NOTE="spark did not answer; tick=ne masurat"
emit measured "$NOTE"
echo "row: $NAME $VARIANT r$REP  boot=${BOOT}s  cpu/player=${PER:-nemasurat}  tps5=${TPS5:--}  p95=${P95:--}"
