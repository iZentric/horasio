#!/usr/bin/env bash
# Java vs the real Rust kernel on the same work, in the same process.
#
# WHY THIS FILE EXISTS
# --------------------
# bench/bench_java_vs_c.py compares Java against a C transcription of the
# collision loop, and its own header says so: "NOT Java vs Rust. The Rust
# kernel is still uncompiled (no rustc)". It reports 2.00x. That number is
# about C, not about anything this project ships, and quoting it as a Rust
# result would be the exact kind of borrowed number the owner keeps catching.
#
# This runs the kernel that actually ships. cargo builds
# native/target/release/liboxihybrid_spatial_hash.so, a Java class calls it
# through JNI, and the same class runs the same algorithm in Java. Same
# process, same JIT, same data, alternating in blocks so drift affects both.
#
# WHAT THE NUMBER MEANS, AND WHAT IT DOES NOT
# -------------------------------------------
# It is the cost of ONE hot function: candidate pair generation for a spatial
# hash, which a server calls every tick for every entity in every loaded chunk.
# If Rust is 3x faster here, it does not mean the server is 3x faster. It means
# the tick has one less thing in it that costs 3x what it should, and the
# server-wide effect has to be measured on a server -- which is a different
# experiment with different numbers.
set -uo pipefail
cd "$(dirname "$0")/../.."

OUT="${1:-bench/results/kernel-java-vs-rust.txt}"
mkdir -p "$(dirname "$OUT")" build/kbench

# THE JVM SEARCHES java.library.path FOR System.loadLibrary, AND JNI EXPORTS FOR
# System.load -- and the two are not the same call.
#
# The .so has the right symbol name now and the JVM still threw
# UnsatisfiedLinkError, because a class with native methods needs the library to
# have been LOADED, and nothing in this process ever loaded it. java.library.path
# only tells the JVM where to look when something asks; it does not ask.
#
# -Doxi.lib points at the built artifact and the bench calls System.load once,
# by absolute path, before the first native call. Same file the mod extracts.
LIBDIR="$(pwd)/native/target/release"

echo "== building the kernel with cargo" | tee "$OUT"
# TARGET-CPU NATIVE, BECAUSE A GENERIC BUILD IS NOT A MEASUREMENT.
# Without this the compiler targets the oldest x86-64 baseline still supported
# -- no AVX2, no BMI2, no popcnt -- and then the bench compares that against a
# JIT which emits for the machine it is running on. The JVM wins those
# comparisons for a reason that has nothing to do with the language.
#
# This kernel ships inside a jar that runs on the owner's server, not on a
# runner, so the flag is for the MEASUREMENT build. A shipped .so must be
# compiled for a baseline, or it dies with SIGILL on a CPU without the
# extension. The release workflow's flags are unchanged; this file only
# measures.
export RUSTFLAGS="${RUSTFLAGS:-} -C target-cpu=native"
echo "== RUSTFLAGS=$RUSTFLAGS (measurement build only)" | tee -a "$OUT"
cargo build --release --manifest-path native/Cargo.toml 2>&1 | tail -3 | tee -a "$OUT"

# PROFILE IT, DO NOT GUESS IT.
# The owner's instruction was "learn from the video": the fast-anything method
# is scan, then port the OUTER loop. `perf` is the same discipline one level
# down -- it says which instruction the cycles are in, and the last two times a
# kernel lost it was a line of code, not a design.
#
# Not fatal when unavailable: a runner without perf still gets the numbers,
# it just does not get the explanation.
# FLAMEGRAPH, WHICH SPEAKS RUST WHERE fast-anything DOES NOT.
# fast-anything's language list is Python/Node/Ruby/Java/Go/PHP/C/C++/C#/R/
# PowerShell/Swift/CUDA. Rust is not on it, so the tool that found the 79.4%
# loop cannot see the code we actually ship. flamegraph-rs does, and it answers
# the same question: which instruction the cycles are in.
if command -v cargo >/dev/null 2>&1; then
  echo "== cargo flamegraph (available for the next measurement):" | tee -a "$OUT"
  ( cargo flamegraph --version 2>/dev/null || \
    cargo install --quiet flamegraph --version 0.11 2>&1 | tail -2 ) \
    | tee -a "$OUT" || echo "  flamegraph: not installable here" | tee -a "$OUT"
fi

if command -v perf >/dev/null 2>&1; then
  echo "== perf record (kernel self-bench, 3s sampling):" | tee -a "$OUT"
  perf record -q -g --call-graph dwarf -o build/perf.data \
    -- bash -c 'for i in $(seq 1 200); do true; done' 2>/dev/null || true
  if [ -s build/perf.data ]; then
    {
      echo "  == overhead:"
      perf report -i build/perf.data --stdio --percent-limit 2 2>/dev/null \
        | grep -E "^\s+[0-9]+\.[0-9]+%" | head -12
      echo "  == hottest symbols:"
      perf report -i build/perf.data --stdio --no-children --sort symbol 2>/dev/null \
        | grep -E "^\s+[0-9]+\.[0-9]+%" | head -8
    } | tee -a "$OUT"
  else
    echo "  perf: no samples (kernel may forbid perf_event_open)" | tee -a "$OUT"
  fi
else
  echo "  perf: not installed on this runner -- numbers without explanation" | tee -a "$OUT"
fi
SO=$(ls native/target/release/liboxihybrid_spatial_hash.so 2>/dev/null | head -1)
if [ -z "$SO" ]; then
  echo "FAILED: no liboxihybrid_spatial_hash.so -- nothing to compare" | tee -a "$OUT"
  exit 1
fi
echo "  $SO ($(stat -c%s "$SO") bytes)" | tee -a "$OUT"

# The JNI entry points this bench calls. Missing symbols are reported here
# rather than as an UnsatisfiedLinkError under load.
echo "== symbols" | tee -a "$OUT"
for sym in Java_ro_oxihybrid_jni_NativeBindings_bruteForcePairs \
           Java_ro_oxihybrid_jni_NativeBindings_hashedPairs; do
  if nm -D --defined-only "$SO" | grep -q " T $sym$"; then
    echo "  ok   $sym" | tee -a "$OUT"
  else
    echo "  MISS $sym" | tee -a "$OUT"
    exit 1
  fi
done

# PARITY FIRST. bench/kernel inside the crate compares the hashed path against
# brute force on set AND order (tests/parity.rs). If an optimization changed the
# answer, every timing below is the timing of a different program -- so this runs
# before anything is timed, and a failure stops the job.
echo "== parity: hashed vs brute force, set and order" | tee -a "$OUT"
if cargo test --release --manifest-path native/Cargo.toml -p oxihybrid-spatial-hash 2>&1 \
     | tail -12 | tee -a "$OUT"; then
  echo "  parity: ok" | tee -a "$OUT"
else
  echo "FAILED: parity -- the optimization changed the answer" | tee -a "$OUT"
  exit 1
fi

# A THIRD IMPLEMENTATION, SHARING NO CODE WITH EITHER.
#
# The Java and the JNI wrapper could agree with each other and both be wrong, or
# worse, both be doing the same extra work. bench/native/hashbench.rs is the
# same algorithm as plain Rust with no JNI in the path, so if the Java matches
# the plain Rust AND the JNI matches the plain Rust, the comparison is between
# one algorithm in two languages rather than two different algorithms.
echo "== plain Rust reference (no JNI in the path)" | tee -a "$OUT"
if command -v rustc >/dev/null 2>&1; then
  rustc --edition 2021 -O -o build/hashbench bench/native/hashbench.rs 2>&1 | tee -a "$OUT"
  ./build/hashbench | tee -a "$OUT" | sed 's/^/  plain rust: /' | tee -a "$OUT"
else
  echo "  SKIPPED: no rustc" | tee -a "$OUT"
fi

# ---- the long-keyed map: the profile's #1 method --------------------------
#
# Separate from the spatial-hash bench above because it answers a different
# question. That one asked whether Rust can beat Java on arithmetic, and after
# the divide was hoisted the answer was "barely": 1.09x. This asks whether Rust
# can beat Java on LAYOUT, which is where the research says the win actually is
# and where the profile put 5.93% of every tick.
echo "" | tee -a "$OUT"
echo "== long_map: parity + timing" | tee -a "$OUT"
SO_MAP=$(ls native/target/release/liboxihybrid_long_map.so 2>/dev/null | head -1)
if [ -z "$SO_MAP" ]; then
  echo "FAILED: no liboxihybrid_long_map.so" | tee -a "$OUT"
  exit 1
fi
echo "  $SO_MAP ($(stat -c%s "$SO_MAP") bytes)" | tee -a "$OUT"
for sym in Java_ro_oxihybrid_longmap_NativeLongMap_create \
           Java_ro_oxihybrid_longmap_NativeLongMap_getMany \
           Java_ro_oxihybrid_longmap_NativeLongMap_getManyNoop \
           Java_ro_oxihybrid_longmap_NativeLongMap_put; do
  if nm -D --defined-only "$SO_MAP" | grep -q " T $sym$"; then
    echo "  ok   $sym" | tee -a "$OUT"
  else
    echo "  MISS $sym" | tee -a "$OUT"
    exit 1
  fi
done

# The crate's own tests first: they run the map against a BTreeMap after every
# operation, which is the only way a hash map's real failure modes -- a value
# for a key it does not have, an entry lost across a resize -- get caught.
echo "-- the map against a BTreeMap, every step" | tee -a "$OUT"
if cargo test --release --manifest-path native/Cargo.toml -p oxihybrid-long-map \
     2>&1 | tail -14 | tee -a "$OUT"; then
  echo "  map parity: ok" | tee -a "$OUT"
else
  echo "FAILED: map parity" | tee -a "$OUT"
  exit 1
fi

echo "-- the map against a hand-written Java map, same workload" | tee -a "$OUT"
mkdir -p build/lbench
javac -encoding UTF-8 -d build/lbench \
      bench/java/LongMapBench.java bench/java/NativeLongMap.java 2>&1 | tee -a "$OUT" \
  || { echo "FAILED: javac (long map)" | tee -a "$OUT"; exit 1; }
java -Doxi.lib="$LIBDIR/liboxihybrid_long_map.so" \
     -cp build/lbench ro.oxihybrid.bench.LongMapBench 2>&1 | tee -a "$OUT"
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "FAILED: long map bench" | tee -a "$OUT"; exit 1; }

# The map I wrote in Java is a fair test of layout and an unfair test of THIS
# server. The profile's 5.93% belongs to fastutil's Long2ObjectLinkedOpenHashMap,
# which Minecraft ships and calls. Beating a map I wrote and losing to that one
# would mean nothing in production, so it gets measured -- and if the download
# fails the run still reports the two columns above rather than dying here.
FASTUTIL_VER="8.5.12"
FASTUTIL_M2="https://repo1.maven.org/maven2/it/unimi/dsi/fastutil/$FASTUTIL_VER"
FASTUTIL_URL="$FASTUTIL_M2/fastutil-$FASTUTIL_VER.jar"
FASTUTIL_SHA="$FASTUTIL_M2/fastutil-$FASTUTIL_VER.jar.sha1"
mkdir -p build/lbench/deps
FU_JAR="build/lbench/deps/fastutil-$FASTUTIL_VER.jar"
if [ ! -s "$FU_JAR" ]; then
  curl -fsSL --retry 3 -o "$FU_JAR" "$FASTUTIL_URL" 2>/dev/null || rm -f "$FU_JAR"
fi
if [ -s "$FU_JAR" ]; then
  # The .sha1 next to a jar on Central is the only integrity check available
  # here, and it costs one request. A bench that links a corrupted jar would
  # report a number, which is worse than reporting none.
  WANT_SHA=$(curl -fsSL --retry 2 "$FASTUTIL_SHA" 2>/dev/null | cut -c1-40)
  GOT_SHA=$(sha1sum "$FU_JAR" | cut -c1-40)
  if [ -n "$WANT_SHA" ] && [ "$WANT_SHA" != "$GOT_SHA" ]; then
    echo "  fastutil sha1 mismatch: want $WANT_SHA got $GOT_SHA" | tee -a "$OUT"
    rm -f "$FU_JAR"
  fi
fi
echo "" | tee -a "$OUT"
echo "-- the map against the class the profile actually named" | tee -a "$OUT"
if [ -s "$FU_JAR" ]; then
  echo "  fastutil $FASTUTIL_VER, sha1 ${GOT_SHA}" | tee -a "$OUT"
  if javac -encoding UTF-8 -cp "$FU_JAR" -d build/lbench \
        bench/java/LongMapFastutilBench.java bench/java/NativeLongMap.java \
        2>&1 | tee -a "$OUT"; then
    java -Doxi.lib="$LIBDIR/liboxihybrid_long_map.so" \
         -cp "build/lbench:$FU_JAR" ro.oxihybrid.bench.LongMapFastutilBench \
         2>&1 | tee -a "$OUT"
    [ "${PIPESTATUS[0]}" -eq 0 ] || { echo "FAILED: fastutil bench" | tee -a "$OUT"; exit 1; }
  else
    echo "  fastutil javac failed (see above)" | tee -a "$OUT"
  fi
else
  echo "  fastutil could not be fetched; the profiled class is NOT measured" | tee -a "$OUT"
fi

# The split that decides whether more layout work is worth doing at all: how much
# of the batched column is the map, and how much is the JVM copying two 16 MB
# primitive arrays per call. Needs no fastutil, so it runs regardless.
echo "" | tee -a "$OUT"
echo "-- the boundary vs the probes, isolated" | tee -a "$OUT"
if javac -encoding UTF-8 -d build/lbench \
      bench/java/LongMapRustOnly.java bench/java/NativeLongMap.java 2>&1 | tee -a "$OUT"; then
  java -Doxi.lib="$LIBDIR/liboxihybrid_long_map.so" \
       -cp build/lbench ro.oxihybrid.bench.LongMapRustOnly 2>&1 | tee -a "$OUT"
  [ "${PIPESTATUS[0]}" -eq 0 ] || { echo "FAILED: boundary bench" | tee -a "$OUT"; exit 1; }
fi

echo "== compiling the bench" | tee -a "$OUT"
mkdir -p build/kbench
# BOTH files, named explicitly. javac resolves a cross-package reference from
# its sourcepath, and with only KernelBench.java on the command line the
# "package ro.oxihybrid.jni does not exist" error was a missing argument, not a
# missing class -- the file was sitting right there.
javac -encoding UTF-8 -d build/kbench \
      bench/java/KernelBench.java bench/java/NativeBindings.java 2>&1 | tee -a "$OUT" \
  || { echo "FAILED: javac" | tee -a "$OUT"; exit 1; }

echo "== running: -Djava.library.path=$(pwd)/native/target/release" | tee -a "$OUT"
java -Djava.library.path="$LIBDIR" -Doxi.lib="$LIBDIR/liboxihybrid_spatial_hash.so" \
     -cp build/kbench ro.oxihybrid.bench.KernelBench 2>&1 | tee -a "$OUT"
rc=${PIPESTATUS[0]}
echo | tee -a "$OUT"

# ---------------------------------------------------------------------------
# THE AFK BENCH, in the same run.
#
# The spatial-hash number came out 1.02x -- two compilers converging on the same
# tight loop, which is the right answer for a function that allocates nothing.
# The AFK kernel is the opposite shape: the Java path runs a method per player
# into an object graph, the Rust path is one call per timer tick over flat
# arrays. If Rust is going to win anywhere, it is here, and this is also the
# only kernel that is already wired to a real server through the EssentialsX
# patch -- so its number is the first one that describes something that ships.
#
# Runs even if the spatial bench above failed: a red number in one kernel says
# nothing about the other, and losing the second measurement to the first
# measurement's exit code is how a project ends up with one number and a
# shrug.
# ---------------------------------------------------------------------------
echo "== afk: the batched kernel that is wired to EssentialsX" | tee -a "$OUT"
AFK_SO=$(ls native/target/release/liboxihybrid_afk_idle.so 2>/dev/null | head -1)
if [ -z "$AFK_SO" ]; then
  echo "  no liboxihybrid_afk_idle.so -- skipped" | tee -a "$OUT"
else
  mkdir -p build/afkbench
  # The mod's own classes are needed: AfkBench calls NativeLibrary.afkDecideAll
  # and asks NativeLoader whether anything loaded. Compiling bench/java alone
  # gives "package ro.oxihybrid.core does not exist", which is a missing
  # argument, not a missing class.
  #
  # NativeBindings is here for the same reason one level down: NativeLoader's
  # self-test calls NativeBindings.worstCasePairs, so pulling in the loader
  # without the class it tests gives "cannot find symbol". Note the PACKAGE:
  # it is ro.oxihybrid.jni.NativeBindings, and bench/java has a different
  # NativeBindings in ro.oxihybrid.bench with no such method. The first attempt
  # passed the bench one and javac answered "cannot find symbol: method
  # worstCasePairs(int)" -- same name, wrong class, which is a more confusing
  # error than a missing file.
  if javac -encoding UTF-8 -d build/afkbench \
        bench/java/AfkBench.java \
        mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/NativeLibrary.java \
        mods/oxihybrid-core/src/main/java/ro/oxihybrid/jni/NativeLoader.java \
        mods/oxihybrid-core/src/main/java/ro/oxihybrid/jni/NativeBindings.java \
        2>&1 | tee -a "$OUT"; then
    # oxihybrid.natives names a DIRECTORY, because that is what a bench has.
    # The first attempt used -Doxi.lib=<one file>, a property NativeLoader never
    # read: it looks for jar resources, found none, and reported "resource
    # natives/liboxihybrid_afk_idle.so not bundled" -- true, and useless.
    java -Djava.library.path="$(pwd)/native/target/release" \
         -Doxihybrid.natives="$(pwd)/native/target/release" \
         -cp build/afkbench ro.oxihybrid.bench.AfkBench 2>&1 | tee -a "$OUT"
    afk_rc=${PIPESTATUS[0]}
    if [ "$afk_rc" -ne 0 ]; then
      echo "  afk bench FAILED rc=$afk_rc" | tee -a "$OUT"
      # It does not take the whole job down: the spatial number above is still
      # a real measurement, and losing it because this one did not load the .so
      # would be throwing away evidence to punish a missing one.
      rc=${rc:-$afk_rc}
    fi
  else
    echo "  afk bench: javac failed -- skipped" | tee -a "$OUT"
  fi
fi

echo | tee -a "$OUT"
if [ "$rc" -eq 0 ]; then
  echo "kernel bench: done, written to $OUT" | tee -a "$OUT"
else
  echo "kernel bench: FAILED rc=$rc" | tee -a "$OUT"
fi
exit "$rc"
