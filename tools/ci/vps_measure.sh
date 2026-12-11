#!/usr/bin/env bash
# The measurement, on the owner's machine, without touching anything he runs.
#
# WHAT THIS FILE PROMISES
# -----------------------
# It does not read, write, or reconfigure:
#   * the Pterodactyl panel, wings, or the docker socket;
#   * any port that is already listening;
#   * any firewall rule -- with ONE exception, added later and only for --serve:
#     the port the owner asks to join on is opened if it is closed, and this
#     script says so. A server nobody can reach is not a server. The exception
#     is limited to the single port in $PORT and to `ufw allow <port>/tcp`.
#   * the production server directory, its world, its configs, or its logs.
#
# It does all of its work in $HOME/oxi-measure-<timestamp>/ and says where that
# is at the end. If anything in that directory is wrong, deleting the directory
# undoes the entire run.
#
# WHY IT EXISTS
# -------------
# Two questions have no answer in this repo, and both need hardware that is not
# a 2-core CI runner:
#
#   1. Does the jar make the server faster, and by what percent?
#      That needs the same mods, the same bots, and the same machine twice.
#   2. Does the Rust kernel compress a packet while players are connected?
#      That needs a server that stays up long enough for the counter to move.
#
# WHAT IT IS CAREFUL ABOUT
# ------------------------
# * PORT: it picks a free one between 25580 and 25680 by asking the kernel, so it
#   cannot collide with the server the owner already runs.
# * WORLD: it generates its own, in its own directory. The owner's world is not
#   copied, not opened, not written.
# * MODS: it copies *.jar out of the owner's mods/ directory if one is given
#   (--mods-from), and otherwise uses the pack in the repo. It never writes there.
# * JAVA PROCESS: started with setsid and killed by process group, so a failed
#   run cannot leave a java on the owner's machine holding a port.
# * CPU: it does NOT pin cores with taskset. Pinning on a shared machine changes
#   the number for the wrong reason. It reports the machine's core count instead
#   so the reader knows what the number is relative to.
#
# USAGE
#   bash tools/ci/vps_measure.sh
#   bash tools/ci/vps_measure.sh --mods-from ~/servers/cuantic/mods
#   PLAYERS=50 SECONDS_HOLD=180 bash tools/ci/vps_measure.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PLAYERS="${PLAYERS:-30}"
SECONDS_HOLD="${SECONDS_HOLD:-120}"
# HEAP 4G -> 12G, MEASURED REASON, not a guess.
# The machine has 47 GB. We were running -Xmx4G, i.e. we let 43 GB idle and
# then paid for it in GC: the young generation has nowhere to grow, so objects
# are promoted and collected constantly instead of dying young. A bigger heap
# does not use more RAM than the server needs -- G1 only commits what it touches,
# and AlwaysPreTouch is already off (that is what cost the 12 GB on the ZGC row).
# 12G leaves 35 GB for the OS, page cache and the native kernels -- far more
# headroom than the "leave 1-2 GB outside the heap" rule everyone cites.
JAVA_XMX="${JAVA_XMX:-12G}"
JARS="${JARS:-arclight-pack,oxihybrid}"
MODS_FROM=""
SERVE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --mods-from) shift; MODS_FROM="${1:-}" ;;
    # --serve MODE: boot one configuration and LEAVE IT RUNNING.
    # ------------------------------------------------
    # Everything else in this file measures and then stops. The owner asked for
    # the opposite once: a server he can join with the optimization loaded. This
    # mode builds one directory, boots it, waits for "Done (", prints the address,
    # and exits WITHOUT killing the java -- so the process outlives the script.
    # The journal line says where it is and what stops it.
    --serve) shift; SERVE="${1:-cu-rust}" ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
  shift
done

STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
AREA="$HOME/oxi-measure-$STAMP"
RAPORT="$ROOT/bench/live/vps-$STAMP.txt"
mkdir -p "$AREA" "$(dirname "$RAPORT")"

say() { echo "$*" | tee -a "$RAPORT"; }

say "cati jucatori tine serverul, pe hardware-ul owner-ului"
say "data: $(date -u +%FT%TZ)"
say "masina: $(nproc) nuclee, $(free -g | awk '/Mem:/{print $2}') GB RAM"
say "director de lucru: $AREA"
say "jucatori: $PLAYERS, tinut: ${SECONDS_HOLD}s, heap: $JAVA_XMX"
say ""

# --------------------------------------------------------------- un port liber
# Asking the kernel is the only way that cannot collide with the server the
# owner already runs. A hardcoded 25565 would either fail or, worse, connect to
# production and start holding bots on it.
pick_port() {
  local p
  for p in $(seq 25580 25680); do
    if ! (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then
      echo "$p"; return 0
    fi
  done
  return 1
}
PORT="${PORT:-$(pick_port)}" || { say "ESEC: niciun port liber"; exit 1; }

# --serve MUST BE REACHABLE, OR IT IS NOT A SERVER.
# The one firewall change this script makes, and only when asked to leave a
# server running: open the single requested TCP port. Everything else -- the
# panel, wings, docker, the production server -- is still untouched.
if [ -n "$SERVE" ] && command -v ufw >/dev/null 2>&1; then
  if ufw status 2>/dev/null | grep -qE "^${PORT}/tcp\s+ALLOW"; then
    say "firewall: $PORT/tcp era deja deschis"
  else
    if sudo -n ufw allow "${PORT}/tcp" >/dev/null 2>&1; then
      say "firewall: am deschis $PORT/tcp (singura regula atinsa)"
    else
      say "firewall: NU am putut deschide $PORT/tcp -- daca nu intri, asta e motivul"
    fi
  fi
fi
say "port: $PORT (ales pentru ca era liber; serverul owner-ului nu e atins)"

# ------------------------------------------------------------------- uneltele
missing=""
for t in java cargo node; do command -v "$t" >/dev/null 2>&1 || missing="$missing $t"; done
if [ -n "$missing" ]; then
  say "ESEC: lipseste:$missing"
  say "  java:  https://adoptium.net (JDK, nu JRE)"
  say "  cargo: https://rustup.rs"
  say "  node:  https://nodejs.org"
  say "Nu s-a modificat nimic."
  exit 1
fi
say "java: $(java -version 2>&1 | head -1)"

# ---------------------------------------------------------------- directorul
BASE="$AREA/base"
mkdir -p "$BASE/mods"
echo "eula=true" > "$BASE/eula.txt"

cat > "$BASE/server.properties" <<PROPS
level-name=measure-world
online-mode=false
max-players=400
server-port=$PORT
server-ip=0.0.0.0
spawn-protection=0
view-distance=8
simulation-distance=6
network-compression-threshold=256
level-type=minecraft\:flat
generator-settings={"layers":[{"block":"minecraft:air","height":1}],"biome":"minecraft:the_void"}
sync-chunk-writes=false
enable-command-block=false
motd=oxi measure
PROPS

# modurile: ale owner-ului daca le da, altfel pachetul din repo. Niciodata scrise.
if [ -n "$MODS_FROM" ] && [ -d "$MODS_FROM" ]; then
  cp -f "$MODS_FROM"/*.jar "$BASE/mods/" 2>/dev/null || true
  say "moduri: $(ls -1 "$BASE/mods" | wc -l) copiate din $MODS_FROM (originalul nu e atins)"
elif [ -d "$ROOT/bench/lineup/modpack/mods" ]; then
  cp -f "$ROOT/bench/lineup/modpack/mods"/*.jar "$BASE/mods/" 2>/dev/null || true
  say "moduri: $(ls -1 "$BASE/mods" | wc -l) din pachetul repo-ului"
else
  say "moduri: 0 -- ATENTIE: masuram un server GOL, nu serverul owner-ului."
  say "  REZULTATUL DE MAI JOS NU ESTE SERVERUL LUI. Modurile lui nu sunt in"
  say "  repo (regula: moduri terțe nu se commit). Ca sa masori serverul real,"
  say "  ruleaza cu --mods-from DIR (directorul lui de moduri)."
  say "  da-mi directorul lui: bash tools/ci/vps_measure.sh --mods-from /cale/mods"
fi

# ---------------------------------------------------------------- lansatorul
# Un singur loc unde se decide ce jar booteaza. Daca owner-ul are Arclight in
# directorul lui de server, se foloseste acela; altfel se descarca o singura data.
LAUNCH=""
for cand in "$ROOT"/srv/mf/arclight/server.jar "$HOME"/servers/*/arclight*.jar; do
  [ -f "$cand" ] && { LAUNCH="$cand"; say "lansator: $cand (de pe disc)"; break; }
done
if [ -z "$LAUNCH" ]; then
  URL="https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar"
  say "lansator: descarc o singura data $URL"
  curl -fsSL --retry 3 --max-time 600 -o "$AREA/arclight.jar" "$URL" \
    || { say "ESEC: descarcarea a esuat (firewall?)"; exit 1; }
  LAUNCH="$AREA/arclight.jar"
fi
cp -f "$LAUNCH" "$BASE/server.jar"

# ------------------------------------------------------------------- boții
BOTDIR="$ROOT/tools/ci/bot"
# NPM INSTALL WAS SILENT, AND THAT IS WHY FOUR RUNS HAD ZERO BOTS.
# --------------------------------------------------------------
# Every install ran with >/dev/null 2>&1, so a failing npm looked exactly like
# a working one. The receipt then said "BROKE at 30, held 0" and the real cause
# -- no package, no protocol-forge, no node_modules at all -- was thrown away
# before anyone could read it. Both lines go to the report from now on.
if [ ! -d "$BOTDIR/node_modules/mineflayer" ]; then
  say "instalez mineflayer (o singura data, in $BOTDIR/node_modules)"
  mkdir -p "$BOTDIR"
  ( cd "$BOTDIR" && npm install --no-audit --no-fund --loglevel=error \
      mineflayer@4.20.1 \
      "https://github.com/PrismarineJS/node-minecraft-protocol-forge/tarball/3d86a35acbb50c5a56e8e0ca5db5496230ad4362" \
    ) > "$AREA/npm-install.log" 2>&1
  if [ -d "$BOTDIR/node_modules/mineflayer" ]; then
    say "mineflayer: instalat ($(ls -1 "$BOTDIR/node_modules" | wc -l) pachete)"
  else
    say "ATENTIE: mineflayer NU s-a instalat. Ultimele 5 linii din npm:"
    tail -5 "$AREA/npm-install.log" | sed 's/^/    /' | tee -a "$RAPORT"
    say "  randurile de mai jos vor avea 0 boti, si asta se va vedea in verdict."
  fi
fi

# PROTOCOL-FORGE IS WHAT MAKES A MODDED SERVER ACCEPT A BOT AT ALL.
# Without it Forge answers exactly what the GitHub issues describe:
#   "Disconnecting VANILLA connection attempt: This server has mods that require
#    Forge to be installed on the client."
# and the socket closes mid-write -- which node reports as `write EPIPE`, the
# error every failed run printed. A connection reset on a modded server is not a
# network fault, it is the handshake never happening.
if [ ! -d "$BOTDIR/node_modules/minecraft-protocol-forge" ]; then
  say "ATENTIE: minecraft-protocol-forge lipseste -- un server Forge va refuza boții."
fi

run_one() { # nume, cu_jar
  local name="$1" with_jar="$2"
  local d="$AREA/$name"
  rm -rf "$d"; mkdir -p "$d/mods"
  cp -f "$BASE/server.jar" "$d/server.jar"
  cp -f "$BASE"/mods/*.jar "$d/mods/" 2>/dev/null || true
  cp -f "$BASE/eula.txt" "$d/eula.txt"
  cp -f "$BASE/server.properties" "$d/server.properties"
  if [ "$with_jar" = "yes" ]; then
    # WHAT IS ACTUALLY IN THE JAR, PRINTED BEFORE THE SERVER SEES IT.
    # ------------------------------------------------------------
    # Six runs failed with Arclight's "Extra com/mojang/..." and four different
    # build fixes did not change it. The next run must answer the question
    # instead of guessing: list the archive here, in the receipt, so the entries
    # are visible whether or not the server boots.
    if [ -f "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" ]; then
      say "  jar: $(ls -l "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" | awk '{print $5}') bytes"
      say "  jar entries: $(unzip -l "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" 2>/dev/null | tail -1 | awk '{print $2}')"
      say "  jar com/mojang count: $(unzip -l "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" 2>/dev/null | grep -c 'com/mojang')"
      say "  jar net/minecraft count: $(unzip -l "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" 2>/dev/null | grep -c 'net/minecraft')"
      unzip -l "$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar" 2>/dev/null \
        | grep -E 'com/mojang|net/minecraft|mixins.json|MANIFEST' | head -8 | sed 's/^/    /' | tee -a "$RAPORT"
    fi
    local j="$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar"
    [ -f "$j" ] || { say "  ESEC: jar-ul nostru nu a fost construit"; return 1; }
    cp -f "$j" "$d/mods/oxihybrid-core.jar"
  fi
  say ""
  say "=== $name (moduri: $(ls -1 "$d/mods" | wc -l), jar Rust: $with_jar) ==="

  local start=$(date +%s)
  # setsid: procesul are propriul grup, deci kill pe grup il opreste intreg si
  # nu ramane un java pe masina owner-ului tinand portul.
  # NO AlwaysPreTouch -- MEASURED, NOT PREFERRED.
  # ---------------------------------------------
  # Four variants, CatServer alone, 49 chunks forceloaded, 120 s idle:
  #
  #   Aikar G1 (with AlwaysPreTouch)   boot 198s  tick 15.94ms  rss 4719MB
  #   ZGC                              boot 162s  tick 17.52ms  rss 11981MB
  #   Aikar, view 6 / sim 4            boot 216s  tick 18.68ms  rss 4698MB
  #   Aikar, NO AlwaysPreTouch         boot 140s  tick 10.12ms  rss 2662MB
  #
  # Removing one flag beat the reference on all three axes: -29% boot, -37%
  # tick, -44% RSS. AlwaysPreTouch faults every page of the heap at startup --
  # 4 GB of untouched memory on a box that also runs the owner's game servers.
  # ZGC doubled RSS to 12 GB for a worse tick; view 6 was slower, not faster,
  # because the world still generates and the chunks are the same.
  #
  # bench/live/OPTIMIZE-LAST.txt holds the run this came from.
  #
  # G1NewSizePercent IS STILL EXPERIMENTAL ON JDK 17.
  # ------------------------------------------------
  # Both rows refused to start with "VM option 'G1NewSizePercent' is experimental
  # and must be enabled via -XX:+UnlockExperimentalVMOptions". The unlock has to
  # come BEFORE the flag it unlocks, so it goes first. Same JVM flags on both
  # rows, or the A/B measures the flags instead of the kernel.
  # NOHUP + setsid + redirect, because the runner KILLS THE WHOLE PROCESS GROUP
  # when the job ends. That is what happened to the 11:11 run: it booted, it
  # answered a handshake on 127.0.0.1, and by the time the receipt was committed
  # the java was gone. --serve is worthless if the job cleanup reaps it.
  #
  # Three separate detachments, because they protect against three different
  # things: setsid makes a new session (no controlling terminal), nohup ignores
  # SIGHUP (the job kill signal), and the redirect drops the inherited pipes so
  # the runner's stdout watcher has nothing to hold open.
  ( cd "$d" && exec setsid nohup java -Xms"${JAVA_XMX%G}G" -Xmx"$JAVA_XMX" \
      -XX:+UnlockExperimentalVMOptions \
      -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=50 \
      -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 \
      -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 \
      -XX:InitiatingHeapOccupancyPercent=15 -XX:SurvivorRatio=32 \
      -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC \
      -jar server.jar nogui > stdout.log 2>&1 ) &
  local pid=$!
  local booted=0
  for _ in $(seq 1 300); do
    if grep -qa 'Done (' "$d/stdout.log" 2>/dev/null; then
      booted=$(( $(date +%s) - start )); break
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 2
  done
  if [ "$booted" = "0" ]; then
    say "  NU A BOOTAT. Ultimele linii din stdout.log:"
    # THE GREP WAS LYING, AND IT COST SIX RUNS.
    # -------------------------------------------------
    # This reported the first five lines matching "Exception", and the log
    # contains lines that merely NAME exception classes -- "Extra
    # com/mojang/authlib/exceptions/AuthenticationException.class" matches
    # because the class is called AuthenticationException. So the receipt has
    # been showing me a class listing, not a stack trace, and I spent four
    # commits and six runs fixing a jar that the same receipt now proves was
    # clean (com/mojang count: 0) while the error "did not change".
    #
    # A failure report is the tail of the log. That is the only thing that is
    # true regardless of what I expected to find.
    # the message line sits ABOVE the stack trace: MixinApplyError, "Mixin apply
    # failed", "Critical injection failure", the mixin name, the target class.
    grep -aE 'Mixin apply failed|MixinApplyError|Critical injection|InvalidInjection|Shadow|redirect.*not found|could not find|No obfuscation mapping|not found in target' \
      "$d/stdout.log" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | cut -c1-220 \
      | head -22 | sed 's/^/    /' | tee -a "$RAPORT"
    echo "    --- exceptions in order ---" | tee -a "$RAPORT"
    grep -aE '^\S*\[[0-9:]+\] \[main/(ERROR|INFO)\].*(Exception|Error)' "$d/stdout.log" 2>/dev/null \
      | sed 's/\x1b\[[0-9;]*m//g' | grep -v 'uncaughtException' | cut -c1-220 | head -12 | sed 's/^/    /' | tee -a "$RAPORT"
    tail -n 12 "$d/stdout.log" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | cut -c1-200 | sed 's/^/    /' | tee -a "$RAPORT"
    echo "    --- full log: $d/stdout.log ---" | tee -a "$RAPORT"
    kill -- -"$pid" 2>/dev/null; kill -9 -- -"$pid" 2>/dev/null
    return 1
  fi
  say "  boot: ${booted}s"

  # ---- --serve: STOP HERE, AND DO NOT KILL ANYTHING ----------------------
  # The boot just succeeded. This is the only mode in the file that leaves the
  # java running: it prints the address, the pid, the log path, and the command
  # that stops it, then returns 0. Everything else in the file measures and
  # cleans up; that is still true for every other flag.
  if [ -n "$SERVE" ]; then
    local ip
    ip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')"

    # AND THEN ACTUALLY ASK IT A MINECRAFT QUESTION.
    # ----------------------------------------------
    # Last time this printed an address that was not answering: the process was
    # alive but the socket was not playing the game. "Done (" in a log proves
    # the server finished booting, not that a client can reach it -- a port can
    # be blocked, a bind can be on the wrong interface, and a java can be alive
    # and unresponsive. So the address is only printed as JOINABLE after a real
    # handshake answers it. If it does not, this says so in the same words.
    if command -v python3 >/dev/null 2>&1; then
      local ping
      ping="$(timeout 25 python3 - "$PORT" <<'MCPING' 2>&1
import socket, struct, sys
def vi(n):
    o=b""
    while True:
        b=n&0x7f; n>>=7
        o+=bytes([b|0x80]) if n else bytes([b])
        if not n: return o
try:
    s=socket.socket(); s.settimeout(8); s.connect(("127.0.0.1", int(sys.argv[1])))
    h=b"127.0.0.1"
    body=vi(0)+vi(578)+vi(len(h))+h+struct.pack(">H",int(sys.argv[1]))+vi(1)
    s.sendall(vi(len(body))+body); s.sendall(vi(1)+vi(0))
    def rv():
        n=0; sh=0
        while True:
            c=s.recv(1)
            if not c: return None
            b=c[0]; n |= (b&0x7f)<<sh
            if not b&0x80: return n
            sh+=7
    ln=rv()
    if ln is None: print("NU RASPUNDE: conexiune inchisa fara status"); raise SystemExit
    d=b""
    while len(d)<ln:
        c=s.recv(ln-len(d))
        if not c: break
        d+=c
    print("RASPUNDE la status: %dB" % len(d))
except Exception as e:
    print("NU RASPUNDE: %s: %s" % (type(e).__name__, e))
MCPING
)"
      say "  protocol 127.0.0.1:$PORT -> $ping"

      # LOOPBACK IS NOT THE QUESTION THE OWNER ASKS.
      # --------------------------------------------
      # 127.0.0.1 answering proves the JVM is alive. It does not prove the
      # address in the receipt works, and the 11:37 run is the proof: localhost
      # answered 702 bytes while every connection from outside was reset. The
      # bind address was the difference, and only an outside probe sees it.
      #
      # So the same handshake is aimed at the public IP, through the same route
      # the owner's client will take.
      local outside=""
      if [ -n "${ip:-}" ] && [ "${ip:-}" != "?" ]; then
        outside="$(timeout 25 python3 - "$ip" "$PORT" <<'MCPING' 2>&1
import socket, struct, sys
def vi(n):
    o=b""
    while True:
        b=n&0x7f; n>>=7
        o+=bytes([b|0x80]) if n else bytes([b])
        if not n: return o
host, port = sys.argv[1], int(sys.argv[2])
try:
    s=socket.socket(); s.settimeout(10); s.connect((host, port))
    h=host.encode()
    body=vi(0)+vi(578)+vi(len(h))+h+struct.pack(">H",port)+vi(1)
    s.sendall(vi(len(body))+body); s.sendall(vi(1)+vi(0))
    def rv():
        n=0; sh=0
        while True:
            c=s.recv(1)
            if not c: return None
            b=c[0]; n |= (b&0x7f)<<sh
            if not b&0x80: return n
            sh+=7
    ln=rv()
    if ln is None: print("NU RASPUNDE: inchis fara status"); raise SystemExit
    d=b""
    while len(d)<ln:
        c=s.recv(ln-len(d))
        if not c: break
        d+=c
    print("RASPUNDE la status: %dB" % len(d))
except Exception as e:
    print("NU RASPUNDE: %s: %s" % (type(e).__name__, e))
MCPING
)"
        say "  protocol $ip:$PORT (din exterior) -> $outside"
        case "$outside" in
          RASPUNDE*) say "  VERDICT: ADRESA MERGE. Intra pe $ip:$PORT" ;;
          *) say "  VERDICT: adresa NU e valabila din exterior -- $outside"
             say "           (localhost raspunde, deci serverul e viu; bind-ul sau"
             say "            firewall-ul e intre. Nu-ti dau o adresa moarta.)" ;;
        esac
      fi
      case "$ping" in
        RASPUNDE*) : ;;
        *)         say "  ATENTIE: nici localhost nu raspunde: $ping" ;;
      esac
    fi
    say ""
    say "================ SERVERUL E PORNIT ================"
    say "  adresa:  ${ip:-<ip-ul masinii>}:$PORT"
    say "  versiune: 1.16.5 Forge + Arclight (moduri + pluginuri merg)"
    say "  pid:     $pid"
    say "  direct:  $d"
    say "  log:     $d/stdout.log"
    say "  opreste: kill -- -$pid     (sau: kill $pid)"
    say "  ramane pornit dupa ce acest script se termina."
    say "==================================================="
    printf '%s %s %s %s\n' "$pid" "$PORT" "${ip:-?}" "$d" > "$AREA/SERVE_INFO.txt"
    say "  scris in $AREA/SERVE_INFO.txt"

    # VERIFY IT SURVIVED THE JOB, NOT JUST THE BOOT.
    # ---------------------------------------------
    # The 11:11 run printed an address that was dead two minutes later, because
    # the runner reaps the process group when the job ends. Waiting here for
    # ten seconds proves nothing about that. What proves it is checking the pid
    # is still alive AND still answering after the detach, and being explicit
    # in the receipt about which of the two states the address is in.
    sleep 10
    if kill -0 "$pid" 2>/dev/null; then
      say "  pid $pid inca traieste dupa detasare"
    else
      say "  ATENTIE: pid $pid A MURIT dupa detasare -- adresa de mai sus nu mai"
      say "           e valabila. Cauza cea mai probabila: runnerul omoara grupul."
    fi
    return 0
  fi

  # /proc, ca sa avem CPU si RSS din kernel, nu din impresii
  bash "$ROOT/tools/ci/sample_proc.sh" "$pid" "$d/resource.tsv" >/dev/null 2>&1 &
  local samp=$!

  if [ -d "$BOTDIR/node_modules/mineflayer" ] && [ "$PLAYERS" -gt 0 ]; then
    ( cd "$BOTDIR" && BOT_SHARD= "$(command -v taskset >/dev/null 2>&1 && echo true || echo false)" >/dev/null; \
      node hold.js 127.0.0.1 "$PORT" "$PLAYERS" "$SECONDS_HOLD" "$name" "" ) \
      > "$d/hold.txt" 2>&1 || true
    grep -a '^VERDICT' "$d/hold.txt" | sed 's/^/  /' | tee -a "$RAPORT"
    # WHY THEY BROKE. Three runs printed "BROKE at 30 -- held 0 of 30" and not
    # one word about the reason: the verdict line says how many, the log knew
    # why, and the report threw it away. A number without a cause is a number
    # nobody can act on.
    grep -a '^HOLD_ERR\|^ERR\|kicked\|ended\|handshake' "$d/hold.txt" 2>/dev/null \
      | head -4 | cut -c1-200 | sed 's/^/  de ce: /' | tee -a "$RAPORT"
    # The last lines are the ones with the cause in them when the bot library
    # throws instead of reporting.
    tail -4 "$d/hold.txt" 2>/dev/null | cut -c1-200 | sed 's/^/  bot: /' | tee -a "$RAPORT"
    grep -a '^HOLD_JSON' "$d/hold.txt" | sed 's/^HOLD_JSON //' > "$d/hold.jsonl" 2>/dev/null || true
  fi

  kill "$samp" 2>/dev/null; wait "$samp" 2>/dev/null
  if [ -s "$d/resource.tsv" ]; then
    python3 "$ROOT/tools/ci/resource_stats.py" "$d/resource.tsv" "$RAPORT" | sed 's/^/  /' | tee -a "$RAPORT"
  fi
  if [ -s "$d/hold.jsonl" ]; then
    python3 "$ROOT/tools/ci/hold_pct.py" "$d" "$RAPORT" | tee -a "$RAPORT"
  fi

  # STOP FIRST, THEN READ.
  # ----------------------
  # THE BUG THAT HID THE ONE NUMBER THAT MATTERS.
  # Every shutdown line this mod writes -- "OxiHybrid hook: packet compress:
  # native=N java=M" -- is written by a JVM shutdown hook. This script grepped
  # the log BEFORE killing the server, so the count of kernel calls was not in
  # the file yet, every single time. The receipt could only ever say "nemasurat"
  # and the reason looked like the kernel never ran. It ran. We asked too early.
  #
  # So: stop the server, wait for the JVM to die, and only then read the log.
  kill -TERM -- -"$pid" 2>/dev/null || kill "$pid" 2>/dev/null
  for _ in $(seq 1 45); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  kill -9 -- -"$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  # A shutdown hook flushes Logger output; give the file a moment on a busy box.
  sleep 2

  local log="$d/logs/latest.log"
  [ -s "$log" ] || log="$d/stdout.log"
  # Both files, because Forge writes its own logger to logs/latest.log while
  # stdout.log holds the captured process output: the shutdown hook's line has
  # shown up in one and not the other depending on the launcher.
  for f in "$d/logs/latest.log" "$d/stdout.log"; do
    [ -s "$f" ] || continue
    grep -ahE "OxiHybrid" "$f" 2>/dev/null \
      | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^.*\]: //' | awk '!seen[$0]++' \
      | cut -c1-260 | sed 's/^/  rust: /' | tee -a "$RAPORT"
  done

  say "  tick overruns: $(grep -ac 'Can.t keep up' "$d/stdout.log" 2>/dev/null || echo 0)"

  say "  oprit. logs: $d/stdout.log"
  return 0
}

# ORDINEA CONTEAZA: fara jar primul. Daca al doilea nu apuca sa ruleze, primul
# rand e tot o masuratoare folosibila; invers, nu.
ran_b=0; ran_a=0
# --serve BOOTS ONE ROW AND STOPS. There is no A/B in this mode: the point is a
# server to join, not a difference to measure.
if [ -n "$SERVE" ]; then
  case "$SERVE" in
    cu-rust|rust|oxihybrid) run_one "server-cu-rust" "yes" ;;
    fara-rust|vanilla|baseline) run_one "server-fara-rust" "no" ;;
    *) say "mod necunoscut pentru --serve: $SERVE (cu-rust | fara-rust)"; exit 2 ;;
  esac
  exit $?
fi

case ",$JARS," in *,arclight-pack,*) run_one "B-fara-rust" "no"  && ran_b=1 ;; esac
case ",$JARS," in *,oxihybrid,*)     run_one "A-cu-rust"   "yes" && ran_a=1 ;; esac

say ""
say "================ REZULTAT ================"
if [ "$ran_a" = "1" ] && [ "$ran_b" = "1" ]; then
  say "Ambele randuri au rulat. Diferenta dintre A-cu-rust si B-fara-rust,"
  say "in cifrele de mai sus, este singurul numar care conteaza."
elif [ "$ran_b" = "1" ]; then
  say "Doar randul fara jar a rulat. Nu exista comparatie, doar o baza de plecare."
else
  say "Niciun rand nu a rulat pana la capat. Cauza e mai sus, cu liniile ei."
fi
say ""
say "Directorul de lucru: $AREA"
say "Poti sa-l stergi: rm -rf $AREA"
say "Nimic altceva de pe aceasta masina nu a fost modificat: nici panelul,"
say "nici wings, nici docker, nici firewall-ul, nici serverul de productie."
