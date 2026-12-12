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

    /**
     * OFF, AND THIS IS THE POINT.
     *
     * <p>The hook rewrote every packet's Deflater to level 1. Level 1 compresses
     * faster than the JDK's default 6 -- less CPU per packet -- and produces
     * MORE BYTES per packet. On a server whose clients are on limited bandwidth
     * that is a bandwidth bug wearing a CPU optimisation's clothes: the bots
     * that joined and then got "socket closed by the server" were not kicked by
     * the tick, they were starved by the pipe.
     *
     * <p>It was also never measured. The counter said how many Deflaters it
     * built; nothing said whether the bytes on the wire went down or up. A
     * change to compression that is not measured against vanilla's own zlib
     * output is a change to the protocol the client has to decode.
     *
     * <p>Off by default. When it comes back it comes back with a byte count on
     * both sides of the comparison, not with a level constant and a hunch.
     */
    private static volatile boolean enabled = false;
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
                + (one == 0
                   ? (enabled
                      ? " -- THE MIXIN DID NOT APPLY, packets use the JDK default"
                      : " -- OFF BY DESIGN (CompressLevelHook.enabled == false), packets"
                        + " use the JDK default. The redirect IS applied; the body"
                        + " declines to change the level until a byte count exists")
                   : "");
    }

    static void resetForTest() {
        levelOne.set(0);
        passthrough.set(0);
        enabled = false;
    }
}
