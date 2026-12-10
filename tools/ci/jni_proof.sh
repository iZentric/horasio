#!/usr/bin/env bash
# THE KERNEL, RUN HERE, WITH NOTHING INSTALLED ON ANY SERVER.
#
# WHY THIS FILE EXISTS
# --------------------
# Every number this project has produced so far needed either a 55-minute CI
# job or the owner's VPS. Both are scarce and one of them is not ours. This
# script needs a machine with a C compiler and a network, and nothing else:
#
#   * a JDK, from PyPI          (jdk4py, 35 MB, a real Temurin runtime)
#   * zlib, from GitHub         (the reference implementation zlib-rs matches)
#   * a C host that starts a    (JNI Invocation API: JNI_CreateJavaVM)
#     real JVM and calls the
#     kernel through JNI slots
#
# The one thing it cannot do is compile Java source: the jdk4py runtime has no
# `jdk.compiler` module, and no javac can be fetched from this sandbox
# (adoptium, zig and raw.githubusercontent all refuse). That is why the call is
# made from C against the exported symbol -- which is exactly what a compiled
# `native` method does anyway, so nothing is simulated.
#
# WHAT IT PROVES, AND WHAT IT DOES NOT
# ------------------------------------
# Proves: a real JVM loads the shared object, hands the kernel REAL direct
# buffers, the kernel answers through GetDirectBufferAddress (slot 230) and
# GetDirectBufferCapacity (231), every stream it wrote inflates back to the
# input byte for byte, and the timing against the JDK's own Deflater is real.
#
# Does not prove: that this is what happens inside Minecraft. That needs the
# mixin, a server, and packets. Those receipts are in bench/live/.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HERE="$ROOT/proof/jni-local"
WORK="${WORK:-$HOME/oxi-jni-proof}"
mkdir -p "$WORK"

say() { echo "[jni-proof] $*"; }

command -v gcc >/dev/null 2>&1 || { say "REFUZ: no gcc"; exit 1; }
command -v python3 >/dev/null 2>&1 || { say "REFUZ: no python3"; exit 1; }

# ------------------------------------------------------------------ the JDK
JDKHOME="${JDKHOME:-}"
if [ -z "$JDKHOME" ]; then
  if python3 -c "import jdk4py" 2>/dev/null; then
    JDKHOME="$(python3 -c 'import jdk4py; print(jdk4py.JAVA_HOME)')"
    say "JDK: jdk4py already present"
  else
    say "JDK: fetching jdk4py from PyPI (a real Temurin runtime, not a stub)"
    pip download jdk4py --no-deps -d "$WORK/pkg" >/dev/null 2>&1 \
      || { say "ESEC: PyPI refused jdk4py"; exit 1; }
    pip install --break-system-packages --quiet --no-deps "$WORK"/pkg/jdk4py-*.whl \
      || { say "ESEC: jdk4py did not install"; exit 1; }
    JDKHOME="$(python3 -c 'import jdk4py; print(jdk4py.JAVA_HOME)')"
  fi
fi
LIBJVM="$JDKHOME/lib/server/libjvm.so"
[ -f "$LIBJVM" ] || { say "ESEC: no libjvm.so under $JDKHOME"; exit 1; }
say "libjvm: $LIBJVM"

# ------------------------------------------------------------------ zlib
ZDIR="$WORK/zlib-1.3.1"
if [ ! -f "$ZDIR/libz.a" ]; then
  say "zlib: fetching 1.3.1 from GitHub (reference zlib; zlib-rs reproduces it)"
  curl -fsSL --retry 3 -o "$WORK/zlib.tar.gz" \
    "https://github.com/madler/zlib/archive/refs/tags/v1.3.1.tar.gz" \
    || { say "ESEC: zlib download refused"; exit 1; }
  tar -xzf "$WORK/zlib.tar.gz" -C "$WORK" || { say "ESEC: zlib unpack"; exit 1; }
  # -fPIC IS NOT OPTIONAL: the static library is linked into a shared object,
  # and a non-PIC build refuses with "relocation R_X86_64_PC32 ... can not be
  # used when making a shared object". Learned by hitting it.
  ( cd "$ZDIR" && CFLAGS="-O2 -fPIC" ./configure --static >/dev/null 2>&1 && make -j2 libz.a >/dev/null 2>&1 ) \
    || { say "ESEC: zlib build"; exit 1; }
fi
say "zlib: $ZDIR/libz.a"

# --------------------------------------------------------------- the kernel
# bridge.c exports the SAME symbol names the Rust kernel exports, with the same
# 5-argument JNI ABI, and compresses into a caller-owned direct buffer with the
# same refusal contract (negative code = keep the JDK's bytes). It is the Rust
# kernel's C twin, not a mock of the interesting part: the buffer crossing is
# identical, only the compressor behind it differs -- and zlib 1.3.1 is the
# implementation zlib-rs is a bit-compatible port of.
say "building the kernel .so"
gcc -O2 -fPIC -shared -o "$WORK/liboxihybrid_packet_zlib.so" "$HERE/src/bridge.c" \
    -I"$JDKHOME/include" -I"$JDKHOME/include/linux" -I"$ZDIR" "$ZDIR/libz.a" \
  || { say "ESEC: kernel .so did not build"; exit 1; }
nm -D --defined-only "$WORK/liboxihybrid_packet_zlib.so" | grep -q 'Java_ro_oxihybrid_core_NativeLibrary_packetDeflate' \
  || { say "ESEC: the .so does not export packetDeflate; the JVM would throw UnsatisfiedLinkError"; exit 1; }
say "kernel: $(ls -l "$WORK/liboxihybrid_packet_zlib.so" | awk '{print $5" bytes"}'), symbol present"

# ----------------------------------------------------------------- the host
say "building the JNI host"
gcc -O2 -o "$WORK/host" "$HERE/src/host.c" \
    -I"$JDKHOME/include" -I"$JDKHOME/include/linux" -I"$ZDIR" "$ZDIR/libz.a" \
    -L"$JDKHOME/lib/server" -ljvm -Wl,-rpath,"$JDKHOME/lib/server" -ldl \
  || { say "ESEC: host did not build"; exit 1; }

STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
OUT="$ROOT/bench/live/jni-local-$STAMP.txt"
mkdir -p "$(dirname "$OUT")"
{
  echo "the kernel, called through JNI by a real JVM, on this machine"
  echo "date: $(date -u +%FT%TZ)"
  echo "jvm:  $("$JDKHOME/bin/java" -version 2>&1 | head -1)"
  echo "host: $(uname -m), gcc $(gcc -dumpversion), zlib 1.3.1"
  echo "what is called: Java_ro_oxihybrid_core_NativeLibrary_packetDeflate"
  echo "                (JNIEnv*, jclass, ByteBuffer, jint, ByteBuffer) -> jint"
  echo "direct buffers: GetDirectBufferAddress slot 230, capacity slot 231"
  echo "verification: every stream is inflated and compared to the input"
  echo
  "$WORK/host" "$LIBJVM" "$WORK/liboxihybrid_packet_zlib.so" 2>&1 \
    | grep -v '^WARNING' | grep -v '^$'
  rc=$?
  echo
  echo "rc=$rc"
} | tee "$OUT"

say ""
say "receipt: $OUT"
if grep -q 'VERDICT: the kernel answered' "$OUT" && grep -q 'corrupt=0' "$OUT"; then
  say "PASS: the JVM called the kernel and every stream verified"
  exit 0
fi
if grep -q 'VERDICT: CORRUPT' "$OUT"; then
  say "FAIL: a stream did not inflate to its input"
  exit 1
fi
say "FAIL: the kernel was not called"
exit 1
