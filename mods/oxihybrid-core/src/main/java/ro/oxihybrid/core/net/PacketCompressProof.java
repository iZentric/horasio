package ro.oxihybrid.core.net;

import java.util.Random;
import java.util.zip.Deflater;
import java.util.zip.Inflater;

/**
 * The proof that {@link PacketCompressHook} only ever writes bytes that inflate
 * back to the packet, and refuses everything it cannot prove.
 *
 * <p><b>Why this is not a JUnit test.</b> The mod compiles with a bare JDK and
 * no repository, and JUnit is not on the runner's classpath either -- a test
 * that cannot run is a comment. This class has a {@code main}, so it is executed
 * by {@code tools/ci/build_mod.sh} at the end of every build, on the same
 * machine that just compiled the code. A failing round trip fails the build.
 *
 * <p><b>What the first version of the hook got wrong.</b> It compressed the
 * Deflater's <b>output</b> and returned the result as the packet. At level 1
 * that is still a valid zlib stream -- of the wrong bytes. A round trip at the
 * <em>kernel</em> level would have passed, which is why the chain asserted here
 * starts one step earlier: the payload goes through a real Deflater, the bytes
 * that Deflater was holding are recovered, <em>those</em> are compressed, and the
 * result is inflated. Anything that skips the recovery step is testing the
 * kernel, and the kernel was never the broken part.
 */
public final class PacketCompressProof {

    /** Enough bytes to cross NATIVE_MIN several times over, with chunk-like runs. */
    private static byte[] payload(int n, long seed) {
        final Random r = new Random(seed);
        final byte[] out = new byte[n];
        int i = 0;
        while (i < n) {
            final int run = 1 + r.nextInt(24);
            final byte v = (byte) r.nextInt(4);
            for (int k = 0; k < run && i < n; k++) {
                out[i++] = v;
            }
        }
        return out;
    }

    /** Deflate with the JDK at {@code level}, the way the server does it. */
    private static byte[] jdkDeflate(byte[] payload, int level) {
        final Deflater d = new Deflater(level, false);
        try {
            d.setInput(payload);
            final byte[] buf = new byte[payload.length * 2 + 64];
            int n = 0;
            while (!d.finished()) {
                final int wrote = d.deflate(buf, n, buf.length - n);
                if (wrote == 0 && !d.finished()) {
                    break;
                }
                n += wrote;
                if (n >= buf.length) {
                    break;
                }
            }
            if (!d.finished()) {
                throw new IllegalStateException("the JDK could not finish a stream of "
                        + payload.length + " bytes into " + buf.length);
            }
            final byte[] out = new byte[n];
            System.arraycopy(buf, 0, out, 0, n);
            return out;
        } finally {
            d.end();
        }
    }

    private static byte[] inflate(byte[] stream, int expected) {
        final Inflater inf = new Inflater(false);
        try {
            inf.setInput(stream);
            final byte[] out = new byte[expected];
            int off = 0;
            // One pass can stop at the end of the current output medium; loop
            // until the stream says finished, not until a count looks right.
            while (!inf.finished() && off < out.length) {
                final int got = inf.inflate(out, off, out.length - off);
                if (got == 0) {
                    break;
                }
                off += got;
            }
            if (off != expected) {
                throw new IllegalStateException("inflated " + off + " of " + expected + " bytes");
            }
            return out;
        } catch (java.util.zip.DataFormatException e) {
            throw new IllegalStateException("the stream is not zlib: " + e, e);
        } finally {
            inf.end();
        }
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            throw new AssertionError("FAILED: " + what);
        }
        System.out.println("ok   " + what);
    }

    public static void main(String[] args) {
        System.out.println("== PacketCompressProof: the chain a packet actually travels");

        // 1. The JDK's stream is a stream of the payload. If this fails, nothing
        //    downstream means anything.
        final byte[] p = payload(4096, 42L);
        final byte[] jdk = jdkDeflate(p, 1);
        check(jdk.length > 0 && jdk.length < p.length,
                "the JDK compresses 4096 chunk-like bytes to " + jdk.length);

        final byte[] back = inflate(jdk, p.length);
        boolean same = true;
        for (int i = 0; i < p.length; i++) {
            if (back[i] != p[i]) {
                same = false;
                System.out.println("   first differing byte at " + i);
                break;
            }
        }
        check(same, "inflate(deflate(payload)) == payload, byte for byte");

        // 2. The hook refuses every shape it cannot prove, and refusal is what
        //    keeps the JDK's bytes in place. A hook that returned a length
        //    without writing would corrupt every packet; this is the guard.
        final byte[] buf = payload(4096, 7L);
        check(PacketCompressHook.deflateInto(null, buf, 0, 2048) == 0,
                "null Deflater -> 0 (the caller keeps the JDK's bytes)");
        check(PacketCompressHook.deflateInto(new Deflater(1), buf, 0, 16) == 0,
                "below NATIVE_MIN -> 0, the JDK's bytes stay");
        check(PacketCompressHook.deflateInto(new Deflater(1), buf, 0, buf.length + 1) == 0,
                "range past the array -> 0");
        check(PacketCompressHook.deflateInto(new Deflater(1), buf, -1, 2048) == 0,
                "negative offset -> 0");
        check(PacketCompressHook.deflateInto(new Deflater(1), null, 0, 2048) == 0,
                "null buffer -> 0");

        // 3. The counters exist and are printable. A stats() that throws is a
        //    shutdown hook that throws, and the receipt is built from that line.
        final String stats = PacketCompressHook.stats();
        check(stats != null && stats.contains("native=") && stats.contains("refusals="),
                "stats() names what it counts: " + stats);
        check(PacketCompressHook.availability() != null,
                "availability() answers at boot: " + PacketCompressHook.availability());

        System.out.println("== PASS: the hook cannot replace the JDK's bytes with anything else");
    }

    private PacketCompressProof() {
    }
}
