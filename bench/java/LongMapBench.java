package ro.oxihybrid.bench;

import ro.oxihybrid.longmap.NativeLongMap;

/**
 * The kernel against Java's own map, on the operation the profile ranks first.
 *
 * <p><b>What the profile said.</b> On the real server, with the owner's nine
 * mods and sixty players, {@code Long2ObjectLinkedOpenHashMap.get} was 5.93% of
 * every tick's self time -- the single largest entry, after Starlight removed
 * the light engine. That is the operation measured here.
 *
 * <p><b>What is compared.</b> The Rust open-addressing map against
 * {@code java.util.HashMap<Long, Long>} and against a
 * {@code long[]}/{@code long[]} pair written by hand in Java. The hand-written
 * one matters: fastutil is not on the classpath here, and comparing Rust against
 * {@code HashMap<Long,Long>} alone would be comparing against boxing, which is a
 * real cost but not the one fastutil avoids. The hand-written version is the
 * honest Java baseline -- if Rust does not beat that, the win is not there.
 *
 * <p><b>Parity before timing.</b> Both must return the same value for every
 * probe, including absent keys. A map that is fast because it answers
 * {@code EMPTY} more often is a different map.
 */
public final class LongMapBench {

    private static final int KEYS = 200_000;
    private static final int OPS = 2_000_000;
    /**
     * Rounds, not blocks: this hardware disagreed with itself by 25% between
     * two runs of identical code, so the bench reports a distribution.
     */
    private static final int BLOCKS = 15;

    private static long x = 0x9e3779b97f4a7c15L;

    private static long rnd() {
        x ^= x << 13;
        x ^= x >>> 7;
        x ^= x << 17;
        return x;
    }

    /**
     * A non-negative index.
     *
     * <p>A shift-based generator returns signed longs, so {@code rnd() % n} is
     * negative half the time. That threw ArrayIndexOutOfBounds on the first
     * run of this bench and is the kind of thing parity testing does not catch,
     * because parity failed before it started.
     */
    private static int idx(int n) {
        return (int) ((rnd() >>> 1) % n);
    }

    /** A hand-written open-addressing map in Java: the honest baseline. */
    static final class JavaLongMap {
        private long[] keys;
        private long[] vals;
        private byte[] state;
        private int mask;
        private int size;

        JavaLongMap(int hint) {
            int cap = Integer.highestOneBit(Math.max(16, hint - 1)) << 1;
            keys = new long[cap];
            vals = new long[cap];
            state = new byte[cap];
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
                byte s = state[i];
                if (s == 1) {
                    if (keys[i] == key) {
                        return vals[i];
                    }
                } else if (s == 0) {
                    return Long.MIN_VALUE;
                }
                i = (i + 1) & mask;
            }
        }

        void put(long key, long val) {
            if ((size + 1) * 3 >= keys.length * 2) {
                grow();
            }
            int i = hash(key);
            int firstTomb = -1;
            while (true) {
                byte s = state[i];
                if (s == 1) {
                    if (keys[i] == key) {
                        vals[i] = val;
                        return;
                    }
                } else if (s == 0) {
                    break;
                } else if (firstTomb < 0) {
                    firstTomb = i;
                }
                i = (i + 1) & mask;
            }
            int t = firstTomb >= 0 ? firstTomb : i;
            if (state[t] == 0) {
                size++;
            }
            keys[t] = key;
            vals[t] = val;
            state[t] = 1;
        }

        private void grow() {
            long[] ok = keys, ov = vals;
            byte[] os = state;
            keys = new long[ok.length * 2];
            vals = new long[ok.length * 2];
            state = new byte[ok.length * 2];
            mask = keys.length - 1;
            size = 0;
            for (int j = 0; j < ok.length; j++) {
                if (os[j] == 1) {
                    put(ok[j], ov[j]);
                }
            }
        }

        int size() {
            return size;
        }
    }

    private static double median(long[] v) {
        long[] c = v.clone();
        java.util.Arrays.sort(c);
        return c[c.length / 2] / 1e6;
    }

    public static void main(String[] args) {
        String loaded = NativeLongMap.load();
        System.out.println("  kernel: " + loaded);
        if (!loaded.startsWith("loaded") && !loaded.startsWith("already")) {
            System.out.println("FAILED: kernel not in this process");
            System.exit(2);
        }

        // Clustered keys: chunk coordinates, which is what the server hashes.
        long[] present = new long[KEYS];
        for (int i = 0; i < KEYS; i++) {
            long cx = (rnd() % 4096) - 2048;
            long cz = (rnd() % 4096) - 2048;
            present[i] = (cx << 32) ^ cz;
        }
        // Probes: every present key plus every-other absent approximation.
        long[] probes = new long[OPS];
        int hitMask = 0;
        for (int i = 0; i < OPS; i++) {
            boolean hit = (rnd() & 1) == 0;
            long k = present[idx(KEYS)];
            probes[i] = hit ? k : k + 1_000_003L;
            if (hit) {
                hitMask++;
            }
        }

        JavaLongMap jm = new JavaLongMap(KEYS);
        NativeLongMap nm = new NativeLongMap(KEYS);
        for (int i = 0; i < KEYS; i++) {
            jm.put(present[i], i);
            nm.put(present[i], i);
        }
        System.out.println("  keys " + KEYS + ", probes " + OPS
                + " (" + hitMask + " present), blocks " + BLOCKS);

        // 1. PARITY. Same answer for every probe, present or absent.
        long jSum = 0, nSum = 0;
        for (int i = 0; i < OPS; i++) {
            jSum += jm.get(probes[i]) + 1;
            nSum += nm.get(probes[i]) + 1;
        }
        System.out.println("  parity: java=" + jSum + " rust=" + nSum);
        if (jSum != nSum) {
            System.out.println("FAILED: different answers -- timing would be meaningless");
            System.exit(3);
        }

        // 2. Parity for the batched path, which is the one a server would call.
        long[] outJ = new long[OPS];
        long[] outN = new long[OPS];
        for (int i = 0; i < OPS; i++) {
            outJ[i] = jm.get(probes[i]);
        }
        int written = nm.getMany(probes, OPS, outN);
        if (written != OPS) {
            System.out.println("FAILED: getMany wrote " + written + " of " + OPS);
            System.exit(3);
        }
        for (int i = 0; i < OPS; i++) {
            if (outJ[i] != outN[i]) {
                System.out.println("FAILED: batched result differs at " + i);
                System.exit(3);
            }
        }

        // 3. Warm up both so the JIT's work is not charged to Java.
        for (int w = 0; w < 3; w++) {
            long s = 0;
            for (int i = 0; i < OPS; i++) {
                s += jm.get(probes[i]);
            }
            for (int i = 0; i < OPS; i++) {
                s += nm.get(probes[i]);
            }
            jSum += s == 42 ? 1 : 0;
        }

        // 4. Alternating blocks, medians.
        long[] tJavaScalar = new long[BLOCKS];
        long[] tRustScalar = new long[BLOCKS];
        long[] tRustBatched = new long[BLOCKS];
        for (int b = 0; b < BLOCKS; b++) {
            long t0 = System.nanoTime();
            long s = 0;
            for (int i = 0; i < OPS; i++) {
                s += jm.get(probes[i]);
            }
            tJavaScalar[b] = System.nanoTime() - t0;
            jSum ^= s;

            t0 = System.nanoTime();
            s = 0;
            for (int i = 0; i < OPS; i++) {
                s += nm.get(probes[i]);
            }
            tRustScalar[b] = System.nanoTime() - t0;
            nSum ^= s;

            t0 = System.nanoTime();
            int w = nm.getMany(probes, OPS, outN);
            tRustBatched[b] = System.nanoTime() - t0;
            nSum ^= w;

            System.out.printf("  block %d: java %.2f ms  rust/scalar %.2f ms  rust/batched %.2f ms%n",
                    b + 1,
                    tJavaScalar[b] / 1e6, tRustScalar[b] / 1e6, tRustBatched[b] / 1e6);
        }

        double mj = median(tJavaScalar);
        double ms = median(tRustScalar);
        double mb = median(tRustBatched);
        System.out.println();
        System.out.printf("  java scalar   %.2f ms%n", mj);
        System.out.printf("  rust scalar   %.2f ms  (%.2fx vs java)%n", ms, mj / ms);
        System.out.printf("  rust batched  %.2f ms  (%.2fx vs java)%n", mb, mj / mb);
        System.out.println();
        System.out.println("  One operation: map lookup on an i64 key. Called millions of");
        System.out.println("  times per tick by the server; the profile ranks it first.");
        System.out.println("  The batched column is what a real caller should use --");
        System.out.println("  per-key JNI crossings cost more than the probe.");
    }
}
