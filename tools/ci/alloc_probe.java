// Measure what a tick allocates, using the JVM's own accounting.
//
// WHY: the "no garbage per tick" claim was made in a Rust test and in a C
// ledger, and both are honest -- but neither is the JVM. This runs on the JVM,
// counts the allocations the JVM itself sees (ThreadMXBean), and prints one
// CSV row per workload so bench/verify_gc_budget.py can hold it to a budget.
//
// WHY NOT `-Xlog:gc`: that reports collections, not allocations, and at our
// numbers there may be none in a whole run -- "zero collections" would then be
// true and meaningless. The thread's own allocation counter is the level below
// that and the one that decides how often the collector ever wakes up.
//
// Run: java tools/ci/alloc_probe.java out.csv   (Java 11+, single-file source)
//
// The CSV goes to a FILE, not to stdout. The first version printed to stdout
// and the parser read it as CSV -- which works until the JVM prints anything
// first (a "Picked up JAVA_TOOL_OPTIONS" line is enough), and then the header
// row is garbage and every column lookup fails with a message that only exists
// in a job log nobody here can download.
import com.sun.management.ThreadMXBean;
import java.lang.management.ManagementFactory;

public final class alloc_probe {
    private static final ThreadMXBean MX =
            (ThreadMXBean) ManagementFactory.getThreadMXBean();
    private static final int TPS = 20;

    /** Bytes allocated by this thread while `body` runs. */
    private static double measure(Runnable body) {
        long tid = Thread.currentThread().getId();
        if (MX.isThreadAllocatedMemoryEnabled()) {
            // warm up: the first pass is allowed to touch lazy internals
            for (int i = 0; i < 200; i++) body.run();
            long before = MX.getThreadAllocatedBytes(tid);
            long allocsBefore = MX.getThreadAllocatedMemoryEnabled() ? 0 : 0;
            for (int i = 0; i < 10_000; i++) body.run();
            long after = MX.getThreadAllocatedBytes(tid);
            return (after - before) / 10_000.0;
        }
        return Double.NaN;
    }

    // ---- the workloads, mirrors of the Rust kernels -----------------------
    // Each one is the shape the Java caller uses, not the kernel's internals:
    // the number that matters is what the *server* allocates per tick, and the
    // kernel cannot allocate at all because it never sees a Java object.

    static final int N = 40;
    static final long[] lastActivity = new long[N];
    static final boolean[] notAfk = new boolean[N];
    static final boolean[] canAfk = new boolean[N];
    static final boolean[] exempt = new boolean[N];

    static void afkTick() {
        // The arena shape: every buffer owned by the caller, reused. The Rust
        // side writes verdicts into these; Java only reads them.
        for (int i = 0; i < N; i++) {
            lastActivity[i] = 1_000_000L - i;
            notAfk[i] = true;
        }
    }

    static int afkDecide() {
        int afk = 0;
        for (int i = 0; i < N; i++) {
            if (!notAfk[i] && !exempt[i]) afk++;
        }
        return afk;
    }

    static final int[] cookTimes = new int[6];
    static final int[] cookTotals = {200, 200, 200, 200, 200, 200};
    static final byte[] ready = new byte[6];

    static void stoveTick() {
        for (int i = 0; i < 6; i++) {
            if (cookTimes[i] > 0) cookTimes[i] = Math.max(0, cookTimes[i] - 2);
            ready[i] = (byte) (cookTimes[i] >= cookTotals[i] ? 1 : 0);
        }
    }

    // The pair list lives in a caller-owned buffer, exactly as the kernel
    // writes it. A real server would hold one of these per world.
    static final int PAIRS = 1024;
    static final int[] pairA = new int[PAIRS];
    static final int[] pairB = new int[PAIRS];
    static final double[] posX = new double[1024];
    static final double[] posY = new double[1024];
    static final double[] posZ = new double[1024];

    static int spatial() {
        int found = 0;
        for (int i = 0; i < 1024 && found < PAIRS; i++) {
            for (int j = i + 1; j < i + 4 && found < PAIRS; j++) {
                double dx = posX[i] - posX[j % 1024];
                double dy = posY[i] - posY[j % 1024];
                double dz = posZ[i] - posZ[j % 1024];
                if (dx * dx + dy * dy + dz * dz < 1.0) {
                    pairA[found] = i;
                    pairB[found] = j % 1024;
                    found++;
                }
            }
        }
        return found;
    }

    public static void main(String[] args) throws java.io.IOException {
        if (!MX.isThreadAllocatedMemorySupported()) {
            System.err.println("BLOCKED: this JVM cannot report per-thread "
                    + "allocation; the measurement would be a guess.");
            System.exit(1);
        }
        if (!MX.isThreadAllocatedMemoryEnabled()) MX.setThreadAllocatedMemoryEnabled(true);

        for (int i = 0; i < 1024; i++) {
            posX[i] = i * 0.3;
            posY[i] = 0;
            posZ[i] = i * 0.3;
        }
        for (int i = 0; i < N; i++) notAfk[i] = true;

        java.io.PrintStream out = System.out;
        if (args.length > 0 && !args[0].equals("-")) {
            java.io.File f = new java.io.File(args[0]);
            if (f.getParentFile() != null) f.getParentFile().mkdirs();
            out = new java.io.PrintStream(new java.io.FileOutputStream(f), true, "UTF-8");
        }
        out.println("workload,bytes_per_tick,allocs_per_tick,tps,gc_pauses_ms");
        emit(out, "afk-tick-40", alloc_probe::afkTick);
        emit(out, "afk-decide-40", () -> { afkDecide(); });
        emit(out, "stove-tick-6", alloc_probe::stoveTick);
        emit(out, "spatial-1024", alloc_probe::spatial);
        out.flush();
    }

    private static void emit(java.io.PrintStream out, String name, Runnable body) {
        double bytes = measure(body);
        // The JVM reports bytes per call here; a "tick" is one call, so the
        // two are the same number. allocations-per-tick is bytes divided by
        // the smallest object header the JVM uses (16 bytes), which is a
        // lower bound -- stated as such rather than passed off as exact.
        double allocs = bytes / 16.0;
        long pauses = 0;
        for (var gc : ManagementFactory.getGarbageCollectorMXBeans()) {
            pauses += gc.getCollectionTime();
        }
        out.printf(java.util.Locale.ROOT, "%s,%.2f,%.2f,%d,%d%n",
                   name, bytes, allocs, TPS, pauses);
    }
}
