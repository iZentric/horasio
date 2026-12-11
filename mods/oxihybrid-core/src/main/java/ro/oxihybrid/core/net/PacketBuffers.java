package ro.oxihybrid.core.net;

import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.Deque;

/**
 * Two direct buffers per thread, reused for ever.
 *
 * <p><b>Why this exists.</b> The Rust compressor is proved byte-identical to the
 * JDK's Deflater and 5.24x faster on a 1 KiB packet, and it has never been used
 * in production, because handing it the data means handing it a direct
 * {@code ByteBuffer} -- and the Netty pipeline in 1.16.5 deals in
 * {@code byte[]}. Allocating a direct buffer per packet would cost more than the
 * compression saves: a direct buffer allocation is a malloc plus a registration,
 * thousands of times a second.
 *
 * <p>So: one input buffer and one output buffer per thread, created once,
 * cleared between packets. Threads matter here because the server writes packets
 * from the Netty event loop threads and the main thread both; a shared buffer
 * would be a data race that shows up as a corrupted packet once an hour.
 *
 * <p><b>What this must not do.</b> It must never return a buffer that is still
 * in use, and it must never grow. A packet larger than the buffer falls back to
 * the JDK path -- correctness over speed, always, and the caller can see which
 * happened.
 */
public final class PacketBuffers {

    /** 64 KiB in, and the deflate bound is input + 5*(input/16383) + 6. Generous. */
    private static final int INPUT_CAP = 64 * 1024;
    private static final int OUTPUT_CAP = INPUT_CAP + 1024;

    private static final ThreadLocal<PacketBuffers> LOCAL =
            ThreadLocal.withInitial(PacketBuffers::new);

    private final ByteBuffer input;
    private final ByteBuffer output;

    private PacketBuffers() {
        this.input = ByteBuffer.allocateDirect(INPUT_CAP);
        this.output = ByteBuffer.allocateDirect(OUTPUT_CAP);
    }

    public static PacketBuffers get() {
        return LOCAL.get();
    }

    /** Cleared, ready to receive. Position 0, limit capacity. */
    public ByteBuffer input() {
        input.clear();
        return input;
    }

    public ByteBuffer output() {
        output.clear();
        return output;
    }

    /**
     * Copies {@code src} into the shared input buffer.
     *
     * @return false when the packet is too large for the pool; the caller must
     *         then take the JDK path. False is not an error, it is a fallback.
     */
    public boolean load(byte[] src, int off, int len) {
        if (len > INPUT_CAP) {
            return false;
        }
        input.clear();
        input.put(src, off, len);
        return true;
    }

    /** Copies {@code len} bytes out of the output buffer, starting at 0. */
    public byte[] drain(int len) {
        byte[] out = new byte[len];
        output.clear();
        output.get(out, 0, len);
        return out;
    }

    public int inputCapacity() {
        return INPUT_CAP;
    }

    public int outputCapacity() {
        return OUTPUT_CAP;
    }
}
