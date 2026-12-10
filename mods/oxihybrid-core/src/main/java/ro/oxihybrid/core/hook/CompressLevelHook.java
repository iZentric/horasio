package ro.oxihybrid.core.hook;

import java.util.concurrent.atomic.AtomicLong;
import java.util.zip.Deflater;

/**
 * Which compression level the server's outgoing streams are actually built at.
 *
 * <p>One number decides whether {@code NetworkCompressMixin} did anything: how
 * many Deflaters were created at level 1 instead of the level the caller asked
 * for. A mixin that fails to apply and a mixin that applies both look identical
 * from the console, and this project has already spent a day on that class of
 * invisibility -- so the count is printed at shutdown next to the collision
 * sweeps.
 *
 * <p>{@link #LEVEL} is 1 because that is the level PacketFixer and Velocity
 * document as the CPU/bandwidth trade a busy server wants. It is a constant, not
 * a config: a config file is a second thing that can be wrong on someone else's
 * machine.
 */
public final class CompressLevelHook {

    /** zlib's fastest setting. Level 6 is the JDK default, level 9 the smallest. */
    public static final int LEVEL = 1;

    private static volatile boolean enabled = true;
    private static final AtomicLong levelOne = new AtomicLong();
    private static final AtomicLong passthrough = new AtomicLong();

    private CompressLevelHook() {
    }

    /**
     * Build the Deflater the server will compress every packet with.
     *
     * @param requested the level the vanilla call site asked for
     * @param nowrap    the zlib header flag, passed through untouched
     */
    public static Deflater deflater(int requested, boolean nowrap) {
        if (!enabled) {
            passthrough.incrementAndGet();
            return new Deflater(requested, nowrap);
        }
        levelOne.incrementAndGet();
        return new Deflater(LEVEL, nowrap);
    }

    /** Test seam, and the switch a future config would flip. */
    public static void setEnabled(boolean on) {
        enabled = on;
    }

    public static long levelOneCount() {
        return levelOne.get();
    }

    public static String summary() {
        final long one = levelOne.get();
        final long pass = passthrough.get();
        return "packet compression level: " + one + " Deflater(s) at level " + LEVEL
                + ", " + pass + " left at the requested level"
                + (one == 0 ? " -- THE MIXIN DID NOT APPLY, packets use the JDK default" : "");
    }

    static void resetForTest() {
        levelOne.set(0);
        passthrough.set(0);
        enabled = true;
    }
}
