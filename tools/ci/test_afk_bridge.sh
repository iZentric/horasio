#!/usr/bin/env bash
# End-to-end: does the EssentialsX bridge actually reach Rust?
#
# WHAT THIS PROVES THAT A UNIT TEST DOES NOT
# ------------------------------------------
# Three things have to be true at once for the native AFK path to work, and
# each one can be true on its own while the chain is dead:
#
#   1. the Rust kernel exports the symbol the JVM computes;
#   2. the bridge finds the provider and accepts its ABI;
#   3. the bridge's batch actually resolves players, rather than falling back
#      to Java for all of them.
#
# (1) is checked statically by bench/verify_jni_names.py, which cannot see (3).
# A chain that reports "enabled" and then hands every player back to Java looks
# exactly like success in a log line, so this test calls decideAll and reads the
# codes it gets.
#
# The plugin jar is the real thing, from the GitHub release, because the point
# is to link against the real interface, not a copy of it.
set -uo pipefail
WORK=build/afk
rm -rf "$WORK"; mkdir -p "$WORK"
RC=0

echo "== 1. the EssentialsX jar"
if ! ls srv/plugins/EssentialsX*.jar >/dev/null 2>&1; then
  mkdir -p srv/plugins
  curl -fsSL --retry 3 --max-time 240 -o "$WORK/ess.zip" \
    "https://github.com/EssentialsX/Essentials/releases/download/2.20.1/EssentialsX-2.20.1.jar" \
    || { echo "FAILED: cannot download EssentialsX"; exit 1; }
  cp "$WORK/ess.zip" srv/plugins/EssentialsX-2.20.1.jar
fi
ESS=$(ls srv/plugins/EssentialsX*.jar | head -1)
echo "using $ESS ($(stat -c%s "$ESS") bytes)"
unzip -l "$ESS" | grep -c "class" | sed 's/^/classes in jar: /'

echo
echo "== 2. compile the bridge against it"
mkdir -p "$WORK/bridge-classes"
# The bridge file is a patch *file*: one standalone class that the plugin's
# build tree would otherwise have to contain. It imports nothing from Bukkit,
# which is why javac can compile it with only the plugin jar on the classpath.
javac --release 8 -nowarn -cp "$ESS" -d "$WORK/bridge-classes" \
  patches/essentialsx/files/com/earth2me/essentials/oxi/*.java || {
    echo "FAILED: the bridge does not compile against the real plugin jar"; exit 1; }
echo "bridge compiled"

echo
echo "== 3. compile the mod's provider side against the bridge"
mkdir -p "$WORK/mod-classes"
# The provider is deliberately written so it does NOT need the bridge to
# compile: it talks to it through reflection. Compiling it with the bridge on
# the classpath would hide a mistake there, so it is compiled *without*.
# The mixin is NOT in this list, and build_mod.sh is the reason: it needs
# org.spongepowered.asm and net.minecraft.*, neither of which exists without a
# Forge toolchain. Including it here compiled it against a stub @Mod and failed
# with 20 "cannot find symbol" errors -- a red job pointing at the one file the
# jar does not even carry. It is checked by tools/ci/verify_mixin_sources.py.
find mods/oxihybrid-core/src/main/java -name '*.java' ! -path '*/mixin/*' > "$WORK/srcs.txt"
javac --release 8 -nowarn -cp "$WORK/stub-classes" -d "$WORK/mod-classes" \
  @"$WORK/srcs.txt" 2>/dev/null || {
    echo "note: compiled against the @Mod stub is not available here; retrying with a generated stub"
    mkdir -p "$WORK/stub/net/minecraftforge/fml/common"
    printf 'package net.minecraftforge.fml.common;\npublic @interface Mod { String value(); }\n' \
      > "$WORK/stub/net/minecraftforge/fml/common/Mod.java"
    javac --release 8 -nowarn -d "$WORK/stub-classes" "$WORK/stub/net/minecraftforge/fml/common/Mod.java"
    javac --release 8 -nowarn -cp "$WORK/stub-classes" -d "$WORK/mod-classes" @"$WORK/srcs.txt" \
      || { echo "FAILED: the mod does not compile"; exit 1; }
  }
echo "mod compiled"

echo
echo
echo "== 4. run it: bridge -> provider -> JNI -> kernel"
cat > "$WORK/Harness.java" <<'EOF'
import com.earth2me.essentials.oxi.OxiAfkBridge;

/**
 * Drives the real bridge, which finds the real provider, which calls the real
 * kernel. Prints what it got, and exits non-zero when the native path did not
 * decide anything.
 */
public final class Harness {
    public static void main(String[] a) {
        System.loadLibrary("oxihybrid_spatial_hash"); // provides nativeAbiVersion
        System.loadLibrary("oxihybrid_afk_idle");

        boolean active = OxiAfkBridge.active();
        System.out.println("bridge active: " + active);
        if (!active) {
            System.out.println("reason: " + OxiAfkBridge.disabledReason());
            System.out.println("FAILED: the bridge did not accept the provider");
            System.exit(1);
        }

        long now = System.currentTimeMillis();
        OxiAfkBridge b = OxiAfkBridge.get();
        if (!b.beginBatch(2, now)) {
            System.out.println("FAILED: beginBatch refused");
            System.exit(1);
        }
        // Player 0: idle for two minutes, allowed to go afk, not kick-exempt.
        // Player 1: active one second ago -- upstream returns immediately, so
        // the bridge must not even put them in the batch.
        int i0 = b.offer(now - 120_000L, true, true, false);
        int i1 = b.offer(now - 1_000L, true, true, false);
        System.out.println("offer -> " + i0 + ", " + i1 + " (-1 means 'Java decides this player')");

        byte[] out = b.finishBatch(60L, 0L); // autoAfk 60 s, no kick
        if (out == null) {
            System.out.println("FAILED: finishBatch refused the whole batch");
            System.exit(1);
        }
        System.out.println("player 0 code: " + out[0] + " (SET_AFK=" + OxiAfkBridge.SET_AFK + ")");
        if (i1 >= 0) {
            System.out.println("player 1 code: " + out[i1] + " (NONE=" + OxiAfkBridge.NONE + ")");
        }
        boolean ok = i0 >= 0 && out[i0] == OxiAfkBridge.SET_AFK && i1 == -1;
        System.out.println(ok ? "PASS: the decision came from Rust"
                              : "FAILED: the codes are not what upstream would produce");
        System.exit(ok ? 0 : 1);
    }
}
EOF

NATIVE=build/native-libs
mkdir -p "$NATIVE"
cp native/target/release/*.so "$NATIVE"/ 2>/dev/null || {
  echo "FAILED: no .so files -- build the kernels first"; exit 1; }
javac --release 8 -nowarn -cp "$WORK/bridge-classes" -d "$WORK/bridge-classes" "$WORK/Harness.java" \
  || { echo "FAILED: harness does not compile against the bridge"; exit 1; }

set +e
java -Djava.library.path="$NATIVE" -cp "$WORK/bridge-classes:$WORK/mod-classes:$ESS" Harness
RC=$?
set -e
echo
echo "harness exit=$RC"
exit $RC
