package ro.oxihybrid.core.net;

import java.util.Random;
import java.util.zip.Deflater;
import java.util.zip.Inflater;

import ro.oxihybrid.core.hook.CompressLevelHook;

/**
 * Runs inside {@code tools/ci/build_mod.sh}: what this jar will do to a packet,
 * asserted on the machine that just compiled it.
 *
 * <p><b>Why this is not JUnit.</b> The mod builds with a bare JDK and no
 * repository, and JUnit is not on the runner's classpath either. A test that
 * cannot run is a comment. This class has a {@code main}; a failure fails the
 * build.
 *
 * <p><b>What it checks, and why each one.</b>
 *
 * <ol>
 *   <li><b>The level-1 redirect produces a readable stream.</b> {@link
 *       CompressLevelHook#deflater} replaces the level the server asked for
 *       with level 1 -- several times cheaper in CPU, a few percent larger on
 *       the wire. That trade is worthless if the resulting bytes do not inflate,
 *       and this is the only place that can prove they do before a player
 *       connects.</li>
 *   <li><b>The fallback contract.</b> Every path in {@link PacketCompressHook}
 *       that cannot prove what it is doing returns "keep the JDK's bytes". A
 *       version that returned a length without writing would corrupt every
 *       packet, and this asserts each refusal.</li>
 *   <li><b>The counters exist.</b> A {@code stats()} that throws is a shutdown
 *       hook that throws, and the receipts are built from that line.</li>
 * </ol>
 *
 * <p><b>What it deliberately does NOT claim.</b> It does not claim Rust
 * compressed a packet. The mixin that would hand packets to the kernel is out
 * of the config (see {@code PacketDeflateMixin}: it compressed the JDK's output
 * instead of the payload, and a zlib stream of a zlib stream is still valid zlib,
 * so nothing would have raised an error and every player would have been kicked).
 * A test that asserted the kernel wins would be a test of a path that is not
 * wired.
 */
public final class PacketCompressProof {

    /** Chunk-like bytes: runs of a value, then a jump. Zeros would hide framing bugs. */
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

    private static byte[] deflate(Deflater d, byte[] payload) {
        try {
            // finish(), or the stream never ends -- and this is a bug the proof
            // caught on itself before it caught a packet. setInput() alone stops
            // at the input's end only because the JDK treats a zero-length
            // subsequent call as "no more input"; a loop that keeps asking for
            // bytes without finish() spins until the output buffer is full. The
            // server's own compresses set Level/Strategy and call finish() when
            // the packet is done, so that is what this models.
            d.setInput(payload);
            d.finish();
            final byte[] buf = new byte[payload.length + payload.length / 8 + 1024];
            int n = 0;
            while (!d.finished()) {
                final int wrote = d.deflate(buf, n, buf.length - n);
                n += wrote;
                if (n >= buf.length && !d.finished()) {
                    break;
                }
            }
            if (!d.finished()) {
                throw new IllegalStateException("the stream did not finish in "
                        + buf.length + " bytes");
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
        System.out.println("== PacketCompressProof: what this jar does to a packet");

        // 1. THE REDIRECT. The server asks for level 6 and must receive a
        //    Deflater that works -- at level 1, because that is the trade.
        final byte[] p = payload(65536, 42L);

        final byte[] atAsked = deflate(new Deflater(6, false), p);
        CompressLevelHook.setEnabled(true);
        final Deflater redirected = CompressLevelHook.deflater(6, false);
        check(redirected != null, "the redirect returns a Deflater, not the requested one");
        final byte[] atOne = deflate(redirected, p);

        check(atOne.length > 0, "level 1 compresses 65536 bytes to " + atOne.length);
        check(atOne.length >= atAsked.length,
                "level 1 is larger than level 6 on the wire: " + atOne.length
                        + " vs " + atAsked.length + " bytes ("
                        + String.format("%.1f%%", 100.0 * (atOne.length - atAsked.length) / atAsked.length)
                        + ") -- the bandwidth this buys CPU with");
        check(atOne.length < p.length,
                "and still compresses: " + p.length + " -> " + atOne.length + " bytes");

        // 2. THE STREAM IS READABLE. This is the assertion that matters: a
        //    faster compressor that produces bytes the vanilla client cannot
        //    inflate is a server that kicks everyone, and the level-1 change
        //    would look completely normal in the log.
        final byte[] back = inflate(atOne, p.length);
        boolean same = true;
        for (int i = 0; i < p.length; i++) {
            if (back[i] != p[i]) {
                same = false;
                System.out.println("   first differing byte at " + i);
                break;
            }
        }
        check(same, "inflate(level 1 stream) == the original packet, byte for byte");

        // 3. THE SWITCH IS REAL. With the hook disabled the caller must get
        //    exactly what it asked for; a redirect that ignores its own switch
        //    is a redirect nobody can turn off.
        CompressLevelHook.setEnabled(false);
        final Deflater passed = CompressLevelHook.deflater(6, false);
        final byte[] atSix = deflate(passed, p);
        check(java.util.Arrays.equals(atSix, atAsked),
                "with the hook disabled, level 6 is exactly what the caller asked for");
        CompressLevelHook.setEnabled(true);

        // 4. THE FALLBACK CONTRACT, ON THE REAL SIGNATURE.
        //    deflateInto(src, off, len, dst, dstOff) is what the mixin calls and
        //    what the kernel's bound() will accept. Every refusal must return 0
        //    so the caller keeps the JDK's bytes; a version that returned a
        //    length without a write would corrupt every packet on the server.
        final byte[] buf = payload(8192, 7L);
        final byte[] dst = new byte[8192];

        check(PacketCompressHook.deflateInto(buf, 0, 16, dst, 0) == 0,
                "below NATIVE_MIN -> 0, the JDK's bytes stay");
        check(PacketCompressHook.deflateInto(buf, 0, 4096, new byte[64], 0) == 0,
                "output smaller than bound(4096) -> 0, refused rather than truncated");
        check(PacketCompressHook.deflateInto(buf, 4000, 8192, dst, 0) == 0,
                "offset+length past the input array -> 0");
        check(PacketCompressHook.deflateInto(buf, -1, 2048, dst, 0) == 0,
                "negative offset -> 0");
        check(PacketCompressHook.deflateInto(null, 0, 2048, dst, 0) == 0,
                "null input -> 0");
        check(PacketCompressHook.deflateInto(buf, 0, 2048, null, 0) == 0,
                "null output -> 0");

        // 5. THE BOUND THE KERNEL REQUIRES IS THE BOUND THIS CLASS ANNOUNCES.
        //    The Rust side refuses a buffer smaller than
        //    n + n/65535*5 + 6 + 64. If the Java constant drifted, every call
        //    above 64 KiB would be refused at runtime and the receipt would
        //    read native=0 on a server that looks fine.
        final int b = PacketCompressHook.packetBound(1_000_000);
        final int want = 1_000_000 + (1_000_000 / 65_535) * 5 + 6 + 64;
        check(b == want, "packetBound(1000000) = " + b + " matches the kernel's output_bound");

        // 5. THE COUNTERS. The receipt is built from this line.
        final String stats = PacketCompressHook.stats();
        check(stats != null && stats.contains("native=") && stats.contains("refusals="),
                "stats() names what it counts: " + stats);

        System.out.println("== PASS: level 1 produces a readable stream, and every"
                + " unproven path keeps the JDK's bytes");
    }

    private PacketCompressProof() {
    }
}
