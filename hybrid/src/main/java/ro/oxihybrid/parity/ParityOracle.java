package ro.oxihybrid.parity;

import ro.oxihybrid.native.NativeBindings;
import ro.oxihybrid.native.NativeLoader;

import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Runs the native kernel and the Java oracle side by side on a sample of real
 * ticks, and disables the kernel the moment they disagree.
 *
 * <p>The sampling rate is the whole design. Checking every tick would double
 * the work and erase the gain being measured. Checking nothing would let a
 * divergence corrupt a world quietly. The default is one tick in
 * {@value #DEFAULT_SAMPLE_EVERY}, which on a 20 TPS server is roughly every
 * three seconds — often enough to catch a systematic divergence within a
 * minute, rare enough to keep the measurement honest.
 *
 * <p>On the first divergence the kernel is switched off permanently for the
 * process. Not "for a while", not "retried after the next tick": a kernel
 * that produced one wrong answer will produce it again, and the server
 * continuing on Java is always preferable to it continuing on wrong.
 */
public final class ParityOracle {

    /** Check one tick in this many. */
    public static final int DEFAULT_SAMPLE_EVERY = 64;

    private final AtomicLong calls = new AtomicLong();
    private final AtomicLong checks = new AtomicLong();
    private final AtomicLong divergences = new AtomicLong();
    private final AtomicReference<String> firstDivergence = new AtomicReference<>();
    private final int sampleEvery;
    private volatile boolean tripped;

    public ParityOracle() {
        this(DEFAULT_SAMPLE_EVERY);
    }

    public ParityOracle(int sampleEvery) {
        if (sampleEvery < 1) {
            throw new IllegalArgumentException("sampleEvery must be >= 1, got " + sampleEvery);
        }
        this.sampleEvery = sampleEvery;
    }

    /** True when the kernel has been switched off because it disagreed. */
    public boolean isTripped() {
        return tripped;
    }

    /** Why it tripped, or {@code null} if it has not. */
    public String firstDivergence() {
        return firstDivergence.get();
    }

    public long calls() {
        return calls.get();
    }

    public long checks() {
        return checks.get();
    }

    public long divergences() {
        return divergences.get();
    }

    /** Check whether this call is a sampled one. */
    public boolean shouldCheck() {
        long n = calls.incrementAndGet();
        return n % sampleEvery == 0;
    }

    /**
     * Run the native kernel, and on sampled calls also the oracle.
     *
     * @return pair count from the native kernel, or a negative code meaning
     *         the caller must use the Java path
     */
    public int runSigned(int[] nativeOut, int outLen, int sampled, int[] oracleScratch,
                         double[] boxes, int boxesLen, double cellX, double cellY, double cellZ) {
        if (tripped) {
            return CollisionKernel.Codes.ERR_PANIC;
        }
        if (!NativeLoader.isAvailable()) {
            return CollisionKernel.Codes.ERR_NULL;
        }

        int nativeN = NativeBindings.hashedPairs(boxes, boxesLen, cellX, cellY, cellZ, nativeOut, outLen);
        if (CollisionKernel.Codes.isFailure(nativeN)) {
            // A failing kernel is not a parity question; it is a busted call.
            // Report it and let the Java path run.
            record("native returned " + CollisionKernel.Codes.describe(nativeN));
            return nativeN;
        }

        if (sampled > 0) {
            int oracleN = CollisionKernel.oraclePairs(boxes, boxesLen, oracleScratch, oracleScratch.length);
            checks.incrementAndGet();
            if (oracleN < 0) {
                record("oracle failed with " + CollisionKernel.Codes.describe(oracleN));
                return CollisionKernel.Codes.ERR_PANIC;
            }
            if (!CollisionKernel.agree(oracleScratch, oracleN, nativeOut, nativeN)) {
                record(CollisionKernel.describeDivergence(oracleScratch, oracleN, nativeOut, nativeN));
                return CollisionKernel.Codes.ERR_PANIC;
            }
        }

        return nativeN;
    }

    private void record(String detail) {
        divergences.incrementAndGet();
        firstDivergence.compareAndSet(null, detail);
        tripped = true;
    }

    /** One line for the once-a-minute log. */
    public String statusLine() {
        if (tripped) {
            return "[oxihybrid] parity TRIPPED after " + calls.get() + " calls, "
                    + checks.get() + " checked: " + firstDivergence.get();
        }
        return "[oxihybrid] parity ok: " + calls.get() + " calls, " + checks.get()
                + " checked (1 in " + sampleEvery + "), 0 divergences";
    }
}
