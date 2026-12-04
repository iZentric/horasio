package ro.oxihybrid.native;

/**
 * Thin declaration layer over the native symbols.
 *
 * <p>Kept separate from {@link NativeLoader} so that a class referring to a
 * native method is never initialised during a pure-Java boot. If these
 * methods were declared on the class that decides whether to load the library,
 * linking a missing symbol could fail before the decision was made.
 *
 * <p>Every method returns a negative error code on failure rather than
 * throwing. The JVM side must check the code and fall back; nothing here is
 * allowed to propagate an exception into the tick loop.
 */
public final class NativeBindings {

    private NativeBindings() {
    }

    /** Brute-force oracle. Fills {@code out} with flattened pairs, returns pair count. */
    public static native int bruteForcePairs(double[] boxes, int boxesLen, int[] out, int outLen);

    /** Hashed kernel. Cell size per axis. Returns pair count or a negative code. */
    public static native int hashedPairs(
            double[] boxes, int boxesLen,
            double cellX, double cellY, double cellZ,
            int[] out, int outLen);

    /** Writes the suggested per-axis cell size into {@code out3}. Returns 0 on success. */
    public static native int suggestCellSize(double[] boxes, int boxesLen, double[] out3);

    /** Worst-case pair count for {@code count} boxes. Pure arithmetic, no inputs. */
    public static native long worstCasePairs(int count);
}
