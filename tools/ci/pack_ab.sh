#!/usr/bin/env bash
# A/B on the owner's REAL pack, on CatServer: with our jar vs without.
#
# What it measures, and what it refuses to claim:
#   boot seconds, idle CPU/RSS, and the server's own "Mean tick time" line
#   which Forge prints every 5 s. That line is the number. spark is not needed
#   and is not downloadable from this sandbox anyway (lucko/spark publishes no
#   release assets).
#
# What it does NOT need: bots. Every earlier run that needed bots reported
#   "0 joined" and no number. This measures the server with nobody on it, and
#   says so in the receipt -- an idle number is weaker than a loaded one, and
#   weaker is allowed as long as it is named.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

SRC="bench/lineup/srv-live"
JAR="$SRC/CatServer-1.16.5-1d8d6313-server.jar"
OUT="${OUT:-build/pack-ab}"
STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
RAPORT="$ROOT/bench/live/pack-ab-$STAMP.txt"
SECONDS_RUN="${SECONDS_RUN:-180}"
HEAP="${HEAP:-4G}"

say() { echo "$@" | tee -a "$RAPORT"; }

say "== A/B pe pack-ul CUANTIC 1.7.7, CatServer, $(date -u +%FT%TZ)"
say "   jar: $(basename "$JAR")  moduri: $(ls -1 "$SRC/mods"/*.jar 2>/dev/null | wc -l)  pluginuri: $(ls -1 "$SRC/plugins"/*.jar 2>/dev/null | wc -l)"
say "   heap: $HEAP   durata per rand: ${SECONDS_RUN}s   jucatori: 0 (masurat idle, si scrie asa)"
say ""

# THE PACK IS GITIGNORED, SO IT IS NOT ON THE RUNNER.
# ---------------------------------------------------
# bench/lineup/srv-live/ is in .gitignore line 86: 58 MB of third-party jars,
# and the rule in this repo is that third-party jars are not committed. That is
# correct, and it also means this script found nothing to boot on CI and exited
# before writing a single line -- which the workflow reported as success because
# the step is continue-on-error.
#
# So the check is explicit and the reason is printed. This script runs where the
# pack actually is: on the owner's machine, or on a runner that has fetched it.
# IF THE PACK IS NOT ON DISK, GET THE ENGINE. AND ONLY THE ENGINE.
# -----------------------------------------------------------------
# bench/lineup/srv-live/ is gitignored (58 MB of third-party jars; this repo does
# not commit those). On a clean runner the directory does not exist and the
# first version of this script wrote nothing at all.
#
# CatServer is different: it is a public release and fetch_servers.sh already
# knows its URL. So the engine comes down from GitHub, the mods are whatever is
# present, and the receipt says exactly how many of each it actually booted. A
# run with 0 mods is still a run, and it is labelled one.
if [ ! -f "$JAR" ]; then
  say "pack-ul nu e pe disc ($SRC) -- aduc CatServer de pe GitHub"
  mkdir -p "$SRC/mods" "$SRC/plugins"
  # fetch_servers.sh writes to srv/jars/, NOT here. That is why the first
  # attempt reported success and then found nothing: the download worked and the
  # script looked in the wrong directory. It fetches there by design (that
  # directory is shared by every b air), so read the jar from where it lands.
  OUT="$ROOT/srv/jars" bash "$ROOT/tools/ci/fetch_servers.sh" catserver-1d8d6313 2>&1 \
    | tail -5 | sed 's/^/  /' | tee -a "$RAPORT"
  # fetch_servers.sh names it catserver-1d8d6313.jar; the original search was
  # case-sensitive on 'CatServer' and found nothing. -iname, and both spellings.
  local_found="$(find "$ROOT/srv/jars" "$SRC" -maxdepth 1 -iname 'catserver*.jar' 2>/dev/null | head -1)"
  if [ -n "$local_found" ]; then
    cp -f "$local_found" "$JAR"
    say "  CatServer: $(basename "$local_found") -> $(basename "$JAR")"
  fi
fi

# THE MODS THAT HAVE A URL GET FETCHED. The rest cannot be.
# --------------------------------------------------------
# manifest-cuantic.json lists 29 files; 15 carry a download URL and 14 are
# 'local' (the owner's own edits, no public source). So a clean runner can
# assemble 15 of 29 and MUST say which 14 are missing -- a run on half a pack is
# a different experiment, not a cheaper one.
if [ "${FETCH_MODS:-yes}" = "yes" ] && [ ! -f "$SRC/mods/$(python3 -c "
import json;d=json.load(open('$ROOT/bench/lineup/modpack/CUANTIC-FULL.json'))
h=[f['file'] for f in d['files'] if f.get('download')]
print(h[0] if h else 'NONE')" 2>/dev/null)" ]; then
  say "moduri: aduc cele cu URL din manifest"
  python3 - "$ROOT" <<'FETCH' 2>&1 | tail -6 | sed 's/^/  /' | tee -a "$RAPORT"
import json, os, sys, urllib.request
root = sys.argv[1]
man = json.load(open(os.path.join(root, "bench/lineup/modpack/CUANTIC-FULL.json")))
dst = os.path.join(root, "bench/lineup/srv-live/mods")
os.makedirs(dst, exist_ok=True)
got = miss = 0
for f in man.get("files", []):
    url = f.get("download")
    name = f.get("file")
    if not url or not name:
        miss += 1
        continue
    path = os.path.join(dst, name)
    if os.path.exists(path):
        got += 1
        continue
    try:
        with urllib.request.urlopen(url, timeout=90) as r, open(path, "wb") as o:
            o.write(r.read())
        got += 1
    except Exception as e:
        miss += 1
        print(f"  nu: {name} ({type(e).__name__})")
print(f"  aduse {got}, lipsa {miss} (cele 'local', fara sursa publica)")
FETCH
fi

if [ ! -f "$JAR" ]; then
  say "ESEC: nici dupa descarcare nu exista $JAR"
  say "  ruleaza unde e pack-ul owner-ului: bash tools/ci/pack_ab.sh"
  exit 2
fi

run_one() { # nume, cu_jar
  local name="$1" with_jar="$2" d="$OUT/$1"
  rm -rf "$d"; mkdir -p "$d/mods" "$d/plugins"
  cp -f "$JAR" "$d/server.jar"
  cp -f "$SRC"/mods/*.jar "$d/mods/" 2>/dev/null
  cp -f "$SRC"/plugins/*.jar "$d/plugins/" 2>/dev/null
  echo "eula=true" > "$d/eula.txt"
  cat > "$d/server.properties" <<PROPS
level-name=world
online-mode=false
max-players=100
server-port=25599
server-ip=127.0.0.1
spawn-protection=0
view-distance=8
simulation-distance=6
network-compression-threshold=256
sync-chunk-writes=false
enable-query=false
enable-rcon=false
motd=pack-ab
PROPS
  if [ "$with_jar" = "yes" ]; then
    local j="$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar"
    [ -f "$j" ] || { say "  ESEC: jar-ul nostru nu exista: $j"; return 1; }
    cp -f "$j" "$d/mods/oxihybrid-core.jar"
  fi
  say "=== $name (moduri: $(ls -1 "$d/mods" | wc -l), jar: $with_jar) ==="
  local start=$(date +%s)
  ( cd "$d" && exec setsid nohup java -Xms"${HEAP%G}G" -Xmx"$HEAP" \
      -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 \
      -XX:+UnlockExperimentalVMOptions -XX:+DisableExplicitGC \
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
    say "  NU A BOOTAT. Ultimele 25 linii:"
    tail -n 25 "$d/stdout.log" 2>/dev/null | sed 's/^/    /' | tee -a "$RAPORT"
    kill -- -"$pid" 2>/dev/null
    return 1
  fi
  say "  boot: ${booted}s"
  # the server reports its own tick time every 5 s; sample it while it settles
  sleep 45
  local cpu1 rss1 t1
  cpu1=$(awk '{print $14+$15}' /proc/$pid/stat 2>/dev/null || echo 0)
  rss1=$(awk '/VmRSS/{print $2}' /proc/$pid/status 2>/dev/null || echo 0)
  sleep "$SECONDS_RUN"
  local cpu2 rss2
  cpu2=$(awk '{print $14+$15}' /proc/$pid/stat 2>/dev/null || echo 0)
  rss2=$(awk '/VmRSS/{print $2}' /proc/$pid/status 2>/dev/null || echo 0)
  local hz=$(getconf CLK_TCK 2>/dev/null || echo 100)
  local cpu_pct=$(( (cpu2-cpu1) * 100 / hz / SECONDS_RUN ))
  say "  idle: cpu=${cpu_pct}%  rss=$((rss2/1024))MB"
  local mtt
  mtt=$(grep -a "Overall: Mean tick time" "$d/stdout.log" 2>/dev/null | tail -5 | sed 's/.*Mean tick time: //;s/ ms.*//')
  if [ -n "$mtt" ]; then
    say "  Mean tick time (ultimele 5 citiri): $(echo $mtt | tr '\n' ' ')"
    echo "$mtt" | awk '{s+=$1;n++} END{if(n)printf "  medie: %.4f ms\n", s/n}' | tee -a "$RAPORT"
  else
    say "  Mean tick time: LIPSA in log"
  fi
  grep -a "OxiHybrid" "$d/stdout.log" 2>/dev/null | sed 's/^/  /' | head -6 | tee -a "$RAPORT"
  kill -- -"$pid" 2>/dev/null; sleep 3; kill -9 -- -"$pid" 2>/dev/null
  return 0
}

run_one "B-fara-jar" "no"
run_one "A-cu-jar"  "yes"

say ""
say "================ REZULTAT ================"
say "Idle pe pack-ul real CUANTIC 1.7.7, 0 jucatori."
say "Un numar de idle NU dovedeste ca optimizarea ajuta sub load -- dovedeste"
say "doar ca nu strica. Pentru load e nevoie de jucatori, si asta se scrie aici"
say "ca sa nu fie confundat mai tarziu."
say "raport: $RAPORT"
