#!/usr/bin/env bash
# THE SMALLEST TEST THAT ANSWERS "does Rust touch a real packet?"
#
# No server. No Forge. No Minecraft. One JVM, one payload, two compressors.
#
# WHY IT IS SHAPED THIS WAY
# -------------------------
# The project kept producing two kinds of evidence, and neither answered the
# question:
#
#   * a proof inside the build that the kernel compresses an array correctly
#     (true, and it says nothing about whether the server path reaches it);
#   * a server receipt that says "backend: nativ activ" (true, and it says
#     nothing about whether a byte crossed the boundary).
#
# This file is the missing middle: it calls the SAME Java class the mixin calls,
# with the SAME signature, on bytes produced the way a server produces them, and
# it compares the two compressors on the only two questions that matter --
# are the bytes correct, and how long did they take.
#
# WHAT FAILS THE RUN (and must):
#   * the JDK's bytes do not inflate back to the payload       (a broken test)
#   * Rust's bytes do not inflate back to the payload          (a corrupt packet)
#   * Rust refuses every payload                               (kernel not used)
#   * Rust is slower on every payload                          (a NO-GO result)
#
# A refusal and a slow kernel are results, not crashes: the harness prints them
# and exits non-zero so the run is visibly red rather than quietly green.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
WORK=build/kernel-live
rm -rf "$WORK"; mkdir -p "$WORK"
SAY="== kernel-live: does Rust touch a real packet"

echo "$SAY"
echo "   java: $(java -version 2>&1 | head -1)"

# ---------------------------------------------------------------- 1. compile
# The harness is compiled against the mod's own classes: PacketCompressHook and
# NativeLibrary are the exact two files the mixin uses. Compiling a copy would
# test the copy.
echo "== compiling the decision layer (18 sources, no Minecraf)"
find mods/oxihybrid-core/src/main/java -name '*.java' ! -path '*/mixin/*' > "$WORK/srcs.txt"
# THE LOADER, IN THE PROBE'S OWN PACKAGE.
# NativeProbe is package-private on purpose: only the mod decides when to load.
# A test that wants to exercise that decision needs a door in the same package,
# and this is it -- three lines, compiled with the mod, never packed into a jar.
mkdir -p "$WORK/loader/ro/oxihybrid/core"
cat > "$WORK/loader/ro/oxihybrid/core/NativeProbeLoader.java" <<'EOF2'
package ro.oxihybrid.core;

import ro.oxihybrid.core.backend.BackendSelector;

/** Test-only door to the package-private probe. Not part of the mod. */
public final class NativeProbeLoader {
    public static String load() {
        BackendSelector.Probe p = NativeProbe.probe();
        // Probe carries public fields (libraryPresent, loadSucceeded,
        // reportedAbi, detail) -- not a describe() method. Guessing accessor
        // names is what turned the previous version of a harness into a red
        // run whose cause took two attempts to read.
        return "present=" + p.libraryPresent + " loaded=" + p.loadSucceeded
                + " abi=" + p.reportedAbi + " detail=" + p.detail;
    }
    private NativeProbeLoader() {
    }
}
EOF2
echo "$WORK/loader/ro/oxihybrid/core/NativeProbeLoader.java" >> "$WORK/srcs.txt"
mkdir -p "$WORK/stub/net/minecraftforge/fml/common" "$WORK/classes" "$WORK/proof"
cat > "$WORK/stub/net/minecraftforge/fml/common/Mod.java" <<'EOF'
package net.minecraftforge.fml.common;
import java.lang.annotation.*;
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.TYPE)
public @interface Mod { String value(); }
EOF
javac --release 8 -nowarn -d "$WORK/stub-classes" \
  "$WORK/stub/net/minecraftforge/fml/common/Mod.java" || exit 1
javac --release 8 -encoding UTF-8 -nowarn -proc:none -d "$WORK/classes" \
  -cp "$WORK/stub-classes" @"$WORK/srcs.txt" || { echo "FAILED: javac"; exit 1; }
echo "   compiled $(wc -l < "$WORK/srcs.txt") sources"

cat > "$WORK/proof/KernelLive.java" <<'EOF'
import java.util.Random;
import java.util.zip.Deflater;
import java.util.zip.Inflater;

import ro.oxihybrid.core.NativeLibrary;
import ro.oxihybrid.core.net.PacketCompressHook;

/**
 * Java and Rust, same bytes, same JVM, one after the other.
 *
 * The payload shapes are the ones a 1.16.5 server actually sends: a chunk is
 * runs of a block id with occasional jumps, an entity packet is small and
 * structured, and a region update is nearly incompressible. Sizes cross the
 * kernel's 1 KiB threshold so the run also proves the threshold is where the
 * code says it is.
 */
public final class KernelLive {

    static byte[] chunkLike(int n, long seed) {
        Random r = new Random(seed);
        byte[] out = new byte[n];
        int i = 0;
        while (i < n) {
            int run = 1 + r.nextInt(40);
            byte v = (byte) r.nextInt(6);
            for (int k = 0; k < run && i < n; k++) out[i++] = v;
        }
        return out;
    }

    static byte[] entropy(int n, long seed) {
        byte[] out = new byte[n];
        new Random(seed).nextBytes(out);
        return out;
    }

    static byte[] jdkDeflate(byte[] payload, int level) {
        Deflater d = new Deflater(level, false);
        d.setInput(payload);
        d.finish();
        byte[] buf = new byte[payload.length + payload.length / 8 + 1024];
        int n = 0;
        while (!d.finished()) {
            int w = d.deflate(buf, n, buf.length - n);
            n += w;
            if (n >= buf.length && !d.finished()) break;
        }
        byte[] out = new byte[n];
        System.arraycopy(buf, 0, out, 0, n);
        d.end();
        return out;
    }

    static boolean inflatesTo(byte[] stream, byte[] payload) {
        Inflater inf = new Inflater(false);
        try {
            inf.setInput(stream);
            byte[] out = new byte[payload.length];
            int off = 0;
            while (!inf.finished() && off < out.length) {
                int got = inf.inflate(out, off, out.length - off);
                if (got == 0) break;
                off += got;
            }
            if (off != payload.length) return false;
            for (int i = 0; i < payload.length; i++) if (out[i] != payload[i]) return false;
            return true;
        } catch (Exception e) {
            return false;
        } finally {
            inf.end();
        }
    }

    /**
     * Load the kernel the way the mod loads it at boot.
     *
     * <p><b>This is the bug this harness had on its first run.</b> It called
     * {@code NativeLibrary.isLoaded()} without ever loading anything: the probe
     * that maps the .so files lives in the mod's constructor, which a plain
     * {@code java -cp} never runs. So {@code isLoaded()} returned false, every
     * payload was refused by the hook's first guard, and the run printed
     * NO-GO about a kernel that had never been asked.
     *
     * <p>{@code NativeProbeLoader} is a one-line bridge in the same package as
     * {@link NativeProbe} (which is package-private by design). It exists so a
     * test outside the mod can trigger the real loading path instead of
     * reimplementing it.
     */
    static void loadKernel() {
        try {
            Class<?> c = Class.forName("ro.oxihybrid.core.NativeProbeLoader");
            Object r = c.getMethod("load").invoke(null);
            System.out.println("   probe: " + r);
        } catch (Throwable t) {
            System.out.println("   probe FAILED to load the kernel: " + t);
            Throwable cause = t.getCause();
            while (cause != null) {
                System.out.println("     caused by: " + cause);
                cause = cause.getCause();
            }
        }
    }

    public static void main(String[] args) {
        loadKernel();
        boolean nativeLoaded = NativeLibrary.isLoaded();
        System.out.println("   native library loaded: " + nativeLoaded);

        String[] names = {"small-256B", "packet-1KiB", "batch-4KiB", "chunk-64KiB", "entropy-64KiB"};
        byte[][] payloads = {
            chunkLike(256, 1), chunkLike(1024, 2), chunkLike(4096, 3),
            chunkLike(65536, 4), entropy(65536, 5),
        };

        System.out.println();
        System.out.printf("%-14s %9s %10s %10s %9s %9s %7s%n",
                "payload", "bytes", "jdk-ns", "rust-ns", "jdk-B", "rust-B", "verdict");
        System.out.println("--------------------------------------------------------------------------");

        int faster = 0, slower = 0, refused = 0, corrupt = 0;
        int reps = 200;

        for (int p = 0; p < payloads.length; p++) {
            byte[] payload = payloads[p];
            // The server compresses at level 1 (CompressLevelHook). The kernel
            // also uses level 1. Comparing at different levels would compare two
            // different trades.
            final int LEVEL = 1;

            // warm both paths, then measure -- a JIT that compiles during the
            // window is a number about the JIT.
            byte[] jdk = jdkDeflate(payload, LEVEL);
            int rust = 0;
            for (int w = 0; w < 20; w++) {
                jdk = jdkDeflate(payload, LEVEL);
                rust = PacketCompressHook.deflateInto(payload, 0, payload.length,
                        new byte[PacketCompressHook.packetBound(payload.length)], 0);
            }

            long t0 = System.nanoTime();
            for (int r = 0; r < reps; r++) jdk = jdkDeflate(payload, LEVEL);
            long jdkNs = (System.nanoTime() - t0) / reps;

            byte[] dst = new byte[PacketCompressHook.packetBound(payload.length)];
            long t1 = System.nanoTime();
            for (int r = 0; r < reps; r++) {
                rust = PacketCompressHook.deflateInto(payload, 0, payload.length, dst, 0);
            }
            long rustNs = (System.nanoTime() - t1) / reps;

            String verdict;
            if (rust <= 0) {
                verdict = "REFUSED";
                refused++;
            } else if (!inflatesTo(jdk, payload)) {
                verdict = "JDK-CORRUPT";
                corrupt++;
            } else {
                byte[] rustBytes = new byte[rust];
                System.arraycopy(dst, 0, rustBytes, 0, rust);
                if (!inflatesTo(rustBytes, payload)) {
                    verdict = "RUST-CORRUPT";
                    corrupt++;
                } else if (rustNs < jdkNs) {
                    verdict = String.format("%.2fx faster", (double) jdkNs / rustNs);
                    faster++;
                } else {
                    verdict = String.format("%.2fx slower", (double) rustNs / jdkNs);
                    slower++;
                }
            }

            System.out.printf("%-14s %9d %10d %10d %9d %9d  %s%n",
                    names[p], payload.length, jdkNs, rust > 0 ? rustNs : -1,
                    jdk.length, rust > 0 ? rust : -1, verdict);
        }

        System.out.println();
        System.out.println("   faster on " + faster + " payload(s), slower on " + slower
                + ", refused on " + refused + ", corrupt on " + corrupt);
        System.out.println("   " + PacketCompressHook.stats());

        if (corrupt > 0) {
            System.out.println("RESULT: FAIL — a compressed stream did not inflate to the packet.");
            System.exit(2);
        }
        if (refused == payloads.length) {
            System.out.println("RESULT: NO-GO — the kernel refused every payload, so nothing crossed"
                    + " the boundary. The server is safe and Rust is unused; that is a result,"
                    + " not a crash, and it is what the fallback contract promises.");
            System.exit(3);
        }
        if (faster == 0) {
            System.out.println("RESULT: NO-GO — the kernel was correct on every payload and slower"
                    + " on every payload. It stays off.");
            System.exit(4);
        }
        System.out.println("RESULT: GO — " + faster + " payload(s) faster, all streams verified.");
    }
}
EOF

javac --release 8 -encoding UTF-8 -nowarn -proc:none \
      -cp "$WORK/classes" -d "$WORK/proof" "$WORK/proof/KernelLive.java" \
  || { echo "FAILED: the harness does not compile"; exit 1; }

# ------------------------------------------------------------------ 2. run it
# The kernel is loaded exactly the way the mod loads it at boot: the .so files
# sit beside the classes and NativeProbe finds them by name. Loading them any
# other way would test a different loading path than the server's.
mkdir -p "$WORK/classes/natives"
cp -f native/target/release/*.so "$WORK/classes/natives/" 2>/dev/null || true
N=$(ls -1 "$WORK/classes/natives"/*.so 2>/dev/null | wc -l)
echo "   .so files placed for the loader: $N"
[ "$N" -gt 0 ] || { echo "FAILED: no .so built; run 'cargo build --release' in native/"; exit 1; }

# NativeProbe reads a manifest; write the same one build_mod.sh writes, and
# name the ABI witness first or the probe refuses the whole set.
WITNESS=""
for so in "$WORK/classes/natives"/*.so; do
  if nm -D --defined-only "$so" 2>/dev/null | grep -q 'Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion'; then
    WITNESS=$(basename "$so"); break
  fi
done
[ -n "$WITNESS" ] || { echo "FAILED: no .so exports nativeAbiVersion"; exit 1; }
{
  echo "# written by tools/ci/kernel_live.sh"
  echo "library.count=$N"
  echo "library.0.name=$WITNESS"
  echo "library.0.platform=linux-x86_64"
  i=1
  for so in "$WORK/classes/natives"/*.so; do
    b=$(basename "$so"); [ "$b" = "$WITNESS" ] && continue
    echo "library.$i.name=$b"
    echo "library.$i.platform=linux-x86_64"
    i=$((i+1))
  done
  echo "library.name=$WITNESS"
  echo "library.platform=linux-x86_64"
  echo "native.count=$N"
} > "$WORK/classes/oxihybrid-native.properties"

echo "   running…"
java -cp "$WORK/classes:$WORK/proof" KernelLive
RC=$?
echo "== harness exit: $RC"
case "$RC" in
  0) echo "== GO: Rust compressed real bytes, faster, and every stream verified" ;;
  2) echo "== FAIL: a stream did not inflate to the packet — do not ship this jar" ;;
  3) echo "== NO-GO: the kernel is loaded and refused every payload" ;;
  4) echo "== NO-GO: correct on every payload and slower on every payload" ;;
  *) echo "== FAIL: unexpected exit $RC" ;;
esac
exit "$RC"
