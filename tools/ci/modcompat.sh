#!/usr/bin/env bash
# Does this server boot AND actually load the mod set?
#
# The lineup answers "how expensive". This answers a different question that a
# timing table cannot: "does it start at all with the mods in, and did the mods
# really load". A server that boots without Farmer's Delight because the jar
# caused a class error and Forge skipped it looks identical to a server that
# loaded it -- unless the log is read.
#
# Usage: modcompat.sh <jar> <name> <port>
# Writes: bench/lineup/<day>/<name>.compat.csv  (one row, no header)
set -uo pipefail
JAR="${1:?jar}"; NAME="${2:?name}"; PORT="${3:?port}"
DAY="${DAY:-$(date -u +%Y-%m-%d)}"
OUT="bench/lineup/$DAY"
DIR="srv-compat/$NAME"
rm -rf "$DIR"; mkdir -p "$OUT" "$DIR/mods" "$DIR/plugins"
ROW="$OUT/$NAME.compat.csv"
RESULT="failed"; NOTE=""

fail() {
  RESULT="failed"; NOTE="$1"
  echo "FAILED: $1"
  cp "$DIR/boot.log" "$OUT/$NAME.compat-boot.log" 2>/dev/null || true
  printf '%s,%s,%s,%s\n' "$NAME" "$RESULT" "${MODS_FOUND:-0}" "${NOTE//,/;}" > "$ROW"
  exit 1
}

# Same list as the lineup: whatever is in modlist.txt, nothing more.
while IFS=$'\t' read -r url name kind; do
  case "$url" in ''|\#*) continue ;; esac
  case "$kind" in
    plugin) t="$DIR/plugins" ;;
    *)      t="$DIR/mods" ;;
  esac
  curl -fsSL --retry 3 --max-time 300 -o "$t/$name" "$url" || fail "cannot download $name"
done < tools/ci/modlist.txt
[ -n "${MODJAR:-}" ] && cp "$MODJAR" "$DIR/mods/"
EXPECTED=$(ls "$DIR/mods" | wc -l)

if [ -n "${FORGE_HOME:-}" ]; then
  cp -r "$FORGE_HOME"/. "$DIR/"
  LAUNCH=""
  for c in run.sh unix_args.txt forge-1.16.5-36.2.34.jar; do
    [ -e "$DIR/$c" ] && LAUNCH="$c" && break
  done
else
  cp "$JAR" "$DIR/server.jar"; LAUNCH="server.jar"
fi

printf 'eula=true\n' > "$DIR/eula.txt"
mkdir -p "$DIR/config"
printf 'level-type=FLAT\nlevel-seed=0\nonline-mode=false\nserver-port=%s\nview-distance=6\nmax-tick-time=-1\nmotd=compat\n' "$PORT" > "$DIR/server.properties"

( cd "$DIR" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC -jar "$LAUNCH" nogui > boot.log 2>&1 ) &
JPID=$!
for _ in $(seq 1 150); do
  grep -q 'Done (' "$DIR/boot.log" 2>/dev/null && break
  kill -0 "$JPID" 2>/dev/null || break
  sleep 2
done
kill "$JPID" 2>/dev/null; sleep 3; kill -9 "$JPID" 2>/dev/null

LOG="$DIR/boot.log"
cp "$LOG" "$OUT/$NAME.compat-boot.log" 2>/dev/null || true
grep -q 'Done (' "$LOG" || fail "nu a pornit cu modurile (vezi $NAME.compat-boot.log)"

# Which mod files did Forge actually take? 1.16.5 prints "Mod File: /path/x.jar"
# for every jar it loads. Counting the expected filenames that appear there is
# the difference between "the server started" and "your mods are running".
MODS_FOUND=0
for f in $(ls "$DIR/mods"); do
  grep -qaF "$f" "$LOG" && MODS_FOUND=$((MODS_FOUND+1))
done
PLUGINS_LOADED=0
for f in $(ls "$DIR/plugins" 2>/dev/null); do
  grep -qai 'Enabling' "$LOG" && PLUGINS_LOADED=1
done

# Errors that name our jars: a class error in a mod is the failure this script
# exists to catch, and Forge only writes it in the log.
ERRORS=$(grep -acE 'Exception|Caused by' "$LOG")
ERRORS_OURS=$(grep -aE 'Exception|Caused by' -A3 "$LOG" | grep -aciE 'oxihybrid|farmersdelight|essentials')

if [ "$MODS_FOUND" -lt "$EXPECTED" ]; then
  fail "doar $MODS_FOUND din $EXPECTED fișiere de moduri apar în log"
fi
if [ "$ERRORS_OURS" -gt 0 ]; then
  fail "$ERRORS_OURS erori care numesc modurile noastre"
fi

RESULT="ok"
NOTE="${MODS_FOUND}/${EXPECTED} moduri încărcate; ${ERRORS} excepții în log (niciuna a modurilor)"
printf '%s,%s,%s,%s\n' "$NAME" "$RESULT" "$MODS_FOUND" "${NOTE//,/;}" > "$ROW"
echo "ok: $NOTE"
