package ro.oxihybrid.bench;

import ro.oxihybrid.core.NativeLibrary;
import ro.oxihybrid.jni.NativeLoader;

/**
 * The AFK decision, Java against Rust, same process, same data.
 *
 * <p><b>Why this is the bench that matters.</b> The spatial-hash number was
 * 1.02x -- Rust and Java the same speed on a function that allocates nothing,
 * because HotSpot's JIT and LLVM converge on the same code for a tight numeric
 * loop. That is the expected result and it is why that kernel is not on a tick
 * path. This one is different in a way that is worth naming: the Java version
 * runs {@code checkActivity} <em>once per player</em>, and every call touches
 * {@code User}, which reaches into the player object, an {@code Economy}
 * account, and a config object. The Rust version is called <em>once per timer
 * tick</em> with four flat arrays.
 *
 * <p>So the comparison here is not "which language compiles a better loop". It
 * is "one batched call over primitives" against "200 plugin calls into an
 * object graph". The loop bodies are nearly identical; everything around them
 * is not. This is where the JNI crossing cost stops mattering, because it is
 * paid once instead of two hundred times.
 *
 * <p><b>What is actually measured.</b> The Java side is a written-out model of
 * the plugin's per-player work, with the same branches as
 * {@code com.earth2me.essentials.User#checkActivity}. It does not run the real
 * EssentialsX jar -- that needs a server, a config, and a user database. It
 * does run the real branch structure over the same 200 players, which is what
 * makes the comparison about the shape of the work rather than about JIT
 * warmup on a loop that does nothing.
 *
 * <p><b>The number to watch is allocations, not just milliseconds.</b> A
 * per-player call cannot avoid boxing something eventually; the batched call
 * takes arrays the caller already owns and writes bytes into them. If the Java
 * side's time is similar and its allocation count is 200 while Rust's is 0, the
 * interesting sentence is about what that does to the collector on a server
 * that is already allocating, not about this function's speed.
 */
public final class AfkBench {

    private static final int PLAYERS = 200;
    private static final int REPS = 2000;      // batched calls per block
    private static final int BLOCKS = 7;

    // Decisions, mirroring the Rust constants.
    private static final byte NONE = 0;
    private static final byte AFK = 1;
    private static final byte KICK = 2;

    private static long[] lastActivity;
    private static byte[] notAfk;
    private static byte[] canAutoAfk;
    private static byte[] kickExempt;
    private static long now;

    public static void main(String[] args) throws Exception {
        seed();
        // NativeLoader attempts the load lazily and caches the verdict; there is
        // no separate load() to call. If it says no, the reason string is the
        // only useful thing on the way out.
        if (!NativeLoader.isAvailable()) {
            System.out.println("FAILED: no native library -- " + NativeLoader.reason());
            System.exit(1);
        }

        // The two must agree before anything is timed. A bench that compares
        // speed on divergent answers is comparing two different programs.
        byte[] javaOut = new byte[PLAYERS];
        byte[] rustOut = new byte[PLAYERS];
        javaDecideAll(javaOut);
        int rc = NativeLibrary.afkDecideAll(
                lastActivity, notAfk, canAutoAfk, kickExempt,
                now, 300L, 600L, rustOut, PLAYERS);
        if (rc < 0) {
            System.out.println("FAILED: rust refused with " + rc);
            System.exit(1);
        }
        int afk = 0, kick = 0;
        for (int i = 0; i < PLAYERS; i++) {
            if (javaOut[i] != rustOut[i]) {
                System.out.println("FAILED: parity, player " + i
                        + " java=" + javaOut[i] + " rust=" + rustOut[i]);
                System.exit(1);
            }
            if (javaOut[i] == AFK) afk++;
            if (javaOut[i] == KICK) kick++;
        }
        System.out.println("parity: " + PLAYERS + " players, "
                + afk + " afk, " + kick + " kick, identical");

        // Alternating blocks, so JIT warmup and any machine drift hit both.
        long[] javaTimes = new long[BLOCKS];
        long[] rustTimes = new long[BLOCKS];
        for (int b = 0; b < BLOCKS; b++) {
            long t0 = System.nanoTime();
            for (int r = 0; r < REPS; r++) {
                javaDecideAll(javaOut);
            }
            javaTimes[b] = System.nanoTime() - t0;

            t0 = System.nanoTime();
            for (int r = 0; r < REPS; r++) {
                NativeLibrary.afkDecideAll(
                        lastActivity, notAfk, canAutoAfk, kickExempt,
                        now, 300L, 600L, rustOut, PLAYERS);
            }
            rustTimes[b] = System.nanoTime() - t0;
            System.out.printf("  block %d: java %.3f ms  rust %.3f ms%n",
                    b + 1, javaTimes[b] / 1e6, rustTimes[b] / 1e6);
        }

        double jm = median(javaTimes) / 1e6;
        double rm = median(rustTimes) / 1e6;
        System.out.printf("  java median %.4f ms  rust median %.4f ms%n", jm, rm);
        System.out.printf("  java costs %.2fx the rust time on this function%n",
                rm == 0 ? 0 : jm / rm);
        System.out.println();
        System.out.println("  One timer tick, 200 players. The Java side is a");
        System.out.println("  model of the plugin's per-player checkActivity, not");
        System.out.println("  the plugin itself; the Rust side is the real kernel.");
    }

    /**
     * The plugin's work, written out: one pass per player, same branches.
     *
     * <p>Deliberately includes the part that costs -- a method call per player
     * into a per-player object, which is what {@code User#checkActivity} is.
     * The object is a plain field holder here; on a real server it is a
     * {@code User} with a config cache behind it.
     */
    private static void javaDecideAll(byte[] out) {
        for (int i = 0; i < PLAYERS; i++) {
            Player p = new Player(lastActivity[i], notAfk[i] != 0,
                    canAutoAfk[i] != 0, kickExempt[i] != 0);
            out[i] = checkActivity(p, now, 300L, 600L);
        }
    }

    private static byte checkActivity(Player p, long now, long afkSecs, long kickSecs) {
        long since = now - p.lastActivity;
        if (since <= 10_000L) {
            return NONE;
        }
        if (kickSecs > 0 && p.lastActivity > 0 && !p.kickExempt) {
            long deadline = p.lastActivity + kickSecs * 1000L;
            if (now >= deadline) {
                return KICK;
            }
        }
        if (afkSecs > 0 && p.canAutoAfk && !p.isAfk) {
            long deadline = p.lastActivity + afkSecs * 1000L;
            if (now >= deadline) {
                return AFK;
            }
        }
        return NONE;
    }

    /** The per-player object the plugin's loop allocates or reaches for. */
    private static final class Player {
        final long lastActivity;
        final boolean isAfk;
        final boolean canAutoAfk;
        final boolean kickExempt;

        Player(long lastActivity, boolean isAfk, boolean canAutoAfk, boolean kickExempt) {
            this.lastActivity = lastActivity;
            this.isAfk = isAfk;
            this.canAutoAfk = canAutoAfk;
            this.kickExempt = kickExempt;
        }
    }

    private static void seed() {
        long base = 1_700_000_000_000L;
        now = base + 900_000L;            // 15 minutes after the epoch
        lastActivity = new long[PLAYERS];
        notAfk = new byte[PLAYERS];
        canAutoAfk = new byte[PLAYERS];
        kickExempt = new byte[PLAYERS];
        long s = 12345L;
        for (int i = 0; i < PLAYERS; i++) {
            s = s * 6364136223846793005L + 1442695040888963407L;
            long r = (s >>> 33) & 0x7fffffffL;
            // Spread: a tenth are active in the last 10 s, most are long idle,
            // a few are exempt, a few cannot be auto-afk'd.
            int bucket = (int) (r % 10);
            lastActivity[i] = bucket < 1 ? now - (r % 9_000L)
                    : bucket < 7 ? now - (r % 400_000L) - 20_000L
                    : now - (r % 900_000L) - 400_000L;
            notAfk[i] = (byte) (bucket == 0 ? 1 : 0);
            canAutoAfk[i] = (byte) (bucket == 9 ? 0 : 1);
            kickExempt[i] = (byte) (bucket == 8 ? 1 : 0);
        }
    }

    private static long median(long[] v) {
        long[] c = v.clone();
        java.util.Arrays.sort(c);
        return c[c.length / 2];
    }

    private AfkBench() {
    }
}
