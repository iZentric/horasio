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

    /** Clumps: which orbs fuse into which. Returns the batch size, or &lt; 0. */
    public static native int clumpsMerge(long[] xs, long[] ys, long[] zs, long[] actor,
                                         int n, long radiusSquared,
                                         int[] out, int[] outOwner, int outLen);

    /** Tick budget: a bitset of sections that must simulate. Returns set bits, or &lt; 0. */
    public static native int tickActivate(byte[] flags, int n, long[] out, int outWords);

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
    public static int mergeOrRefuse(long[] xs, long[] ys, long[] zs, long[] actor,
                                    long radiusSquared, int[] out, int[] outOwner) {
        if (!available()) {
            return -1;
        }
        final int n = xs.length;
        if (ys.length != n || zs.length != n || actor.length != n
                || out.length < n || outOwner.length < n) {
            // Mismatched arrays mean the caller and this class disagree about
            // the batch. Refuse rather than read past the end of one of them.
            return -1;
        }
        try {
            return clumpsMerge(xs, ys, zs, actor, n, radiusSquared, out, outOwner, out.length);
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            // A library from another build, or a symbol the verifier refused.
            // The server keeps running on Java and the log says why, once.
            NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }

    /**
     * Which sections must tick this tick.
     *
     * @return set-bit count, or -1 when Java must walk the sections itself.
     */
    public static int activateOrRefuse(byte[] flags, long[] out) {
        if (!available()) {
            return -1;
        }
        if (flags.length == 0) {
            return 0;
        }
        final int words = (flags.length + 63) / 64;
        if (out.length < words) {
            return -1;
        }
        try {
            return tickActivate(flags, flags.length, out, out.length);
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }
}
