/*
 * The Java that ships to clients today, benchmarked so that "Java is slower"
 * stops being an assumption.
 *
 * This is the collision loop in its original form: one double[] of AABBs, a
 * nested loop, and vanilla's own strict-inequality test. It is deliberately
 * NOT the kernel — it is the thing the kernel would replace, written the way
 * Forge 1.16.5 writes it.
 *
 * HOW IT RUNS HERE
 *
 * There is a full JDK in this environment (Temurin 25) but no `jdk.compiler`,
 * so it cannot compile Java. `javac` comes from OpenJDK 25 compiled to
 * WebAssembly (see tools/java-wasm/), and the class then runs on TeaVM's
 * runtime — also WebAssembly.
 *
 * That matters for the number, and the number is labelled accordingly
 * everywhere: this is Java-on-Wasm, not HotSpot. A JIT would optimise this
 * loop and could land at or below the C figure. So the honest reading is
 * "these two implementations agree on 241 pairs, and the Wasm-Java takes 2.0x
 * the time of -O2 C", NOT "Java is 2x slower than Rust".
 *
 * Run via: python3 bench/bench_java_vs_c.py
 */
class ParityBench {
    static final int N = 2000;
    static final int REPS = 200;

    /* The same xorshift32 the C harness uses, so both see the same input. */
    static long x = 88172645463325252L;

    static double rnd() {
        x ^= x << 13; x ^= x >>> 7; x ^= x << 17;
        return (double) ((x >>> 11) & ((1L << 53) - 1)) / (double) (1L << 53);
    }

    public static void main(String[] args) {
        double[] flat = new double[N * 6];
        for (int i = 0; i < N; i++) {
            double cx = rnd() * 60 - 30, cy = rnd() * 10 - 2, cz = rnd() * 60 - 30;
            flat[i * 6] = cx - 0.3;
            flat[i * 6 + 1] = cy;
            flat[i * 6 + 2] = cz - 0.3;
            flat[i * 6 + 3] = cx + 0.3;
            flat[i * 6 + 4] = cy + 1.8;
            flat[i * 6 + 5] = cz + 0.3;
        }
        for (int w = 0; w < 50; w++) pairs(flat);
        long t0 = System.nanoTime();
        long sink = 0;
        for (int r = 0; r < REPS; r++) sink += pairs(flat);
        long t1 = System.nanoTime();
        System.out.println("{\"n\":" + N + ",\"ns_per_run\":" + ((t1 - t0) / REPS)
                + ",\"pairs\":" + (sink / REPS) + "}");
    }

    static int pairs(double[] b) {
        int n = b.length / 6, w = 0;
        for (int i = 0; i < n; i++)
            for (int j = i + 1; j < n; j++)
                if (hit(b, i, j)) w++;
        return w;
    }

    /* net.minecraft.util.math.AxisAlignedBB#intersects, 1.16.5 */
    static boolean hit(double[] b, int i, int j) {
        int p = i * 6, q = j * 6;
        return b[p] < b[q + 3] && b[p + 3] > b[q]
            && b[p + 1] < b[q + 4] && b[p + 4] > b[q + 1]
            && b[p + 2] < b[q + 5] && b[p + 5] > b[q + 2];
    }
}
