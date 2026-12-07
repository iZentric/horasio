#!/usr/bin/env bash
# One hybrid, one question: what does it cost with 30 players on it?
#
# WHAT IS MEASURED, AND WHY THESE FOUR NUMBERS
# --------------------------------------------
#   idle      -- server booted, nobody online, sampled for 20 s
#   loaded    -- 30 bots connected and holding, sampled for 40 s
#   per player -- (loaded - idle) / 30, CPU percent
#
# RSS and CPU seconds come from /proc, i.e. from the kernel, not from the
# server's own report. A server that says it is fine while burning a core is
# the exact failure this is meant to catch. "Did the bots stay" comes from the
# bots, not the server.
#
# WHAT IS NOT MEASURED
# --------------------
# TPS/MSPT as the server reports it: Paper forks have /tps, Arclight may not,
# CatServer has its own. Running a different command per candidate is not a
# benchmark. CPU per player is comparable across all of them; tick time is not
# collected here and the page says so.
#
# The runner has 2 cores. 30 bots cost CPU on the same machine as the server,
# so absolute percentages are pessimistic; the comparison between candidates
# is the point, and every candidate pays the same bot tax.
set -uo pipefail

JAR="${1:?usage: players_bench.sh <jar> <name> <port>}"
NAME="${2:?name}"
PORT="${3:?port}"
BOTS="${BOTS:-30}"
IDLE_SECS="${IDLE_SECS:-30}"
LOAD_SECS="${LOAD_SECS:-40}"
# A server that has just printed "Done (" is not idle: it is still generating
# spawn chunks, running its first garbage collections and compiling bytecode.
# The first run of this script sampled "idle" 0 s after Done and got 169.8 %
# CPU on an empty Arclight, then 34.5 % with 30 bots on it -- a negative cost
# per player, which is the signature of a measurement that started too early
# rather than of a server that gets faster with players.
SETTLE_SECS="${SETTLE_SECS:-90}"
OUT=".live/players"
DIR="srv-players/$NAME"
mkdir -p "$OUT" "$DIR/mods"
rm -rf "$DIR"; mkdir -p "$DIR/mods"

# A row that disappears is worse than a bad row: the matrix says nine
# configurations and the table shows four, with no way to tell whether the other
# five were never run or failed. So the file exists from the first second, in
# status=running, and is rewritten at the end. Anything that kills this script
# leaves a status= line behind instead of nothing.
write_status() {
  printf 'name=%s\nstatus=%s\nnote=%s\n' "$NAME" "$1" "${2:-}" > "$OUT/$NAME.txt"
}
mkdir -p "$OUT"
write_status running "started, no numbers yet"

echo "== $NAME"
[ -f "$JAR" ] || { echo "no jar at $JAR"; write_status failed "jar missing"; exit 1; }
cp "$JAR" "$DIR/server.jar"
if [ -n "${MODJAR:-}" ] && [ -f "${MODJAR:-}" ]; then
  cp "$MODJAR" "$DIR/mods/" && echo "mod: $(basename "$MODJAR")"
else
  echo "mod: none -- this run measures the hybrid alone"
fi

printf 'eula=true\n' > "$DIR/eula.txt"
cat > "$DIR/server.properties" <<EOF
server-port=$PORT
server-ip=
online-mode=false
level-type=FLAT
view-distance=6
max-players=60
spawn-protection=0
allow-nether=false
network-compression-threshold=256
EOF

( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC -jar server.jar nogui > boot.log 2>&1 ) &
JPID=$!

boot_start=$(date +%s)
for _ in $(seq 1 200); do
  grep -q 'Done (' "$DIR/boot.log" 2>/dev/null && break
  kill -0 "$JPID" 2>/dev/null || {
    echo "died during boot"; tail -15 "$DIR/boot.log"
    cp "$DIR/boot.log" "$OUT/$NAME-boot.log" 2>/dev/null || true
    write_status failed "server died during boot"
    exit 1
  }
  sleep 2
done
BOOT=$(( $(date +%s) - boot_start ))
echo "boot: ${BOOT}s"

HZ=$(getconf CLK_TCK)
cpu_ticks() { awk '{print $14+$15}' "/proc/$JPID/stat" 2>/dev/null || echo 0; }
rss_mb() { local k; k=$(awk '/VmRSS/{print $2}' "/proc/$JPID/status" 2>/dev/null || echo 0); echo $(( k / 1024 )); }
sample() { # sample <seconds> -> "cpu_pct rss_mb"
  local s="$1" c0 c1
  c0=$(cpu_ticks); local r; r=$(rss_mb); sleep "$s"; c1=$(cpu_ticks)
  awk -v d=$(( c1 - c0 )) -v h="$HZ" -v s="$s" -v m="$r" 'BEGIN{printf "%.1f %d", 100*d/h/s, m}'
}

echo "settling ${SETTLE_SECS}s before calling anything idle"
sleep "$SETTLE_SECS"
echo "idle: sampling ${IDLE_SECS}s"
read -r IDLE_CPU IDLE_RSS <<<"$(sample "$IDLE_SECS")"
echo "idle: cpu=${IDLE_CPU}% rss=${IDLE_RSS}MB"

echo "connecting $BOTS bots"
( cd "$DIR" && python3 ../../tools/ci/loadbot.py --port "$PORT" --count "$BOTS" \
    --seconds "$LOAD_SECS" --report "../../$OUT/$NAME-load.json" > "../../$OUT/$NAME-load.txt" 2>&1 ) &
BOTPID=$!
sleep 15   # joins, chunk streaming, the first burst of work

echo "loaded: sampling ${LOAD_SECS}s"
read -r LOAD_CPU LOAD_RSS <<<"$(sample "$LOAD_SECS")"
JOINED=$(python3 - "$OUT/$NAME-load.json" <<'PY'
import json,sys,os
try:
    d=json.load(open(sys.argv[1]))
    print(f"{d['joined']} {d['still_connected']} {d['join_seconds']}")
except Exception:
    print("0 0 0")
PY
)
read -r J STILL JSECS <<<"$JOINED"
echo "loaded: cpu=${LOAD_CPU}% rss=${LOAD_RSS}MB joined=$J stayed=$STILL"

wait $BOTPID 2>/dev/null
kill "$JPID" 2>/dev/null; sleep 4; kill -9 "$JPID" 2>/dev/null

PER=$(awk -v a="$LOAD_CPU" -v b="$IDLE_CPU" -v n="$J" \
  'BEGIN{ if (n>0) printf "%.2f", (a-b)/n; else print "0" }')
# A negative cost per player is not a result, it is a broken window. Say so
# instead of publishing it: the first run produced -4.51 % and would have gone
# on the page as a number.
if awk -v p="$PER" 'BEGIN{exit !(p < 0)}'; then
  echo "WARNING: loaded CPU is below idle CPU. The idle window was contaminated;"
  echo "         treat this run as unmeasured, not as a result."
  PER="unmeasured"
fi
cat > "$OUT/$NAME.txt" <<EOF
name=$NAME
status=measured
boot_seconds=$BOOT
bots_requested=$BOTS
bots_joined=$J
bots_stayed=$STILL
join_seconds=$JSECS
idle_cpu_pct=$IDLE_CPU
idle_rss_mb=$IDLE_RSS
loaded_cpu_pct=$LOAD_CPU
loaded_rss_mb=$LOAD_RSS
cpu_pct_per_player=$PER
ram_mb_idle_delta=$(( LOAD_RSS - IDLE_RSS ))
EOF
cat "$OUT/$NAME.txt"
