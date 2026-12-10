package ro.oxihybrid.core.net;

import java.lang.reflect.Field;
import java.util.zip.Deflater;

/**
 * Recovers the bytes a {@link Deflater} was fed, so the Rust kernel can
 * compress <b>the packet</b> instead of the JDK's output.
 *
 * <h2>Why reflection, and why only once</h2>
 *
 * <p>{@code java.util.zip.Deflater} keeps its input in one of three JDK fields:
 * {@code input} (a {@code byte[]}) on the old zlib-based implementation,
 * {@code inputArray} on the newer one, and {@code inputBuffer} when the caller
 * used the {@code ByteBuffer} overload. There is no public accessor for any of
 * them: {@code getBytesRead()} returns a count, not the bytes.
 *
 * <p>Reading one of those fields is the only way to get the packet back without
 * inflating the JDK's output first -- which would cost a full inflate per
 * packet, and would make the kernel's win pay for itself twice. So the field is
 * found once per JVM, cached, and read per call. If no field is readable --
 * a JDK that renamed them, a {@code SecurityManager} that forbids it, a
 * {@code Deflater} built around a native stream we cannot see -- {@link #recover}
 * returns {@code null} and the caller keeps the JDK's bytes. That is the same
 * contract every other fallback in this mod has.
 *
 * <h2>The one thing this must never do</h2>
 *
 * <p>Never return the output of {@code deflate}. A zlib stream of a zlib stream
 * is still a valid zlib stream, so no decoder downstream would complain -- the
 * client would simply receive garbage where the packet should have been. That
 * is the failure this class exists to prevent, and it is why the field names
 * below are the only three accepted.
 */
public final class DeflaterInput {

    /** The JDK's field names for what the Deflater was fed, in the order seen in the wild. */
    private static final String[] FIELDS = {"inputArray", "input", "inputBuffer"};

    /** Resolved once. A sentinel keeps "not tried" distinct from "tried, not found". */
    private static volatile Field field;
    private static volatile boolean resolved;

    private DeflaterInput() {
    }

    /** The bytes the Deflater was fed, or {@code null} when they cannot be recovered. */
    public static byte[] recover(Deflater self) {
        if (self == null) {
            return null;
        }
        final Field f = field();
        if (f == null) {
            return null;
        }
        try {
            final Object v = f.get(self);
            if (v == null) {
                return null;
            }
            final int fed = self.getTotalIn();
            if (fed <= 0) {
                return null;
            }
            if (v instanceof byte[]) {
                final byte[] arr = (byte[]) v;
                if (fed > arr.length) {
                    return null;
                }
                // Copy the part the Deflater actually consumed. The array is the
                // caller's, and may hold more than one packet; getTotalIn() is
                // the exact count it was given.
                final byte[] out = new byte[fed];
                System.arraycopy(arr, 0, out, 0, fed);
                return out;
            }
            if (v instanceof java.nio.ByteBuffer) {
                final java.nio.ByteBuffer bb = (java.nio.ByteBuffer) v;
                if (fed > bb.capacity()) {
                    return null;
                }
                final byte[] out = new byte[fed];
                // Absolute gets do not move the Deflater's own position, which
                // is state the JDK is still using.
                for (int i = 0; i < fed; i++) {
                    out[i] = bb.get(i);
                }
                return out;
            }
            return null;
        } catch (Throwable t) {
            // IllegalAccessException on a JDK with a closed module, an
            // InaccessibleObjectException, or a field whose type moved. All of
            // them mean "keep the JDK's bytes", never "guess".
            return null;
        }
    }

    /** Find the field once. Synchronised on the class, not per call. */
    private static Field field() {
        if (resolved) {
            return field;
        }
        synchronized (DeflaterInput.class) {
            if (resolved) {
                return field;
            }
            for (String name : FIELDS) {
                try {
                    final Field f = Deflater.class.getDeclaredField(name);
                    f.setAccessible(true);
                    field = f;
                    break;
                } catch (Throwable t) {
                    // try the next name
                }
            }
            resolved = true;
            return field;
        }
    }

    /** Does this JVM let us read a Deflater's input? Printed at boot, once. */
    public static String describe() {
        final Field f = field();
        return f == null
                ? "packet input NOT readable on this JDK -- the kernel cannot see a packet,"
                  + " every packet stays in the JDK (this is the safe outcome)"
                : "packet input readable via Deflater." + f.getName();
    }
}
