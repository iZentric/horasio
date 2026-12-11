package ro.oxihybrid.core.net;

import ro.oxihybrid.core.NativeLibrary;

/**
 * The inbound admission decision: refuse a frame before Netty allocates for it.
 *
 * <h2>The two exploits this exists for</h2>
 *
 * <b>Book ban.</b> A written book holds up to 100 pages of Unicode that does
 * not compress. A few of them in a shulker box produce a frame near the
 * protocol's ~2 MiB ceiling, and a player who receives one is disconnected on
 * every reconnect until the world file is edited by hand.
 *
 * <p><b>Chunk ban.</b> The same payload dropped on the ground, so anyone who
 * loads that chunk is kicked.
 *
 * <p>Neither is fixable by a plugin on 1.16.5, and neither is a vanilla bug
 * that was patched -- the version simply has no length check on this path.
 *
 * <h2>Why the decision is worth moving off the main thread</h2>
 *
 * The JDK-side check would run on the Netty event loop, which is also where the
 * decompressor runs. The point of deciding first is to avoid that work on a
 * frame that will be refused, so the check itself must be cheaper than the work
 * it prevents. It is: two integer comparisons and a division.
 *
 * <p>It is in Rust for the same reason every other kernel here is -- see
 * {@code native/kernels/packet_admit/src/lib.rs} -- and because a hostile
 * {@code declared_len} multiplied by a ratio can overflow, which is the kind of
 * arithmetic this project does not want written three times on three code
 * paths.
 *
 * <h2>What happens when the native library is absent</h2>
 *
 * {@link #admit} falls back to the JDK: the same comparisons, written out once.
 * That is deliberately different from {@code NativeLongMap}, which returns null
 * instead of a Java stand-in. The difference is what is being measured: a long
 * map exists to be <i>faster</i>, so a silent Java stand-in would make every
 * measurement of it a lie. This class exists to <i>be there</i> -- refusing a
 * book-ban frame is a security property, and a security property that
 * disappears when a shared object fails to load is not a property.
 *
 * <p>So: same answer either way, and {@link #isNative()} says which path
 * answered, so a receipt can prove the native one ran.
 */
public final class PacketAdmit {

    /** Admit the frame. Mirrors {@code code::OK} in the Rust kernel. */
    public static final int OK = 0;
    /** Declared length is over the frame ceiling. */
    public static final int ERR_TOO_LARGE = -1;
    /** Wire length is over the compressed ceiling. */
    public static final int ERR_COMPRESSED_TOO_LARGE = -2;
    /** Expansion ratio over the ceiling. */
    public static final int ERR_RATIO = -3;
    /** A negative length or a zero ratio limit. */
    public static final int ERR_ARGS = -4;
    /** Over the protocol's own 2 MiB ceiling. */
    public static final int ERR_PROTOCOL = -5;

    /** Matches {@code PROTOCOL_MAX} in the kernel. */
    public static final int PROTOCOL_MAX = 2 * 1024 * 1024;

    /** Matches {@code DEFAULT_INBOUND_MAX}. */
    public static final int DEFAULT_INBOUND_MAX = 512 * 1024;
    /** Matches {@code DEFAULT_COMPRESSED_MAX}. */
    public static final int DEFAULT_COMPRESSED_MAX = 512 * 1024;
    /** Matches {@code DEFAULT_MAX_RATIO}. */
    public static final int DEFAULT_MAX_RATIO = 100;

    private static final boolean NATIVE = NativeLibrary.isLoaded();

    private PacketAdmit() {
    }

    /** True when the Rust kernel answered the last decision. */
    public static boolean isNative() {
        return NATIVE;
    }

    /**
     * Decide whether to admit a frame.
     *
     * @param wireLen       bytes that arrived, compressed
     * @param declaredLen   bytes the frame claims once decompressed
     * @param inboundMax    largest decompressed frame to admit
     * @param compressedMax largest compressed frame to admit
     * @param maxRatio      largest declared-to-wire expansion to admit
     * @return {@link #OK}, or a negative code explaining the refusal
     */
    public static int admit(final int wireLen,
                            final int declaredLen,
                            final int inboundMax,
                            final int compressedMax,
                            final int maxRatio) {
        // A negative length cannot come from an honest header. Answering here,
        // on both paths, keeps a caller's bug visible: casting -1 to an
        // unsigned width would turn it into a 2 MiB frame and admit it.
        if (wireLen < 0 || declaredLen < 0 || inboundMax < 0 || compressedMax < 0 || maxRatio < 0) {
            return ERR_ARGS;
        }
        if (NATIVE) {
            final int rc = admit0(wireLen, declaredLen, inboundMax, compressedMax, maxRatio);
            // A native refusal and a native panic are both negative, and both
            // mean "do not admit". Returning the code as-is keeps the receipt
            // honest about which one it was.
            return rc;
        }
        return admitJava(wireLen, declaredLen, inboundMax, compressedMax, maxRatio);
    }

    /** Convenience overload with the shipped defaults. */
    public static int admit(final int wireLen, final int declaredLen) {
        return admit(wireLen, declaredLen,
                DEFAULT_INBOUND_MAX, DEFAULT_COMPRESSED_MAX, DEFAULT_MAX_RATIO);
    }

    /**
     * The JDK path. Must answer exactly what the Rust path answers -- the
     * parity test in {@code src/test} is what keeps that true, and it compares
     * the two over generated inputs rather than over a few examples.
     */
    static int admitJava(final int wireLen, final int declaredLen,
                         final int inboundMax, final int compressedMax,
                         final int maxRatio) {
        final int inMax = clampLimit(inboundMax, DEFAULT_INBOUND_MAX);
        final int compMax = clampLimit(compressedMax, DEFAULT_COMPRESSED_MAX);
        final int ratio = maxRatio == 0 ? DEFAULT_MAX_RATIO : maxRatio;

        if (declaredLen > PROTOCOL_MAX || wireLen > PROTOCOL_MAX) {
            return ERR_PROTOCOL;
        }
        if (declaredLen > inMax) {
            return ERR_TOO_LARGE;
        }
        if (wireLen > compMax) {
            return ERR_COMPRESSED_TOO_LARGE;
        }
        if (wireLen == 0) {
            return declaredLen == 0 ? OK : ERR_RATIO;
        }
        // Integer division, like the kernel: multiplying can overflow on a
        // hostile wireLen, and a wrapped comparison admits a bomb.
        if (declaredLen / wireLen > ratio) {
            return ERR_RATIO;
        }
        return OK;
    }

    /**
     * Zero and above-protocol limits fall back to the defaults, matching
     * {@code Limits::clamped}. A config with a typo must not disconnect
     * everybody.
     */
    private static int clampLimit(final int value, final int fallback) {
        return value == 0 || value > PROTOCOL_MAX ? fallback : value;
    }

    /**
     * The native decision. Returns {@link #OK} or a negative code.
     *
     * <p>Declared here rather than in a nested holder so a missing symbol is a
     * {@code NoClassDefFoundError} at the call site, which the caller sees,
     * instead of a silent fallback nobody notices.
     */
    private static native int admit0(int wireLen, int declaredLen,
                                     int inboundMax, int compressedMax, int maxRatio);
}
