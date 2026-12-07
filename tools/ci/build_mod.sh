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

# The @Mod annotation is a marker with no members and no behaviour. Forge itself
# is not reachable from every environment (maven.minecraftforge.net is blocked in
# the agent's sandbox and not guaranteed on a runner), and a build that depends
# on a specific host to compile two empty lines is fragile for no reason.
#
# So the stub below is compiled into a classpath-only directory. The jar that
# ships does NOT contain it: at runtime Forge provides the real annotation, and a
# duplicate class in a mod jar is how class-loading conflicts start.
mkdir -p "$WORK/stub/net/minecraftforge/fml/common"
cat > "$WORK/stub/net/minecraftforge/fml/common/Mod.java" <<'EOF'
package net.minecraftforge.fml.common;
import java.lang.annotation.*;
/* Compile-only stub, empty on purpose: the members mirror the real annotation. */
@Retention(RetentionPolicy.RUNTIME)
@Target(ElementType.TYPE)
public @interface Mod {
    String value();
    @Retention(RetentionPolicy.RUNTIME)
    @Target({})
    @interface EventBusSubscriber { String modid() default ""; }
}
EOF
echo "compiling the @Mod stub"
javac --release 8 -nowarn -d "$WORK/stub-classes" \
  "$WORK/stub/net/minecraftforge/fml/common/Mod.java" || exit 1
CP="$WORK/stub-classes"
echo "the stub is compile-only; the shipped jar does not contain it, because at"
echo "runtime Forge provides the real annotation and a duplicate class in a mod"
echo "jar is how class-loading conflicts start"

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
# META-INF does not exist in the classes dir until something creates it: javac only
# writes package directories. The first jar shipped without mods.toml because of
# this, and a mod jar without mods.toml has no name, no version and no dependencies.
mkdir -p "$WORK/classes/META-INF"
cp mods/oxihybrid-core/src/main/resources/META-INF/mods.toml "$WORK/classes/META-INF/mods.toml"
[ -s "$WORK/classes/META-INF/mods.toml" ] || { echo "FAILED: mods.toml missing"; exit 1; }
JAR="$OUT/oxihybrid-core-0.1.0.jar"
rm -f "$JAR"
jar --create --file "$JAR" --manifest /dev/null -C "$WORK/classes" . 2>/dev/null \
  || (cd "$WORK/classes" && jar cf "$OLDPWD/$JAR" .)
echo "== built $JAR ($(stat -c%s "$JAR") bytes)"
unzip -l "$JAR" | tail -15
