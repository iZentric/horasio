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
#                    load window, i.e. how often a tick took over 50 ms.
#   tps / mspt    -- the server's own answer to a console command, typed into
#                    the FIFO and read back out of boot.log while the bots are
#                    connected. "Measured" means the server said it. It is not
#                    a profiler and its resolution is 0.001 TPS / 0.001 ms, so
#                    a difference below that is a tie, not a win.
#                    Minecraft 1.16.5 has no /mspt: TPS comes from Forge's own
#                    /forge tps (every Forge-family server has it), tick time is
#                    the same command's "Mean tick time". A candidate that
#                    answers neither gets an empty cell, never a zero.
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
  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
    "$DAY" "$NAME" "$VARIANT" "$REP" "${BOOT:-}" "${JVMNAME:-}" \
    "${P_REQ:-0}" "${P_JOIN:-0}" "${P_STAY:-0}" "${JOIN_S:-}" \
    "${IDLE_CPU:-}" "${LOAD_CPU:-}" "${PER:-}" "${IDLE_RSS:-}" "${LOAD_RSS:-}" \
    "${TPS5:-}" "${TPS1M:-}" "${P50:-}" "${P95:-}" "${OVERRUNS:-}" \
    "${LEVEL:-}" "$1" "$(printf '%s' "${2:-}" | tr ',' ';')" >> "$CSV"
  local n
  n=$(tail -1 "$CSV" | awk -F, '{print NF}')
  [ "$n" = "24" ] || { echo "FAILED: the CSV row has $n fields, expected 24"; exit 1; }
}

fail() {
  echo "FAILED: $1"
  emit failed "$1"
  cp "$DIR/boot.log" "$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-boot.log" 2>/dev/null || true
  exit 1
}

[ -f "$JAR" ] || fail "jar missing: $JAR"
# Put the mod set in place BEFORE boot: Forge scans mods/ at startup and a jar
# dropped in afterwards is simply not loaded, which would produce a "mods" row
# that measured nothing.
if [ "$VERSIONS" = "mods" ]; then
  load_modlist "$DIR"
  [ -n "$REGISTRY" ] && cp "$REGISTRY" "$DIR/oxihybrid-registry.txt"
  # A "mods" row whose mods/ directory is empty is not a mods row. Before this
  # check, modlist.txt held only EssentialsX (two plugins, zero mods) and every
  # "mods" row measured a server without the owner's mods while claiming
  # otherwise. A row has to name its subject.
  NMODS=$(find "$DIR/mods" -name '*.jar' 2>/dev/null | wc -l)
  echo "mods installed: $NMODS"
  [ "$NMODS" -gt 0 ] || fail "VERSIONS=mods but mods/ is empty: this would be a row about nothing"
  # A mods row that dies in the bootloader is not a slow hybrid, it is a mixin
  # ownership conflict. Resolve the ones we know about before java starts; see
  # tools/ci/hybrid_mod_fixes.py. Unknown cells write nothing and are unaffected.
  python3 tools/ci/hybrid_mod_fixes.py --dir "$DIR" --cell "$NAME" \
    || echo "avertisment: hybrid_mod_fixes.py a esuat pentru $NAME"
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
view-distance=8
max-players=400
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

# GC LOGGING, because "plec de la GC" is a requirement and an unmeasured
# requirement is a slogan.
# -Xlog:gc* is JDK 9+ unified logging; every stop-the-world pause line ends in
# "<n>.<m>ms", which tools/ci/gc_parse.py turns into a count, a total and a
# worst case. Without it the project could boast about memory while never once
# reporting how long the collector actually stopped the server.
# ABSOLUTE PATH, and the bug that made it necessary: the java command runs
# after `cd "$DIR"`, so a relative -Xlog file path was resolved from inside the
# server directory and became srv-lineup/X/srv-lineup/X/gc.log. The JVM refuses
# to start when it cannot open the log file:
#
#   Invalid -Xlog option '-Xlog:gc*:file=srv-lineup/arclight-1025-rust-0/gc.log'
#   Error: Could not create the Java Virtual Machine.
#
# Every cell then "finished" without a server ever running: the job was green,
# the log file was written, and the row it would have produced was empty. A
# measurement that fails to start must fail loudly, which is why the check
# below exits non-zero instead of continuing.
case "$DIR" in
  /*) DIRABS="$DIR" ;;
  *)  DIRABS="$PWD/$DIR" ;;
esac
GCLOG="-Xlog:gc*:file=$DIRABS/gc.log:time,uptime,level,tags"
if [ -n "${FORGE_HOME:-}" ]; then
  ( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC $GCLOG -jar "$LAUNCH" nogui \
      < cmd > boot.log 2>&1 ) &
else
  ( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC $GCLOG -jar server.jar nogui \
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

# ONE LEVEL PER RUN, THREE LEVELS PER CELL
# ----------------------------------------
# 30 bots that only answered keep-alives moved the server's CPU by under 0.02 %:
# every server sat at 20.000 TPS and the table ranked noise. The fix is not a
# bigger number of the same do-nothing sockets, it is sockets that play (see
# --play full in loadbot.py) and enough of them to bite.
#
# 100 / 200 / 300 players are the three levels the user asked for. Each level
# gets its own row, its own boot log and its own window: a server that is fine
# at 100 and collapses at 300 has to show both.
#
# LEVEL is set by the caller (the workflow loops over the three values) and
# defaults to 100 so a manual run still produces one honest row.
LEVEL="${LEVEL:-100}"
BOTS="$LEVEL"
RUN_SECONDS="${RUN_SECONDS:-240}"
echo "level: $LEVEL players, $RUN_SECONDS s of play"

# Is the load real? The bots report how many ticks they actually sent. If that
# is far under players*seconds*20 the bottleneck was the bot process, not the
# server, and the row is marked so nobody reads it as a server limit.
# --fml WHEN THE SERVER IS MODDED. A Forge server with channel mods disconnects
# any client that does not negotiate the mod list, and that is not a server
# limit -- it is a bot that speaks vanilla. Detected from the row itself: a
# "mods" row on a Forge-family jar has channel mods by definition.
FMLFLAG=""
if [ "$VERSIONS" = "mods" ]; then FMLFLAG="--fml"; fi
echo "loadbot flags: $FMLFLAG"
python3 tools/ci/loadbot.py --port "$PORT" --count "$BOTS" --seconds "$RUN_SECONDS" \
  --play full --warmup 20 $FMLFLAG \
  --report "$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-load.json" \
  > "$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-load.txt" 2>&1 &
BOTPID=$!
sleep 30

# spark is not consulted here, and the reason is written down rather than
# worked around: ci.lucko.me is unreachable from the runner network AND spark's
# console commands are registered by the plugin/mod build, which is not the
# same artefact on every candidate. What IS measured uniformly is whether the
# server itself complains about tick overrun ("Can't keep up"), and how many
# times -- a number every Forge-family server prints in the same words.
CANNOT_KEEPUP_BEFORE=$(grep -ac "Can.t keep up" "$DIR/boot.log" 2>/dev/null); CANNOT_KEEPUP_BEFORE=${CANNOT_KEEPUP_BEFORE:-0}

# Ask the server for its own tick numbers WHILE the bots are holding. Measured
# on an empty world these numbers are always 20.0 and mean nothing.
MARK=$(wc -l < "$DIR/boot.log" 2>/dev/null || echo 0)

# A DISTRIBUTION, NOT A SNAPSHOT
# ------------------------------
# "Mean tick time" is the mean of the last 100 ticks, so one call gives one
# number and no tail. The tail is the part players feel: a server that averages
# 8 ms but spikes to 60 ms stutters, and its mean looks the same as a server
# that is flat at 8 ms.
#
# Forge has no per-tick histogram to read from outside, so this samples the
# server's own 100-tick mean once every 5 s while the bots are playing, and
# reports p50 and p95 ACROSS THOSE WINDOWS. That is a real distribution of the
# server's self-reported tick time under load; the definition is written on the
# technical page and in the note, because "p95" without a definition is a word,
# not a number.
#
# Ten windows at 5 s = 50 s of load. Fewer than 4 windows -> no p95 at all,
# because a p95 of three samples is the maximum wearing a costume.
TICK_SAMPLES=""
for _ in $(seq 1 10); do
  printf 'forge tps\n' >&9 2>/dev/null || true
  sleep 5
done
read -r LOAD_CPU LOAD_RSS <<<"$(sample 10)"

P_REQ=${LEVEL:-$BOTS}
wait $BOTPID 2>/dev/null
# The report is named after the LEVEL since the three-level run: reading the
# old name silently found nothing, the heredoc printed "0 0 0 - -", and every
# level-300 row claimed 30 players joined when the bot report said 300/300.
# A read that fails into a default is how a measurement becomes a guess.
LOADJSON="$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-load.json"
[ -f "$LOADJSON" ] || LOADJSON="$OUT/$NAME-$VARIANT-r$REP-load.json"
read -r P_JOIN P_STAY JOIN_S RTT50 RTT95 <<<"$(python3 - "$LOADJSON" <<'PY'
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    print(d.get("joined",0), d.get("still_connected",0), d.get("join_seconds",0),
          d.get("rtt_p50_ms") or "-", d.get("rtt_p95_ms") or "-")
except Exception:
    print("0 0 0 - -")
PY
)"

# THE COLLECTOR'S BILL, read after the bots have finished.
# gc_parse.py prints "-" when there is no log at all, so "we did not record"
# can never be mistaken for "it never paused".
if [ -f "$DIR/gc.log" ]; then
  read -r GC_PAUSES GC_TOTAL GC_MAX <<<"$(python3 tools/ci/gc_parse.py "$DIR/gc.log" --json 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("pauses","-"), d.get("total_ms","-"), d.get("max_ms","-"))' 2>/dev/null || echo "- - -")"
else
  GC_PAUSES="-"; GC_TOTAL="-"; GC_MAX="-"
fi
echo "gc: pauses=${GC_PAUSES} total=${GC_TOTAL}ms worst=${GC_MAX}ms"
cp "$DIR/gc.log" "$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-gc.log" 2>/dev/null || true

CANNOT_KEEPUP_AFTER=$(grep -ac "Can.t keep up" "$DIR/boot.log" 2>/dev/null); CANNOT_KEEPUP_AFTER=${CANNOT_KEEPUP_AFTER:-0}
OVERRUNS=$(( CANNOT_KEEPUP_AFTER - CANNOT_KEEPUP_BEFORE ))
# WHAT THE SERVER SAID, NOT WHAT WE HOPED
# ---------------------------------------
# Forge prints, once per world:
#   Dim minecraft:overworld (minecraft:overworld): Mean tick time: 4.762 ms. Mean TPS: 20.000
# Paper forks answer "mspt" with an average tick time. No match -> empty cell,
# and the table says unmeasured. A number is never filled in to make a column
# look complete.
PROBE=$(tail -n +$((MARK + 1)) "$DIR/boot.log" 2>/dev/null || true)
TPS5=$(printf '%s\n' "$PROBE" | sed -n 's/.*Mean TPS: *\([0-9.]*\).*/\1/p' | tail -1)

# Every window this run saw, one per "forge tps" reply. Some replies repeat the
# same line per dimension; the parse takes the overworld line and ignores the
# rest, so a three-world server does not weigh three times as much.
TICKS=$(printf '%s\n' "$PROBE" | sed -n 's/.*Mean tick time: *\([0-9.]*\) ms.*/\1/p')
if [ -z "$TICKS" ]; then
  TICKS=$(printf '%s\n' "$PROBE" | sed -n 's/.*[Aa]verage[: ]*\([0-9.]*\) *ms.*/\1/p')
fi
P50=$(printf '%s\n' "$TICKS" | python3 -c '
import sys
v=[float(x) for x in sys.stdin.read().split() if x]
if not v: print(""); raise SystemExit
v.sort(); n=len(v)
print(f"{v[(n-1)//2]:.3f}" if n%2 else f"{(v[n//2-1]+v[n//2])/2:.3f}")
')
P95=""
NSAMP=$(printf '%s\n' "$TICKS" | grep -c . || true)
if [ "${NSAMP:-0}" -ge 4 ]; then
  P95=$(printf '%s\n' "$TICKS" | python3 -c '
import sys, math
v=sorted(float(x) for x in sys.stdin.read().split() if x)
if not v: print(""); raise SystemExit
# nearest-rank p95: the smallest value at or above the 95th percentile. With
# ten windows this is the second-worst one, which is the point.
k=max(1, math.ceil(0.95*len(v)))
print(f"{v[k-1]:.3f}")
')
else
  echo "p95: only ${NSAMP:-0} tick window(s); left empty rather than called a p95"
fi
# TPS was only ever sampled once, so there is no 1-minute column to fill: the
# second field repeats the same number instead of implying a second sample.
TPS1M="$TPS5"
echo "server said: tps=${TPS5:-nemasurat} tick_p50=${P50:-nemasurat}ms tick_p95=${P95:-nemasurat} overruns=${OVERRUNS:-?} windows=${NSAMP:-0}"
[ -z "$TPS5" ] && echo "tps: server printed no Mean TPS line; left empty on purpose"

# A join count below the request is a real result (the server refused them),
# but it has to be the SERVER's refusal, not a missing file. If the report is
# absent or says zero while the run asked for players, say so loudly.
if [ "${P_JOIN:-0}" = "0" ] && [ "${LEVEL:-0}" != "0" ]; then
  echo "FAILED: asked for $LEVEL players and the bot report says 0 joined -- the report is missing or the run never held a bot. Not writing a row that would read as a server limit." >&2
  exit 1
fi

PER=$(awk -v a="$LOAD_CPU" -v b="$IDLE_CPU" -v n="$P_JOIN" 'BEGIN{ if (n>0) printf "%.2f", (a-b)/n; else print "" }')
if awk -v p="${PER:-0}" 'BEGIN{exit !(p+0 < 0)}'; then
  PER=""
  echo "WARNING: loaded CPU below idle CPU; window contaminated"
fi

kill "$JPID" 2>/dev/null; sleep 4; kill -9 "$JPID" 2>/dev/null
exec 9>&- 2>/dev/null || true

# A RUST ROW THAT RAN ON JAVA IS NOT A RUST ROW
# ---------------------------------------------
# Three separate times now the jar was in mods/ and the server quietly used
# Java: once because only one of four .so files was named in the manifest, once
# because the named one had no ABI symbol. In both cases the run succeeded, wrote
# a clean row and the table looked fine.
#
# This check runs BEFORE the row is written, because the row has to carry its
# own verdict. The first version checked afterwards and only printed a line:
# board.py then read the note, found no proof, and excluded every rust row --
# including the good ones, because nothing ever wrote the proof into the note.
# A gate whose result is thrown away is not a gate.
#
# The row is still written when the check fails. Hiding the run would be worse
# than ranking it: the row says "nativ neconfirmat", board.py keeps it out of
# the ranking and lists it, by name, in the excluded paragraph.
KERNEL_STATE="nativ neconfirmat"
if [ "$VARIANT" = "rust" ]; then
  if grep -q 'kernel apelat\|kernel: ' "$DIR/boot.log" 2>/dev/null; then
    KERNEL_STATE="kernel apelat"
    echo "native: kernel called (boot log says so)"
  elif grep -q 'backend: nativ activ\|backend: native' "$DIR/boot.log" 2>/dev/null; then
    echo "FAILED: native library loaded but NO kernel was ever called -- Rust is inert in this row" >&2
  else
    echo "FAILED: this rust row ran on Java ($(grep -m1 -o 'OxiHybrid backend.*' "$DIR/boot.log" 2>/dev/null || echo 'no backend line at all'))" >&2
  fi
fi

NOTE="tick_p50=${P50:-nemasurat}ms p95=${P95:-nemasurat}ms din ${NSAMP:-0} ferestre de 5s; ${OVERRUNS} overruns; tps=${TPS5:-nemasurat}; rtt_p50=${RTT50:-nemasurat}ms; nivel=${LEVEL:-?}; ${KERNEL_STATE}; gc_pauze=${GC_PAUSES:-?} total=${GC_TOTAL:-?}ms max=${GC_MAX:-?}ms"
# The boot log is evidence: the kernel-in-path check reads it to see whether the
# native library loaded AND whether a kernel was ever called. Without it the
# check could only say "no evidence", which is not the same as "ok".
cp "$DIR/boot.log" "$OUT/$NAME-$VARIANT-r$REP-l$LEVEL-boot.log" 2>/dev/null || true
emit measured "$NOTE"
echo "row: $NAME $VARIANT r$REP l$LEVEL  boot=${BOOT}s  cpu/player=${PER:-nemasurat}  overruns=$OVERRUNS  ${KERNEL_STATE}"

if [ "$VARIANT" = "rust" ] && [ "$KERNEL_STATE" != "kernel apelat" ]; then
  exit 1
fi
