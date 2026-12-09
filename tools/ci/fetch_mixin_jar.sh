#!/usr/bin/env bash
# Find the real Mixin annotations, from whatever is already on disk.
#
# WHY THIS IS A SCRIPT AND NOT A CURL TO MAVEN
# --------------------------------------------
# build_mod.sh compiles our mixin against the REAL org.spongepowered.asm.mixin
# annotations. A stub would be a second copy of a class Forge provides, and a
# duplicate class in a mod jar is how class-loading conflicts start -- so the
# annotations have to come from a jar that really contains them.
#
# Two things were wrong with the first attempt:
#
#   1. hold.yml curled the Arclight server jar and grepped its file list for
#      "org/spongepowered/asm/mixin/Mixin.class". Arclight is a Forge hybrid;
#      Forge keeps its libraries as NESTED jars inside the server artifact, not
#      as bare classes at the root. The grep matched nothing and the step
#      failed with "server jar has no Mixin annotations" -- while the jar was
#      perfectly fine. That is a check that measures where a library is stored,
#      not whether it is there.
#
#   2. maven.minecraftforge.net is not reachable from every environment, and
#      repo1.maven.org is not reachable from the agent's sandbox either. A build
#      that needs a specific host to compile two annotations is fragile for no
#      reason.
#
# So: look inside the server jar first, direct entries and nested jars alike;
# fall back to Maven Central only when the server jar genuinely has no Mixin,
# and say which path was taken so a build log is never ambiguous.
set -uo pipefail

SERVER_JAR="${1:-}"
OUT="${2:-build/mixin-annotations.jar}"
mkdir -p "$(dirname "$OUT")"

have_mixin() {
  # A jar "has Mixin" if the annotation class is reachable at the top level.
  unzip -l "$1" 2>/dev/null | grep -q 'org/spongepowered/asm/mixin/Mixin\.class'
}

if [ -n "$SERVER_JAR" ] && [ -f "$SERVER_JAR" ]; then
  if have_mixin "$SERVER_JAR"; then
    echo "mixin annotations: $SERVER_JAR (at the root of the server jar)"
    cp -f "$SERVER_JAR" "$OUT"
    exit 0
  fi

  # Nested libraries: extract every *.jar entry whose path mentions mixin, then
  # keep the first one that actually contains the annotation.
  TMP=build/mixinlib
  rm -rf "$TMP"; mkdir -p "$TMP"
  mapfile -t NESTED < <(unzip -Z1 "$SERVER_JAR" 2>/dev/null | grep -iE '\.jar$' | grep -i 'mixin')
  i=0
  for entry in "${NESTED[@]}"; do
    i=$((i+1))
    base="$TMP/$(basename "$entry")"
    unzip -p "$SERVER_JAR" "$entry" > "$base" 2>/dev/null || continue
    if have_mixin "$base"; then
      echo "mixin annotations: nested in $(basename "$SERVER_JAR") -> $entry"
      cp -f "$base" "$OUT"
      exit 0
    fi
  done
  echo "server jar has $((${#NESTED[@]})) nested jars matching 'mixin', none with the annotation"
fi

# Last resort: Maven, in the order that matches how a 1.16.5 Forge server
# resolves. The Arclight artifact is a BOOTSTRAP -- it has no nested Forge
# libraries because it downloads them on first boot, which is why mixinlib/ was
# empty and this fallback is the normal path, not an edge case.
#
# Forge 1.16.5 (36.2.x) ships Mixin 0.8.4. Three hosts, tried in order, because
# no single Maven host is reachable from every environment: repo1.maven.org is
# blocked in the agent's sandbox, and a build that depends on one host is a
# build that fails for a reason unrelated to its code.
for URL in \
  "https://maven.minecraftforge.net/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar" \
  "https://repo1.maven.org/maven2/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar" \
  "https://libraries.minecraft.net/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar"
do
  echo "fetching $URL"
  if curl -fsSL --retry 2 --max-time 120 -o "$OUT.part" "$URL"; then
    mv "$OUT.part" "$OUT"
    if have_mixin "$OUT"; then
      echo "mixin annotations: Maven, sha1 $(sha1sum "$OUT" | cut -d' ' -f1)  <-- pin this"
      exit 0
    fi
    echo "  downloaded, but no org/spongepowered/asm/mixin/Mixin.class inside"
  fi
done
echo "FAILED: no local jar has the annotations and no Maven host answered"
exit 1
