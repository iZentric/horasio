#!/usr/bin/env bash
# The actual server, on the actual port, with an actual world.
#
# WHAT THIS REPLACES
# ------------------
# Everything so far answered the server list. The owner got the login refusal
# text, which proves the network path works end to end -- and then asked for a
# server they can play on tonight. This is that: a real JVM, a real world, real
# plugins, on the port ufw already allows.
#
# WHY ARCLIGHT FIRST, PAPER SECOND, VANILLA THIRD
# ----------------------------------------------
# Arclight is the hybrid (Forge mods + Bukkit plugins). Paper is Bukkit only.
# Vanilla is neither. The order is "as hybrid as possible, as long as it boots" --
# a server that loads plugins is worth more than one that loads mods and crashes.
set -uo pipefail

PORT="${PORT:-25574}"
HEAP="${HEAP:-1500M}"
MINUTES="${MINUTES:-240}"
JAVA="${JAVA:-java}"
mkdir -p server .live

log() { echo "$(date -u +%H:%M:%SZ) $*" | tee -a ".live/server-$PORT.log"; }

fetch() {  # fetch <url> <dest>
  local url="$1" dest="$2" i
  for i in 1 2 3; do
    curl -fL --retry 2 --max-time 240 -o "$dest" "$url" && \
      python3 -c "import sys;sys.exit(0 if open('$dest','rb').read(2)==b'PK' else 1)" && return 0
    log "download failed (attempt $i): $url"
    rm -f "$dest"
    sleep 5
  done
  return 1
}

# 1. the jar
JAR=""
if [ -z "${SKIP_ARCLIGHT:-}" ]; then
  if fetch "https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar" server/arclight.jar; then
    JAR=server/arclight.jar
    log "arclight 1.16.5-1.0.25 downloaded"
  fi
fi

if [ -z "$JAR" ]; then
  BUILD=$(curl -fsSL --max-time 60 "https://api.papermc.io/v2/projects/paper/versions/1.16.5" \
          | python3 -c 'import json,sys;print(json.load(sys.stdin)["builds"][-1])' 2>/dev/null)
  if [ -n "${BUILD:-}" ] && fetch "https://api.papermc.io/v2/projects/paper/versions/1.16.5/builds/$BUILD/downloads/paper-1.16.5-$BUILD.jar" server/paper.jar; then
    JAR=server/paper.jar
    log "paper 1.16.5 build $BUILD downloaded"
  fi
fi

if [ -z "$JAR" ]; then
  log "no bukkit server available, falling back to vanilla (no plugins)"
  if fetch "https://piston-data.mojang.com/v1/objects/1b557e7b033b583cd96abb775cf9e79bcd4eb11b/server.jar" server/vanilla.jar; then
    JAR=server/vanilla.jar
  fi
fi

if [ -z "$JAR" ]; then
  log "FATAL: no jar could be downloaded"
  echo "state=no-jar" > .live/server.txt
  exit 1
fi
echo "jar=$JAR" > .live/server.txt

# 1b. the ping responder from earlier runs may still hold the port, in its own
# session. A healthy-looking status reply from THAT process is how a dead server
# keeps looking alive.
if command -v fuser >/dev/null 2>&1; then
  OLD=$(fuser -n tcp "$PORT" 2>/dev/null | tr -d ' ')
  [ -n "$OLD" ] && { log "port $PORT held by pid $OLD, killing it"; kill -9 $OLD 2>/dev/null; sleep 2; }
else
  pkill -f "fake_server.py" 2>/dev/null || true
  pkill -f "mc_status.py" 2>/dev/null || true
  sleep 2
fi

# 2. config: a world somebody can actually stand in
# Arclight launches with --gameDir . and the jar path relative to the CALLER, so
# its working directory is the repository root, not server/. Writing eula.txt
# inside server/ produced "You need to agree to the EULA" and a dead JVM.
# Both places, because which one a given server reads is not worth guessing on a
# fourth run.
echo "eula=true" > eula.txt
echo "eula=true" > server/eula.txt
cd server
cat > server.properties <<PROPS
server-port=$PORT
server-ip=
online-mode=false
level-name=world
level-type=DEFAULT
generate-structures=true
spawn-protection=0
view-distance=6
simulation-distance=4
max-players=20
motd=OxiHybrid 1.16.5 - server real
difficulty=normal
gamemode=survival
allow-nether=true
enable-command-block=true
PROPS
# server.properties must also exist where the JVM looks.
cp server.properties ../server.properties 2>/dev/null || true
cd ..

# 3. boot, and hold
log "booting $JAR on $PORT with -Xmx$HEAP"
# gameDir is the parent of the jar. Arclight's launcher resolves `--gameDir .`
# against the CALLER's cwd, so the JVM is started from the repo root and the
# jar is addressed relative to it. eula.txt and server.properties live there.
JAR_ABS="$(cd "$(dirname "$JAR")" && pwd)/$(basename "$JAR")"
setsid nohup "$JAVA" -Xms512M -Xmx"$HEAP" -XX:+UseG1GC -jar "$JAR_ABS" nogui \
  > "server/boot.log" 2>&1 < /dev/null &
PID=$!
log "pid $PID"

# Wait for readiness by looking for the port, not the log: a log line can lie
# and a bound socket cannot.
READY=0
for _ in $(seq 1 180); do
  if python3 - "$PORT" <<'PY'
import socket, sys
s = socket.socket()
s.settimeout(1)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
    print("open")
except OSError:
    raise SystemExit(1)
PY
  then READY=1; break; fi
  kill -0 "$PID" 2>/dev/null || { log "process died during boot"; tail -30 server/boot.log | tee -a ".live/server-$PORT.log"; break; }
  sleep 2
done

DONE_MARK=$(grep -ac "Done (" server/boot.log 2>/dev/null || echo 0)
if [ "$READY" = 1 ]; then
  log "port $PORT is open (Done markers: $DONE_MARK)"
  { echo "port=$PORT"; echo "jar=$JAR"; echo "join=169.58.65.236:$PORT"; echo "state=up";
    echo "since=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > .live/server.txt
else
  { echo "port=$PORT"; echo "state=died"; echo "tail<<EOF"; tail -15 server/boot.log; echo "EOF"; } > .live/server.txt
fi
cat .live/server.txt

# 4. report, every minute, where it can be read
for _ in $(seq 1 $(( MINUTES ))); do
  sleep 60
  ALIVE=$(kill -0 "$PID" 2>/dev/null && echo yes || echo no)
  JOINS=$(grep -c "joined the game" server/boot.log 2>/dev/null || echo 0)
  RSS=$(awk '/VmRSS/{print int($2/1024)"MB"}' "/proc/$PID/status" 2>/dev/null || echo "?")
  { echo "port=$PORT"; echo "jar=$JAR"; echo "join=169.58.65.236:$PORT";
    echo "state=$([ "$ALIVE" = yes ] && echo up || echo dead)";
    echo "rss=$RSS"; echo "joins=$JOINS"; echo "at=$(date -u +%H:%M:%SZ)"; } > .live/server.txt
  grep -E "Done \(|Starting minecraft server|FAILED|Exception" server/boot.log 2>/dev/null | tail -5 >> ".live/server-$PORT.log"
  git add -f .live/server.txt .live/server-$PORT.log server/boot.log 2>/dev/null
  git diff --cached --quiet 2>/dev/null || {
    git commit -q -m "server: $ALIVE rss=$RSS joins=$JOINS" 2>/dev/null
    git pull --rebase --autostash -q origin "${GITHUB_REF_NAME:-main}" 2>/dev/null || true
    git push -q origin "HEAD:${GITHUB_REF_NAME:-main}" 2>/dev/null || true
  }
done
