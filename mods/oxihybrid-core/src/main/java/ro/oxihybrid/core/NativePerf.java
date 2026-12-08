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
    public static native int clumpsPick(long[] xs, long[] ys, long[] zs,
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
    public static native int randomTickBatch(int state, int[] origins, int mask,
                                             int n, int[] out, int outLen);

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
            return clumpsPick(xs, ys, zs, alive, isSelf, n, probeX, probeY, probeZ, m,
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
    public static int randomTickOrRefuse(int state, int[] origins, int mask, int[] out) {
        if (!available()) {
            return -1;
        }
        if (origins.length % 3 != 0 || out.length < origins.length) {
            return -1;
        }
        try {
            return randomTickBatch(state, origins, mask, origins.length / 3, out, out.length);
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }
}
