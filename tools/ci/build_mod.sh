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

# Confirm the annotation is actually there before blaming javac for not finding it.
if ! unzip -l "$FML_JAR" | grep -q 'net/minecraftforge/fml/common/Mod.class'; then
  echo "FAILED: $FML_JAR does not contain net/minecraftforge/fml/common/Mod.class"
  unzip -l "$FML_JAR" | grep -i 'forge/fml/common/Mod' | head -5
  exit 1
fi
echo "FML annotation found"

# 2. compile. --release 8 so the jar loads on a 1.16.5 server running JDK 8,
#    even though the build itself may run on 17.
find mods/oxihybrid-core/src/main/java -name '*.java' > build/mod-sources.txt
echo "compiling $(wc -l < build/mod-sources.txt) sources"
javac --release 8 -encoding UTF-8 -nowarn \
      -cp "$FML_JAR" -d "$WORK/classes" @build/mod-sources.txt || {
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
