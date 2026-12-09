package ro.oxihybrid.core;

/**
 * The two performance kernels, behind one class with one rule: <b>every call can
 * be refused, and a refusal means Java decides.</b>
 *
 * <h2>Why this class is defensive to the point of paranoia</h2>
 *
 * These two kernels change things the player sees: which XP orbs merge, and
 * which chunks simulate a tick. A wrong answer from either is not a slow server,
 * it is lost experience or a mob that stands still. So the contract is not "the
 * kernel is right", it is "the kernel may always say no".
 *
 * Every method returns a negative value on refusal, and the caller is written to
 * treat that as "run the mod's own code". There is no path where a refusal is
 * silently interpreted as success.
 *
 * <h2>What is NOT here</h2>
 *
 * Nothing that touches entities, worlds, chunks or inventories. The kernels take
 * arrays of numbers and return arrays of numbers, and this class only moves those
 * arrays. That boundary is why the files can be reviewed without a running
 * server.
 */
public final class NativePerf {

    private NativePerf() {
    }

    /**
     * Clumps: for each new orb, which existing orb absorbs it.
     *
     * <p>Ported 1:1 from {@code jaredlll08/Clumps} (MIT),
     * {@code MixinExperienceOrb.tryMergeToExisting}: a 1x1x1 box centred on the new
     * orb, first eligible orb in it wins, eligible meaning alive and not itself.
     *
     * <p>Returns the number of new orbs decided, or a negative value when the
     * caller must run Clumps' own Java path.
     */
    /**
     * The five performance entry points, declared under the names the Rust
     * library actually exports.
     *
     * <p><b>Why the names look like that.</b> JNI resolves a method {@code foo}
     * in {@code ro.oxihybrid.core.NativePerf} to exactly one symbol:
     * {@code Java_ro_oxihybrid_core_NativePerf_foo}. The kernels also export
     * plain C names ({@code oxi_clumps_pick}) because {@code bench/} links them
     * directly, and they carry those C names as functions rather than as an
     * alias. Declaring the Java method as {@code oxi_clumps_pick} is what makes
     * both sides agree without {@code RegisterNatives} and without a bridging
     * library: the JVM looks for
     * {@code Java_ro_oxihybrid_core_NativePerf_oxi_clumps_pick}, and
     * {@code native/kernels/&#42;/src/lib.rs} exports exactly that.
     *
     * <p><b>This was broken and invisible.</b> Until 2026-12-09 the declarations
     * used the short names ({@code clumpsPick}), so the symbol the JVM wanted did
     * not exist, the first call threw {@code UnsatisfiedLinkError}, the catch
     * below reported "the kernel declined", and the server ran pure Java while
     * the log said the native path was active. {@code bench/verify_jni_names.py}
     * now reads both sides and fails on a mismatch; it existed the whole time and
     * was not run against these five.
     */

    public static native int oxi_clumps_pick(long[] xs, long[] ys, long[] zs,
                                        byte[] alive, byte[] isSelf, int n,
                                        long[] probeX, long[] probeY, long[] probeZ, int m,
                                        int[] out, int outLen);

    /**
     * Random-tick targets for a batch of sections, ported from Lithium's
     * {@code LevelMixin.lithium$getRandomPosInChunk}.
     *
     * <p>Returns the new LCG state the caller must store, or negative on refusal.
     * The state is returned rather than mutated in place so a failed call cannot
     * leave the level half-advanced.
     */
    public static native int oxi_random_tick_batch(int state, int[] origins, int mask,
                                             int n, int[] out, int outLen);

    /**
     * Advance the tick deadline, ported from Pumpkin's {@code ticker.rs}.
     *
     * <p>Returns the new absolute deadline in nanoseconds since the loop base, or
     * {@code Long.MIN_VALUE} on refusal. When the server is overloaded past
     * vanilla's gate, {@code skipOut[0]} receives the lag in milliseconds and
     * {@code skipOut[1]} the tick count; otherwise {@code skipOut[0]} is -1 and
     * the caller logs nothing.
     */
    public static native long oxi_tick_begin(long nextTickNanos, long lastWarningNanos,
                                        long nowNanos, long nanosPerTick,
                                        long[] skipOut, int skipLen);

    /** How long to park before the next tick. Never negative, by contract. */
    public static native long oxi_park_nanos(long nextTickNanos, long nowNanos);

    /** Nanoseconds per tick for a target rate; 0 for an invalid rate. */
    public static native long oxi_nanos_per_tick(int tps);

    /**
     * Whether the performance kernels are loadable at all.
     *
     * <p>False is a normal state, not an error: the mod jar is built without
     * natives on a machine that has no Rust toolchain, and a server owner may
     * drop the .so files to run pure Java. The server must start either way.
     */
    public static boolean available() {
        return NativeLibrary.isLoaded();
    }

    /**
     * Run the merge decision, or say clearly that Java must do it.
     *
     * @return the number of entries written into {@code out}, or -1 when the
     *         caller should fall back. Never a partial answer: a batch is either
     *         answered completely or refused completely, so the caller never has
     *         to merge a half-decided list.
     */
    public static int pickOrRefuse(long[] xs, long[] ys, long[] zs,
                                   byte[] alive, byte[] isSelf,
                                   long[] probeX, long[] probeY, long[] probeZ,
                                   int[] out) {
        if (!available()) {
            return -1;
        }
        final int n = xs.length;
        final int m = probeX.length;
        if (ys.length != n || zs.length != n || alive.length != n || isSelf.length != n
                || probeY.length != m || probeZ.length != m
                || out.length < m) {
            // Mismatched arrays mean the caller and this class disagree about the
            // batch. Refuse rather than read past the end of one of them.
            return -1;
        }
        try {
            return oxi_clumps_pick(xs, ys, zs, alive, isSelf, n, probeX, probeY, probeZ, m,
                              out, out.length);
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }

    /**
     * Which sections must tick this tick.
     *
     * @return set-bit count, or -1 when Java must walk the sections itself.
     */
    /**
     * The tick deadline arithmetic, with the whole schedule in one call.
     *
     * <p>Returns a two-element array: the new deadline, and the park duration the
     * caller should sleep for. A {@code null} return means "run the schedule
     * yourself" -- the caller keeps its own fixed sleep, which is slower but
     * cannot be wrong.
     *
     * <p>This is the one call that changes the shape of the server's day, so it is
     * written to fail closed: every branch that is not a clean answer returns null
     * rather than a plausible number.
     */
    public static long[] tickStep(long nextTickNanos, long lastWarningNanos,
                                  long nowNanos, long nanosPerTick, boolean[] skipped) {
        if (!available() || skipped == null || skipped.length < 1) {
            return null;
        }
        if (nanosPerTick <= 0) {
            return null;
        }
        final long[] skip = new long[2];
        try {
            final long next = oxi_tick_begin(nextTickNanos, lastWarningNanos, nowNanos,
                                        nanosPerTick, skip, skip.length);
            if (next == Long.MIN_VALUE) {
                return null;
            }
            final long park = oxi_park_nanos(next, nowNanos);
            if (park < 0) {
                // Cannot happen: parkNanos clamps at zero. If it ever does, the
                // caller must not sleep for a negative duration, which panics.
                return null;
            }
            skipped[0] = skip[0] >= 0;
            return new long[] { next, park };
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            NativeLibrary.notePerfFallback(e);
            return null;
        }
    }

    public static int randomTickOrRefuse(int state, int[] origins, int mask, int[] out) {
        if (!available()) {
            return -1;
        }
        if (origins.length % 3 != 0 || out.length < origins.length) {
            return -1;
        }
        try {
            return oxi_random_tick_batch(state, origins, mask, origins.length / 3, out, out.length);
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }
}
