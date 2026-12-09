package ro.oxihybrid.jni;

/**
 * Thin declaration layer over the native symbols.
 *
 * <p><b>Why this file lives in mods/ and not in hybrid/.</b> It declared every
 * net_stage and spatial_hash symbol correctly, and no jar contained it:
 * tools/ci/build_mod.sh compiles <code>mods/oxihybrid-core/src/main/java</code>
 * and nothing else, so the nine sink methods and the four collision methods
 * were symbols with no caller in any artifact that ever shipped.
 * <code>bench/verify_jni_names.py</code> said PASS for all thirteen because it
 * read the source tree instead of the build. The source moved here; the
 * contract did not change.
 *
 * <p>Kept as its own class so that a class referring to a native method is
 * never initialised during a pure-Java boot. If these methods were declared on
 * the class that decides whether to load the library, linking a missing symbol
 * could fail before the decision was made.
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

    // ---------------------------------------------------------------------
    // Packet staging. The kernel is native/kernels/net_stage; these are its
    // symbols. A handle is an index with a generation in the high half, so a
    // handle held past its connection's death is rejected rather than writing
    // into whichever player reused the slot. Zero is never a valid handle.
    //
    // Everything here returns a negative code on failure and never throws: a
    // staging bug must degrade to the Java path, not kill the tick loop.
    // ---------------------------------------------------------------------

    /**
     * Reserve a sink for one connection. Returns a handle, or a negative code.
     *
     * <p>{@code capacity} is the most bytes one tick may stage for this player.
     * It is allocated once, here, and never grown -- growing per tick is the
     * allocation this kernel exists to remove, and a packet that outgrows its
     * sink is a {@code max_packet} misconfiguration.
     */
    public static native long sinkCreate(int capacity);

    /** Free a sink. A second call with the same handle reports a miss. */
    public static native int sinkDestroy(long handle);

    /** Sinks alive in this process. A world unload asserts this is zero. */
    public static native int sinkCount();

    /** Sinks created since process start, for the leak check. */
    public static native long sinkCreated();

    /** Clear the sink for a new tick. Returns bytes staged last tick. */
    public static native int sinkBeginTick(long handle);

    /**
     * Append one packet. Returns the new total length, or a negative code.
     *
     * <p>{@code -10} means the packet did not fit, which is the failure two of
     * the loudest tracker issues report; it is a named code so a receipt can
     * print it instead of a bare negative.
     */
    public static native int sinkStage(long handle, byte[] payload, int payloadLen);

    /** Copy this tick's staged bytes into a caller-owned array. Returns bytes copied. */
    public static native int sinkDrain(long handle, byte[] out, int outLen);

    /** Packets staged over the sink's life. Diagnostics, for the fallback count. */
    public static native long sinkPackets(long handle);

    /** Log once that the native staging path is live, not merely loaded. */
    public static native void sinkAnnounce(int capacity);
}
