#!/usr/bin/env bash
# Compile the mod's Java with a stub Forge jar, on a machine with no Forge.
#
# WHY: verify_mod_backend.py checks the *rules*; it says so itself
# ("NEVERIFICAT AICI: compilarea Java"). Every bug found in this file today was
# invisible to it and would have appeared as a failed CI job ten minutes later:
# a Probe constructor that did not exist, a missing method, a typo in a field.
# javac costs two seconds and turns all of those into one message.
#
# The stub is not shipped: it is compiled into a throwaway directory, and the
# annotation it fakes is the only Forge symbol the mod touches.
set -uo pipefail
WORK=build/javac-check
rm -rf "$WORK"; mkdir -p "$WORK/stub/net/minecraftforge/fml/common" "$WORK/stub/net/minecraftforge/eventbus/api" "$WORK/classes"

cat > "$WORK/stub/net/minecraftforge/fml/common/Mod.java" <<'EOF'
package net.minecraftforge.fml.common;
import java.lang.annotation.*;
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.TYPE)
public @interface Mod { String value(); }
EOF
# Forge 1.16.5 is FML on the new event bus; the entry point imports only @Mod,
# but a stub for the bus keeps a future @SubscribeEvent from breaking this.
cat > "$WORK/stub/net/minecraftforge/eventbus/api/SubscribeEvent.java" <<'EOF'
package net.minecraftforge.eventbus.api;
import java.lang.annotation.*;
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD)
public @interface SubscribeEvent {}
EOF

javac --release 8 -nowarn -d "$WORK/stub-classes" $(find "$WORK/stub" -name '*.java') || exit 1
# The mixin is NOT in this list, and build_mod.sh is the reason: it needs
# org.spongepowered.asm and net.minecraft.*, neither of which exists without a
# Forge toolchain. Including it here compiled it against a stub @Mod and failed
# with 20 "cannot find symbol" errors -- a red job pointing at the one file the
# jar does not even carry. It is checked by tools/ci/verify_mixin_sources.py.
find mods/oxihybrid-core/src/main/java -name '*.java' ! -path '*/mixin/*' > "$WORK/srcs.txt"
echo "compiling $(wc -l < "$WORK/srcs.txt") files against the stub"
if javac --release 8 -encoding UTF-8 -Xlint:-options -d "$WORK/classes" \
      -cp "$WORK/stub-classes" @"$WORK/srcs.txt"; then
  echo "OK: the Java compiles (rule checks and syntax agree)"
else
  echo "FAILED: the Java does not compile -- fix before touching the bench"
  exit 1
fi
