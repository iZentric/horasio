package ro.oxihybrid.bench;

import ro.oxihybrid.longmap.NativeLongMap;

/**
 * One question: how much of the Rust number is the boundary?
 *
 * <p>The fuller bench times everything against everything, and its batched
 * column blends two costs -- the map's probes and the JVM's array copy. This
 * measures only the second half of that split: {@code getMany} against
 * {@code getManyNoop} on identical arrays, same process, same allocations. The
 * difference is the map. It is the number that decides whether any further work
 * on the layout is worth doing, because a boundary that dominates would mean the
 * probes are already fast enough and the crossing is the problem.
 *
 * <p>Both arrays are filled with the same probe pattern the main bench uses, so
 * the cache behaviour is the real one and not a flat walk.
 */
public final class LongMapRustOnly {

    private static final int KEYS = 200_000;
    private static final int OPS = 2_000_000;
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

    public static void main(String[] args) {
        String loaded = NativeLongMap.load();
        System.out.println("  kernel: " + loaded);
        if (!loaded.startsWith("loaded") && !loaded.startsWith("already")) {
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

        NativeLongMap nm = new NativeLongMap(KEYS);
        for (int i = 0; i < KEYS; i++) {
            nm.put(present[i], i);
        }
        long[] out = new long[OPS];

        // Warm both paths so the first-call JIT and the page faults from the
        // 16 MB arrays are not charged to either side.
        for (int w = 0; w < 5; w++) {
            nm.getMany(probes, OPS, out);
            nm.getManyNoop(probes, OPS, out);
        }

        long[] tReal = new long[ROUNDS];
        long[] tNoop = new long[ROUNDS];
        for (int b = 0; b < ROUNDS; b++) {
            long t0 = System.nanoTime();
            nm.getManyNoop(probes, OPS, out);
            tNoop[b] = System.nanoTime() - t0;

            t0 = System.nanoTime();
            nm.getMany(probes, OPS, out);
            tReal[b] = System.nanoTime() - t0;
        }

        long[] sr = tReal.clone();
        long[] sn = tNoop.clone();
        java.util.Arrays.sort(sr);
        java.util.Arrays.sort(sn);
        double real = sr[ROUNDS / 2] / 1e6;
        double noop = sn[ROUNDS / 2] / 1e6;
        System.out.printf("  boundary only (copy, no lookups)  %6.2f ms%n", noop);
        System.out.printf("  boundary + 2M lookups             %6.2f ms%n", real);
        System.out.printf("  lookups therefore cost            %6.2f ms", real - noop);
        if (real > 0) {
            System.out.printf("  (%.0f%% of the call)%n", 100.0 * (real - noop) / real);
        }
        System.out.println("  If the lookups are a small share, the boundary is the");
        System.out.println("  problem and the layout is already fine.");
    }
}
