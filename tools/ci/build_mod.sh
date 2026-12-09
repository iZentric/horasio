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
# The jar built here ships the decision layer, not the Mixin: a Mixin needs
# org.spongepowered.asm and net.minecraft.* on the classpath, and the whole point
# of this build is that it needs neither. The file is compiled and checked by
# tools/ci/verify_mixin_sources.py against stubs, and by the Forge build when one
# exists. Shipping a .java that javac cannot see here would break this build for
# a file that would not work in the jar anyway -- the mixin config names a class
# the jar must contain, so a jar built here without it is a jar that fails at load
# with "mixin config refers to a missing class", which is at least visible.
find mods/oxihybrid-core/src/main/java -name '*.java' \
  ! -path '*/mixin/*' > build/mod-sources.txt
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

# 3a. EVERY library has to be loadable by name, not just the one the manifest
#     names. NativeProbe loads exactly `natives/<library.name>`; the other three
#     .so files were packed and never loaded, which is why 'backend: native'
#     never appeared in a server log even though the jar contained Rust.
#     One probe per .so, one manifest line per .so.
if [ -n "$NATIVES" ]; then
  # The ABI witness is the library that EXPORTS nativeAbiVersion, and the
  # manifest must name it first. The first version named whatever `ls` returned
  # first, so the probe loaded afk_idle as the witness, found no ABI symbol
  # there, and the mod logged 'backend EROARE ... ruleaza pe Java pur' -- Rust
  # present in the jar, refused at boot. A witness is not a file, it is a file
  # with the symbol.
  WITNESS=""
  for so in native/target/release/*.so; do
    if nm -D --defined-only "$so" 2>/dev/null | grep -q 'Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion'; then
      WITNESS=$(basename "$so"); break
    fi
  done
  [ -n "$WITNESS" ] || { echo "FAILED: no .so exports nativeAbiVersion; the probe has nothing to load first"; exit 1; }
  echo "ABI witness: $WITNESS"
  {
    echo "# Written by tools/ci/build_mod.sh. Not edited by hand."
    echo "library.count=$NATIVES"
    # witness first, it is index 0 by construction
    echo "library.0.name=$WITNESS"
    echo "library.0.platform=linux-x86_64"
    i=1
    for so in native/target/release/*.so; do
      base=$(basename "$so")
      [ "$base" = "$WITNESS" ] && continue
      echo "library.$i.name=$base"
      echo "library.$i.platform=linux-x86_64"
      i=$((i+1))
    done
    # kept for the older single-library reader
    echo "library.name=$WITNESS"
    echo "library.platform=linux-x86_64"
    echo "native.count=$NATIVES"
  } > "$WORK/classes/oxihybrid-native.properties"
  cat "$WORK/classes/oxihybrid-native.properties"
fi

# 4. jar
# META-INF does not exist in the classes dir until something creates it: javac only
# writes package directories. The first jar shipped without mods.toml because of
# this, and a mod jar without mods.toml has no name, no version and no dependencies.
# 3b. the manifest the probe reads. Written by the build, next to the natives it
#     describes, so it cannot claim a library the jar does not have:
#     NativeProbe treats a manifest promising a missing file as a build error,
#     which is exactly what it is.


# 3c. the resource pack descriptor. Forge warns twice per boot without it.
cp mods/oxihybrid-core/src/main/resources/pack.mcmeta "$WORK/classes/pack.mcmeta"

mkdir -p "$WORK/classes/META-INF"
cp mods/oxihybrid-core/src/main/resources/META-INF/mods.toml "$WORK/classes/META-INF/mods.toml"
[ -s "$WORK/classes/META-INF/mods.toml" ] || { echo "FAILED: mods.toml missing"; exit 1; }

# 3d. THE MIXIN CONFIG, WHICH mods.toml NAMES AND THE JAR DID NOT CARRY.
#     mods.toml has said `mixins="oxihybrid-core.mixins.json"` since the mixin
#     landed, and this script copied mods.toml and pack.mcmeta and nothing else.
#     A jar whose manifest points at a config it does not contain fails at load
#     with "mixin config refers to a missing file" -- and only that, so the
#     mod still looked like it loaded. Checked by name, not by a glob: a copied
#     file with the wrong name is the same failure with a greener log.
MIXIN_CFG=mods/oxihybrid-core/src/main/resources/oxihybrid-core.mixins.json
if [ -f "$MIXIN_CFG" ]; then
  cp "$MIXIN_CFG" "$WORK/classes/oxihybrid-core.mixins.json"
  echo "packed the mixin config: $(basename "$MIXIN_CFG")"
fi
JAR="$OUT/oxihybrid-core-0.1.0.jar"
rm -f "$JAR"
jar --create --file "$JAR" --manifest /dev/null -C "$WORK/classes" . 2>/dev/null \
  || (cd "$WORK/classes" && jar cf "$OLDPWD/$JAR" .)
echo "== built $JAR ($(stat -c%s "$JAR") bytes)"
unzip -l "$JAR"

# The listing above is the evidence: every line below must be present, and a
# missing one is a failed build, not a warning. `unzip -l | tail` had already
# hidden which natives were packed once; grepping for the exact names cannot.
echo "== checks"
# Every .so the workspace built must be in the jar, and the check derives its
# list from the build directory instead of naming four libraries by hand. The
# hand-written list was correct for four kernels and silently wrong at five and
# eight -- it would have passed while three kernels sat unpacked and unreachable.
NEEDED="META-INF/mods.toml pack.mcmeta oxihybrid-native.properties ro/oxihybrid/core/OxiHybridCore.class"
# The config mods.toml names, when one exists. Without this line the file above
# could be copied and still absent from the jar and this build would pass.
if [ -f "$MIXIN_CFG" ]; then NEEDED="$NEEDED oxihybrid-core.mixins.json"; fi
for so in native/target/release/*.so; do
  NEEDED="$NEEDED natives/$(basename "$so")"
done
for need in $NEEDED; do
  if unzip -l "$JAR" | grep -q " $need\$"; then
    echo "ok   $need"
  else
    echo "MISS $need"
    MISSING=1
  fi
done
[ "${MISSING:-0}" = "0" ] || { echo "FAILED: jar is missing files listed above"; exit 1; }
echo "all required entries present"

# 4. AND CAN ANY OF IT BE CALLED? The NEEDED list above passes for a jar whose
#    every .so is packed and whose every class predates the native path. It
#    cannot see that nine JNI sink declarations live in hybrid/src/main/java,
#    which this script does not compile: symbols present, callers absent, Rust
#    idle. The checker opens the finished jar and reads its class files, so it
#    answers about the artifact rather than the source tree.
if ! python3 tools/ci/verify_jar_reachability.py "$JAR"; then
  echo "FAILED: the jar contains Rust that nothing in it can call"
  exit 1
fi
