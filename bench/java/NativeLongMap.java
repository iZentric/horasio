package ro.oxihybrid.longmap;

/**
 * Java side of the long-keyed map kernel.
 *
 * <p><b>Why this class name is load-bearing.</b> A JNI symbol is
 * {@code Java_} + the declaring class's binary name + {@code _} + method, so
 * only a class whose binary name is exactly {@code ro.oxihybrid.longmap.NativeLongMap}
 * can call the exports in {@code native/kernels/long_map/src/jni.rs}. Two
 * earlier attempts at a different bench in this project failed on exactly that,
 * both times with every symbol present in the library.
 *
 * <p><b>Why batched.</b> {@link #getMany} exists because a JNI downcall costs
 * tens of nanoseconds and a probe costs a few. Calling {@link #get} per key from
 * Java spends more time at the boundary than in the map, which is the mistake a
 * neighbouring project measured at 0.8x.
 *
 * <p><b>Nothing here throws for a normal absence.</b> A missing key is
 * {@link #EMPTY}; a negative return is a bug or a freed handle and is documented
 * per method.
 */
public final class NativeLongMap implements AutoCloseable {

    /** Must equal the Rust constant: the "not present" marker. */
    public static final long EMPTY = Long.MIN_VALUE;

    /** The arguments were not usable. */
    public static final int ERR_BAD_ARGS = -1;
    /** The handle was not issued by the library, or was freed. */
    public static final int ERR_BAD_HANDLE = -2;
    /** A panic was caught at the boundary; the map is untouched. */
    public static final int ERR_PANIC = -3;

    private static volatile boolean loaded;

    private long handle;

    /**
     * Load the kernel once, by absolute path.
     *
     * @return a sentence suitable for a log line, never throws
     */
    public static String load() {
        if (loaded) {
            return "already loaded";
        }
        String path = System.getProperty("oxi.lib");
        if (path == null) {
            return "oxi.lib not set";
        }
        java.io.File f = new java.io.File(path);
        if (!f.isFile()) {
            return "no library at " + path;
        }
        try {
            System.load(f.getAbsolutePath());
            loaded = true;
            return "loaded " + f.getName();
        } catch (Throwable t) {
            return "System.load failed: " + t.getClass().getSimpleName()
                    + (t.getMessage() == null ? "" : ": " + t.getMessage());
        }
    }

    public NativeLongMap(int capacityHint) {
        if (!loaded) {
            throw new IllegalStateException("NativeLongMap.load() was never called");
        }
        this.handle = create(capacityHint);
        if (this.handle <= 0) {
            throw new IllegalStateException("kernel refused to create a map: " + handle);
        }
    }

    private static native long create(int capacityHint);

    private static native int destroy(long handle);

    private static native long put(long handle, long key, long value);

    private static native long get(long handle, long key);

    private static native int getMany(long handle, long[] keys, int keysLen,
                                      long[] out, int outLen);

    private static native int size(long handle);

    private static native int getManyNoop(long handle, long[] keys, int keysLen,
                                          long[] out, int outLen);

    /** Previous value for {@code key}, or {@link #EMPTY}. */
    public long put(long key, long value) {
        long rc = put(handle, key, value);
        if (rc < 0 && rc != EMPTY) {
            throw new IllegalStateException("put failed: " + rc);
        }
        return rc;
    }

    /** Value for {@code key}, or {@link #EMPTY}. */
    public long get(long key) {
        return get(handle, key);
    }

    /**
     * Fill {@code out[i]} with the value of {@code keys[i]}.
     *
     * @return how many were written, or a negative code
     */
    public int getMany(long[] keys, int n, long[] out) {
        return getMany(handle, keys, n, out, out.length);
    }

    /**
     * The same crossing as {@link #getMany} with the lookups removed.
     *
     * <p>Exists to put a number on the floor under the batched column. HotSpot
     * pins arrays of references but not primitive arrays, so
     * {@code GetLongArrayElements} copies: at two million keys that is 16 MB in
     * and 16 MB copied back on every call. Whatever this returns is time the
     * map cannot influence.
     */
    public int getManyNoop(long[] keys, int n, long[] out) {
        return getManyNoop(handle, keys, n, out, out.length);
    }

    /** Entries in the map, or a negative code. */
    public int size() {
        return size(handle);
    }

    @Override
    public void close() {
        if (handle > 0) {
            destroy(handle);
            handle = 0;
        }
    }
}
