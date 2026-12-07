package ro.oxihybrid.core;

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
}
