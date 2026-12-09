package ro.oxihybrid.bench;

/**
 * Java against the Rust kernel that actually ships, on the same function.
 *
 * <p><b>Which class calls the library.</b> The .so exports
 * {@code Java_ro_oxihybrid_jni_NativeBindings_hashedPairs}, so the JVM looks for
 * the symbol named after the DECLARING class, not after this one. Declaring
 * {@code native hashedPairs} on {@code KernelBench} produces
 * {@code UnsatisfiedLinkError} while the symbol sits in the library perfectly
 * well -- which is exactly what the first run of this bench did. The
 * declarations below therefore live in {@link Bindings}, whose name is the one
 * the kernel was built against, and this class is only the measurement.
 *
 * <p><b>Why line-for-line against the kernel.</b> The first version of the Java
 * bucketed boxes by centre cell and compared only within a cell; the kernel
 * emits every intersecting pair through an inflated integer window. Timing
 * those two would have measured which algorithm was written, and the
 * faster-looking one would have been the one doing less work. The Java below is
 * a transcription: same span pre-pass, same window, same rejection test, same
 * strict-inequality intersect, same output order.
 *
 * <p><b>Why correctness first.</b> A kernel that is fast because it finds
 * different pairs is a different program. Pair counts must match exactly, and
 * the first 64 pairs must match in order, before any timing is printed.
 */
public final class KernelBench {

    private static final int ENTITIES = 2048;
    private static final int REPS = 200;
    private static final int BLOCKS = 5;

    private static long x = 88172645463325252L;

    private static double rnd() {
        x ^= x << 13;
        x ^= x >>> 7;
        x ^= x << 17;
        return (double) ((x >>> 11) & ((1L << 53) - 1)) / (double) (1L << 53);
    }

    private static long cellOf(double value, double cellSize) {
        return (long) Math.floor(value / cellSize);
    }

    private static boolean intersects(double[] b, int i, int j) {
        int a = i * 6, c = j * 6;
        return b[a] < b[c + 3] && b[c] < b[a + 3]
                && b[a + 1] < b[c + 4] && b[c + 1] < b[a + 4]
                && b[a + 2] < b[c + 5] && b[c + 2] < b[a + 5];
    }

    /** The kernel's algorithm, transcribed. Same order of operations. */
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
        // Per-box cell range, computed once, exactly as the kernel now does.
        // Leaving the Java recomputing six divides per pair would have made the
        // comparison dishonest in the other direction: the improvement would
        // look like a Rust win when it is a change both sides got.
        long[] lo = new long[n * 3];
        long[] hi = new long[n * 3];
        for (int j = 0; j < n; j++) {
            int q = j * 6;
            lo[j * 3] = cellOf(b[q], cx);
            lo[j * 3 + 1] = cellOf(b[q + 1], cy);
            lo[j * 3 + 2] = cellOf(b[q + 2], cz);
            hi[j * 3] = cellOf(b[q + 3], cx);
            hi[j * 3 + 1] = cellOf(b[q + 4], cy);
            hi[j * 3 + 2] = cellOf(b[q + 5], cz);
        }
        int w = 0;
        int cap = out.length;
        for (int i = 0; i < n; i++) {
            long minCx = lo[i * 3] - spanX;
            long maxCx = hi[i * 3] + spanX;
            long minCy = lo[i * 3 + 1] - spanY;
            long maxCy = hi[i * 3 + 1] + spanY;
            long minCz = lo[i * 3 + 2] - spanZ;
            long maxCz = hi[i * 3 + 2] + spanZ;
            for (int j = i + 1; j < n; j++) {
                if (lo[j * 3] > maxCx) continue;
                if (hi[j * 3] < minCx) continue;
                if (lo[j * 3 + 1] > maxCy) continue;
                if (hi[j * 3 + 1] < minCy) continue;
                if (lo[j * 3 + 2] > maxCz) continue;
                if (hi[j * 3 + 2] < minCz) continue;
                if (intersects(b, i, j)) {
                    if (w + 1 >= cap) return -101;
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

        // BEFORE ANY NATIVE CALL. See NativeBindings.load for why this is not
        // java.library.path.
        String loaded = ro.oxihybrid.jni.NativeBindings.load();
        System.out.println("  kernel: " + loaded);
        if (!loaded.startsWith("loaded")) {
            System.out.println("FAILED: the kernel is not in this process");
            System.exit(2);
        }

        System.out.println("  entities " + ENTITIES + ", reps " + REPS
                + ", blocks " + BLOCKS + ", cell " + CX + "/" + CY + "/" + CZ);

        int jp = hashedPairsJava(boxes, ENTITIES, CX, CY, CZ, outJava);
        int rp = ro.oxihybrid.jni.NativeBindings.hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
        System.out.println("  pairs: java=" + jp + " rust=" + rp);
        if (rp < 0) {
            System.out.println("FAILED: the kernel returned error " + rp);
            System.exit(2);
        }
        if (jp != rp) {
            System.out.println("FAILED: different answers -- timing would be meaningless");
            System.exit(3);
        }
        if (jp == 0) {
            System.out.println("FAILED: zero pairs -- the loop did not do work");
            System.exit(4);
        }
        int cmp = Math.min(jp, 64) * 2;
        for (int k = 0; k < cmp; k++) {
            if (outJava[k] != outRust[k]) {
                System.out.println("FAILED: output differs at index " + k);
                System.exit(3);
            }
        }

        for (int w = 0; w < 50; w++) {
            hashedPairsJava(boxes, ENTITIES, CX, CY, CZ, outJava);
            ro.oxihybrid.jni.NativeBindings.hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
        }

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
                ro.oxihybrid.jni.NativeBindings.hashedPairs(boxes, ENTITIES, CX, CY, CZ, outRust, outRust.length);
            }
            tRust[blk] = System.nanoTime() - t0;

            System.out.printf("  block %d: java %.4f ms  rust %.4f ms%n",
                    blk + 1, tJava[blk] / 1e6 / REPS, tRust[blk] / 1e6 / REPS);
        }

        double mj = median(tJava) / REPS, mr = median(tRust) / REPS;
        System.out.println();
        System.out.printf("  java median %.4f ms per run%n", mj);
        System.out.printf("  rust median %.4f ms per run%n", mr);
        System.out.printf("  java costs %.2fx the rust time on this function%n", mj / mr);
        System.out.println();
        System.out.println("  One function: candidate pairs for a spatial hash, called");
        System.out.println("  every tick per entity batch. It is not a claim about server");
        System.out.println("  throughput -- that is measured on a server, separately.");
    }
}
