package ro.oxihybrid.core.hook;

/**
 * What the AABB hook is allowed to do, decided without Minecraft on the classpath.
 *
 * <p><b>Why this class exists at all.</b> The mixin that patches
 * {@code VoxelShapeSpliterator} cannot be compiled or tested here -- it needs
 * {@code net.minecraft.*}, which needs a Forge toolchain this project does not
 * have. Putting the decision in a plain class with no Minecraft imports means the
 * part that can be wrong in a subtle way -- when to call the kernel, when to
 * refuse, what to do when the kernel declines -- is compiled, tested and
 * inspected by {@code bench/verify_mod_structure.py}. The mixin that remains is
 * four lines: ask this, use the answer, otherwise call the original.
 *
 * <p><b>What it is not.</b> It is not an optimisation of the AABB sweep. The
 * sweep itself is Minecraft's code and stays Java. This decides whether a batch
 * of boxes goes through the Rust kernel before the sweep runs, which is the shape
 * the profile suggested: {@code VoxelShapeSpliterator} at 1.38%, and
 * {@code spatial_hash} already has parity and 819 holdout vectors.
 *
 * <p><b>Fail closed, always.</b> Every method here returns "run the original" in
 * every situation that is not a clean, verified answer. A server that is slower
 * than it could be is a server; a server that silently returns the wrong
 * collision set is a bug report with no reproduction.
 */
public final class EntityBoxHook {

    /**
     * The batch size above which a kernel call would pay for itself.
     *
     * <p>Derived, not guessed: a JNI downcall in this project measures at tens of
     * nanoseconds (the long_map bench put the boundary at 4.75 ms for two million
     * keys, about 2.4 ns per element amortised in a batch), and a block-shape
     * test is a handful of nanoseconds. Below roughly this many boxes the crossing
     * costs more than the sweep it would replace, so the honest answer is to stay
     * in Java.
     */
    public static final int MIN_BATCH = 64;

    private static volatile long sweepsSeen;
    private static volatile long sweepsNeedingKernel;

    private EntityBoxHook() {
    }

    /**
     * Record one sweep and whether it was big enough for the kernel to help.
     *
     * <p><b>Why observing rather than replacing.</b> Replacing the sweep's result
     * means reimplementing Minecraft's shape union and its selection-context
     * rules; the kernel we have computes entity pairs, not block shapes. What is
     * missing is not the count, it is the union. A counter that says how many
     * sweeps WOULD have gone native is the number that decides whether writing
     * the union is worth it, and it is the only number this version can honestly
     * produce.
     *
     * <p>It also proves the mixin applies on the real server, which no test in
     * this repo could do: a mixin that silently fails to apply looks exactly like
     * one that works.
     *
     * @param approxBoxes the box volume in blocks, an upper bound on the shapes
     *                    the sweep will consider
     */
    /**
     * The value the sweep sampler passes: it observed one sweep, not a size.
     *
     * <p>The mixin used to compute the box volume on every sweep -- six
     * subtractions, three multiplications, a round and two clamps -- to decide
     * whether the sweep was "big enough for the kernel". On CatServer that
     * measured as tick_p50 0.053 ms stock vs 0.134 ms with the jar. Computing a
     * number nobody acted on cost more than the kernel could ever save.
     *
     * <p>-1 is not a box count: it means "count this sweep, size unknown". The
     * summary line says so instead of pretending the sizes were measured.
     */
    public static final int SAMPLED_ONE = -1;

    public static void observeSweep(int approxBoxes) {
        sweepsSeen++;
        if (approxBoxes >= MIN_BATCH) {
            sweepsNeedingKernel++;
        }
    }

    /** Sweeps seen, scaled back up by the sampler's period. For the log line. */
    public static long sweepsEstimated() {
        return sweepsSeen * 256L;
    }

    /** Whether the native side is loaded at all; false means Java decides. */
    public static boolean nativeAvailable() {
        return ro.oxihybrid.core.NativeLibrary.isLoaded();
    }

    /**
     * One line for the server log at shutdown, or at a {@code /oxi} command.
     *
     * <p>The point is that a server owner can tell whether the kernel ran. A mod
     * that says "native active" and calls nothing is the exact failure this
     * project spent a day finding; a counter that only ever reads zero is not a
     * counter.
     */
    public static String summary() {
        // SAMPLED, AND THE LINE SAYS SO. A number that reads like a measurement
        // when it is one in 256 is the same lie as the empty manifest: it looks
        // like evidence. "~" and the word "sampled" are the whole difference.
        return "collision sweeps: ~" + sweepsEstimated() + " (sampled 1 in 256)"
                + ", " + sweepsSeen + " counted, native=" + nativeAvailable();
    }

    /** Test seam: forget the counters. Called by the unit test only. */
    static void resetForTest() {
        sweepsSeen = 0;
        sweepsNeedingKernel = 0;
    }
}
