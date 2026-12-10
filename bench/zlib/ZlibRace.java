import java.nio.ByteBuffer;
import java.util.zip.Deflater;
import java.util.Arrays;

/**
 * The measurement that decides whether the kernel is worth wiring at all.
 *
 * <p>Not a microbenchmark of zlib against zlib-rs in the abstract. This is the
 * exact shape of the server's packet path: {@code new Deflater(6)}, compress a
 * packet into a fresh array, close. Per call. That is what the network thread
 * does thousands of times a second, and it is what the Rust kernel has to beat
 * before a single line of mixin is justified.
 *
 * <p>The payloads are the ones a 1.16.5 server actually sends: a chunk section
 * (structured, 64 KiB) and an inventory/entity batch (small, poorly
 * compressible). A kernel can win one and lose the other, and only the
 * measurement says which.
 *
 * <p>Output is one line per case in a format {@code bench/zlib/compare.py} can
 * read next to the Rust numbers: {@code case name bytes ns}.
 */
public final class ZlibRace {

    private static final int WARMUP = 2000;
    private static final int ITERATIONS = 20000;

    public static void main(String[] args) {
        System.out.println("# java.util.zip.Deflater level 6, same payloads as the Rust race");

        race("chunk64k", chunkPayload());
        race("batch4k", batchPayload());
        race("threshold256", thresholdPayload());
    }

    private static byte[] chunkPayload() {
        // 64 KiB of structured block data: the shape of a chunk section packet.
        byte[] p = new byte[64 * 1024];
        for (int i = 0; i < p.length / 8; i++) {
            long v = i;
            for (int b = 0; b < 8; b++) {
                p[i * 8 + b] = (byte) (v >>> (b * 8));
            }
        }
        return p;
    }

    private static byte[] batchPayload() {
        // Entity movement batches: coordinates and ids, mostly high-entropy.
        byte[] p = new byte[4096];
        long s = 0x9E3779B97F4A7C15L;
        for (int i = 0; i < p.length; i++) {
            s ^= s << 13; s ^= s >>> 7; s ^= s << 17;
            p[i] = (byte) s;
        }
        return p;
    }

    private static byte[] thresholdPayload() {
        byte[] p = new byte[256];
        for (int i = 0; i < p.length; i++) p[i] = (byte) i;
        return p;
    }

    private static void race(String name, byte[] payload) {
        Deflater d = new Deflater(6);
        byte[] bound = new byte[payload.length + 64];
        for (int i = 0; i < WARMUP; i++) {
            compressOne(payload, bound);
        }
        d.end();

        long best = Long.MAX_VALUE;
        long totalOut = 0;
        for (int round = 0; round < 5; round++) {
            long t0 = System.nanoTime();
            for (int i = 0; i < ITERATIONS; i++) {
                totalOut += compressOne(payload, bound);
            }
            long dt = System.nanoTime() - t0;
            if (dt < best) best = dt;
        }
        long perOp = best / ITERATIONS;
        System.out.printf("%s %d %d%n", name, payload.length, perOp);
    }

    /**
     * One call, with the object churn the real path has: a fresh Deflater and a
     * fresh output array. Reusing the Deflater across calls would measure a
     * different program than the one the server runs.
     */
    private static int compressOne(byte[] payload, byte[] bound) {
        Deflater d = new Deflater(6);
        try {
            d.setInput(payload);
            d.finish();
            int n = d.deflate(bound);
            return n;
        } finally {
            d.end();
        }
    }
}
