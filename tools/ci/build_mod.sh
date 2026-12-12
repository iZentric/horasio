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

# THE COMPILER IS A VARIABLE, NOT AN ASSUMPTION.
# Eleven javac calls in this file, and every one of them failed on a machine
# without a JDK with the same three words. tools/ci/javac_shim.sh uses a real
# javac when there is one, and fetches the Eclipse compiler when there is not.
JAVAC_BIN="${JAVAC_BIN:-bash $(dirname "${BASH_SOURCE[0]}")/javac_shim.sh}"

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
$JAVAC_BIN --release 8 -nowarn -d "$WORK/stub-classes" \
  "$WORK/stub/net/minecraftforge/fml/common/Mod.java" || exit 1
CP="$WORK/stub-classes"
echo "the stub is compile-only; the shipped jar does not contain it, because at"
echo "runtime Forge provides the real annotation and a duplicate class in a mod"
echo "jar is how class-loading conflicts start"

# 2. compile. --release 8 so the jar loads on a 1.16.5 server running JDK 8,
#    even though the build itself may run on 17.
# THE MIXIN IS IN THE JAR NOW, AND IT WAS NOT BEFORE.
#
# Every jar this project has ever shipped excluded */mixin/* from compilation:
# the reason was that a Mixin needs net.minecraft.* and org.spongepowered.asm,
# and this build was deliberately dependency-free. The consequence was measured
# on a real server and printed by our own code:
#
#     OxiHybrid hook: collision sweeps seen: 0, of which 0 were big enough
#
# Zero. Not "few" -- the class was not in the jar, so it could not apply. Three
# weeks of a Rust kernel with parity and 819 holdout vectors, and the one file
# that would let it see a tick was never compiled.
#
# The fix is not to add ForgeGradle (three runs died there). It is to compile
# the mixin against:
#   * Minecraft types: stubs, generated from verify_mixin_sources.py's own dict
#     so the build and the checker cannot disagree, never packed into the jar;
#   * Mixin annotations: the REAL ones, out of the server jar the mod runs
#     beside -- the same jar that is downloaded for every CI cell.
# A stub for org.spongepowered.asm.mixin would be a second copy of a class Forge
# provides, and a duplicate class in a mod jar is how class conflicts start.
#
# The mixin config gains "refmap": false at the same time. Without a refmap Mixin
# resolves the method name literally, and "func_241457_a_" is the SRG name that
# exists in the obfuscated server jar -- which is exactly what runs in
# production. The config carried a comment saying this; the comment was not a
# setting.
find mods/oxihybrid-core/src/main/java -name '*.java' > build/mod-sources.txt
echo "sources include the mixin: $(grep -c '/mixin/' build/mod-sources.txt) file(s)"
MAIN_SOURCES=build/mod-main-sources.txt
MIXIN_SOURCES=build/mod-mixin-sources.txt
grep -v '/mixin/' build/mod-sources.txt > "$MAIN_SOURCES" || true
grep    '/mixin/' build/mod-sources.txt > "$MIXIN_SOURCES" || true

echo "compiling $(wc -l < "$MAIN_SOURCES") sources (decision layer)"
$JAVAC_BIN --release 8 -encoding UTF-8 -nowarn \
      -cp "$CP" -d "$WORK/classes" @"$MAIN_SOURCES" || {
        echo "FAILED: javac"; exit 1; }

# The Mixin needs Minecraft types and org.spongepowered.asm. Both are compile-
# only: the stubs are never packed, and the annotations come from the server
# jar, which at runtime Forge already provides.
if [ -s "$MIXIN_SOURCES" ]; then
  MIXIN_OK=1
  MIXIN_ANNOTATIONS="${MIXIN_ANNOTATIONS:-${MIXIN_SERVER_JAR:-}}"
  if [ -z "${MIXIN_SERVER_JAR:-}" ] || [ ! -f "${MIXIN_SERVER_JAR:-}" ]; then
    echo "no MIXIN_SERVER_JAR: the mixin cannot be compiled, and this build"
    echo "will produce a jar WITHOUT it. The reachability check below fails"
    echo "that jar, on purpose: a mod that reports 'native active' and sees"
    echo "zero sweeps is the exact failure this script was changed for."
    MIXIN_OK=0
  fi
  if [ "$MIXIN_OK" = "1" ]; then
    # Refresh the stubs from the checker's own table, so a signature that moves
    # in one place moves everywhere.
    python3 - <<'PYS' || { echo "FAILED: cannot write mixin stubs"; exit 1; }
import sys, pathlib
sys.path.insert(0, "tools/ci")
import verify_mixin_sources as v
out = pathlib.Path("build/mixin-stubs")
for rel, body in v.STUBS.items():
    # ONLY the Minecraft types. verify_mixin_sources carries stubs for
    # org.spongepowered.asm as well, because its own check compiles in a
    # temporary directory with nothing else on the classpath -- but writing
    # those out here would compile our mixin against a FAKE @Mixin while the
    # real annotations sat unused in MIXIN_SERVER_JAR, which is the opposite of
    # what this build promises. A fake annotation produces a class that loads
    # and does nothing at runtime: the exact "0 sweeps" bug, once more.
    if "/spongepowered/" in rel:
        continue
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(body, encoding="utf-8")
print("minecraft stubs only; the annotations come from the real jar")
PYS
    # $WORK/classes is on the classpath and it was NOT before: the mixin calls
    # EntityBoxHook.observeSweep, that class is compiled a few lines above into
    # $WORK/classes, and javac was given only the stubs and the server jar --
    # so the internal build answered "cannot find symbol: EntityBoxHook" and the
    # whole step failed before a single server booted. Our own classes are not
    # imports from elsewhere; they are what the jar is made of.
    # -proc:none IS THE FIX, AND IT TOOK A STACK TRACE TO SEE
    # ------------------------------------------------------
    # org.spongepowered:mixin ships an ANNOTATION PROCESSOR (the obfuscation
    # service that generates refmaps). javac discovers any processor on the
    # classpath and runs it, and Mixin's processor immediately needs
    # org.objectweb.asm.tree.MethodNode, which a mixin jar does not carry:
    #
    #   An annotation processor threw an uncaught exception.
    #   java.lang.NoClassDefFoundError: org/objectweb/asm/tree/MethodNode
    #     at org.spongepowered.asm.mixin.injection.struct.InjectionInfo...
    #   FAILED: javac (mixin)
    #
    # So the compiler died on a service we never asked for. It is also a service
    # we do not want: the mixin config sets "refmap": false, because there is no
    # refmap in this build and Mixin resolves the SRG name directly -- so the
    # processor has nothing to write.
    #
    # -proc:none turns annotation processing off entirely. If a refmap is ever
    # needed, the alternative is adding ASM to the classpath, not removing this.
    # THE STUBS ARE COMPILED, NOT SHIPPED, AND THE `-d` BELOW USED TO FORGET THAT
    # --------------------------------------------------------------------------
    # `-d "$WORK/classes"` sent the compiled stubs and the compiled mixin to the
    # same directory, and the jar is made from that directory. So the jar carried
    # net/minecraft/util/math/shapes/VoxelShapes.class -- our four-line stand-in,
    # with exactly two methods on it -- into a running server. The classloader
    # takes the first VoxelShapes it finds, Arclight's patches call a third method
    # on it, and the boot dies before Done with:
    #
    #   NoSuchMethodError: VoxelShape VoxelShapes.func_197873_a(d,d,d,d,d,d)
    #   at net.minecraft.server.Main.main(MainMixin.java:92)
    #   Fail to launch Arclight.
    #
    # A mod that is supposed to change nothing had replaced a core Minecraft
    # class with a stub. That is the whole reason the server would not boot, and
    # it looked like an Arclight bug for two runs.
    #
    # Now: stubs go to their own directory, which is never jarred.
    rm -rf "$WORK/stubclasses"; mkdir -p "$WORK/stubclasses"
    $JAVAC_BIN --release 8 -encoding UTF-8 -nowarn -proc:none \
          -cp "$CP:$MIXIN_ANNOTATIONS:$WORK/classes:$MIXIN_SERVER_JAR" \
          -d "$WORK/stubclasses" \
          $(find build/mixin-stubs -name '*.java') || { echo "FAILED: javac (stubs)"; exit 1; }
    # THE MIXIN COMPILES INTO ITS OWN DIRECTORY, NOT INTO THE MOD'S CLASSES.
    # --------------------------------------------------------------------
    # `-d "$WORK/classes"` is javac's output directory, and javac writes a
    # .class there for EVERY source it compiles -- including every stub on the
    # sourcepath it had to resolve while compiling the mixin. So the mod's
    # classes directory filled up with net/minecraft/... and com/mojang/...
    # copies, and the jar built from that directory shipped them. Arclight
    # refused the jar, correctly, with five "Extra com/mojang/..." lines.
    #
    # Compiling the mixin to $WORK/mixinclasses keeps the two apart: the stubs
    # are a compile-time fiction, the mod's classes are what ships. The jar is
    # built from $WORK/classes + $WORK/mixinclasses, and from nothing else.
    rm -rf "$WORK/mixinclasses"; mkdir -p "$WORK/mixinclasses"
    $JAVAC_BIN --release 8 -encoding UTF-8 -nowarn -proc:none \
          -cp "$CP:$MIXIN_ANNOTATIONS:$WORK/classes:$WORK/stubclasses:$MIXIN_SERVER_JAR" \
          -d "$WORK/mixinclasses" \
          @"$MIXIN_SOURCES" || { echo "FAILED: javac (mixin)"; exit 1; }
    # THE MIXIN COMPILES INTO ITS OWN DIRECTORY, AND IS THEN COPIED WITH AN
    # ABSOLUTE PATH.
    # -------------------------------------------------------------------
    # The copy used to read:
    #
    #     ( cd "$WORK/mixinclasses" && find . -name '*.class' \
    #         -exec cp --parents {} "$WORK/classes/" \; 2>/dev/null ) \
    #       || cp -rf "$WORK/mixinclasses"/. "$WORK/classes"/
    #
    # $WORK is relative ("build/mod"), so after the cd it pointed at
    # build/mod/mixinclasses/build/mod/classes -- a directory that does not
    # exist. cp failed for every file. `2>/dev/null` threw the error away, and
    # the subshell still exited 0 (find's status, not cp's), so the `||`
    # fallback never ran either.
    #
    # The result: javac compiled all five mixins, printed "mixin compiled
    # against mixin.jar", and then the classes were dropped on the floor. The
    # jar shipped with the native libraries, mods.toml and the mixin CONFIG --
    # and none of the classes that config names. That is why `shipped` was 0
    # while every build step reported success.
    #
    # Found by running it: the MISS lines for all five mixin classes in
    # .live/mod-jar.txt, on run 48948696492, after the Mixin download was
    # fixed and the build got far enough to reach the jar listing.
    #
    # So: absolute path, no error suppression, and the count is checked.
    WORK_ABS="$(cd "$WORK" && pwd)"
    before=$(find "$WORK_ABS/classes" -name '*.class' 2>/dev/null | wc -l)
    ( cd "$WORK/mixinclasses" && find . -name '*.class' -exec cp --parents {} "$WORK_ABS/classes/" \; ) \
      || { echo "FAILED: could not copy the compiled mixin classes into the mod's classes"; exit 1; }
    after=$(find "$WORK_ABS/classes" -name '*.class' 2>/dev/null | wc -l)
    if [ "$after" -le "$before" ]; then
      echo "FAILED: the mixin compiled but no class reached the jar's input directory"
      echo "        before=$before after=$after  (mixins in $WORK/mixinclasses:)"
      find "$WORK/mixinclasses" -name '*.class' | sed 's/^/        /'
      exit 1
    fi
    echo "mixin classes merged into the jar input: $((after - before)) file(s)"

    # AND THE CHECK THAT WOULD HAVE CAUGHT IT: the jar may not contain a single
    # class from the net/minecraft, net/minecraftforge or com/mojang trees. Those
    # belong to the server, never to a mod.
    for stale in $(find "$WORK/classes/net" "$WORK/classes/com" -name '*.class' 2>/dev/null); do
      echo "FAILED: the jar would ship $stale -- a Minecraft class inside a mod is"
      echo "        a classloader conflict by construction, not by accident"
      exit 1
    done
    echo "mixin compiled against $(basename "$MIXIN_SERVER_JAR")"
    echo "mixin annotations from $(basename "$MIXIN_ANNOTATIONS")"
  fi
fi

# 2b. RUN THE COMPRESSION PROOF, ON THE MACHINE THAT JUST COMPILED IT.
# -------------------------------------------------------------------
# PacketCompressHook had no test, and its first version compressed the JDK's
# OUTPUT instead of the payload -- a zlib stream of a zlib stream, which the
# client cannot read. Every fallback path was correct, so nothing would have
# looked wrong in a log: the server would have said "native active" and every
# player would have been kicked. The proof below starts one step earlier than a
# kernel round trip (it recovers what the Deflater was holding) and fails the
# BUILD, not a run three hours later.
echo "== running the compression proof"
mkdir -p "$WORK/proof"
$JAVAC_BIN --release 8 -encoding UTF-8 -nowarn -proc:none \
      -cp "$WORK/classes" -d "$WORK/proof" \
      mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/net/PacketCompressProof.java \
      || { echo "FAILED: the compression proof does not compile"; exit 1; }
java -cp "$WORK/classes:$WORK/proof" ro.oxihybrid.core.net.PacketCompressProof \
      || { echo "FAILED: PacketCompressHook would corrupt packets"; exit 1; }

# 3. the native libraries, if they were built. A jar without them is still a
#    valid mod: NativeProbe reports the native side absent and Java runs.
NATIVES=""
# A CARGO WORKSPACE PUTS ITS ARTIFACTS IN FIVE PLACES.
# ---------------------------------------------------
# A measurement server printed "jar fara parte nativa (build fara Rust)" on a
# machine where cargo had just built every crate. The reason: this glob was
# native/target/release/*.so, and the workspace root has no [[bin]], so cargo
# writes each member's cdylib to native/target/<triple>/release/ and the
# shared deps to native/target/release/deps/. Looking in one directory out of
# three is how a jar ships "Java-only" and calls it a design decision.
for d in native/target/release native/target/*/release native/target/release/deps \
         native/target/*/release/deps; do
  [ -d "$d" ] || continue
  found=$(ls "$d"/liboxihybrid_*.so 2>/dev/null | wc -l)
  [ "$found" -gt 0 ] || continue
  mkdir -p "$WORK/classes/natives"
  # cp -L: cargo's deps/ entries are fine as hard links, but a symlinked one
  # must be dereferenced or the jar gets a dangling name.
  for f in "$d"/liboxihybrid_*.so; do
    cp -fL "$f" "$WORK/classes/natives/" 2>/dev/null || true
  done
  echo "natives: $found from $d"
done
if [ -d "$WORK/classes/natives" ]; then
  # One per kernel: the same name from a second directory is the same library.
  NATIVES=$(ls -1 "$WORK/classes/natives" | wc -l)
  echo "packed $NATIVES native libraries: $(ls -1 "$WORK/classes/natives" | tr '\n' ' ')"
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
  # From the packed directory, not from a path guess: whatever reached the jar
  # is exactly what the probe will try to load, and the two must not be able to
  # disagree. (They did: the manifest globbed native/target/release/, which a
  # cargo workspace leaves empty, while the packer had just copied nine .so
  # files from target/<triple>/release/.)
  # `nm` IS NOT ON A RUNNING SERVER, AND ITS ABSENCE LOOKED LIKE A BAD LIBRARY.
  # ------------------------------------------------------------------------
  # A run printed "packed 11 native libraries" and then "FAILED: no .so exports
  # nativeAbiVersion" in the same breath. The libraries were fine; binutils is
  # not installed on a machine that only runs Minecraft. Three readers, cheapest
  # last, and the last one needs no tools at all: a symbol name lives verbatim
  # in the ELF's dynamic string table, so a binary-safe grep finds it.
  exports_abi() {
    local f="$1"
    if command -v nm >/dev/null 2>&1; then
      nm -D --defined-only "$f" 2>/dev/null | grep -q 'Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion' && return 0
    fi
    if command -v readelf >/dev/null 2>&1; then
      readelf --dyn-syms -W "$f" 2>/dev/null | grep -q 'Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion' && return 0
    fi
    grep -aq 'Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion' "$f"
  }
  for so in "$WORK/classes/natives"/*.so; do
    if exports_abi "$so"; then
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
    for so in "$WORK/classes/natives"/*.so; do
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
# THE REFMAP, BECAUSE THE CONFIG NOW NAMES ONE.
# ---------------------------------------------
# `"refmap": false` meant Mixin resolved target names literally, and the
# comment said that was right because Arclight runs the obfuscated SRG jar.
# The boot on run 48949802282 disproved it:
#
#   @Inject ... could not find any targets matching 'func_241457_a_' in
#   VoxelShapes. No refMap loaded.
#   Redirector oxi$levelOne ... (0/1) succeeded. Scanned 40 target(s).
#
# Forty methods were enumerated; the class was right; the name was not there.
# Arclight is a Forge hybrid and loads ModLauncher's classes, so the SRG name
# Mixin compiled against is not the only name to try -- it needs the map that
# says both.
#
# The config and this file are generated together by bench/mixin/gen_refmap.py,
# which is the single place the SRG table lives. This step checks they agree and
# packs the file the config names, so a refmap that exists on disk but not in
# the jar cannot happen again -- that is the same class of bug as the mixin
# classes that compiled and were dropped.
if [ -f "$MIXIN_CFG" ]; then
  REFMAP_NAME=$(python3 -c "
import json,sys
cfg = json.load(open('$MIXIN_CFG'))
r = cfg.get('refmap')
print(r if isinstance(r, str) else '')
" 2>/dev/null)
  if [ -n "$REFMAP_NAME" ]; then
    REFMAP_SRC="mods/oxihybrid-core/src/main/resources/$REFMAP_NAME"
    if [ ! -f "$REFMAP_SRC" ]; then
      echo "FAILED: the mixin config names refmap '$REFMAP_NAME', which does not exist."
      echo "        Run: python3 bench/mixin/gen_refmap.py"
      exit 1
    fi
    cp "$REFMAP_SRC" "$WORK/classes/$REFMAP_NAME"
    echo "packed the refmap the config names: $REFMAP_NAME"
  fi
fi
JAR="$OUT/oxihybrid-core-0.1.0.jar"
rm -f "$JAR"

# AND THE SAME RULE, APPLIED ONE LAST TIME, TO THE DIRECTORY THE JAR IS MADE FROM.
# The compile above now writes mixin output to its own directory, but every
# earlier version of this script wrote into $WORK/classes, and a stale build/ dir
# survived an incremental run. Deleting the three server-owned trees here makes
# the jar correct whether or not anything upstream was correct.
for tree in net/minecraft net/minecraftforge com/mojang; do
  rm -rf "$WORK/classes/$tree"
done

# THE MANIFEST IS HOW FORGE FINDS A MIXIN, AND THIS BUILD SHIPPED AN EMPTY ONE.
# ---------------------------------------------------------------------------
# `--manifest /dev/null` writes a manifest with no attributes at all. The mixin
# config sat inside the jar, mods.toml named it, mixins.json listed three
# mixins -- and Mixin never read any of it, because on Forge 1.16.5 the
# ModLauncher mixin service discovers configs from the jar manifest's
# `MixinConfigs` attribute. No attribute, no config, no injection, no error:
# `required: false` made the silence legal and `required: true` could not help
# because the config was never offered to Mixin in the first place.
#
# That is why every server printed `nativ activ (ABI 1)` -- the mod loads, the
# probe loads the .so -- while `reached=0` said, truthfully, that no packet ever
# came near the hook.
#
# The manifest is written out instead of generated, so it can be read.
MF="$WORK/MANIFEST.MF"
{
  echo "Manifest-Version: 1.0"
  echo "Implementation-Title: OxiHybrid Core"
  echo "Implementation-Version: 0.1.0"
  if [ -f "$MIXIN_CFG" ]; then
    # The exact filename, because Mixin resolves it against the jar root.
    echo "MixinConfigs: oxihybrid-core.mixins.json"
  fi
} > "$MF"

# jar --create wants CRLF-safe attributes and a blank line at the end; the file
# above is valid input and `jar` normalises it.
# NO `jar` TOOL, NO `cfm`, NO DIRECTORY WALK.
# ------------------------------------------
# Three fixes in a row tried to make `jar cfm` stop packing Minecraft classes,
# and three runs later Arclight still printed "Extra com/mojang/...". Whatever
# the cause -- a stale directory, a second compile pass, a javac that writes a
# stub next to the thing that references it -- the lesson is the method:
# ARCHIVING A DIRECTORY trusts its contents. This project cannot afford to trust
# a directory it has been wrong about three times.
#
# So the jar is built ONLY from an explicit list of paths: the mod's own sources'
# output plus the resources it declares plus the natives it packed. Nothing else
# can get in, because nothing else is named. And `zip` is used instead of `jar`,
# so the build works on a machine without a JDK -- which is the other thing that
# has cost this project a week.
INCLUDE="$(cd "$WORK" && pwd)/jar-include.txt"
: > "$INCLUDE"
# DIRECTORY NAMES ARE NOT ENOUGH: `zip -@` with "ro/oxihybrid/" stores the
# directory entry and nothing inside it. Tested, not assumed -- the archive came
# out with one zero-length entry. Every file is named explicitly, taken from the
# whitelist trees, and a tree with no files in it is a build failure rather than
# a mod jar with no classes.
add_tree() { # prefix
  local p="$1" n=0 f
  while IFS= read -r f; do
    echo "${f#./}" >> "$INCLUDE"; n=$((n+1))
  done < <( cd "$WORK/classes" && find ".$p" -name '*.class' 2>/dev/null )
  [ "$n" -gt 0 ] || { echo "FAILED: no .class files under $p -- the jar would be empty"; exit 1; }
}
add_tree "/ro/oxihybrid"
# THE REFMAP BELONGS IN THIS LIST TOO, AND IT WAS NOT IN IT.
# A file packed into $WORK/classes but missing from the jar's include list is
# the same bug as the mixin classes: present on disk, absent from the artifact.
for f in META-INF/mods.toml pack.mcmeta oxihybrid-core.mixins.json oxihybrid-native.properties ${REFMAP_NAME:-}; do
  [ -f "$WORK/classes/$f" ] && echo "$f" >> "$INCLUDE"
done
if [ -d "$WORK/classes/natives" ]; then
  while IFS= read -r f; do echo "${f#./}" >> "$INCLUDE"; done \
    < <( cd "$WORK/classes" && find ./natives -type f 2>/dev/null )
fi
echo "jar will contain $(wc -l < "$INCLUDE") entries, all named"

rm -f "$JAR"
( cd "$WORK/classes" && zip -q -X -@ "$(cd "$OLDPWD" && pwd)/$JAR" < "$INCLUDE" ) \
  || { echo "FAILED: could not zip the mod's own files"; exit 1; }

# THE MANIFEST GOES IN AS ITS OWN ENTRY, last, so it cannot be overwritten by a
# file inside the classes tree.
mkdir -p "$WORK/mf/META-INF"
cp "$MF" "$WORK/mf/META-INF/MANIFEST.MF"
( cd "$WORK/mf" && zip -q -X "$OLDPWD/$JAR" META-INF/MANIFEST.MF ) \
  || { echo "FAILED: could not add the manifest"; exit 1; }

# THE JAR MAY NOT CONTAIN A SINGLE MINECRAFT CLASS.
# -----------------------------------------------
# The check for this already existed, in the mixin branch, and it passed -- and
# the jar still shipped com/mojang/authlib and com/mojang/datafixers, because
# `jar cfm ... .` from $WORK/classes picks up anything that got written there
# after the check ran, and a second compile pass can write into that directory.
# Arclight said it exactly: "Extra com/mojang/...", five lines of them, and the
# server did not boot.
#
# So the check moves here, to the jar itself, after it is built: list its
# entries and refuse the three trees that belong to the server. A mod with a
# copy of Mojang's classes is a classloader conflict by construction.
for tree in net/minecraft net/minecraftforge com/mojang; do
  if unzip -l "$JAR" 2>/dev/null | grep -q " $tree/"; then
    echo "FAILED: the jar contains $tree/ -- those belong to the server."
    echo "        A mod that ships them replaces Minecraft's own classes at"
    echo "        classload time. Entries:"
    unzip -l "$JAR" | grep " $tree/" | head -10 | sed 's/^/        /'
    exit 1
  fi
done
echo "ok   the jar contains no net/minecraft, net/minecraftforge or com/mojang class"

# AND PROVE IT, IN THE JAR, NOT IN THE INTENTION.
unzip -p "$JAR" META-INF/MANIFEST.MF > "$WORK/manifest-check.txt" 2>/dev/null || true
if [ -f "$MIXIN_CFG" ]; then
  if grep -qi '^MixinConfigs:' "$WORK/manifest-check.txt"; then
    echo "ok   manifest names the mixin config: $(grep -i '^MixinConfigs:' "$WORK/manifest-check.txt" | tr -d '\r')"
  else
    echo "FAILED: the jar manifest has no MixinConfigs attribute -- Forge will never"
    echo "        load oxihybrid-core.mixins.json, and every mixin in this jar is dead"
    echo "        code that reports nothing. Manifest was:"
    sed 's/^/        /' "$WORK/manifest-check.txt"
    exit 1
  fi
fi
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
if [ "${MIXIN_OK:-0}" = "1" ]; then
  # EVERY MIXIN THE CONFIG NAMES, NOT THE ONE THAT HAPPENED TO BE CHECKED.
  # -------------------------------------------------------------------
  # This list said VoxelShapeSweepMixin and stopped there. PacketDeflateMixin
  # and NetworkCompressMixin could be absent from the jar and this build would
  # still print "all required entries present" and ship. And they could be
  # absent for an ordinary reason: a javac error in one mixin file is caught,
  # but a mixin silently dropped from build/mod-sources.txt is not.
  #
  # The consequence was six rounds of "nativ activ, kernel never called". The
  # kernel was fine. The hook was not in the jar.
  #
  # So the list is DERIVED from the config that names them: whatever mixins.json
  # promises is what this checks. A mixin can only be missing from the jar if
  # this build fails, which is the correct order of events.
  for mx in $(python3 -c "
import json,sys
cfg = json.load(open('$MIXIN_CFG'))
print(' '.join(cfg.get('mixins', [])))
"); do
    NEEDED="$NEEDED ro/oxihybrid/core/mixin/$mx.class"
  done
  NEEDED="$NEEDED ro/oxihybrid/core/hook/EntityBoxHook.class"
  # AND THE REFMAP, IF THE CONFIG NAMES ONE. It is the file that turns the SRG
  # name in the annotation into a name the loaded class actually has; a jar
  # with the config and without it fails every injection with
  # "No refMap loaded", on a server that started fine.
  if [ -n "${REFMAP_NAME:-}" ]; then NEEDED="$NEEDED $REFMAP_NAME"; fi
fi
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
