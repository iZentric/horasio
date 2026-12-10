package ro.oxihybrid.core.net;

import java.nio.ByteBuffer;

import ro.oxihybrid.core.NativeLibrary;

/**
 * The 5% rule, applied to the one place a number already exists.
 *
 * <p><b>The number.</b> Measured on one machine, same payloads, both sides:
 *
 * <pre>
 *   chunk 64 KiB : JDK 4,319,091 ns  Rust 2,234,129 ns   1.93x faster
 *   batch 4 KiB  : JDK    58,460 ns  Rust    50,163 ns   1.17x faster
 *   packet 256 B : JDK    18,161 ns  Rust    21,463 ns   1.18x SLOWER
 * </pre>
 *
 * <p>So this is not "move the network to Rust". It is one decision, at one call
 * site, taken from the numbers and nowhere else: <b>compress in Rust above
 * {@link #NATIVE_MIN} bytes, use the JDK below it.</b> A slow case inside a hot
 * loop is worse than no kernel, which is the sentence the 256-byte row wrote.
 *
 * <p><b>Why 1 KiB.</b> The 4 KiB case wins by 17% and the 256-byte case loses by
 * 18%, so the crossing point is between them. 1 KiB is above the crossing with
 * margin and below every chunk packet a 1.16.5 server sends, which is the class
 * of packet this exists for. The 1 KiB figure is a chosen boundary, not a
 * measured one -- the two measured points bracket it and nothing finer was run.
 *
 * <p><b>Why it cannot hurt.</b> Every failure path returns {@code null}, and
 * {@code null} means the caller runs exactly the code that ran before this file
 * existed. No native library, a buffer that is not direct, an output that does
 * not fit, a panic on the Rust side: all of them end in the JDK's own
 * {@code Deflater}. A player cannot reach a state that the vanilla path would
 * not also have reached.
 */
public final class PacketCompressHook {

    /** Below this, the JDK wins the measurement. Above it, so does Rust. */
    static final int NATIVE_MIN = 1024;

    private static volatile long nativeCalls;
    private static volatile long javaCalls;
    private static volatile long bytesIn;
    private static volatile long bytesOut;
    private static volatile long refusals;

    private PacketCompressHook() {
    }

    /** A reused direct buffer per thread: allocating one per packet is the garbage this exists to remove. */
    private static final ThreadLocal<ByteBuffer> IN =
            ThreadLocal.withInitial(() -> ByteBuffer.allocateDirect(256 * 1024));
    private static final ThreadLocal<ByteBuffer> OUT =
            ThreadLocal.withInitial(() -> ByteBuffer.allocateDirect(256 * 1024));

    /**
     * Compress {@code data} in Rust when it is big enough for that to be faster.
     *
     * <p>Returns {@code null} to mean "the caller must do this itself". That is
     * the only fallback signal, deliberately: a caller that forgets to check it
     * gets a {@code NullPointerException} immediately, not a silent empty packet
     * that a player sees as a disconnect ten seconds later.
     */
    public static byte[] compress(byte[] data) {
        if (data == null || data.length < NATIVE_MIN) {
            return null;
        }
        if (!NativeLibrary.isLoaded()) {
            javaCalls++;
            return null;
        }

        ByteBuffer in = null;
        ByteBuffer out = null;
        try {
            in = IN.get();
            out = OUT.get();
            if (data.length > in.capacity() || data.length > out.capacity()) {
                // A packet larger than the reusable buffer is a chunk that did not
                // fit; the JDK can grow, this cannot. Let it.
                refusals++;
                javaCalls++;
                return null;
            }

            in.clear();
            in.put(data);
            in.flip();
            out.clear();

            final int written = NativeLibrary.packetDeflate(in, data.length, out);
            if (written <= 0) {
                refusals++;
                javaCalls++;
                return null;
            }

            final byte[] result = new byte[written];
            out.position(0);
            out.limit(written);
            out.get(result);
            nativeCalls++;
            bytesIn += data.length;
            bytesOut += written;
            return result;
        } catch (Throwable t) {
            // A compression helper may not kill a connection, and it may not lie
            // about which path ran. Count it and hand the work back.
            refusals++;
            javaCalls++;
            return null;
        }
    }


    /**
     * Compress the {@code produced} bytes already sitting in {@code buf} at
     * {@code off}, in place, and return the new length.
     *
     * <p>This is the call site the whole project was missing: it is invoked from
     * a mixin on {@code Deflater.deflate}, so it runs for every compressed packet
     * the server sends -- chunk data, entity movement, inventory -- not for a
     * probe at boot.
     *
     * <p>The input and output buffers are the same array. Java's Deflater wrote
     * {@code produced} bytes at {@code off}; the kernel reads them from there and
     * writes its own stream back over the same region. That is safe because the
     * kernel takes the input length explicitly and a zlib stream is never longer
     * than {@code bound(n)} = {@code n + n/1000 + 12}, which the Deflater was
     * already asked to respect when it chose to produce {@code n} bytes into this
     * array. If the kernel cannot fit, it refuses and the caller keeps the JDK's
     * bytes.
     *
     * @return the kernel's length, or a value <= 0 to mean "keep the JDK's"
     */
    public static int deflateInto(byte[] buf, int off, int produced) {
        if (buf == null || produced < NATIVE_MIN || off < 0 || off + produced > buf.length) {
            javaCalls++;
            return 0;
        }
        if (!NativeLibrary.isLoaded()) {
            javaCalls++;
            return 0;
        }
        ByteBuffer in = null;
        ByteBuffer out = null;
        try {
            in = IN.get();
            out = OUT.get();
            if (produced > in.capacity() || produced > out.capacity()) {
                refusals++;
                javaCalls++;
                return 0;
            }
            in.clear();
            in.put(buf, off, produced);
            in.flip();
            out.clear();

            final int written = NativeLibrary.packetDeflate(in, produced, out);
            if (written <= 0 || off + written > buf.length) {
                refusals++;
                javaCalls++;
                return 0;
            }
            out.position(0);
            out.limit(written);
            out.get(buf, off, written);
            nativeCalls++;
            bytesIn += produced;
            bytesOut += written;
            return written;
        } catch (Throwable t) {
            refusals++;
            javaCalls++;
            return 0;
        }
    }

    /**
     * The line that decides whether any of this was real.
     *
     * <p>{@code native=0} means the kernel never ran, whatever the log said about
     * "backend: nativ activ". {@code java=0} on a busy server means the counters
     * are lying, because small packets must go the other way.
     */
    public static String stats() {
        final long n = nativeCalls;
        final long j = javaCalls;
        final long total = n + j;
        final String pct = total == 0 ? "n/a"
                : String.format("%.1f%%", 100.0 * n / total);
        final String saved = bytesIn == 0 ? "n/a"
                : String.format("%.1f%%", 100.0 * (bytesIn - bytesOut) / bytesIn);
        return "packet compress: native=" + n + " java=" + j + " (" + pct
                + " native) in=" + bytesIn + "B out=" + bytesOut + "B (" + saved
                + " smaller) refusals=" + refusals;
    }

    /** True only when the kernel answered at least once. */
    public static boolean proven() {
        return nativeCalls > 0;
    }

    static void resetForTest() {
        nativeCalls = 0;
        javaCalls = 0;
        bytesIn = 0;
        bytesOut = 0;
        refusals = 0;
    }
}
