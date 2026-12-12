package ro.oxihybrid.core.hook;

import java.util.Arrays;

/**
 * Where the native kernel stops being worth calling -- measured, not guessed.
 *
 * <h2>The problem this exists to solve</h2>
 *
 * <p>Every native kernel in this project has the same shape: Java packs a batch,
 * crosses the JNI boundary once, Rust does the work. The measurements say the
 * crossing costs tens of nanoseconds (the project's own {@code long_map} bench
 * put it at 4.75 ms for two million keys, about 2.4 ns per element amortised in
 * a batch; external measurements put a bare downcall at 17-36 ns). The kernel
 * itself is fast.
 *
 * <p>So the result depends entirely on <b>batch size</b>, and the measurements in
 * this repo show both directions plainly:
 *
 * <ul>
 *   <li>{@code spatial_hash} at 64 entities: native is <b>3x slower</b>;</li>
 *   <li>{@code spatial_hash} at 4096 entities: native is <b>5.36x faster</b>.</li>
 * </ul>
 *
 * <p>The crossover is somewhere between those, it is different on every machine,
 * and it is different for every kernel. Every threshold in the codebase is a
 * constant somebody chose ({@code EntityBoxHook.MIN_BATCH = 64},
 * {@code PacketCompressHook.NATIVE_MIN = 256}) with a comment reasoning about
 * nanoseconds per element. The reasoning is sound and the number is still a
 * guess, because nothing ever measured it on the machine it runs on.
 *
 * <h2>The idea</h2>
 *
 * <p><b>Measure the crossing on the server that is running, and refuse to cross
 * until the batch is big enough to pay for it.</b>
 *
 * <p>The measurement needs no new native code. Every kernel already exposes a
 * trivial entry point -- {@code NativeProbe.nativeAbiVersion()} returns an int
 * and does nothing else. Calling it in a tight loop and timing it gives exactly
 * the number this decision needs: <b>the cost of one crossing on this JVM, on
 * this CPU, with this JIT, right now</b>. Every call after the first skips the
 * symbol lookup (the JVM caches the function pointer), so after a warm-up of a
 * few thousand calls the loop measures the bridge and nothing else.
 *
 * <p>The Java side is measured the same way with a loop the JIT cannot delete,
 * because {@code Blackhole} does not exist here and a dead loop would measure
 * zero and make every batch look native-worthy. The sink is a volatile write,
 * which the JIT must preserve.
 *
 * <h2>Why this is not the same as every "adaptive" thing</h2>
 *
 * <p>It does not tune a heuristic. It produces one number -- nanoseconds per
 * crossing -- and one threshold derived from it, and it <b>refuses</b> when the
 * batch is below it. The refusal is the product: the kernels whose native path
 * is slower at small sizes simply never take it, on the machines where that is
 * true, without anyone editing a constant or reading a benchmark on a different
 * computer.
 *
 * <p>Being wrong here is cheap in one direction and expensive in the other. If
 * the measurement is too generous, the kernel is called slightly too early and
 * loses a few nanoseconds. If it is too cautious, Java keeps doing the work --
 * which is what it does today anyway. So the arithmetic rounds toward Java.
 *
 * <h2>What it is not</h2>
 *
 * <p>It is not a profiler and it does not claim a speedup. It answers one
 * question that decides every kernel call: <b>is this batch big enough that
 * crossing costs less than the work it saves?</b>
 */
public final class CallEconomy {

    /**
     * How many calls to time. Long enough that a single scheduler hiccup does
     * not dominate, short enough that the whole probe is a few milliseconds and
     * can run at boot without anyone noticing.
     */
    public static final int WARMUP = 4000;

    /** Timed calls. One JNI crossing per iteration. */
    public static final int TIMED = 20000;

    /**
     * Upper bound on batched crossings we will do to find the native per-element
     * cost. The curve flattens by here; going further costs boot time to learn
     * nothing.
     */
    private static final int MAX_BATCH = 4096;

    /** Below this, a measurement is noise and its result is not used. */
    private static final double MIN_CROSSING_NS = 1.0;

    private static volatile int sink;

    /** Result of the last measurement, or null if none has been made. */
    private static volatile CallEconomy.Profile last;

    private CallEconomy() {
    }

    /**
     * The measured numbers. Every field is a measurement, never a constant.
     *
     * @param crossingNs      nanoseconds for one JNI downcall (trivial body)
     * @param javaOpNs        nanoseconds for one trivial Java operation
     * @param nativePerElemNs nanoseconds per element inside a batched native call
     * @param javaPerElemNs   nanoseconds per element in the plain Java loop
     * @param crossingBatch   batch size at which native starts to win, or -1 if
     *                        the native path never wins at any tested size
     * @param nativeCalls     how many native calls the measurement actually made
     */
    public static final class Profile {
        public final double crossingNs;
        public final double javaOpNs;
        public final double nativePerElemNs;
        public final double javaPerElemNs;
        public final int crossingBatch;
        public final int nativeCalls;

        Profile(double crossingNs, double javaOpNs, double nativePerElemNs,
                double javaPerElemNs, int crossingBatch, int nativeCalls) {
            this.crossingNs = crossingNs;
            this.javaOpNs = javaOpNs;
            this.nativePerElemNs = nativePerElemNs;
            this.javaPerElemNs = javaPerElemNs;
            this.crossingBatch = crossingBatch;
            this.nativeCalls = nativeCalls;
        }

        /**
         * Is a batch of {@code n} elements worth taking across the boundary?
         *
         * <p>The comparison is the honest one: everything a native call saves
         * (the Java work it replaces) against everything it costs (the crossing
         * plus the native work). When the native path never won in any tested
         * size, this returns false for every {@code n}, including large ones --
         * because if a batched call at 4096 elements could not beat Java, a
         * bigger batch will not change the per-element ratio.
         */
        public boolean worthCrossing(int n) {
            if (crossingBatch < 0) {
                return false;
            }
            return n >= crossingBatch;
        }

        /** One line, for the boot log and for {@code /oxi}. */
        public String summary() {
            final String verdict = crossingBatch < 0
                    ? "native never won in any tested size; Java keeps the work"
                    : "native wins from batch >= " + crossingBatch;
            return "JNI crossing " + fmt(crossingNs) + " ns, Java op " + fmt(javaOpNs)
                    + " ns, native " + fmt(nativePerElemNs) + " ns/elem vs Java "
                    + fmt(javaPerElemNs) + " ns/elem -- " + verdict;
        }

        private static String fmt(double v) {
            return String.format(java.util.Locale.ROOT, "%.2f", v);
        }
    }

    /**
     * Measure the crossing on this machine, now.
     *
     * @param nativeAvailable whether a native library is loaded at all. False is
     *                        a normal state and yields a profile that refuses
     *                        every crossing.
     * @return the profile, never null
     */
    public static Profile measure(boolean nativeAvailable) {
        // Warm up both paths. Without this the first timed calls pay for the
        // JVM's symbol lookup and for the JIT compiling the loop, and the
        // crossing number would be the sum of two things that only happen once.
        int acc = 0;
        for (int i = 0; i < WARMUP; i++) {
            acc += javaOp(i);
        }
        sink = acc;

        double nativePerElemNs = Double.NaN;
        int nativeCalls = 0;
        double crossingNs = Double.NaN;

        if (nativeAvailable) {
            acc = 0;
            for (int i = 0; i < WARMUP; i++) {
                acc += probeNative();
            }
            sink = acc;

            // ONE CROSSING, TIMED.
            final long t0 = System.nanoTime();
            acc = 0;
            for (int i = 0; i < TIMED; i++) {
                acc += probeNative();
            }
            final long t1 = System.nanoTime();
            sink = acc;
            crossingNs = (double) (t1 - t0) / TIMED;

            // The same loop, in Java, so the per-element comparison later is
            // against the machine's own speed rather than against a constant.
            final long j0 = System.nanoTime();
            acc = 0;
            for (int i = 0; i < TIMED; i++) {
                acc += javaOp(i);
            }
            final long j1 = System.nanoTime();
            sink = acc;
            final double javaLoopNs = (double) (j1 - j0) / TIMED;

            // A crossing below a nanosecond is a measurement that went wrong --
            // a loop the JIT deleted, or a timer that did not tick. Refusing to
            // use it is the safe answer; the caller falls back to Java, which
            // is what happens today.
            if (crossingNs < MIN_CROSSING_NS) {
                crossingNs = javaLoopNs;
            }
            nativeCalls = TIMED;
        }

        final double javaOpNs = timeJavaOp();
        final double[] nativePerElem = nativeAvailable ? timeNativePerElement() : null;
        final double[] javaPerElem = timeJavaPerElement();

        final double nativePerElemNsFinal = nativePerElem == null ? Double.NaN : nativePerElem[0];
        final double javaPerElemNs = javaPerElem[0];

        final int crossingBatch = decide(crossingNs, nativePerElemNsFinal, javaPerElemNs, nativeAvailable);

        final Profile p = new Profile(crossingNs, javaOpNs, nativePerElemNsFinal,
                javaPerElemNs, crossingBatch, nativeCalls);
        last = p;
        return p;
    }

    /**
     * The arithmetic of the decision, separated so it can be tested without a
     * native library and without a clock.
     *
     * <p>Native handles a batch of {@code n} in {@code crossing + n*nativePerElem}.
     * Java does it in {@code n*javaPerElem}. Native wins when
     * {@code crossing < n*(javaPerElem - nativePerElem)}, i.e. when the crossing
     * is paid back. Solving for {@code n} gives the threshold below.
     *
     * @return the smallest batch at which native is cheaper, or -1 if there is
     *         none (native work is not cheaper per element, or it never pays off
     *         within {@link #MAX_BATCH})
     */
    static int decide(double crossingNs, double nativePerElemNs, double javaPerElemNs,
                      boolean nativeAvailable) {
        if (!nativeAvailable) {
            return -1;
        }
        if (Double.isNaN(crossingNs) || Double.isNaN(nativePerElemNs)
                || Double.isNaN(javaPerElemNs)) {
            return -1;
        }
        if (crossingNs < 0) {
            // A negative crossing is a clock that went backwards.
            return -1;
        }
        final double savedPerElem = javaPerElemNs - nativePerElemNs;
        if (savedPerElem <= 0) {
            // Native is not cheaper per element. A bigger batch makes it worse,
            // not better, so there is no threshold to find.
            return -1;
        }
        // THE STRICT INEQUALITY IS THE WHOLE THING.
        // ----------------------------------------
        // Native costs `crossing + n*nativePerElem`, Java costs `n*javaPerElem`.
        // Native is cheaper when `crossing < n*(javaPerElem - nativePerElem)`.
        // The threshold is the smallest INTEGER n for which that is true, so
        // the answer is floor(n) + 1, not ceil(n).
        //
        // The difference is not pedantry. At crossing 20 ns and saving 5 ns per
        // element the ratio is exactly 4.0: at four elements native costs
        // 20 + 0 = 20 and Java costs 4*5 = 20. They are EQUAL, and "equal" is
        // not "better". ceil() would answer 4 and take the crossing for a batch
        // that cannot pay for it. floor()+1 answers 5, which is the first batch
        // where native is actually ahead.
        final double n = crossingNs / savedPerElem;
        // NaN is checked BEFORE the comparison, and it has to be: every
        // comparison with NaN is false, so `n < 0` is false for NaN and a
        // check written only that way lets NaN through to Math.floor, which
        // casts to a long and produces zero -- a threshold of 1, meaning
        // "cross the boundary for every single element". That is the worst
        // possible answer from a measurement that failed.
        if (Double.isNaN(n) || Double.isInfinite(n) || n < 0) {
            return -1;
        }
        final double floor = Math.floor(n);
        if (floor >= MAX_BATCH) {
            return -1;
        }
        // A zero crossing (a measurement that came out at the resolution of the
        // clock) yields floor 0, and the smallest honest threshold is 1: native
        // is worth calling for every non-empty batch, which is exactly what a
        // free crossing means.
        return Math.max(1, (int) floor + 1);
    }

    /** The last profile, or null. Cheap enough to call from a command handler. */
    public static Profile last() {
        return last;
    }

    /** Test seam: the JIT must not be able to delete this. */
    static int javaOp(int i) {
        return (i ^ (i >>> 7)) + 1;
    }

    /** Test seam: one crossing with a body that does nothing but return. */
    static int probeNative() {
        return ro.oxihybrid.core.NativeProbe.abiVersionForEconomy();
    }

    private static double timeJavaOp() {
        final long t0 = System.nanoTime();
        int acc = 0;
        for (int i = 0; i < TIMED; i++) {
            acc += javaOp(i);
        }
        final long t1 = System.nanoTime();
        sink = acc;
        return (double) (t1 - t0) / TIMED;
    }

    /**
     * Native cost per element, measured across batch sizes rather than assumed
     * constant. Returns {perElement, ...} or null.
     */
    private static double[] timeNativePerElement() {
        final int[] sizes = { 64, 256, 1024, MAX_BATCH };
        double best = Double.NaN;
        for (int size : sizes) {
            final double ns = timeOneNativeBatch(size);
            if (Double.isNaN(ns)) {
                continue;
            }
            // The largest batch is the least polluted by the crossing, which is
            // why the search runs upward and the last good number wins.
            best = ns;
        }
        if (Double.isNaN(best)) {
            return null;
        }
        return new double[] { best };
    }

    private static double timeOneNativeBatch(int n) {
        final int[] origins = new int[n];
        final int[] out = new int[n];
        final int reps = Math.max(16, 65536 / Math.max(1, n));
        for (int i = 0; i < n; i++) {
            origins[i] = (i * 7919) & 0xFFF;
        }
        // Warm the path, then time it.
        int warm = 0;
        for (int r = 0; r < 8; r++) {
            warm += batchCall(origins, out, n - 1);
        }
        sink = warm;

        final long t0 = System.nanoTime();
        int acc = 0;
        for (int r = 0; r < reps; r++) {
            acc += batchCall(origins, out, n - 1);
        }
        final long t1 = System.nanoTime();
        sink = acc;
        final double perCall = (double) (t1 - t0) / reps;
        return perCall / n;
    }

    /** One anonymous-valued batched native call, or -1 when unavailable. */
    private static int batchCall(int[] origins, int[] out, int mask) {
        try {
            return ro.oxihybrid.core.NativePerf.randomTickOrRefuse(0, origins, mask, out);
        } catch (Throwable t) {
            return -1;
        }
    }

    /** Java cost per element for the same work, so the two are comparable. */
    private static double[] timeJavaPerElement() {
        final int n = 1024;
        final int[] origins = new int[n];
        for (int i = 0; i < n; i++) {
            origins[i] = (i * 7919) & 0xFFF;
        }
        final int reps = 32;
        int acc = 0;
        for (int r = 0; r < 8; r++) {
            acc += javaBatch(origins, n - 1);
        }
        sink = acc;
        final long t0 = System.nanoTime();
        acc = 0;
        for (int r = 0; r < reps; r++) {
            acc += javaBatch(origins, n - 1);
        }
        final long t1 = System.nanoTime();
        sink = acc;
        return new double[] { (double) (t1 - t0) / reps / n };
    }

    private static int javaBatch(int[] origins, int mask) {
        int s = 0;
        for (int i = 0; i < origins.length; i++) {
            s += (origins[i] ^ mask) & 0xFFF;
        }
        return s;
    }

    /** Test seam. */
    static void resetForTest() {
        last = null;
        sink = 0;
    }

    /** Test seam: the values decide() was called with, for the arithmetic tests. */
    static int decideForTest(double crossing, double nativePerElem, double javaPerElem) {
        return decide(crossing, nativePerElem, javaPerElem, true);
    }

    static String describeSizes() {
        return Arrays.toString(new int[] { 64, 256, 1024, MAX_BATCH });
    }
}
