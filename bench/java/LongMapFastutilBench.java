package ro.oxihybrid.bench;

import it.unimi.dsi.fastutil.longs.Long2ObjectLinkedOpenHashMap;
import it.unimi.dsi.fastutil.longs.Long2LongOpenHashMap;
import ro.oxihybrid.longmap.NativeLongMap;

/**
 * The honest baseline: the class the profile actually named.
 *
 * <p><b>Why this file exists separately.</b> {@code LongMapBench} compares
 * against a map I wrote in Java, which is a fair test of layout but not a fair
 * test of <em>this server</em>. The profile's 5.93% belongs to
 * {@code it.unimi.dsi.fastutil.longs.Long2ObjectLinkedOpenHashMap}, which is
 * what Minecraft runs. Beating a hand-written map and losing to fastutil would
 * mean nothing on the server, so the map has to be measured against fastutil or
 * not claimed at all.
 *
 * <p><b>Why it compiles separately.</b> fastutil is not a dependency of this
 * repository and must never become one just so a bench can link. The build
 * compiles this file only when the jar was fetched, so a run without network
 * still produces the other two columns instead of failing.
 *
 * <p><b>Why both fastutil maps.</b> The profiled class stores objects. A
 * {@code Long2ObjectLinkedOpenHashMap<Long>} charges the map for the boxing and
 * for the linked-order bookkeeping that a server pays on every chunk it touches,
 * and that is the real cost. {@code Long2LongOpenHashMap} is the same library's
 * primitive map: the strongest thing fastutil can field against a primitive
 * layout. Reporting only the first would overstate the win; only the second
 * would hide that the server does not use it.
 */
public final class LongMapFastutilBench {

    private static final int KEYS = 200_000;
    private static final int OPS = 2_000_000;
    /**
     * Rounds, not blocks.
     *
     * <p>A single run of this bench on this hardware disagreed with itself by
     * 25%: the same unmodified kernel measured 8.00 ms one run and 6.63 ms the
     * next, so one number proves nothing. Each map is timed in every round and
     * the per-round ratio is what gets summarised, because interleaving cancels
     * drift that would otherwise load one side.
     */
    private static final int ROUNDS = 15;

    private static long x = 0x9e3779b97f4a7c15L;

    private static long rnd() {
        x ^= x << 13;
        x ^= x >>> 7;
        x ^= x << 17;
        return x;
    }

    private static int idx(int n) {
        return (int) ((rnd() >>> 1) % n);
    }


    /**
     * The current Rust layout, written in Java: {key, val} pairs, sixteen bytes,
     * slot state encoded in the key word.
     *
     * <p>This is the isolating experiment. If this beats fastutil then the layout
     * is right and the remaining gap is the JNI boundary or Rust codegen. If it
     * loses to fastutil too, the layout itself is wrong and no amount of kernel
     * work will fix it. One column separates two hypotheses that the Rust
     * numbers alone cannot tell apart.
     */
    static final class JavaEntryMap {
        private long[] k;
        private long[] v;
        private int mask;
        private int size;
        private static final long EMPTY = Long.MIN_VALUE;
        private static final long TOMB = Long.MIN_VALUE + 1;

        JavaEntryMap(int hint) {
            int cap = Integer.highestOneBit(Math.max(16, hint - 1)) << 1;
            k = new long[cap];
            v = new long[cap];
            java.util.Arrays.fill(k, EMPTY);
            mask = cap - 1;
        }

        private int hash(long key) {
            long z = key;
            z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
            z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
            return (int) ((z ^ (z >>> 31)) & mask);
        }

        long get(long key) {
            int i = hash(key);
            while (true) {
                long kk = k[i];
                if (kk == key) {
                    return v[i];
                }
                if (kk == EMPTY) {
                    return EMPTY;
                }
                i = (i + 1) & mask;
            }
        }

        void put(long key, long val) {
            if ((size + 1) * 4 >= k.length * 3) {
                grow();
            }
            int i = hash(key);
            int tomb = -1;
            while (true) {
                long kk = k[i];
                if (kk == key) {
                    v[i] = val;
                    return;
                }
                if (kk == EMPTY) {
                    break;
                }
                if (kk == TOMB && tomb < 0) {
                    tomb = i;
                }
                i = (i + 1) & mask;
            }
            int t = tomb >= 0 ? tomb : i;
            if (k[t] == EMPTY) {
                size++;
            }
            k[t] = key;
            v[t] = val;
        }

        private void grow() {
            long[] ok = k, ov = v;
            k = new long[ok.length * 2];
            v = new long[ok.length * 2];
            java.util.Arrays.fill(k, EMPTY);
            mask = k.length - 1;
            size = 0;
            for (int j = 0; j < ok.length; j++) {
                if (ok[j] != EMPTY && ok[j] != TOMB) {
                    put(ok[j], ov[j]);
                }
            }
        }

        int size() {
            return size;
        }
    }

    private static long[] sorted(long[] v) {
        long[] c = v.clone();
        java.util.Arrays.sort(c);
        return c;
    }

    /** Median and minimum, because a mean hides a JIT or GC spike. */
    private static void report(String name, long[] v) {
        long[] c = v.clone();
        java.util.Arrays.sort(c);
        double med = c[c.length / 2] / 1e6;
        double min = c[0] / 1e6;
        System.out.printf("  %-34s median %7.2f ms   min %7.2f ms%n", name, med, min);
    }

    public static void main(String[] args) {
        String loaded = NativeLongMap.load();
        System.out.println("  kernel: " + loaded);
        if (!loaded.startsWith("loaded") && !loaded.startsWith("already")) {
            System.out.println("FAILED: kernel not in this process");
            System.exit(2);
        }

        long[] present = new long[KEYS];
        for (int i = 0; i < KEYS; i++) {
            long cx = (rnd() % 4096) - 2048;
            long cz = (rnd() % 4096) - 2048;
            present[i] = (cx << 32) ^ cz;
        }
        long[] probes = new long[OPS];
        for (int i = 0; i < OPS; i++) {
            boolean hit = (rnd() & 1) == 0;
            long k = present[idx(KEYS)];
            probes[i] = hit ? k : k + 1_000_003L;
        }

        Long2ObjectLinkedOpenHashMap<Long> fobj = new Long2ObjectLinkedOpenHashMap<>(KEYS);
        Long2LongOpenHashMap fprim = new Long2LongOpenHashMap(KEYS);
        JavaEntryMap jem = new JavaEntryMap(KEYS);
        NativeLongMap nm = new NativeLongMap(KEYS);
        for (int i = 0; i < KEYS; i++) {
            Long boxed = Long.valueOf(i);
            fobj.put(present[i], boxed);
            fprim.put(present[i], i);
            jem.put(present[i], i);
            nm.put(present[i], i);
        }

        // Parity first: absent must read as EMPTY on every path.
        long fSum = 0, pSum = 0, nSum = 0;
        for (int i = 0; i < OPS; i++) {
            Long got = fobj.get(probes[i]);
            fSum += (got == null ? Long.MIN_VALUE : got.longValue()) + 1;
            pSum += fprim.get(probes[i]) + 1;
            nSum += nm.get(probes[i]) + 1;
        }
        long eSum = 0;
        for (int i = 0; i < OPS; i++) {
            eSum += jem.get(probes[i]) + 1;
        }
        fSum += eSum;
        System.out.println("  parity: fastutil-obj=" + fSum + " fastutil-prim=" + pSum
                + " rust=" + nSum + " java-entry=" + eSum);
        if (fSum - eSum != pSum || pSum != nSum || eSum != nSum) {
            System.out.println("FAILED: the maps disagree on what is present");
            System.exit(3);
        }

        for (int w = 0; w < 4; w++) {
            long s = 0;
            for (int i = 0; i < OPS; i++) {
                Long g = fobj.get(probes[i]);
                s += g == null ? 0 : g.longValue();
            }
            for (int i = 0; i < OPS; i++) {
                s += fprim.get(probes[i]);
            }
            for (int i = 0; i < OPS; i++) {
                s += nm.get(probes[i]);
            }
            fSum ^= s;
        }

        long[] out = new long[OPS];
        long[] tObj = new long[ROUNDS];
        long[] tPrim = new long[ROUNDS];
        long[] tEntry = new long[ROUNDS];
        long[] tRustScalar = new long[ROUNDS];
        long[] tRustBatch = new long[ROUNDS];
        double[] ratioObj = new double[ROUNDS];
        double[] ratioPrim = new double[ROUNDS];
        for (int b = 0; b < ROUNDS; b++) {
            long t0 = System.nanoTime();
            long s = 0;
            for (int i = 0; i < OPS; i++) {
                Long g = fobj.get(probes[i]);
                s += g == null ? 0 : g.longValue();
            }
            tObj[b] = System.nanoTime() - t0;
            fSum ^= s;

            t0 = System.nanoTime();
            s = 0;
            for (int i = 0; i < OPS; i++) {
                s += fprim.get(probes[i]);
            }
            tPrim[b] = System.nanoTime() - t0;
            pSum ^= s;

            t0 = System.nanoTime();
            s = 0;
            for (int i = 0; i < OPS; i++) {
                s += nm.get(probes[i]);
            }
            tRustScalar[b] = System.nanoTime() - t0;
            nSum ^= s;

            t0 = System.nanoTime();
            s = 0;
            for (int i = 0; i < OPS; i++) {
                s += jem.get(probes[i]);
            }
            tEntry[b] = System.nanoTime() - t0;
            nSum ^= s;

            t0 = System.nanoTime();
            nSum ^= nm.getMany(probes, OPS, out);
            tRustBatch[b] = System.nanoTime() - t0;

            // Per-round ratios, computed while both numbers come from the same
            // few milliseconds of machine state.
            ratioObj[b] = (double) tObj[b] / tRustBatch[b];
            ratioPrim[b] = (double) tPrim[b] / tRustBatch[b];
        }

        System.out.println();
        report("fastutil Long2ObjectLinked (server)", tObj);
        report("fastutil Long2Long (primitive)", tPrim);
        report("java {key,val} entry map", tEntry);
        report("rust scalar (per-key JNI)", tRustScalar);
        report("rust batched (getMany)", tRustBatch);
        // How much of the batched column is the map, and how much is the
        // boundary. A primitive array CANNOT be pinned by HotSpot -- pinning is
        // for arrays of references -- so GetLongArrayElements copies, and with
        // 2M keys and 2M outputs that is 16 MB in and 16 MB back, every call.
        // Timing a call whose body does nothing puts a number on that floor.
        long[] boundary = new long[ROUNDS];
        for (int b = 0; b < ROUNDS; b++) {
            long t0 = System.nanoTime();
            nm.getMany(new long[0], 0, out);
            boundary[b] = System.nanoTime() - t0;
        }
        // Above measures the empty call. Now the real shape: same sizes, no work.
        long[] nopOut = new long[OPS];
        long[] nopKeys = new long[OPS];
        for (int b = 0; b < ROUNDS; b++) {
            long t0 = System.nanoTime();
            nm.getManyNoop(nopKeys, OPS, nopOut);
            boundary[b] = System.nanoTime() - t0;
        }
        java.util.Arrays.sort(boundary);
        System.out.println();
        System.out.printf("  crossing alone (copy in+out, no lookups): median %6.2f ms%n",
                boundary[ROUNDS / 2] / 1e6);
        System.out.printf("  rust batched total:                       median %6.2f ms%n",
                sorted(tRustBatch)[ROUNDS / 2] / 1e6);

        java.util.Arrays.sort(ratioObj);
        java.util.Arrays.sort(ratioPrim);
        System.out.printf("%n  rust batched vs profiled class: median %.2fx   worst %.2fx   best %.2fx%n",
                ratioObj[ROUNDS / 2], ratioObj[0], ratioObj[ROUNDS - 1]);
        System.out.printf("  rust batched vs primitive map:  median %.2fx   worst %.2fx   best %.2fx%n",
                ratioPrim[ROUNDS / 2], ratioPrim[0], ratioPrim[ROUNDS - 1]);
        System.out.println("  A ratio above 1.00 means Rust was faster in that round.");
        System.out.println("  The spread is the honest headline on this hardware; a");
        System.out.println("  median alone would hide it.");
        System.out.println("  The profiled class is the object map: that is what 5.93% of");
        System.out.println("  a tick was spent in. Compare against the primitive row only");
        System.out.println("  to see how much of the win is layout and how much is boxing.");
    }
}
