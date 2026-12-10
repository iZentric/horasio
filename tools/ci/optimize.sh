#!/usr/bin/env bash
# MEASURED OPTIMISATION, NO PLAYERS, NO MODS, NO PLUGINS.
# =======================================================
# Every variant below changes ONE thing and is measured the same way:
#   boot time -> /forceload add 49 chunks -> 120 s idle -> read
#   "Mean tick time" plus CPU and RSS from /proc.
#
# Why forceload: a distantly loaded chunk forces real lighting, real entity
# ticking and real block updates. It is the only load this box can generate
# without players, and it is identical every run, which a boot-time number is
# not. If a variant wins here it wins because of the flag, not because of luck.
#
# The rule of gold: measure, and revert anything that does not improve.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="$ROOT/bench/lineup/srv-live"
JAR="${JAR:-$SRC/CatServer-1.16.5-1d8d6313-server.jar}"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
OUT="$ROOT/bench/live/opt-$STAMP.txt"
IDLE="${IDLE:-120}"
HEAP="${HEAP:-4G}"
RCON_PORT="${RCON_PORT:-25575}"
mkdir -p "$ROOT/bench/live"
say(){ echo "$@" | tee -a "$OUT"; }

say "== optimizare masurata, CatServer gol (0 moduri, 0 pluginuri, 0 jucatori)"
say "   $STAMP  heap: $HEAP  idle: ${IDLE}s  forceload: 49 chunk-uri"

# THE JAR IS NOT IN GIT. bench/lineup/srv-live/ is gitignored, so on a clean
# runner the first version of this exited in one second and the step still said
# 'success' because of continue-on-error. Fetch it here, and fail for real.
if [ ! -f "$JAR" ]; then
  say "jar-ul nu e pe disc -- il aduc"
  OUT="$ROOT/srv/jars" bash "$ROOT/tools/ci/fetch_servers.sh" catserver-1d8d6313 \
    2>&1 | tail -3 | sed 's/^/  /' | tee -a "$OUT"
  found="$(find "$ROOT/srv/jars" -maxdepth 1 -iname 'catserver*.jar' 2>/dev/null | head -1)"
  if [ -n "$found" ]; then
    mkdir -p "$SRC"; cp -f "$found" "$JAR"; say "  $(basename "$found") -> $(basename "$JAR")"
  fi
fi
[ -f "$JAR" ] || { say "ESEC: lipseste $JAR"; exit 2; }

# One clean directory per variant, seeded from the same world so the chunk
# work is identical. Without this the second variant generates different
# terrain and the comparison is against a different map.
WORLD_SEED="${WORLD_SEED:-1234567890}"

run_variant(){
  local name="$1"; shift
  local flags="$*"
  local d="$ROOT/bench/live/opt-run/$name"
  rm -rf "$d"; mkdir -p "$d/mods" "$d/plugins"
  cp "$JAR" "$d/server.jar"
  # the same ten config knobs for every variant, so only the flags differ
  cat > "$d/server.properties" <<EOF
online-mode=false
level-seed=$WORLD_SEED
level-type=default
enable-rcon=true
rcon.port=$RCON_PORT
rcon.password=optpass
broadcast-rcon-to-ops=false
view-distance=${VIEW_DIST:-8}
simulation-distance=${SIM_DIST:-6}
network-compression-threshold=${COMPRESSION:-256}
sync-chunk-writes=${SYNC_WRITES:-false}
max-tick-time=-1
spawn-protection=0
max-players=400
EOF
  cat > "$d/eula.txt" <<EOF
eula=true
EOF
  # shellcheck disable=SC2086
  ( cd "$d" && exec setsid nohup java -Xms"${HEAP}" -Xmx"$HEAP" $flags \
      -Dterminal.jline=false -Dterminal.ansi=false -jar server.jar nogui ) \
      > "$d/boot.log" 2>&1 &
  local pid=$! t0=$SECONDS
  # wait for "Done (" -- that is the same instant every time
  for _ in $(seq 1 300); do
    if grep -qa "Done (" "$d/boot.log" 2>/dev/null; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then
      say "  $name: NU A BOOTAT"; tail -8 "$d/boot.log" | sed 's/^/    /' | tee -a "$OUT"
      return 1
    fi
    sleep 1
  done
  local boot=$((SECONDS - t0))
  if ! grep -qa "Done (" "$d/boot.log" 2>/dev/null; then
    say "  $name: boot > ${boot}s, abandonat"
    kill -9 "$pid" 2>/dev/null; return 1
  fi
  # real load: 49 chunks, a 7x7 square around spawn
  python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON_PORT" optpass \
    "forceload add -48 -48 48 48" "save-off" "save-all flush" >/dev/null 2>&1
  sleep "$IDLE"
  local tick cpu rss
  tick=$(grep -aoE "Mean tick time: [0-9.]+ ms" "$d/boot.log" | tail -1 | grep -oE "[0-9.]+")
  cpu=$(ps -o %cpu= -p "$pid" 2>/dev/null | tr -d ' ')
  rss=$(awk '/VmRSS/{print $2}' "/proc/$pid/status" 2>/dev/null)
  say "  $name: boot ${boot}s  tick ${tick:-?}ms  cpu ${cpu:-?}%  rss $(( ${rss:-0} / 1024 ))MB"
  echo "$name	$boot	${tick:-}	${cpu:-}	$(( ${rss:-0} / 1024 ))" >> "$ROOT/bench/live/opt-$STAMP.tsv"
  kill -9 "$pid" 2>/dev/null
  wait "$pid" 2>/dev/null
  sleep 3
}

AIKAR="-XX:+UnlockExperimentalVMOptions -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:+AlwaysPreTouch -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15 -XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC"

say ""
say "--- A: Aikar (referinta) ---"
run_variant aikar "$AIKAR"

say ""
say "--- B: Aikar + ZGC ---"
run_variant zgc "-XX:+UseZGC -XX:+ZGenerational -XX:+AlwaysPreTouch -XX:+DisableExplicitGC"

say ""
say "--- C: Aikar, view 6 / sim 4 (mai putin de incarcat) ---"
VIEW_DIST=6 SIM_DIST=4 run_variant aikar-view6 "$AIKAR"

say ""
say "--- D: Aikar fara AlwaysPreTouch (boot mai rapid?) ---"
run_variant no-pretouch "-XX:+UnlockExperimentalVMOptions -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15 -XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC"

say ""
say "================ REZULTAT ================"
if [ -f "$ROOT/bench/live/opt-$STAMP.tsv" ]; then
  printf "  %-14s %6s %10s %7s %7s\n" varianta boot tick cpu rss | tee -a "$OUT"
  while IFS=$'\t' read -r n b t c r; do
    printf "  %-14s %5ss %9sms %6s%% %6sMB\n" "$n" "$b" "$t" "$c" "$r" | tee -a "$OUT"
  done < "$ROOT/bench/live/opt-$STAMP.tsv"
  say ""
  say "  castigator = tick minim; la egalitate, boot."
fi
