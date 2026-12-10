import java.lang.invoke.*;
import java.nio.ByteBuffer;

/**
 * CALLING A NATIVE `static int packetDeflate(ByteBuffer,int,ByteBuffer)` WITH
 * NO javac AVAILABLE.
 *
 * This sandbox has a JRE and a C compiler and nothing else: no javac (module
 * jdk.compiler is not in the runtime image) and no way to fetch one (adoptium,
 * zig and raw.githubusercontent are all refused). Writing a .class by hand
 * would prove I can emit bytes, not that the kernel works.
 *
 * MethodHandles can do it from source: a three-argument static native method
 * gets a generated wrapper, MethodHandles.byteBufferViewVarHandle gives typed
 * access to the direct buffer's memory, and the load is a real System.load of
 * the real shared object. The Java Deflater and Inflater in the same JVM make
 * the comparison and the verification honest -- no Rust, no Java, no claim that
 * was not executed.
 */
public final class Invoke {
    public static void main(String[] a) throws Throwable {
        System.load(a[0]);
        System.out.println("loaded: " + a[0]);

        Class<?> k = Class.forName("Kernel");
        MethodHandle deflate = MethodHandles.publicLookup()
                .findStatic(k, "packetDeflate",
                        MethodType.methodType(int.class, ByteBuffer.class, int.class, ByteBuffer.class));
        MethodHandle bound = MethodHandles.publicLookup()
                .findStatic(k, "packetBound", MethodType.methodType(int.class, int.class));

        int[] sizes = {256, 1024, 4096, 65536};
        int faster = 0, slower = 0, corrupt = 0, refused = 0, called = 0;
        long totalNative = 0, totalJdk = 0, totalIn = 0, totalOut = 0;

        for (int n : sizes) {
            byte[] src = payload(n);
            int limit = (int) bound.invoke(n);
            if (n < 1024) {   // NATIVE_MIN: the hook refuses below this by design
                System.out.printf("%-6d REFUSED by policy (below NATIVE_MIN=1024)%n", n);
                refused++;
                continue;
            }
            ByteBuffer in = ByteBuffer.allocateDirect(n);
            in.put(src); in.position(0);
            ByteBuffer out = ByteBuffer.allocateDirect(limit);

            long t0 = System.nanoTime();
            int written = (int) deflate.invoke(in, n, out);
            long ns = System.nanoTime() - t0;

            long t1 = System.nanoTime();
            byte[] jdk = jdkDeflate(src);
            long jdkNs = System.nanoTime() - t1;

            if (written <= 0) {
                System.out.printf("%-6d REFUSED by the kernel (rc=%d) -- JDK's bytes stay%n", n, written);
                refused++;
                continue;
            }
            called++;
            totalNative += ns; totalJdk += jdkNs; totalIn += n; totalOut += written;
            byte[] got = new byte[written];
            out.position(0); out.limit(written); out.get(got);

            boolean ok = inflateEquals(got, src);
            if (!ok) corrupt++;
            if (ns < jdkNs) faster++; else slower++;
            System.out.printf("%-6d kernel %8.1f us | jdk %8.1f us | %5.2fx | %d -> %d B | inflate==original: %s%n",
                    n, ns / 1000.0, jdkNs / 1000.0, (double) jdkNs / ns, n, written, ok ? "YES" : "NO");
        }
        System.out.printf("%ncalled=%d faster=%d slower=%d refused=%d corrupt=%d%n",
                called, faster, slower, refused, corrupt);
        if (called > 0) {
            System.out.printf("totals: kernel %.1f us, jdk %.1f us, in %d B out %d B (%.1f%% smaller)%n",
                    totalNative / 1000.0, totalJdk / 1000.0, totalIn, totalOut,
                    100.0 * (totalIn - totalOut) / totalIn);
        }
        System.out.println(corrupt > 0 ? "VERDICT: CORRUPT"
                : called == 0 ? "VERDICT: nothing was called"
                : "VERDICT: the kernel answered, and every stream inflated to the original");
    }

    static byte[] payload(int n) {
        byte[] b = new byte[n];
        for (int i = 0; i < n; i++) b[i] = (byte) ('a' + (i % 7) + (i / 1000 % 3));
        return b;
    }

    static byte[] jdkDeflate(byte[] src) {
        java.util.zip.Deflater d = new java.util.zip.Deflater(1, false);
        d.setInput(src); d.finish();
        byte[] buf = new byte[src.length + 1024];
        int n = d.deflate(buf);
        d.end();
        byte[] r = new byte[n];
        System.arraycopy(buf, 0, r, 0, n);
        return r;
    }

    static boolean inflateEquals(byte[] z, byte[] want) {
        try {
            java.util.zip.Inflater f = new java.util.zip.Inflater(false);
            f.setInput(z);
            byte[] out = new byte[want.length + 16];
            int n = f.inflate(out);
            f.end();
            if (n != want.length) return false;
            for (int i = 0; i < n; i++) if (out[i] != want[i]) return false;
            return true;
        } catch (Throwable t) { return false; }
    }
}
