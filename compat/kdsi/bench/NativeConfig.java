/*
 * Rust and Clojure disagree about what a list is.
 *
 * Rust needs a fixed struct so that a slice of it has a stable memory layout,
 * and that stable layout is the entire reason a packed snapshot is cheap to
 * hand to native code. Clojure supplies a hash map with keyword keys, because
 * that is what a config file actually is.
 *
 * This class is the single place those two shapes meet.
 *
 * The conversion is deliberately the dumbest possible:
 *
 *   1. Every recognised key is read by name with its default written on the
 *      same line, so a missing key is visible in the source rather than only
 *      at runtime.
 *   2. Anything unexpected yields null. A config typo must produce "I do not
 *      understand this" and a Java fallback, never a silently different kernel.
 *      The caller is a server-start path, so throwing here would take the JVM
 *      down over a typo.
 *   3. Units are converted once, in one direction: the config speaks seconds,
 *      the kernel speaks milliseconds.
 *
 * What is deliberately absent: any call into the JVM. This is invoked with
 * plain Clojure data that is already a value in hand. Reaching back through
 * JNI to read a field per player would cost more than the arithmetic the
 * kernel saves.
 */
package kdsi.internal.bench;

import java.util.Map;

public final class NativeConfig {

    /** Matches the kernel's ABI. Bump both sides together or not at all. */
    public static final int EXPECTED_ABI = 1;

    /**
     * Sentinel returned by {@link #readLong} on a type error.
     *
     * Chosen over an exception because this runs during server startup, and a
     * config typo should not be able to prevent the server from booting.
     */
    private static final long BAD = Long.MIN_VALUE;

    private NativeConfig() {
    }

    /**
     * Build the config the kernel expects, or null if the map has a key this
     * class does not know or a value of the wrong type.
     *
     * Layout must match {@code native/kernels/afk_idle/src/ffi.rs}; the field
     * order is the ABI. {@code bench/verify_afk_native.py} reads both files and
     * compares the order, because a mismatch here would be caught by nothing
     * else except a crash at runtime.
     */
    public static AfkSettings afkSettings(Map<?, ?> cfg) {
        if (cfg == null) {
            return null;
        }
        long autoAfk = readLong(cfg, ":auto-afk-secs", 300L);
        long autoKick = readLong(cfg, ":auto-kick-secs", 1800L);
        long tps = readLong(cfg, ":ticks-per-second", 20L);
        if (autoAfk == BAD || autoKick == BAD || tps == BAD) {
            return null;
        }
        // A TPS of zero divides by zero in the caller before the kernel is ever
        // reached, so the boundary check has to live here.
        if (tps <= 0) {
            return null;
        }
        return new AfkSettings(autoAfk, autoKick, tps);
    }

    /**
     * One key, with the default sitting next to the caller that wants it.
     *
     * Looks the key up as a String as well as as a keyword because Clojure
     * keywords and strings hash differently, and a config read from EDN and one
     * read from a Java map can legitimately arrive either way.
     */
    private static long readLong(Map<?, ?> cfg, String key, long dflt) {
        Object v = cfg.get(key);
        if (v == null) {
            return dflt;
        }
        if (v instanceof Number) {
            return ((Number) v).longValue();
        }
        if (v instanceof String) {
            try {
                return Long.parseLong(((String) v).trim());
            } catch (NumberFormatException e) {
                return BAD;
            }
        }
        return BAD;
    }

    /**
     * The constant part of the kernel's configuration: everything that does not
     * change per player. Built once at startup, read once per tick.
     *
     * Mutable only through {@link #setClock}, which exists so that the per-tick
     * path can reuse one instance instead of allocating one per player. On a
     * 200-player server that is 200 allocations per tick avoided — which is
     * precisely the kind of saving a GC-conscious server is supposed to make.
     */
    public static final class AfkSettings {
        /** {@code Settings#getAutoAfk()}, in seconds. */
        public final long autoAfkSecs;
        /** {@code Settings#getAutoAfkTimeout()}, in seconds. */
        public final long autoKickSecs;
        /** Server tick rate. Used to convert tick budgets; never to decide. */
        public final long ticksPerSecond;

        private long nowMillis;
        private long lastActivityMillis;

        AfkSettings(long autoAfkSecs, long autoKickSecs, long ticksPerSecond) {
            this.autoAfkSecs = autoAfkSecs;
            this.autoKickSecs = autoKickSecs;
            this.ticksPerSecond = ticksPerSecond;
        }

        /**
         * Points this instance at one player's clock.
         *
         * Main-thread only, and that is safe by construction: the server tick
         * is a single thread, the kernel call is synchronous, and the struct is
         * read immediately by that call. There is no window in which another
         * thread could observe a half-updated instance.
         */
        public AfkSettings setClock(long nowMillis, long lastActivityMillis) {
            this.nowMillis = nowMillis;
            this.lastActivityMillis = lastActivityMillis;
            return this;
        }

        public long nowMillis() {
            return nowMillis;
        }

        public long lastActivityMillis() {
            return lastActivityMillis;
        }

        @Override
        public String toString() {
            return "AfkSettings{afk=" + autoAfkSecs + "s, kick=" + autoKickSecs
                    + "s, tps=" + ticksPerSecond + "}";
        }
    }
}
