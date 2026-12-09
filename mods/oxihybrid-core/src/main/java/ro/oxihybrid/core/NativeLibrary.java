package ro.oxihybrid.core;

import java.nio.ByteBuffer;

/**
 * Native method declarations, in one class, so their JVM symbol names are
 * predictable and reviewable.
 *
 * <p><b>The rule this class exists to enforce.</b> A JVM does not bind native
 * methods by a friendly name. It computes exactly one symbol from the declaring
 * class and the method:
 *
 * <pre>
 *   ro.oxihybrid.core.NativeLibrary.afkDecideAll
 *     -&gt; Java_ro_oxihybrid_core_NativeLibrary_afkDecideAll
 * </pre>
 *
 * If that string is not in the shared object, {@code System.load} still
 * succeeds — the library is fine — and the first <em>call</em> throws
 * {@link UnsatisfiedLinkError}. Every caller in this mod catches {@link
 * Throwable} and falls back to Java by design, so the failure mode is not a
 * crash: the server runs, everything works, and the native path is never used.
 * That is the expensive kind of bug, and it is why
 * {@code bench/verify_jni_names.py} compares these declarations against the
 * symbols Rust exports on every push.
 *
 * <p><b>Batching, not per-item calls.</b> Every method here resolves a whole
 * array in one call. A JNI call costs more than the arithmetic it wraps, so one
 * call per tick beats one call per player, though both are correct.
 */
public final class NativeLibrary {

    private NativeLibrary() {
    }

    /**
     * Resolves the idle decision for {@code n} players in one call.
     *
     * @return 0 on success, negative on refusal (in which case every element of
     *         {@code out} is "Java must decide" and the caller runs upstream's
     *         code for every player).
     */
    public static native int afkDecideAll(long[] lastActivity, byte[] notAfk,
                                          byte[] canAutoAfk, byte[] kickExempt,
                                          long now, long autoAfkSecs, long autoKickSecs,
                                          byte[] out, int n);

    // The four spatial-hash methods are NOT declared here, and that is a
    // deliberate boundary: their JVM symbol names derive from the declaring
    // class, and they are declared by `ro.oxihybrid.jni.NativeBindings` in the
    // `hybrid` module. Declaring them here as well would ask the verifier for
    // four symbols (`Java_ro_oxihybrid_core_NativeLibrary_hashedPairs`, ...)
    // that no crate exports -- an invented contract, which is the exact class
    // of mistake this file exists to prevent.

    /**
     * One lit-stove tick, in place.
     *
     * @deprecated not on any hot path yet: the Farmer's Delight patch is not
     *             applied to a jar this build produces, so nothing calls it.
     */
    @Deprecated
    public static native int stoveCookStep(int[] times, int[] totals,
                                           byte[] occupied, byte[] ready, int n);

    /** @deprecated not on any hot path yet; see {@link #stoveCookStep}. */
    @Deprecated
    public static native int stoveCoolStep(int[] times, int[] totals, int n);

    /** @deprecated not on any hot path yet; see {@link #stoveCookStep}. */
    @Deprecated
    public static native int stoveCountReady(byte[] ready, int n);

    /**
     * Compresses {@code input_len} bytes of the direct buffer {@code input}
     * into the direct buffer {@code output}.
     *
     * <p><b>Direct buffers, not arrays.</b> A {@code byte[]} reaching JNI goes
     * through {@code GetByteArrayElements}, which is allowed to COPY. On a
     * packet that copy is exactly the garbage this method exists to prevent, so
     * the buffers here must be direct and are addressed in place. The JVM never
     * moves them.
     *
     * <p>Returns the number of bytes written, or a negative code. On any
     * negative return the caller must compress with the JDK's {@code Deflater}
     * into the same output buffer; nothing was written.
     *
     * <p>The output buffer must have at least {@link #packetBound(int)} bytes;
     * a smaller one is refused rather than truncated.
     */
    public static native int packetDeflate(ByteBuffer input, int inputLen, ByteBuffer output);

    /**
     * Decompresses the zlib stream at the start of {@code input} into
     * {@code output}, using at most {@code outputLen} bytes of the latter.
     *
     * <p>Returns the decompressed length, {@code -2} when the output was too
     * small, {@code -3} when the bytes are not a zlib stream this can read, or
     * another negative code for a refusable call. On {@code -3} the caller must
     * let the JDK raise the error, so the message the player sees stays
     * vanilla's.
     */
    public static native int packetInflate(ByteBuffer input, int inputLen,
                                          ByteBuffer output, int outputLen);

    /**
     * The output size to reserve for {@code inputLen} input bytes -- zlib's
     * {@code compressBound}. Exported so nothing on the Java side hardcodes
     * the formula.
     */
    public static native int packetBound(int inputLen);

    // ---------------------------------------------------------------------
    // State the performance kernels need. Deliberately not a getter chain:
    // three fields and one counter, because a fallback that is never counted is
    // a fallback nobody notices, and the whole point of the counter is that the
    // server can say "the native path declined 40 times" instead of quietly
    // being slow and looking fine.
    // ---------------------------------------------------------------------

    private static volatile boolean loaded;
    private static volatile long perfFallbacks;
    private static volatile String lastPerfFailure;

    /**
     * Whether the native libraries are present and passed their contract check.
     *
     * <p>Set by whatever loads the libraries. Defaults to false, which is the
     * safe direction: a mod jar with no natives behaves like the stock server.
     */
    public static boolean isLoaded() {
        return loaded;
    }

    /** Called by the loader once {@link NativeProbe} has vouched for the ABI. */
    public static void markLoaded() {
        loaded = true;
    }

    /**
     * Record a refusal from the performance path.
     *
     * <p>Not an exception and not a stack trace per call: the first one logs, the
     * rest increment. A per-call stack trace on a path that runs every tick would
     * turn a fallback into an outage.
     */
    public static void notePerfFallback(Throwable cause) {
        perfFallbacks++;
        if (lastPerfFailure == null) {
            lastPerfFailure = cause.getClass().getSimpleName()
                    + (cause.getMessage() == null ? "" : ": " + cause.getMessage());
            java.util.logging.Logger.getLogger("OxiHybrid")
                    .warning("performance kernel declined, Java decides from now on: "
                             + lastPerfFailure);
        }
    }

    /** How many times a performance kernel refused since boot. */
    public static long perfFallbackCount() {
        return perfFallbacks;
    }

    /** The first refusal's cause, or null. */
    public static String lastPerfFailure() {
        return lastPerfFailure;
    }
}
