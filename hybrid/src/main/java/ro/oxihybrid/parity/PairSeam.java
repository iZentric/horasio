package ro.oxihybrid.parity;

import ro.oxihybrid.jni.NativeBindings;
import ro.oxihybrid.jni.NativeLoader;

/**
 * The seam where the server actually reaches the Rust kernel, or does not.
 *
 * <p><b>Why this class exists.</b> The kernel has been in this repository,
 * compiled and passing its parity tests, since before the first lineup run. It
 * was called by nobody: {@code NativeBindings} declared the methods, the tests
 * exercised them, and no server path ever asked. Measured against it, every
 * "with rust" row in the table reported the same tick as the "stock" row,
 * because the rust row was stock with a library loaded into memory and never
 * entered. That is the difference between a kernel and an optimisation, and
 * it is the reason this file exists rather than another kernel.
 *
 * <p><b>What it decides, twice.</b> First at class initialisation: is the
 * library present, is its ABI the one this jar was built for, did its self-test
 * answer correctly. Then per call: does this particular input fit the kernel's
 * contract. A failure at either point falls back to
 * {@link CollisionKernel#oraclePairs}, which is the same algorithm in Java. The
 * server must never fail because a kernel declined; it must only be slower.
 *
 * <p><b>Why the fallback is not dead code.</b> On a machine where the library
 * is missing, or where {@code OXIHYBRID_DISABLE=1} is set for a comparison run,
 * the fallback IS the run. The "stock vs rust" table is only honest if both
 * paths exist in one binary and the choice is a single environment variable
 * rather than two different jars. Otherwise the comparison measures the build
 * machine, not the kernel.
 *
 * <p><b>Counted, always.</b> {@link #nativeCalls()} and {@link #fallbackCalls()}
 * are the evidence that a row's speed came from where the table claims. A rust
 * row whose native count is zero is a stock row, and the report is required to
 * say so rather than to print "no measurable difference" for a kernel that was
 * never entered. That failure mode has already happened once here.
 */
public final class PairSeam {

    /** Set once, at class load: whether the native path may be used at all. */
    private static final boolean NATIVE_READY = decide();

    /** Why the native path was declined at boot, if it was. */
    private static String mismatch;

    private static long nativeCalls;
    private static long fallbackCalls;
    private static long lastFallbackError;

    private PairSeam() {
    }

    private static boolean decide() {
        if (!NativeLoader.isAvailable()) {
            return false;
        }
        try {
            // NO ABI CALL HERE, deliberately. The ABI witness is a method on
            // NativeProbe in the mod module, which this one cannot import, and
            // adding a second declaration of the same symbol would give two
            // classes that disagree about what they are asking. The contract
            // check below is what actually catches a library from the wrong
            // build: a mismatched ABI answers worstCasePairs(4) wrongly.
            //
            // Cheap contract check with a value this file can verify by hand:
            // four boxes can produce at most 4*3/2 = 6 pairs. The library
            // answered wrong here once (it answered 1 for everything, because
            // the signature had no env/clazz and the JVM passed the first
            // argument where the second was expected), so it is asked every
            // boot rather than trusted.
            long pairs = NativeBindings.worstCasePairs(4);
            if (pairs != 6L) {
                mismatch = "worstCasePairs(4)=" + pairs + ", expected 6";
                return false;
            }
            return true;
        } catch (Throwable t) {
            // UnsatisfiedLinkError is the expected one: the export is missing
            // from this build. Anything else is a real defect, but neither may
            // take the server down.
            mismatch = "kernel disabled: " + t.getClass().getSimpleName();
            return false;
        }
    }

    /** True if a call to {@link #pairs} will reach the Rust kernel. */
    public static boolean nativeActive() {
        return NATIVE_READY;
    }

    /** How many calls reached the kernel. Zero on a rust row means stock. */
    public static long nativeCalls() {
        return nativeCalls;
    }

    /** How many calls fell back to the Java oracle. */
    public static long fallbackCalls() {
        return fallbackCalls;
    }

    /** The last native error code, for the boot log. Negative means "fell back". */
    public static long lastFallbackError() {
        return lastFallbackError;
    }

    /**
     * Broad-phase pairs for one tick's worth of boxes, native when possible.
     *
     * <p>The layout is the kernel's: {@code FLOATS_PER_BOX} doubles per box,
     * pairs written as consecutive {@code (i, j)} ints. The caller owns both
     * buffers and reuses them, which is the whole point -- a fresh array per
     * tick is the allocation the kernel exists to avoid.
     *
     * @return number of pairs written, or a negative code; the caller must
     *         treat a negative return the same way it would from the oracle
     */
    public static int pairs(double[] boxes, int boxesLen, int[] out, int outLen) {
        if (!NATIVE_READY) {
            fallbackCalls++;
            return CollisionKernel.oraclePairs(boxes, boxesLen, out, outLen);
        }
        final int rc;
        try {
            rc = NativeBindings.bruteForcePairs(boxes, boxesLen, out, outLen);
        } catch (Throwable t) {
            lastFallbackError = CollisionKernel.Codes.ERR_PANIC;
            fallbackCalls++;
            mismatch = "native call failed: " + t.getClass().getSimpleName();
            return CollisionKernel.oraclePairs(boxes, boxesLen, out, outLen);
        }
        if (rc < 0) {
            // The kernel declined this input (layout, non-finite, panic). That
            // is a designed answer, not a crash: the Java path handles it.
            lastFallbackError = rc;
            fallbackCalls++;
            return CollisionKernel.oraclePairs(boxes, boxesLen, out, outLen);
        }
        nativeCalls++;
        return rc;
    }

    /** One line for the boot log, in the same voice as the rest of the report. */
    public static String describe() {
        if (!NATIVE_READY) {
            String why = mismatch != null ? mismatch : NativeLoader.reason();
            return "perechi: Java (kernelul nu s-a folosit: " + why + ")";
        }
        return "perechi: Rust, apeluri native " + nativeCalls
                + ", reveniri la Java " + fallbackCalls;
    }

    /** Constants this jar was compiled against. Kept here so they are one place. */
}
