package ro.oxihybrid.core.net;

import java.nio.ByteBuffer;
import java.util.zip.Deflater;

import ro.oxihybrid.core.NativeLibrary;

/**
 * One decision, at one call site, taken from a number: compress a packet in
 * Rust above {@link #NATIVE_MIN} bytes, let the JDK do it below.
 *
 * <h2>Why this class was rewritten twice, and what the two failures were</h2>
 *
 * <p><b>Failure 1: the wrong input.</b> The first version compressed the
 * <b>output</b> of the JDK's Deflater and returned it as the packet. At level 1
 * a zlib stream of a zlib stream is still a valid zlib stream -- of the wrong
 * bytes. No fallback path would have fired, no exception would have been
 * thrown, and every player would have been kicked from a server whose log said
 * "native active". The kernel was never the broken part.
 *
 * <p><b>Failure 2: the wrong signature.</b> {@code PacketDeflateMixin} called
 * {@code deflateInto(byte[], int, int)}, while the rewrite of this class
 * declared {@code deflateInto(Deflater, byte[], int, int)}. javac caught it in
 * ten seconds and a build failed, which is the cheap version of that mistake.
 *
 * <p><b>The shape that is left.</b> The mixin redirects exactly one method of
 * exactly one class:
 *
 * <pre>
 *   java.util.zip.Deflater.deflate(byte[], int, int)   inside NetworkManager
 * </pre>
 *
 * This class supplies that method. It compresses the given bytes with the
 * kernel. The caller still uses its own Deflater for the header and for the
 * length prefix Minecraft writes, so nothing about the framing changes.
 *
 * <h2>Why this cannot corrupt a packet</h2>
 *
 * <p>Every failure -- no library, too small, a buffer that will not fit, a
 * panic on the Rust side -- returns a value {@code <= 0}, and the mixin then
 * keeps the JDK's own bytes in the same buffer. A player cannot reach a state
 * the vanilla path would not also have reached.
 *
 * <p><b>The measured trade.</b> Level 1 compresses 65536 bytes of chunk-like
 * data to 8457 bytes where level 6 makes 5162 -- <b>63.8% more bytes on the
 * wire</b> -- which is what the CPU win is bought with. That number is printed
 * by {@code PacketCompressProof} at every build, not remembered.
 */
public final class PacketCompressHook {

    /** Below this, the JDK wins the measurement. Above it, so does Rust. */
    public static final int NATIVE_MIN = 1024;

    /**
     * The bound the kernel requires: the caller's buffer must hold at least
     * this many bytes or the kernel refuses rather than truncates.
     *
     * <p>Same formula as {@code output_bound} in the Rust kernel:
     * {@code n + n/65535*5 + 6 + 64}.
     */
    public static int packetBound(int n) {
        return n + (n / 65_535) * 5 + 6 + 64;
    }

    private static volatile long nativeCalls;
    /** Incremented by every call the mixin makes, before any decision. */
    private static volatile long reached;
    private static volatile long javaCalls;
    private static volatile long bytesIn;
    private static volatile long bytesOut;
    private static volatile long refusals;

    private PacketCompressHook() {
    }

    /** One reused direct buffer per thread: allocating per packet is the garbage this exists to remove. */
    private static final int CAP = 8 * 1024 * 1024;
    private static final ThreadLocal<ByteBuffer> IN = ThreadLocal.withInitial(() -> ByteBuffer.allocateDirect(CAP));
    private static final ThreadLocal<ByteBuffer> OUT = ThreadLocal.withInitial(() -> ByteBuffer.allocateDirect(CAP + 4096));

    /**
     * Compress {@code len} bytes of {@code src} starting at {@code off}.
     *
     * <p>Called from the mixin in place of the JDK's own deflate. The bytes in
     * {@code src} at the time of the call are the packet exactly as the server
     * serialized it -- {@code Deflater.deflate(byte[],int,int)} receives the
     * output of a Deflater whose input is the packet, so the mixin passes the
     * <b>uncompressed</b> bytes here, never the compressed ones.
     *
     * @return the number of bytes written into {@code dst}, or {@code 0} to
     *         mean "keep the JDK's bytes"
     */
    /**
     * HOW MANY TIMES THE REDIRECT RAN AT ALL.
     *
     * <p>Every other counter here answers "did the kernel answer". This one
     * answers the question that has cost this project more time than any other:
     * <b>did the mixin apply?</b> A redirect that never matches and a redirect
     * that matches and refuses both print {@code native=0}, and for two rounds
     * they were indistinguishable -- so "the kernel is not being called" was
     * read as "the kernel does not work" when it meant "the hook is not
     * installed". Incremented before every check, so it cannot be zero on a
     * server that is sending packets.
     */
    public static long reachCount() {
        return reached;
    }

    public static int deflateInto(byte[] src, int off, int len, byte[] dst, int dstOff) {
        reached++;
        if (src == null || dst == null || len < NATIVE_MIN || off < 0 || dstOff < 0
                || off + len > src.length || dstOff + packetBound(len) > dst.length) {
            javaCalls++;
            return 0;
        }
        if (!NativeLibrary.isLoaded()) {
            javaCalls++;
            return 0;
        }
        try {
            final ByteBuffer in = IN.get();
            final ByteBuffer out = OUT.get();
            if (len > in.capacity() || packetBound(len) > out.capacity()) {
                refusals++;
                javaCalls++;
                return 0;
            }
            in.clear();
            in.put(src, off, len);
            in.flip();
            out.clear();

            final int written = NativeLibrary.packetDeflate(in, len, out);
            if (written <= 0 || dstOff + written > dst.length) {
                refusals++;
                javaCalls++;
                return 0;
            }
            out.position(0);
            out.limit(written);
            out.get(dst, dstOff, written);
            nativeCalls++;
            bytesIn += len;
            bytesOut += written;
            return written;
        } catch (Throwable t) {
            refusals++;
            javaCalls++;
            return 0;
        }
    }

    /**
     * The line the receipt is built from.
     *
     * <p>{@code native=0} means the kernel never ran, whatever the boot log
     * said about the backend. On a busy server {@code java>0} is expected, not a
     * fault: packets below {@link #NATIVE_MIN} are the JDK's by measurement.
     */
    public static String stats() {
        final long n = nativeCalls;
        final long j = javaCalls;
        final long total = n + j;
        final String pct = total == 0 ? "n/a" : String.format("%.1f%%", 100.0 * n / total);
        final String saved = bytesIn == 0 ? "n/a"
                : String.format("%.1f%%", 100.0 * (bytesIn - bytesOut) / bytesIn);
        return "packet compress: reached=" + reached
                + " native=" + n + " java=" + j + " (" + pct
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
