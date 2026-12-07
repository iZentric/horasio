#!/usr/bin/env bash
# Build the mod jar with nothing but a JDK.
#
# The mod needs exactly one Forge symbol -- the @Mod annotation -- and no
# Minecraft class. ForgeGradle exists to compile mods that import Minecraft; this
# one does not, so pulling in a decompiled game to build it is unnecessary weight
# that had already cost three failed runs.
#
# The Forge annotation is compiled against any jar that contains FML: the
# Arclight server jar is one, it is downloadable from GitHub, and it is the same
# thing the jar will run beside.
set -uo pipefail

OUT="${OUT:-mods/oxihybrid-core/build/libs}"
FML_JAR="${FML_JAR:-}"
WORK=build/mod
mkdir -p "$WORK/classes" "$OUT" build

# 1. a jar that contains net/minecraftforge/fml/common/Mod.class
if [ -z "$FML_JAR" ] || [ ! -s "$FML_JAR" ]; then
  FML_JAR=build/fml.jar
  if [ ! -s "$FML_JAR" ]; then
    curl -fL --retry 3 --max-time 300 -o "$FML_JAR" \
      "https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar" || {
        echo "FAILED: could not download a jar containing FML"; exit 1; }
  fi
fi
echo "FML classpath: $FML_JAR"

# The annotation must be somewhere on the classpath before javac is blamed for
# not finding it. Arclight is a launcher, not a merged jar: FML lives either in
# its own libraries or inside the jar as a nested archive, so the search covers
# both. The first version looked only at the top level and concluded the
# annotation was missing.
CP="$FML_JAR"
find_fml() {
  local jar="$1"
  unzip -l "$jar" 2>/dev/null | grep -q 'net/minecraftforge/fml/common/Mod.class' && return 0
  return 1
}
if ! find_fml "$FML_JAR"; then
  echo "FML not at the top level of $FML_JAR; looking inside nested jars"
  mkdir -p "$WORK/nested"
  unzip -o -q "$FML_JAR" '*.jar' -d "$WORK/nested" 2>/dev/null
  NESTED=""
  while IFS= read -r inner; do
    if find_fml "$inner"; then NESTED="$inner"; break; fi
  done < <(find "$WORK/nested" -name '*.jar' 2>/dev/null)
  if [ -n "$NESTED" ]; then
    echo "FML found in nested jar: $NESTED"
    CP="$FML_JAR:$NESTED"
  else
    echo "FAILED: no FML annotation anywhere in the Arclight jar"
    unzip -l "$FML_JAR" | head -20
    exit 1
  fi
fi
echo "FML annotation on the classpath"

# 2. compile. --release 8 so the jar loads on a 1.16.5 server running JDK 8,
#    even though the build itself may run on 17.
find mods/oxihybrid-core/src/main/java -name '*.java' > build/mod-sources.txt
echo "compiling $(wc -l < build/mod-sources.txt) sources"
javac --release 8 -encoding UTF-8 -nowarn \
      -cp "$CP" -d "$WORK/classes" @build/mod-sources.txt || {
        echo "FAILED: javac"; exit 1; }

# 3. the native libraries, if they were built. A jar without them is still a
#    valid mod: NativeProbe reports the native side absent and Java runs.
NATIVES=""
if ls native/target/release/*.so >/dev/null 2>&1; then
  mkdir -p "$WORK/classes/natives"
  cp native/target/release/*.so "$WORK/classes/natives/"
  NATIVES=$(ls native/target/release/*.so | wc -l)
  echo "packed $NATIVES native libraries"
else
  echo "no native libraries built: the jar will run Java-only, by design"
fi

# 4. jar
cp mods/oxihybrid-core/src/main/resources/META-INF/mods.toml "$WORK/classes/META-INF/mods.toml"
JAR="$OUT/oxihybrid-core-0.1.0.jar"
rm -f "$JAR"
jar --create --file "$JAR" --manifest /dev/null -C "$WORK/classes" . 2>/dev/null \
  || (cd "$WORK/classes" && jar cf "$OLDPWD/$JAR" .)
echo "== built $JAR ($(stat -c%s "$JAR") bytes)"
unzip -l "$JAR" | tail -15
