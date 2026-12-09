#!/usr/bin/env bash
# Turn the client modpack into an honest server modpack.
#
# WHY THIS FILE EXISTS
# --------------------
# Every capacity number this project has recorded was measured on servers with
# an empty mods/ directory. bench/lineup/modpack/mods does not exist, and the
# client pack sits in client/mods where a server cannot see it. So "100 players"
# meant a hundred bots standing in a void with no mods loaded -- a measurement of
# a server nobody runs.
#
# It cannot be fixed by copying all fourteen client jars. A server modpack is a
# different question from a client modpack, and getting it wrong in the other
# direction is worse than an empty folder: a mod that needs the client renderer
# crashes the server at boot, and a boot failure under load looks exactly like a
# server that cannot hold players.
#
# So each jar is sorted into one of three piles by what it is, and the third
# pile is printed rather than guessed:
#
#   RUNTIME  client-and-server mods: registered in a world, must be on both
#            sides, safe to load on a dedicated server
#   LIBRARY  dependencies the RUNTIME jars declare: useless alone, fatal if
#            missing, so they travel with them
#   CLIENT   rendering, shaders, HUD, minimaps, keybinds, sound: a dedicated
#            server has no renderer and several of these crash or spin at boot
#
# The list below is the classification, in one place, with the reason on the
# line. A jar that is in none of the three lists is reported as UNKNOWN and the
# script fails: silently dropping a mod changes what is being measured, and
# silently including one can stop the server from booting.
set -uo pipefail

SRC="${SRC:-bench/lineup/modpack/client/mods}"
DST="${DST:-bench/lineup/modpack/mods}"
mkdir -p "$DST"

# --- CLIENT: no renderer on a dedicated server ------------------------------
# Evidence, not opinion: mods.toml declares side="CLIENT" for the first two,
# and the other three only touch the renderer/HUD. Installing any of these on a
# server either does nothing or throws during boot.
CLIENT="
entitycollisionfpsfix-1.16-1.0.1.jar   mods.toml side=CLIENT (renderer fix)
out_of_sight-1.16.4-1.0.1.jar   mods.toml side=CLIENT (client culling)
Modernxl 1.16.5.jar   shader/renderer replacement
obfuscate-0.6.3-1.16.5.jar   hides names in the HUD
"

# --- RUNTIME: world content and game logic; the server must have them ------
RUNTIME="
Clumps-6.0.0.28.jar   merges XP orbs -- a SERVER perf mod, and
                                       the direct rival of our clumps_xp kernel
Pizzaland_v68.jar   blocks, items, world content
cfm-7.0.0pre22-1.16.3.jar   furniture: block entities, ticking
vehicle-mod-0.45.2-1.16.5 (1).jar   moving entities
additional-guns-0.7.1-1.16.5.jar   items and projectiles
cgm-1.2.6-1.16.5.jar   guns and projectiles
pamhc2foodcore-1.16.3-1.0.2.jar   food items
modernlife-1.16.5-1.15.jar   blocks and items
connectivity-2.4-1.16.5.jar   login/network compatibility, both sides
lazydfu-0.1.3.jar   startup tweak, declares side=BOTH
"

# --- LIBRARY: nothing alone, required by the above --------------------------
LIBRARY="
"

# --- classification --------------------------------------------------------
# Membership is decided by the first whitespace-separated field of each line,
# so a list can explain itself on the same line it names a jar.
in_list() {
  # Two filename shapes exist in this pack and both were silently unmatched
  # once: most names are one word, "Modernxl 1.16.5.jar" and
  # "vehicle-mod-0.45.2-1.16.5 (1).jar" are not. So the whole line up to the
  # reason is compared, with the reason separated by THREE spaces -- two spaces
  # are how "(1)" and "1.16.5" are already written inside those filenames.
  printf '%s\n' "$1" | awk -v want="$2" '
    index($0, want "   ") == 1 || $0 == want { found = 1 }
    END { exit found ? 0 : 1 }'
}

copied=0; skipped=0; unknown=""
for jar in "$SRC"/*.jar; do
  [ -f "$jar" ] || continue
  base=$(basename "$jar")
  # The lists carry a reason after each filename, so the match is on the first
  # field. An exact-line match silently matched nothing once already.
  if in_list "$RUNTIME" "$base" || in_list "$LIBRARY" "$base"; then
    cp -f "$jar" "$DST/"
    echo "server   $base"
    copied=$((copied+1))
  elif in_list "$CLIENT" "$base"; then
    echo "client   $base   (not copied: no renderer on a server)"
    skipped=$((skipped+1))
  else
    unknown="$unknown$base\n"
  fi
done

if [ -n "$unknown" ]; then
  echo
  echo "FAILED: these jars are in no list, so what they are is unknown:"
  printf "$unknown" | sed 's/^/  /'
  echo "Add each to RUNTIME, LIBRARY or CLIENT with its reason. Guessing either"
  echo "way changes what is being measured."
  exit 1
fi

echo
echo "server modpack: $DST  ($copied jars, $skipped client-only)"
# A server modpack with zero jars is the bug this script was written for.
[ "$copied" -gt 0 ] || { echo "FAILED: no jars copied; the server would boot empty"; exit 1; }
