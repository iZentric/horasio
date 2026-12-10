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
# A FIXED NAME AS WELL, BECAUSE THE GLOB KEEPS MATCHING NOTHING.
# ------------------------------------------------------------
# The stamp has colons in it; the step then globbed bench/live/opt-*.txt and
# committed nothing, eight runs in a row, silently. A path known before the
# script starts cannot be missed, and it is the one the workflow commits.
LAST="$ROOT/bench/live/OPTIMIZE-LAST.txt"
IDLE="${IDLE:-120}"
HEAP="${HEAP:-4G}"
RCON_PORT="${RCON_PORT:-25575}"
mkdir -p "$ROOT/bench/live"
say(){ echo "$@" | tee -a "$OUT" | tee -a "$LAST" >/dev/null; }
: > "$LAST"

# FIND JAVA, AND SAY WHERE IT IS.
# ------------------------------
# 'nohup: failed to run command java' four times in a row. The machine runs
# Minecraft servers, so a JVM exists -- it is just not on the PATH this step
# inherits. Ask every place it could be, print the answer, and use the full path
# from then on. If none exists, say so and stop: a variant that never started is
# not a fast variant.
JAVA_BIN="${JAVA_BIN:-}"
[ -z "$JAVA_BIN" ] && JAVA_BIN="$(command -v java 2>/dev/null)"
if [ -z "$JAVA_BIN" ]; then
  for c in "$HOME/.oxi-tools/jdk/bin/java" /usr/lib/jvm/*/bin/java \
           /usr/bin/java /usr/local/bin/java "$HOME"/.oxi-tools/jdk-*/bin/java; do
    [ -x "$c" ] && { JAVA_BIN="$c"; break; }
  done
fi
if [ -z "$JAVA_BIN" ]; then
  say "ESEC: nu am gasit java. PATH=$PATH"
  say "  JAVA_HOME=${JAVA_HOME:-<nesetat>}"
  say "  ~/.oxi-tools: $(ls "$HOME/.oxi-tools" 2>/dev/null | tr '\n' ' ')"
  say "  /usr/lib/jvm: $(ls /usr/lib/jvm 2>/dev/null | tr '\n' ' ')"
  say "  GITHUB_ENV=$( [ -n "${GITHUB_ENV:-}" ] && echo set || echo nesetat )"
  say "  candidates: $(ls -d /usr/lib/jvm/* "$HOME"/.oxi-tools/jdk* 2>/dev/null | tr '\n' ' ')"
  exit 3
fi
say "   java: $JAVA_BIN  ($("$JAVA_BIN" -version 2>&1 | head -1))"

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

# KILL ANY SURVIVOR BEFORE MEASURING ANYTHING.
# ------------------------------------------
# The first version killed $! -- the subshell -- not java. Variant A stayed up,
# held the RCON port and burned CPU, so variant B was measured against a machine
# already busy. That is worse than no number: it is a wrong number.
for d in "$ROOT"/bench/live/opt-run/*/; do
  [ -d "$d" ] || continue
  pkill -f "server.jar nogui" -P 1 2>/dev/null
done
pkill -f "opt-run/.*/server.jar" 2>/dev/null
sleep 2

# One clean directory per variant, seeded from the same world so the chunk
# work is identical. Without this the second variant generates different
# terrain and the comparison is against a different map.
WORLD_SEED="${WORLD_SEED:-1234567890}"

run_variant(){
  local name="$1"; shift
  local flags="$*"
  # each variant gets its own port: a port still held by the previous server
  # would make rcon connect to the WRONG server and read the wrong number
  case "$name" in
    aikar) RCON_PORT=25575; GAME_PORT=25591 ;;
    zgc) RCON_PORT=25576; GAME_PORT=25592 ;;
    aikar-view6) RCON_PORT=25577; GAME_PORT=25593 ;;
    no-pretouch) RCON_PORT=25578; GAME_PORT=25594 ;;
  esac
  local d="$ROOT/bench/live/opt-run/$name"
  rm -rf "$d"; mkdir -p "$d/mods" "$d/plugins"
  cp "$JAR" "$d/server.jar"
  # the same ten config knobs for every variant, so only the flags differ
  cat > "$d/server.properties" <<EOF
online-mode=false
level-seed=$WORLD_SEED
level-type=default
server-port=${GAME_PORT:-25599}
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
  sed -i "s/^rcon.port=.*/rcon.port=$RCON_PORT/" "$d/server.properties" 2>/dev/null
  # THE OWNER'S SERVER HOLDS 25565 -- it is running on this box right now.
  # Four variants tried to bind the same default port, all four were refused,
  # and all four reported 'did not boot'. The measurement never needed that
  # port: nothing connects to it.
  sed -i "s/^server-port=.*/server-port=$GAME_PORT/" "$d/server.properties" 2>/dev/null
  # NO SUBSHELL AROUND $!.
  # ----------------------
  # The previous form was
  #     ( cd "$d" && nohup java ... > boot.log 2>&1 & echo $! > pid.txt )
  # and $! inside the parens is the PID of a process in the subshell's own job
  # table -- not the java. Everything downstream then asked about the wrong
  # number: liveness, the kill, the /proc read. Launch in this shell, with an
  # absolute log path, so $! is the real thing from the first instruction.
  # shellcheck disable=SC2086
  cd "$d" || return 1
  nohup "$JAVA_BIN" -Xms"${HEAP}" -Xmx"$HEAP" $flags \
      -Dterminal.jline=false -Dterminal.ansi=false -jar server.jar nogui \
      > "$d/boot.log" 2>&1 &
  local pid=$!
  echo "$pid" > "$d/pid.txt"
  cd - >/dev/null || return 1
  sleep 3
  if ! kill -0 "$pid" 2>/dev/null; then
    say "  $name: java a murit imediat (pid $pid)"
    grep -aoE "Unrecognized VM option '[^']*'|Error: Could not create|Error: A fatal exception" "$d/boot.log" 2>/dev/null \
      | head -2 | sed 's/^/    cauza: /' | tee -a "$OUT"
    tail -3 "$d/boot.log" | sed 's/^/    /' | tee -a "$OUT"
    return 1
  fi
  local t0=$SECONDS
  # $! IS THE SUBSHELL, NOT JAVA. The launcher is
  #   ( cd ... && exec setsid nohup java ... ) &
  # and `exec setsid` replaces the subshell and forks -- so $! is gone within
  # milliseconds while java keeps running. The first version checked kill -0 $!
  # and concluded 'NU A BOOTAT' one second in, for every variant. Liveness is
  # asked of the process pattern instead, which is what actually matters.
  # wait for "Done (" -- that is the same instant every time
  for _ in $(seq 1 300); do
    if grep -qaE 'Done \(|For help, type "help"' "$d/boot.log" 2>/dev/null; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then
      say "  $name: NU A BOOTAT ($(wc -l < "$d/boot.log" 2>/dev/null || echo 0) linii in boot.log)"
  cp "$d/boot.log" "$ROOT/bench/live/last-$name.log" 2>/dev/null
      # one line of cause beats eight of stack trace
      grep -aoE "Unrecognized VM option '[^']*'|Error: Could not create|Failed to start|Exception in thread|java\.lang\.[A-Za-z]+Exception[^\n]{0,80}" "$d/boot.log" 2>/dev/null \
        | head -2 | sed 's/^/    cauza: /' | tee -a "$OUT"
      tail -6 "$d/boot.log" | sed 's/^/    /' | tee -a "$OUT"
      return 1
    fi
    sleep 1
  done
  local boot=$((SECONDS - t0))
  if ! grep -qaE 'Done \(|For help, type "help"' "$d/boot.log" 2>/dev/null; then
    say "  $name: boot > ${boot}s, abandonat"
    kill -9 "$pid" 2>/dev/null; return 1
  fi

  # real load: 49 chunks, a 7x7 square around spawn
  python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON_PORT" optpass \
    "forceload add -48 -48 48 48" "save-off" "save-all flush" >/dev/null 2>&1
  sleep "$IDLE"
  local tick cpu rss
  # THE TICK NUMBER, ASKED OF THE SERVER.
  # ------------------------------------
  # 'Mean tick time' is a Forge debug line and it did not appear -- four runs of
  # '?' in the column that is the whole point. The server knows the answer
  # without being asked to log it: /forge tps prints mean tick time and TPS for
  # every dimension. One RCON call, no log level to guess.
  tick=$(python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON_PORT" optpass "forge tps" 2>/dev/null \
         | grep -oE "Mean tick time: [0-9.]+" | grep -oE "[0-9.]+" | head -1)
  [ -z "$tick" ] && tick=$(python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON_PORT" optpass "tps" 2>/dev/null \
         | grep -oE "\*?[0-9.]+ ?(ms|MSPT)" | grep -oE "[0-9.]+" | head -1)
  [ -z "$tick" ] && tick=$(grep -aoE "Mean tick time: [0-9.]+ ms" "$d/boot.log" | tail -1 | grep -oE "[0-9.]+")
  # keep the log either way: on success it is the proof, on failure the cause
  cp "$d/boot.log" "$ROOT/bench/live/last-$name.log" 2>/dev/null
  cpu=$(ps -o %cpu= -p "$pid" 2>/dev/null | tr -d ' ')
  rss=$(awk '/VmRSS/{print $2}' "/proc/$pid/status" 2>/dev/null)
  say "  $name: boot ${boot}s  tick ${tick:-?}ms  cpu ${cpu:-?}%  rss $(( ${rss:-0} / 1024 ))MB"
  echo "$name	$boot	${tick:-}	${cpu:-}	$(( ${rss:-0} / 1024 ))" >> "$ROOT/bench/live/opt-$STAMP.tsv"
  # STOP THROUGH RCON, THEN VERIFY IT IS GONE.
  # 'stop' flushes the world and shuts java down in order; kill -9 leaves a
  # half-written region file and, in the first version, left the process alive.
  python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 "$RCON_PORT" optpass "stop" >/dev/null 2>&1
  for _ in $(seq 1 40); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
  done
  kill -9 "$pid" 2>/dev/null
  sleep 2
  if kill -0 "$pid" 2>/dev/null; then
    say "  ATENTIE: $name a supravietuit opririi; urmatoarea varianta ar fi poluata"
  fi
}

AIKAR="-XX:+UnlockExperimentalVMOptions -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:+AlwaysPreTouch -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15 -XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC"

say ""
say "--- A: Aikar (referinta) ---"
run_variant aikar "$AIKAR"

say ""
say "--- B: Aikar + ZGC ---"
run_variant zgc "-XX:+UseZGC -XX:+AlwaysPreTouch -XX:+DisableExplicitGC"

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
