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
#   tick          -- how many times the server printed "Can't keep up" in the
#                    load window, i.e. how often a tick took over 50 ms. Spark
#                    would give TPS and a p95, but it is not downloadable from
#                    the runner and its console commands differ per candidate,
#                    so TPS stays "nemasurat" rather than guessed.
#   players       -- from the bots: requested, joined, still connected
#
# WHY THE OVERRUN COUNT
# ---------------------
# It is the one tick signal every Forge-family server emits, in the same words,
# without a plugin being installed. Its weakness is that it is a count of bad
# ticks, not a distribution: a server that is 45 ms everywhere and one that is
# 8 ms everywhere both print zero.
#
# Usage: lineup.sh <jar> <name> <variant> <rep> <port> [modjar]
set -uo pipefail

# THE MOD LIST, DOWNLOADED OR NOT AT ALL
# --------------------------------------
# tools/ci/modlist.txt is the user's list: one "url  <tab> filename" per line,
# '#' starts a comment. Nothing is vendored in the repo -- GitHub's terms do not
# allow redistributing mod jars, and a stale jar in a bench run is worse than a
# missing one. A download that fails is fatal here: a "mods" row measured with
# half the mods would be a number with no subject.
load_modlist() {
  local list="tools/ci/modlist.txt" target="$1" n=0
  [ -f "$list" ] || { echo "no modlist at $list"; return 1; }
  while IFS=$'\t' read -r url name kind; do
    case "$url" in ''|\#*) continue ;; esac
    case "$kind" in
      plugin) mkdir -p "$DIR/plugins"; target="$DIR/plugins" ;;
      mod|"") mkdir -p "$DIR/mods";   target="$DIR/mods" ;;
      *) fail "modlist: unknown kind '$kind' for $name" ;;
    esac
    [ -s "$target/$name" ] && { echo "have $name"; continue; }
    curl -fsSL --retry 3 --max-time 300 -o "$target/$name" "$url" \
      || fail "modlist: cannot download $name from $url"
    echo "got $name ($(stat -c%s "$target/$name") bytes)"
    n=$((n+1))
  done < "$list"
  echo "modlist: $n new file(s)"
}


JAR="${1:?jar}"; NAME="${2:?name}"; VARIANT="${3:?variant}"; REP="${4:?rep}"; PORT="${5:?port}"
MODJAR="${6:-}"
# VERSIONS names the mod set: "base" (nothing installed, the historical run) or
# "mods" (the user's list: Farmer's Delight + EssentialsX + our mod). A separate
# column, not a silent change, because the numbers are not comparable across it.
VERSIONS="${VERSIONS:-base}"
REGISTRY="${REGISTRY:-}"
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
  # No field here may contain a comma. The first version wrote "G1,jdk11" and
  # shifted every column after it by one: chart.py then read idle CPU (18.17)
  # as "cost per player" and the page would have said a server costs 18 % of a
  # core per player. The check at the bottom of this function is the guard.
  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
    "$DAY" "$NAME" "$VARIANT" "$REP" "${BOOT:-}" "${JVMNAME:-}" \
    "${P_REQ:-0}" "${P_JOIN:-0}" "${P_STAY:-0}" "${JOIN_S:-}" \
    "${IDLE_CPU:-}" "${LOAD_CPU:-}" "${PER:-}" "${IDLE_RSS:-}" "${LOAD_RSS:-}" \
    "${TPS5:-}" "${TPS1M:-}" "${P50:-}" "${OVERRUNS:-}" "$1" "$(printf '%s' "${2:-}" | tr ',' ';')" >> "$CSV"
  local n
  n=$(tail -1 "$CSV" | awk -F, '{print NF}')
  [ "$n" = "22" ] || { echo "FAILED: the CSV row has $n fields, expected 22"; exit 1; }
}

fail() {
  echo "FAILED: $1"
  emit failed "$1"
  cp "$DIR/boot.log" "$OUT/$NAME-$VARIANT-r$REP-boot.log" 2>/dev/null || true
  exit 1
}

[ -f "$JAR" ] || fail "jar missing: $JAR"
# Put the mod set in place BEFORE boot: Forge scans mods/ at startup and a jar
# dropped in afterwards is simply not loaded, which would produce a "mods" row
# that measured nothing.
if [ "$VERSIONS" = "mods" ]; then
  load_modlist "$DIR"
  [ -n "$REGISTRY" ] && cp "$REGISTRY" "$DIR/oxihybrid-registry.txt"
fi

if [ -n "${FORGE_HOME:-}" ]; then
  # Plain Forge: the installer produces a directory (libraries/ + a universal
  # jar + a launch script), not a single server jar. It is run in place, with
  # the same directory layout the installer made, so we never repackage
  # Mojang's files -- we run what the installer wrote.
  cp -r "$FORGE_HOME"/. "$DIR/"
  LAUNCH=""
  for cand in run.sh unix_args.txt forge-1.16.5-36.2.34.jar; do
    [ -e "$DIR/$cand" ] && LAUNCH="$cand" && break
  done
  [ -n "$LAUNCH" ] || fail "forge directory has no run.sh, args file or jar"
  echo "forge launch: $LAUNCH"
else
  cp "$JAR" "$DIR/server.jar"
fi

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
JVMNAME="G1-jdk11"   # no comma: this field lands in a CSV line

# Console through a FIFO, so spark can be asked a question mid-run and the
# answer lands in the same log as everything else.
mkfifo "$DIR/cmd" 2>/dev/null || true
if [ -n "${FORGE_HOME:-}" ]; then
  ( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC -jar "$LAUNCH" nogui \
      < cmd > boot.log 2>&1 ) &
else
  ( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC -jar server.jar nogui \
      < cmd > boot.log 2>&1 ) &
fi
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
# 30 bots cost about as much CPU as the server does, on the same two cores.
# Measured: 30 bots moved the server's own CPU by ~0.0-0.02 %. That is not
# "players are free"; it is "bots are not players" -- a bot joins, holds the
# socket and answers keep-alives, while a player sends movement, looks around,
# opens containers and loads chunks. The header of the results page says this.
python3 tools/ci/loadbot.py --port "$PORT" --count "$BOTS" --seconds 150 \
  --report "$OUT/$NAME-$VARIANT-r$REP-load.json" > "$OUT/$NAME-$VARIANT-r$REP-load.txt" 2>&1 &
BOTPID=$!
sleep 25

# spark is not consulted here, and the reason is written down rather than
# worked around: ci.lucko.me is unreachable from the runner network AND spark's
# console commands are registered by the plugin/mod build, which is not the
# same artefact on every candidate. What IS measured uniformly is whether the
# server itself complains about tick overrun ("Can't keep up"), and how many
# times -- a number every Forge-family server prints in the same words.
CANNOT_KEEPUP_BEFORE=$(grep -ac "Can.t keep up" "$DIR/boot.log" 2>/dev/null); CANNOT_KEEPUP_BEFORE=${CANNOT_KEEPUP_BEFORE:-0}
read -r LOAD_CPU LOAD_RSS <<<"$(sample 40)"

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

CANNOT_KEEPUP_AFTER=$(grep -ac "Can.t keep up" "$DIR/boot.log" 2>/dev/null); CANNOT_KEEPUP_AFTER=${CANNOT_KEEPUP_AFTER:-0}
OVERRUNS=$(( CANNOT_KEEPUP_AFTER - CANNOT_KEEPUP_BEFORE ))
TPS5=""; TPS1M=""; P50=""; P95=""

PER=$(awk -v a="$LOAD_CPU" -v b="$IDLE_CPU" -v n="$P_JOIN" 'BEGIN{ if (n>0) printf "%.2f", (a-b)/n; else print "" }')
if awk -v p="${PER:-0}" 'BEGIN{exit !(p+0 < 0)}'; then
  PER=""
  echo "WARNING: loaded CPU below idle CPU; window contaminated"
fi

kill "$JPID" 2>/dev/null; sleep 4; kill -9 "$JPID" 2>/dev/null
exec 9>&- 2>/dev/null || true

NOTE="tick: ${OVERRUNS} overruns during 40s load; TPS nemasurat"
# The boot log is evidence: the kernel-in-path check reads it to see whether the
# native library loaded AND whether a kernel was ever called. Without it the
# check could only say "no evidence", which is not the same as "ok".
cp "$DIR/boot.log" "$OUT/$NAME-$VARIANT-r$REP-boot.log" 2>/dev/null || true
emit measured "$NOTE"
echo "row: $NAME $VARIANT r$REP  boot=${BOOT}s  cpu/player=${PER:-nemasurat}  overruns=$OVERRUNS"
