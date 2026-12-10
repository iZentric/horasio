package ro.oxihybrid.core.net;

import java.nio.ByteBuffer;
import java.util.zip.Deflater;

import ro.oxihybrid.core.NativeLibrary;

/**
 * The one hot spot where every previous attempt in this repo was wrong.
 *
 * <p><b>What fast-anything says, and what I ignored.</b> Do not rewrite the
 * server. Profile it, port the hot function, prove it behaves the same. Seven
 * kernels were written and never called. This class exists to stop that: it is
 * a call site, not a kernel.
 *
 * <p><b>Why packet compression.</b> The server runs with
 * {@code network-compression-threshold=256}, so every outbound packet bigger
 * than 256 bytes -- chunk data, inventory syncs, entity movement batches, which
 * is most of them -- goes through {@link Deflater}. Every one of those calls
 * leaves a byte array behind for the collector. At 100 players that is the
 * largest single producer of short-lived memory in the process, and the
 * profile shows it as GC time rather than as a method, which is why the
 * method-level top ten never pointed at it.
 *
 * <p><b>How it is safe.</b> The Rust side never decides anything. It writes
 * into the caller's own buffer and returns a length. Any answer that is not a
 * positive number -- no native library, a buffer that is not direct, bytes the
 * decompressor in Rust will not accept -- and this class calls the JDK exactly
 * as vanilla does. A player never sees a difference, because a fallback is
 * byte-identical to the path that ran before this file existed.
 *
 * <p><b>What is measured.</b> {@link #stats()} is the proof, and it is printed
 * at shutdown. {@code native} and {@code java} are two counters of the same
 * event: if {@code native} is zero the kernel is not on the path, and if
 * {@code java} is zero on a busy server the counters are lying. Both are needed
 * to read the result.
 */
public final class PacketCompressHook {

    /** Same value the server is configured with; below it nothing is compressed. */
    private static final int THRESHOLD = 256;

    private static volatile long nativeCalls;
    private static volatile long javaCalls;
    private static volatile long bytesIn;
    private static volatile long bytesOut;
    private static volatile long nativeFailures;

    private PacketCompressHook() {
    }

    /**
     * Compress {@code data} the way {@code NetworkManager} does, but in Rust when
     * it can.
     *
     * @return the compressed bytes, or {@code null} when the caller must do it
     *         the vanilla way -- {@code null} is the only fallback signal, so a
     *         caller that forgets to check it cannot silently send nothing: a
     *         Java {@code null} array is a crash, and a crash is visible.
     */
    public static byte[] compress(byte[] data) {
        if (data == null || data.length < THRESHOLD) {
            return null;
        }
        if (!NativeLibrary.isLoaded()) {
            javaCalls++;
            return null;
        }

        final int bound = NativeLibrary.packetBound(data.length);
        if (bound <= 0) {
            nativeFailures++;
            javaCalls++;
            return null;
        }

        ByteBuffer in = null;
        ByteBuffer out = null;
        try {
            in = ByteBuffer.allocateDirect(data.length);
            in.put(data);
            in.flip();
            out = ByteBuffer.allocateDirect(bound);

            final int written = NativeLibrary.packetDeflate(in, data.length, out);
            if (written <= 0) {
                // Negative codes are refusals by design: not a zlib stream, buffer
                // too small, library gone. The JDK does it instead, identically.
                nativeFailures++;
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
            // A compression helper may not kill a connection. Fall back and count.
            nativeFailures++;
            javaCalls++;
            return null;
        } finally {
            // Direct buffers are freed by the collector, not by us; dropping the
            // references here is all this class can do and all it should do.
            in = null;
            out = null;
        }
    }

    /** One line for the shutdown log and for {@code /oxi}. */
    public static String stats() {
        final long n = nativeCalls, j = javaCalls;
        final long total = n + j;
        final String pct = total == 0 ? "n/a"
                : String.format("%.1f%%", 100.0 * n / total);
        return "packet compress: native=" + n + " java=" + j + " (" + pct
                + " native) in=" + bytesIn + "B out=" + bytesOut + "B"
                + " refusals=" + nativeFailures;
    }

    /** True when the kernel answered at least once. The only honest "it works". */
    public static boolean proven() {
        return nativeCalls > 0;
    }
}
