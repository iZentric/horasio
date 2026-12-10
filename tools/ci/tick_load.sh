#!/usr/bin/env bash
# MSPT under REAL tick load, with ZERO players.
#
# Every measurement in this project has needed players, and every player has
# needed the bots, and the bots do not survive Forge login. So there has never
# been a tick number. This is the way out: drive the server from its own
# console. A console command runs on the server thread exactly like a player
# action, so /fill, /summon and /forceload produce the same tick work -- block
# updates, entity ticking, chunk loading -- without a single connection.
#
# WHAT IT MEASURES: the server's own "Mean tick time" line, which it prints
# every 5 seconds. That is MSPT as the server itself computes it, not a
# stopwatch around a process.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
AREA="${AREA:-$HOME/oxi-load-$STAMP}"
JAR="${JAR:-mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar}"
PORT="${PORT:-25581}"
HEAP="${HEAP:-4G}"
DUR="${DUR:-180}"
WITH_JAR="${WITH_JAR:-yes}"
RAPORT="bench/live/load-$STAMP.txt"
mkdir -p "$AREA" bench/live

say(){ echo "$@" | tee -a "$RAPORT"; }

say "== tick load, no players =="
say "stamp: $STAMP  port: $PORT  jar: $WITH_JAR  durata: ${DUR}s"

# launcher
L=""
for c in "$ROOT"/srv/mf/arclight/server.jar "$HOME"/servers/*/arclight*.jar; do
  [ -f "$c" ] && { L="$c"; break; }
done
if [ -z "$L" ]; then
  L="$AREA/server.jar"
  [ -f "$L" ] || curl -fsSL --retry 3 --max-time 600 -o "$L" \
    "https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar" \
    || { say "ESEC: lansatorul nu s-a descarcat"; exit 1; }
fi
say "lansator: $(basename "$L")"

D="$AREA/srv"
rm -rf "$D"; mkdir -p "$D/mods"
cp -f "$L" "$D/server.jar"
echo "eula=true" > "$D/eula.txt"
{
  echo "level-name=load-world"
  echo "online-mode=false"
  echo "server-port=$PORT"
  echo "server-ip=127.0.0.1"
  echo "max-players=0"
  echo "spawn-protection=0"
  echo "view-distance=8"
  echo "simulation-distance=8"
  echo "level-type=minecraft\\:flat"
  echo 'generator-settings={"layers":[{"block":"minecraft:bedrock","height":1}],"biome":"minecraft:plains"}'
  echo "sync-chunk-writes=false"
  echo "network-compression-threshold=256"
} > "$D/server.properties"

# the pack's mods, if the owner's dir is given: same server he runs
if [ -n "${MODS_FROM:-}" ] && [ -d "${MODS_FROM:-}" ]; then
  cp -f "$MODS_FROM"/*.jar "$D/mods/" 2>/dev/null
  say "moduri: $(ls -1 "$D/mods" | wc -l) din $MODS_FROM"
fi
if [ "$WITH_JAR" = "yes" ]; then
  [ -f "$JAR" ] || { say "ESEC: jar-ul nostru lipseste: $JAR"; exit 1; }
  cp -f "$JAR" "$D/mods/oxihybrid-core.jar"
  say "jar OxiHybrid: $(ls -l "$JAR" | awk '{print $5}') bytes"
else
  say "jar OxiHybrid: NU (rulare de control)"
fi

# A FIFO IS THE CONSOLE. Without it there is no way to send a command to a
# server started by a script, and without commands there is no load.
FIFO="$AREA/stdin"
mkfifo "$FIFO"
( cd "$D" && exec setsid java -Xms"${HEAP%G}G" -Xmx"$HEAP" -jar server.jar nogui \
    < "$FIFO" > "$D/stdout.log" 2>&1 ) &
PID=$!
exec 9>"$FIFO"   # keep the write end open, or the server sees EOF and stops

booted=0
for _ in $(seq 1 300); do
  grep -qa 'Done (' "$D/stdout.log" 2>/dev/null && { booted=1; break; }
  kill -0 "$PID" 2>/dev/null || break
  sleep 2
done
if [ "$booted" = 0 ]; then
  say "NU A BOOTAT. Ultimele linii:"
  tail -25 "$D/stdout.log" 2>/dev/null | sed 's/^/  /' | tee -a "$RAPORT"
  kill -- -"$PID" 2>/dev/null; exit 1
fi
say "boot: ok"

# ---- idle baseline: what the server costs doing nothing
sleep 60
idle=$(grep -a 'Overall: Mean tick time' "$D/stdout.log" | tail -1 | sed 's/.*Mean tick time: \([0-9.]*\) ms.*/\1/')
say "idle MSPT: ${idle:-?}"

# ---- the load. Console commands run on the server thread, exactly like a
# player's action, so this is tick work and not a simulation of one.
say "load: fill + summon + forceload (fara jucatori)"
for i in $(seq 0 15); do
  echo "fill $((i*16)) 1 $((i*16)) $((i*16+15)) 40 $((i*16+15)) minecraft:stone" >&9
  echo "fill $((i*16)) 41 0 $((i*16+15)) 44 200 minecraft:oak_leaves" >&9
done
for i in $(seq 1 400); do
  echo "summon minecraft:zombie $((i%64)) 5 $((i*3%64))" >&9
done
for i in $(seq -5 5); do
  echo "forceload add $((i*16)) $((i*16))" >&9
done
sleep 20
echo "save-all flush" >&9

# ---- sample for DUR seconds
say "eșantionez ${DUR}s..."
for _ in $(seq 1 $((DUR/5))); do sleep 5; done

tail -n 400 "$D/stdout.log" | grep -a 'Overall: Mean tick time' \
  | sed 's/.*Mean tick time: \([0-9.]*\) ms.*/\1/' | tail -n $((DUR/5)) > "$AREA/ticks.txt"
n=$(wc -l < "$AREA/ticks.txt")
if [ "$n" -gt 0 ]; then
  stats=$(python3 - "$AREA/ticks.txt" <<'PY'
import sys
v=sorted(float(x) for x in open(sys.argv[1]) if x.strip())
if not v: print("goale"); raise SystemExit
def p(q):
    i=min(len(v)-1,max(0,int(round(q*(len(v)-1)))))
    return v[i]
print(f"n={len(v)} p50={p(.5):.3f} p95={p(.95):.3f} max={v[-1]:.3f} mean={sum(v)/len(v):.3f}")
PY
)
  say "MSPT sub load: $stats"
  say "fișier brut: $AREA/ticks.txt"
else
  say "ATENTIE: serverul nu a tiparit linii 'Mean tick time' in fereastra"
fi

echo "stop" >&9
sleep 20
kill -- -"$PID" 2>/dev/null; kill -9 -- -"$PID" 2>/dev/null
exec 9>&-
say "oprit. logs: $D/stdout.log"
