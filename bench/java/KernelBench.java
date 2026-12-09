package ro.oxihybrid.bench;

/**
 * Java against the Rust kernel that actually ships, on the same work.
 *
 * <p><b>Why this file exists.</b> {@code bench/bench_java_vs_c.py} compares
 * Java with a C transcription of the collision loop and says so in its own
 * header: "NOT Java vs Rust. The Rust kernel is still uncompiled (no rustc)".
 * It reports 2.00x, which is a fact about C. This measures
 * {@code liboxihybrid_spatial_hash.so} -- the file the mod packs and loads --
 * against a Java implementation of the same algorithm, in the same process, on
 * the same data.
 *
 * <p><b>Why the alternation.</b> Every measurement runs Java and Rust in
 * alternating blocks and reports medians. A single block each would let thermal
 * drift or a JIT compiling mid-run land entirely on one side, and on a shared
 * CI runner that is the difference between 2x and 4x.
 *
 * <p><b>Why correctness is checked first.</b> A kernel that is fast because it
 * finds fewer pairs is not a kernel. The pair counts must match exactly before
 * any timing is reported, and this bench exits non-zero if they do not.
 */
public final class KernelBench {

    /** Entities in one tick's batch. A busy modded world sees this many. */
    private static final int ENTITIES = 2048;
    /** Runs per block; the median of these is one measurement. */
    private static final int REPS = 200;
    /** Blocks per side, alternating. */
    private static final int BLOCKS = 5;

    private static long x = 88172645463325252L;

    private static double rnd() {
        x ^= x << 13;
        x ^= x >>> 7;
        x ^= x << 17;
        return (double) ((x >>> 11) & ((1L << 53) - 1)) / (double) (1L << 53);
    }

    private static native int hashedPairs(double[] boxes, int boxesLen,
                                          double cellX, double cellY, double cellZ,
                                          int[] out, int outLen);

    /**
     * The same algorithm, in Java, written to match the Rust line for line.
     *
     * <p><b>Why line for line.</b> The first version of this method bucketed
     * boxes by their centre cell and only compared boxes in the SAME cell. The
     * kernel emits every pair whose boxes actually intersect, found through an
     * inflated integer window, so it does strictly more work. Timing those two
     * against each other would have measured which algorithm was written, not
     * which language ran it -- and the faster-looking one would have been the
     * one doing less.
     *
     * <p>So this is a transcription: the same span pre-pass, the same window,
     * the same integer rejection test, the same strict-inequality intersect.
     * Correctness is checked before timing and the pair ORDER is compared too,
     * because the kernel guarantees ascending j and a sort would be a cost
     * neither side should pay.
     */
    private static long cellOf(double value, double cellSize) {
        return (long) Math.floor(value / cellSize);
    }

    private static boolean intersects(double[] b, int i, int j) {
        int a = i * 6, c = j * 6;
        return b[a] < b[c + 3] && b[c] < b[a + 3]
                && b[a + 1] < b[c + 4] && b[c + 1] < b[a + 4]
                && b[a + 2] < b[c + 5] && b[c + 2] < b[a + 5];
    }

    private static int hashedPairsJava(double[] b, int n,
                                       double cx, double cy, double cz,
                                       int[] out) {
        long spanX = 0, spanY = 0, spanZ = 0;
        for (int i = 0; i < n; i++) {
            int o = i * 6;
            long sx = cellOf(b[o + 3], cx) - cellOf(b[o], cx);
            long sy = cellOf(b[o + 4], cy) - cellOf(b[o + 1], cy);
            long sz = cellOf(b[o + 5], cz) - cellOf(b[o + 2], cz);
            if (sx > spanX) spanX = sx;
            if (sy > spanY) spanY = sy;
            if (sz > spanZ) spanZ = sz;
        }
        int w = 0;
        int cap = out.length;
        for (int i = 0; i < n; i++) {
            int o = i * 6;
            long minCx = cellOf(b[o], cx) - spanX;
            long maxCx = cellOf(b[o + 3], cx) + spanX;
            long minCy = cellOf(b[o + 1], cy) - spanY;
            long maxCy = cellOf(b[o + 4], cy) + spanY;
            long minCz = cellOf(b[o + 2], cz) - spanZ;
            long maxCz = cellOf(b[o + 5], cz) + spanZ;
            for (int j = i + 1; j < n; j++) {
                int q = j * 6;
                if (cellOf(b[q], cx) > maxCx) continue;
                if (cellOf(b[q + 3], cx) < minCx) continue;
                if (cellOf(b[q + 1], cy) > maxCy) continue;
                if (cellOf(b[q + 4], cy) < minCy) continue;
                if (cellOf(b[q + 2], cz) > maxCz) continue;
                if (cellOf(b[q + 5], cz) < minCz) continue;
                if (intersects(b, i, j)) {
                    if (w + 1 >= cap) return -101;   // ERR_OUT_TOO_SMALL
                    out[w] = i;
                    out[w + 1] = j;
                    w += 2;
                }
            }
        }
        return w / 2;
    }

    private static double median(long[] v) {
        long[] c = v.clone();
        java.util.Arrays.sort(c);
        return c[c.length / 2] / 1e6;
    }

    public static void main(String[] args) {
        double[] boxes = new double[ENTITIES * 6];
        for (int i = 0; i < ENTITIES; i++) {
            double cx = rnd() * 60 - 30, cy = rnd() * 10 - 2, cz = rnd() * 60 - 30;
            double hw = 0.3 + rnd() * 0.5, hh = 0.9 + rnd(), hd = 0.3 + rnd() * 0.5;
            int o = i * 6;
            boxes[o] = cx - hw; boxes[o + 1] = cy - hh; boxes[o + 2] = cz - hd;
            boxes[o + 3] = cx + hw; boxes[o + 4] = cy + hh; boxes[o + 5] = cz + hd;
        }
        final double CX = 2.0, CY = 2.0, CZ = 2.0;
        int[] outJava = new int[ENTITIES * 32 * 2];
        int[] outRust = new int[outJava.length];

        System.out.println("  entities " + ENTITIES + ", reps " + REPS
                + ", blocks " + BLOCKS + ", cell " + CX + "/" + CY + "/" + CZ);

        // 1. CORRECTNESS FIRST. A faster kernel that finds different pairs is
        //    a different program, and its timing would mean nothing.
        int jp = hashedPairsJava(boxes, ENTITIES, CX, CY, CZ, outJava);
        int rp = hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
        System.out.println("  pairs: java=" + jp + " rust=" + rp);
        if (rp < 0) {
            System.out.println("FAILED: the kernel returned error " + rp
                    + " (native library not on java.library.path?)");
            System.exit(2);
        }
        if (jp != rp) {
            System.out.println("FAILED: different answers -- the timing would be meaningless");
            System.exit(3);
        }
        if (jp == 0) {
            System.out.println("FAILED: zero pairs -- the loop did not do work");
            System.exit(4);
        }
        for (int k = 0; k < jp && k < 64; k++) {
            if (outJava[k * 2] != outRust[k * 2] || outJava[k * 2 + 1] != outRust[k * 2 + 1]) {
                System.out.println("FAILED: pair " + k + " differs");
                System.exit(3);
            }
        }

        // 2. WARM UP BOTH. A JIT that compiles inside the timed block would
        //    charge Java for work it does once.
        for (int w = 0; w < 50; w++) {
            hashedPairsJava(boxes, ENTITIES, CX, CY, CZ, outJava);
            hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
        }

        // 3. ALTERNATING BLOCKS. Same process, same arrays, same data.
        long[] tJava = new long[BLOCKS];
        long[] tRust = new long[BLOCKS];
        for (int blk = 0; blk < BLOCKS; blk++) {
            long t0 = System.nanoTime();
            for (int r = 0; r < REPS; r++) {
                hashedPairsJava(boxes, ENTITIES, CX, CY, CZ, outJava);
            }
            tJava[blk] = System.nanoTime() - t0;

            t0 = System.nanoTime();
            for (int r = 0; r < REPS; r++) {
                hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
            }
            tRust[blk] = System.nanoTime() - t0;

            System.out.printf("  block %d: java %.3f ms  rust %.3f ms%n",
                    blk + 1, tJava[blk] / 1e6, tRust[blk] / 1e6);
        }

        double mj = median(tJava), mr = median(tRust);
        System.out.println();
        System.out.printf("  java median %.3f ms%n", mj);
        System.out.printf("  rust median %.3f ms%n", mr);
        System.out.printf("  rust is %.2fx the speed of java on this function%n", mj / mr);
        System.out.println();
        System.out.println("  This is ONE function -- candidate pairs for a spatial hash,");
        System.out.println("  called every tick per entity batch. It is not a claim about");
        System.out.println("  server throughput; that is measured on a server, separately.");
    }
}
