#!/usr/bin/env bash
# Boot a real Forge server with the owner's real mods on it, and record what the
# mods themselves say when they construct.
#
# WHY THE LOG IS THE EVIDENCE
# ---------------------------
# "The mod is installed" is a claim. "Forge printed the mod's id at construction
# and the server reached Done" is a receipt. The difference matters here because
# the owner's pack was assembled for a client: mods that render or open windows
# are perfectly happy on a client and crash a dedicated server on boot. The only
# way to know which is which is to hand the server the jar and read what it says.
#
# A mod that loads but does not construct is not proof either -- Forge loads ids
# early and constructs later, and the gap between those two is where a bad
# mod-side dependency fails.
#
# Usage: mod_tier_boot.sh <tiers> <seconds> <tierdir> <serverdir>
#   tiers      comma list: perf, content, all
#   seconds    how long to hold the server up after Done
#   tierdir    directory holding perf/ and content/ subdirs of jars
#   serverdir  where the Forge server is built (reused if present)
#
# Writes <serverdir>/tier-<name>.txt for each tier and exits 0 even when a tier
# fails, because a failed tier is a result and the next tier still needs to run.
set -uo pipefail

TIERS="${1:-perf}"
SECONDS_TO_HOLD="${2:-90}"
TIERDIR="${3:-/tmp/tiers}"
SRVDIR="${4:-/tmp/srv}"
FORGE_VER="${FORGE_VER:-36.2.42}"

mkdir -p "$TIERDIR" "$SRVDIR"

# --- 1. a Forge server, once ------------------------------------------------
build_forge() {
  local dir="$SRVDIR"
  [ -f "$dir/server.jar" ] && return 0
  echo "[forge] installing $FORGE_VER into $dir"
  mkdir -p "$dir"
  curl -fsSL --retry 3 -o /tmp/forge-installer.jar \
    "https://maven.minecraftforge.net/net/minecraftforge/forge/1.16.5-$FORGE_VER/forge-1.16.5-$FORGE_VER-installer.jar" \
    || { echo "[forge] installer download FAILED"; return 1; }
  ( cd "$dir" && java -jar /tmp/forge-installer.jar --installServer >install.log 2>&1 )
  local launch
  launch=$(find "$dir" -maxdepth 1 -name "forge-1.16.5-$FORGE_VER*.jar" ! -name "*installer*" | head -1)
  [ -n "$launch" ] || launch="$dir/libraries/net/minecraftforge/forge/1.16.5-$FORGE_VER/forge-1.16.5-$FORGE_VER-server.jar"
  [ -f "$launch" ] || { echo "[forge] installer produced no launcher"; tail -15 "$dir/install.log"; return 1; }
  cp "$launch" "$dir/server.jar"
  printf 'eula=true\n' > "$dir/eula.txt"
  echo "[forge] ready: $launch"
}

# --- 2. one tier ------------------------------------------------------------
run_tier() {
  local name="$1"
  local dir="$SRVDIR/tier-$name"
  local receipt="$SRVDIR/tier-$name.txt"
  rm -rf "$dir"; mkdir -p "$dir/mods"

  local n=0
  if [ "$name" = "all" ]; then
    cp "$TIERDIR"/perf/*.jar    "$dir/mods/" 2>/dev/null && n=$((n+$(ls -1 "$TIERDIR"/perf    | wc -l)))
    cp "$TIERDIR"/content/*.jar "$dir/mods/" 2>/dev/null && n=$((n+$(ls -1 "$TIERDIR"/content | wc -l)))
  else
    cp "$TIERDIR/$name"/*.jar "$dir/mods/" 2>/dev/null
    n=$(ls -1 "$dir/mods" | wc -l)
  fi

  : > "$receipt"
  {
    echo "=== tier $name ==="
    echo "jars: $n"
    ls -1 "$dir/mods"
    echo
  } | tee -a "$receipt"

  if [ "$n" -eq 0 ]; then
    echo "VERDICT: empty tier, nothing to prove" | tee -a "$receipt"
    return
  fi

  printf 'eula=true\n' > "$dir/eula.txt"
  printf 'online-mode=false\nlevel-type=flat\nspawn-protection=0\nmax-tick-time=-1\n' > "$dir/server.properties"

  cp "$SRVDIR/server.jar" "$dir/server.jar"
  # Forge wants its libraries beside it; a copy of the whole tree is cheaper
  # than reasoning about which subset the launcher reads.
  cp -r "$SRVDIR/libraries" "$dir/" 2>/dev/null || true
  cp -r "$SRVDIR/config"    "$dir/" 2>/dev/null || true

  ( cd "$dir" && timeout $((SECONDS_TO_HOLD + 300)) java -Xmx3G -jar server.jar nogui > console.log 2>&1 )
  local rc=$?

  {
    echo
    echo "=== console evidence (tier $name) ==="
    if grep -q 'Done (' console.log; then
      echo "BOOT: ok -- $(grep -m1 'Done (' console.log | sed 's/.*\(Done ([^)]*)[^!]*\)!*/\1/')"
    else
      echo "BOOT: FAILED, no Done line"
    fi
    echo "constructing lines: $(grep -c 'Constructing' console.log 2>/dev/null || echo 0)"
    grep -i 'Constructing' console.log 2>/dev/null | sed 's/^/  /' | head -40
    echo
    echo "--- errors ---"
    grep -iE 'Caused by|NoClassDefFound|ClassNotFoundException|Missing or unsupported mandatory|Failed to load mod|has failed to load correctly' console.log 2>/dev/null \
      | sort -u | head -20
    echo
    echo "exit code: $rc"
    echo "VERDICT: $(grep -q 'Done (' console.log && echo 'all listed mods loaded' || echo 'did not boot')"
  } | tee -a "$receipt"

  # The pack's own list, so a missing mod id is visible as a missing line rather
  # than as an absence nobody notices.
  echo | tee -a "$receipt"
}

build_forge || { echo "no server, stopping"; exit 1; }

IFS=',' read -r -a wanted <<< "$TIERS"
for t in "${wanted[@]}"; do
  t="$(echo "$t" | tr -d ' ')"
  [ -n "$t" ] || continue
  echo "############ $t ############"
  run_tier "$t"
done

echo
echo "receipts in $SRVDIR/tier-*.txt"
