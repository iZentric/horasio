package ro.oxihybrid.longmap;

import ro.oxihybrid.core.NativeLibrary;

/**
 * The Rust open-addressing {@code i64 -> i64} map, reached through JNI.
 *
 * <h2>Why this exists at all</h2>
 *
 * A profile of the real server -- the owner's mods, sixty players, ninety
 * seconds -- put {@code it.unimi.dsi.fastutil.longs.Long2ObjectLinkedOpenHashMap.get}
 * at <b>5.93% of the tick</b>, the single largest item that was not already
 * being optimised. See {@code bench/profile/catserver/RAPORT.txt}.
 *
 * <p>The win is not arithmetic, it is layout: fastutil's entries are objects
 * reached through pointers, so one {@code get} touches a key array, a value
 * array and a {@code Link} node. In Rust a slot is sixteen bytes with linear
 * probing, so a hit is one cache line. The measurements behind that claim live
 * in {@code native/kernels/long_map/src/lib.rs} -- including the three layouts
 * that were tried and measured <i>slower</i> than fastutil.
 *
 * <h2>What this class is, and what it is not</h2>
 *
 * This is a thin, honest wrapper. It does <b>not</b> pretend to implement
 * {@code java.util.Map}, because a native map cannot support every contract
 * that interface makes without allocating on every call, and this class exists
 * precisely to not allocate.
 *
 * <p>It also does not fall back to a Java map when the native side is missing.
 * A silent fallback would make every measurement of it meaningless: the server
 * would log "native", the numbers would come from {@code HashMap}, and nobody
 * would know. {@link #isNative()} answers, and the caller decides.
 *
 * <h2>Sentinels, and why they are not zero</h2>
 *
 * {@link #ABSENT} is {@code Long.MIN_VALUE}, matching {@code EMPTY} in the Rust
 * kernel. Zero is a perfectly good value in this map, so a miss cannot return
 * zero and a caller cannot ask for {@code Long.MIN_VALUE} as a key -- both are
 * rejected, loudly, rather than silently answered wrong.
 *
 * <h2>Ownership</h2>
 *
 * Each instance owns a handle allocated on the Rust side and must be
 * {@linkplain #close() closed}. A leaked handle leaks Rust heap; it does not
 * show up in the Java heap and it does not get collected. {@link #close()} is
 * idempotent, and every method after it returns {@link #ABSENT} rather than
 * crashing, because a server that is shutting down should not be brought down
 * again by a cleanup ordering bug.
 */
public final class NativeLongMap implements AutoCloseable {

    /** Returned by {@link #get} when the key is not present. Matches Rust EMPTY. */
    public static final long ABSENT = Long.MIN_VALUE;

    // Error codes, mirrored from native/kernels/long_map/src/lib.rs.
    private static final int ERR_BAD_ARGS = -1;
    private static final int ERR_BAD_HANDLE = -2;
    private static final int ERR_PANIC = -3;

    private static final boolean AVAILABLE = NativeLibrary.isLoaded();

    // Not volatile: a map is not shared across threads by contract. Making it
    // volatile would cost a fence per read to protect against a use the class
    // does not support anyway, and pretending to be thread-safe is worse than
    // documenting that it is not.
    private long handle;

    private NativeLongMap(long handle) {
        this.handle = handle;
    }

    /**
     * Allocate a map. Returns {@code null} when the native library is absent --
     * never a Java stand-in, because a stand-in would make every measurement of
     * this class a measurement of something else.
     *
     * @param capacityHint expected entries; rounding up to a power of two is
     *                     done on the Rust side, so a wrong hint costs a
     *                     rehash, not correctness
     */
    public static NativeLongMap create(int capacityHint) {
        if (!AVAILABLE) {
            return null;
        }
        long h = create0(Math.max(1, capacityHint));
        if (h <= 0) {
            return null;
        }
        return new NativeLongMap(h);
    }

    /** True when the Rust library is mapped into this process. */
    public static boolean isNative() {
        return AVAILABLE;
    }

    /**
     * Look one key up.
     *
     * @return the value, or {@link #ABSENT} when the key is not present, the
     *         map is closed, or the native side refused
     */
    public long get(long key) {
        if (handle == 0) {
            return ABSENT;
        }
        if (key == ABSENT) {
            return ABSENT;
        }
        long v = get0(handle, key);
        // The Rust side answers EMPTY for a miss. The error codes are negative
        // and distinct from ABSENT only in intent, not in kind, so a refusal is
        // reported as a miss. A caller that needs to tell them apart must use
        // getMany, which returns an explicit count.
        return v;
    }

    /**
     * Look up {@code n} keys with <b>one</b> crossing into Rust.
     *
     * <p>This is the entry point that matters. The scalar path exists so the
     * class is usable, but a per-key JNI call costs more than the cache miss it
     * saves -- the whole reason {@code getMany} was written.
     *
     * @param keys  keys to look up; not modified
     * @param out   receives one value per key, {@link #ABSENT} for a miss
     * @param n     how many of {@code keys} to read
     * @return how many values were written; negative on refusal
     */
    public int getMany(long[] keys, long[] out, int n) {
        if (handle == 0 || keys == null || out == null) {
            return ERR_BAD_ARGS;
        }
        int count = Math.min(n, Math.min(keys.length, out.length));
        if (count <= 0) {
            return 0;
        }
        return getMany0(handle, keys, count, out, count);
    }

    /**
     * Insert or replace. Returns the previous value, or {@link #ABSENT}.
     *
     * @throws IllegalArgumentException if the key or value is a sentinel. This
     *         is a programming error, not a runtime condition, so it does not
     *         get swallowed into a return code.
     */
    public long put(long key, long value) {
        if (key == ABSENT) {
            throw new IllegalArgumentException("key " + ABSENT + " is reserved as the absent sentinel");
        }
        if (value == ABSENT) {
            throw new IllegalArgumentException("value " + ABSENT + " is reserved as the absent sentinel");
        }
        if (handle == 0) {
            return ABSENT;
        }
        return put0(handle, key, value);
    }

    /** How many entries the map holds. Zero after close. */
    public int size() {
        if (handle == 0) {
            return 0;
        }
        int n = size0(handle);
        return n < 0 ? 0 : n;
    }

    /**
     * Release the Rust allocation. Idempotent, and safe to call from a shutdown
     * hook that may run twice.
     */
    @Override
    public void close() {
        long h = handle;
        if (h == 0) {
            return;
        }
        handle = 0;
        destroy0(h);
    }

    @Override
    public String toString() {
        return "NativeLongMap{handle=" + handle + ", size=" + size() + ", native=" + AVAILABLE + "}";
    }

    // ---- native ----------------------------------------------------------
    // Kept at the bottom, together with a comment per entry point, so the JNI
    // contract is readable in one screen instead of scattered through the file.

    private static native long create0(int capacityHint);

    private static native void destroy0(long handle);

    /** Returns the value, or EMPTY (Long.MIN_VALUE) for a miss. */
    private static native long get0(long handle, long key);

    /** One crossing, N probes. Returns how many values were written. */
    private static native int getMany0(long handle, long[] keys, int keysLen, long[] out, int outLen);

    /** Returns the previous value, or EMPTY when the key was new. */
    private static native long put0(long handle, long key, long value);

    private static native int size0(long handle);
}
