#!/usr/bin/env bash
# What the tick actually spends its time on, with players on the server.
#
# WHY NOT jfr_profile.sh
# ----------------------
# That script records a server standing still. An idle server's hottest method
# is the netty selector waiting for a packet, and ranking that tells you nothing
# about a tick -- it tells you the server is waiting, which you knew.
#
# This boots the server, joins real bots (mineflayer with the Forge handshake,
# the same holder the capacity runs use), and records while they are connected.
# The profile is therefore of the workload the owner asked about: a modded
# hybrid with people on it.
#
# WHY JFR AND NOT async-profiler
# ------------------------------
# async-profiler needs no restart and is the better instrument, but it has to be
# downloaded at run time from a host this project can reach only through CI.
# JFR is already in the JVM, records allocations as well as CPU (jdk.ObjectAllocationSample
# and jdk.ObjectAllocationInNewTLAB), and rank_jfr.py already reads it.
# Allocations are the point here: the research says Rust wins on allocation and
# memory layout, not on tight maths loops, so the profile has to show both.
#
# USAGE
#   profile_under_load.sh <name> <players> <seconds> [heap] [jars-label]
#   jars: forge|arclight|catserver|oxihybrid|... see mf_hold.sh
set -uo pipefail
cd "$(dirname "$0")/../.."

NAME="${1:?usage: profile_under_load.sh NAME PLAYERS SECONDS}"
PLAYERS="${2:-60}"
SECS="${3:-90}"
HEAP="${4:-4G}"
JAR_KIND="${5:-catserver}"

# ABSOLUTE PATHS, because the server runs with `cd` into its own directory.
# The first run of this script passed a relative .jfr filename and JFR resolved
# it against the server's working directory, producing a path with
# bench/profile/catserver/bench/profile/ in it -- a directory that does not
# exist -- and the JVM refused to start at all. A missing recording should never
# be able to stop a server from booting.
ROOT="$(pwd)"
WORK="bench/profile/$NAME"
rm -rf "$WORK"; mkdir -p "$WORK/mods"
mkdir -p bench/profile
OUT="$ROOT/bench/profile/profile-$NAME-$(date -u +%Y%m%dT%H%M%SZ)"

say() { printf '%s\n' "$*" | tee -a "$WORK/RAPORT.txt"; }

say "profil sub sarcina: $NAME"
say "  jucători: $PLAYERS, durată: ${SECS}s, heap: $HEAP"

# --- the server ------------------------------------------------------------
ARCLIGHT="https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar"
CATSERVER="https://github.com/Luohuayu/CatServer/releases/download/23.05.26-1/CatServer-1.16.5-1d8d6313-server.jar"

case "$JAR_KIND" in
  catserver|oxihybrid)
    if [ ! -s catserver/server.jar ]; then
      mkdir -p catserver
      curl -fsSL --retry 3 -o catserver/server.jar "$CATSERVER" || { say "descărcare eșuată"; exit 1; }
    fi
    cp -f catserver/server.jar "$WORK/server.jar"
    ;;
  arclight*)
    curl -fsSL --retry 3 -o "$WORK/server.jar" "$ARCLIGHT" || { say "descărcare eșuată"; exit 1; }
    ;;
  *)
    say "jar necunoscut: $JAR_KIND"; exit 1 ;;
esac

# --- the mods (the owner's own pack, from the manifest) --------------------
if [ -d bench/lineup/modpack/mods ]; then
  n=0
  for m in bench/lineup/modpack/mods/*.jar; do
    [ -f "$m" ] && cp -f "$m" "$WORK/mods/" && n=$((n+1))
  done
  say "  moduri: $n"
else
  say "  ATENȚIE: bench/lineup/modpack/mods lipsește; se profilează un server gol"
fi

# STARLIGHT IS FETCHED BY fetch_server_mods.py INTO THE SAME DIRECTORY, so it is
# already in mods/ above. Reported here so the receipt says whether the profile
# was of a server with a rewritten light engine or of vanilla's.
if ls "$WORK/mods/" 2>/dev/null | grep -qi starlight; then
  say "  Starlight: DA (motor de lumină rescris)"
else
  say "  Starlight: NU"
fi

if [ "$JAR_KIND" = "oxihybrid" ] && [ -f lineup-modjar/oxihybrid-core.jar ]; then
  cp -f lineup-modjar/oxihybrid-core.jar "$WORK/mods/"
  say "  mod Rust: da"
fi

cat > "$WORK/eula.txt" <<< "eula=true"
cat > "$WORK/server.properties" <<'PROPS'
online-mode=false
max-players=400
spawn-protection=0
view-distance=8
simulation-distance=6
level-name=world
sync-chunk-writes=false
motd=oxihybrid profile
PROPS

# --- record ----------------------------------------------------------------
JFR="$OUT.jfr"
say "  JFR: $JFR"
say "  setări: profile (10 ms), plus ObjectAllocationSample"

# Pinning: the server gets half the cores and the bots the other half, for the
# same reason the capacity runs do -- a profile of a server fighting its own
# load generator is a profile of the fight.
ncpu=$(nproc 2>/dev/null || echo 1)
pin_server=""; pin_bots=""
if [ "$ncpu" -ge 4 ] && command -v taskset >/dev/null 2>&1; then
  half=$((ncpu / 2))
  pin_server="taskset -c 0-$((half - 1))"
  pin_bots="taskset -c $half-$((ncpu - 1))"
  say "  nuclee: server 0-$((half-1)), boți $half-$((ncpu-1))"
fi

( cd "$WORK" && exec $pin_server java \
    -Xms"$HEAP" -Xmx"$HEAP" -XX:+UseG1GC \
    -XX:StartFlightRecording="filename=$JFR,settings=profile,dumponexit=true" \
    -jar server.jar nogui > stdout.log 2>&1 ) &
SRV=$!

say "  se așteaptă 'Done ('"
booted=0
for _ in $(seq 1 300); do
  if grep -qa 'Done (' "$WORK/stdout.log" "$WORK/logs/latest.log" 2>/dev/null; then booted=1; break; fi
  kill -0 "$SRV" 2>/dev/null || { say "  serverul a murit la boot"; tail -8 "$WORK/stdout.log" | sed 's/^/    /' | tee -a "$WORK/RAPORT.txt"; exit 1; }
  sleep 2
done
[ "$booted" -eq 1 ] || { say "  nu a bootat în 10 min"; exit 1; }
say "  bootat"

# --- load ------------------------------------------------------------------
say "  boți: $PLAYERS"
( cd tools/ci/bot && NODE_PATH="${NODE_PATH:-}" $pin_bots node hold.js 127.0.0.1 25565 \
    "$PLAYERS" "$SECS" "prof" "" ) > "$WORK/hold.txt" 2>&1 &
BOTS=$!

sleep "$SECS"
wait "$BOTS" 2>/dev/null || true
grep -a '^VERDICT' "$WORK/hold.txt" | sed 's/^/  /' | tee -a "$WORK/RAPORT.txt"

# --- orderly stop, so the recording flushes --------------------------------
say "  oprire (recording-ul se scrie la ieșire)"
kill -TERM "$SRV" 2>/dev/null || true
for _ in $(seq 1 60); do kill -0 "$SRV" 2>/dev/null || break; sleep 2; done
kill -KILL "$SRV" 2>/dev/null || true

[ -s "$JFR" ] || { say "  FĂRĂ înregistrare la $JFR"; exit 1; }
say "  înregistrare: $(stat -c%s "$JFR") bytes"

# --- rank it ---------------------------------------------------------------
say ""
say "== top metode după timp propriu =="
if [ -f tools/ci/rank_jfr.py ]; then
  python3 tools/ci/rank_jfr.py "$JFR" 2>&1 | head -40 | tee -a "$WORK/RAPORT.txt"
else
  say "  rank_jfr.py lipsește"
fi

say ""
say "== alocări =="
python3 tools/ci/rank_jfr.py "$JFR" --mode alloc 2>&1 | head -25 | tee -a "$WORK/RAPORT.txt" \
  || say "  (rank_jfr.py nu are modul alloc -- vezi ce evenimente are)"
