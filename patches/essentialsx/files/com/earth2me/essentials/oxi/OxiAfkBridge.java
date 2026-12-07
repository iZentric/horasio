package com.earth2me.essentials.oxi;

import java.util.Optional;
import java.util.ServiceLoader;

/**
 * Optional native acceleration for EssentialsX's idle/auto-afk decision.
 *
 * <p>This class is a <strong>drop-in dependency</strong>: it compiles and runs
 * with nothing but the JDK and Bukkit on the classpath. On a normal Paper
 * server {@link #active()} is {@code false} from the first call onwards, and
 * {@code User#checkActivity} runs exactly as upstream wrote it.
 *
 * <p>Why the decision is batched rather than per-player: the whole point is to
 * remove work from {@code EssentialsTimer}, which walks the online list every
 * tick. A native call per player would cost more than the arithmetic it
 * replaces. So {@link #beginBatch}, {@link #offer}, {@link #finishBatch} collect
 * the inputs for one tick and resolve every player in a single call.
 *
 * <p>The invariant that makes this safe to bolt onto a running plugin: the
 * batch <em>never</em> decides more than upstream would. {@link #offer} mirrors
 * upstream's early returns exactly; if anything is uncertain — an unreadable
 * field, a missing setting, an exception from the native side — the player is
 * marked as "Java path" and the caller runs upstream's code for that player
 * only.
 *
 * <p>Concurrency: {@code EssentialsTimer} runs on the main thread and this
 * class is documented as main-thread-only. It uses one reusable buffer, so a
 * second tick cannot start before the first finishes; that is guaranteed by
 * Bukkit's scheduler, not by a lock, and {@link #offer} throws
 * {@link IllegalStateException} if the contract is ever broken rather than
 * corrupting the batch silently.
 */
public final class OxiAfkBridge {

    /** ABI this class was compiled against. */
    public static final int EXPECTED_ABI = 1;

    /**
     * Result codes. These mirror the kernel's bytes; the caller switches on
     * them and never on a boolean, because "no decision" and "Java must decide"
     * are different outcomes with different costs.
     */
    public static final byte NONE = 0;
    public static final byte SET_AFK = 1;
    public static final byte KICK = 2;
    /** Not decided natively; run upstream's code for this player. */
    public static final byte JAVA = 3;

    private static final boolean VERBOSE =
            Boolean.parseBoolean(System.getProperty("oxihybrid.verbose", "false"));

    private enum State { UNCHECKED, ENABLED, DISABLED }

    private static volatile State state = State.UNCHECKED;
    private static volatile OxiAfkKernel kernel;
    private static volatile String disabledReason;

    /** Grows to the high-water mark of the online count and stays there. */
    private long[] lastActivity = new long[64];
    private byte[] notAfk = new byte[64];
    private byte[] canAutoAfk = new byte[64];
    private byte[] kickExempt = new byte[64];
    private byte[] out = new byte[64];

    private int count;
    private boolean open;
    private long batchNow;

    private OxiAfkBridge() {
    }

    private static final OxiAfkBridge INSTANCE = new OxiAfkBridge();

    /** Main-thread-only singleton; there is exactly one timer. */
    public static OxiAfkBridge get() {
        return INSTANCE;
    }

    /** Provider SPI. OxiHybrid ships the implementation. */
    public interface OxiAfkKernel {
        int abiVersion();

        /**
         * Resolves every player in the batch.
         *
         * @return {@code 0} on success; negative on refusal, in which case the
         *         caller must treat all {@code out} entries as {@link #JAVA}.
         */
        int decideAll(long[] lastActivity, byte[] notAfk, byte[] canAutoAfk,
                      byte[] kickExempt, long now, long autoAfkSecs,
                      long autoKickSecs, byte[] out, int n);
    }

    public static boolean active() {
        return resolve();
    }

    private static boolean resolve() {
        if (state == State.ENABLED) {
            return true;
        }
        if (state == State.DISABLED) {
            return false;
        }
        synchronized (OxiAfkBridge.class) {
            if (state != State.UNCHECKED) {
                return state == State.ENABLED;
            }
            try {
                Optional<OxiAfkKernel> found = loadFirst();
                if (!found.isPresent()) {
                    disable("no provider on the service path");
                    return false;
                }
                OxiAfkKernel k = found.get();
                int abi = k.abiVersion();
                if (abi != EXPECTED_ABI) {
                    disable("ABI mismatch: provider " + abi + ", expected " + EXPECTED_ABI);
                    return false;
                }
                kernel = k;
                state = State.ENABLED;
                log("native afk kernel enabled (ABI " + abi + ")");
                return true;
            } catch (Throwable t) {
                disable(t.getClass().getSimpleName() + ": " + t.getMessage());
                return false;
            }
        }
    }

    private static Optional<OxiAfkKernel> loadFirst() {
        // 1. A provider published on the service path. This is the clean way and
        //    it stays, so a third party can ship one.
        for (OxiAfkKernel k : ServiceLoader.load(OxiAfkKernel.class,
                OxiAfkBridge.class.getClassLoader())) {
            return Optional.of(k);
        }
        // 2. The OxiHybrid mod, by name.
        //
        //    ServiceLoader cannot serve this one: it instantiates the class it
        //    finds and casts it to OxiAfkKernel, so the provider would have to
        //    *implement* this interface at compile time -- and the mod must also
        //    load on servers that have never heard of EssentialsX, where naming
        //    this interface would make it fail to link.
        //
        //    So the mod builds a java.lang.reflect.Proxy at runtime instead, and
        //    we ask it for that proxy here. The cast is safe because the plugin
        //    is the side that has the interface.
        try {
            Class<?> provider = Class.forName("ro.oxihybrid.core.essentials.EssentialsAfkProvider",
                    false, OxiAfkBridge.class.getClassLoader());
            Object made = provider.getMethod("create").invoke(null);
            if (made instanceof OxiAfkKernel) {
                return Optional.of((OxiAfkKernel) made);
            }
            if (made == null) {
                log("OxiHybrid is present but declined to provide a kernel");
            }
        } catch (ClassNotFoundException expectedOnPaper) {
            // No OxiHybrid mod on this server. That is the normal case.
        } catch (Throwable t) {
            log("OxiHybrid provider threw: " + t.getClass().getSimpleName() + ": " + t.getMessage());
        }
        return Optional.empty();
    }

    private static void disable(String why) {
        disabledReason = why;
        state = State.DISABLED;
        log("native afk kernel disabled: " + why + " — falling back to Java");
    }

    private static void log(String msg) {
        if (VERBOSE) {
            System.out.println("[OxiHybrid/EssentialsX] " + msg);
        }
    }

    public static String disabledReason() {
        return disabledReason;
    }

    // ---- batch API ---------------------------------------------------------

    /**
     * Starts a batch for one timer tick.
     *
     * @param now the single {@code System.currentTimeMillis()} sample for this
     *            tick. Upstream samples inside each player's check, so two
     *            players 3 ms apart could get different answers at a boundary;
     *            sampling once is what makes the batch equivalent rather than
     *            merely close.
     * @return {@code false} if the native path is off, in which case the caller
     *         must not call {@link #offer} or {@link #finishBatch}.
     */
    public boolean beginBatch(int expected, long now) {
        if (!active()) {
            return false;
        }
        if (open) {
            throw new IllegalStateException(
                    "beginBatch while a batch is open — the timer is not main-thread-serialised");
        }
        ensureCapacity(expected);
        count = 0;
        batchNow = now;
        open = true;
        return true;
    }

    /**
     * Adds one player, mirroring upstream's early returns.
     *
     * <p>Returns the player's index in this batch, or {@code -1} when the
     * native path will not decide this player and the caller must run
     * upstream's code for them. {@code -1} is returned for the common case —
     * a player inside the 10 s grace period, whose check upstream returns from
     * immediately — and for any case where this class is not certain it can
     * reproduce upstream exactly.
     */
    public int offer(long lastActivityMs, boolean isNotAfk, boolean canAutoAfk,
                     boolean kickExempt) {
        if (!open) {
            throw new IllegalStateException("offer outside a batch");
        }
        // Upstream: `if (now - lastActivity <= 10000) return;`
        // Reproduced with the same operator, because `<=` versus `<` here is a
        // one-millisecond window that a busy server does hit.
        if (batchNow - lastActivityMs <= 10_000L) {
            return -1;
        }
        ensureCapacity(count + 1);
        // `this.` is not style here, it is the bug: the parameters are named
        // after the fields they fill, so `canAutoAfk[count] = ... canAutoAfk`
        // reads as indexing a boolean. javac says "array required, but boolean
        // found" and the file does not build -- which it had not, ever, because
        // until now nothing compiled this file against the real plugin.
        this.lastActivity[count] = lastActivityMs;
        this.notAfk[count] = (byte) (isNotAfk ? 1 : 0);
        this.canAutoAfk[count] = (byte) (canAutoAfk ? 1 : 0);
        this.kickExempt[count] = (byte) (kickExempt ? 1 : 0);
        return count++;
    }

    /**
     * Resolves the batch.
     *
     * @param autoAfkSecs  {@code Settings#getAutoAfk()}
     * @param autoKickSecs {@code Settings#getAutoAfkTimeout()}
     * @return the decisions, index-for-index with what {@link #offer} returned,
     *         or {@code null} if the batch was refused. A {@code null} return
     *         means every player uses the Java path; it is not an error and
     *         must not be logged as one, because it is also what a server
     *         without OxiHybrid produces on its first and only attempt.
     */
    public byte[] finishBatch(long autoAfkSecs, long autoKickSecs) {
        if (!open) {
            throw new IllegalStateException("finishBatch without a batch");
        }
        open = false;
        if (count == 0) {
            return null;
        }
        try {
            int rc = kernel.decideAll(lastActivity, notAfk, canAutoAfk, kickExempt,
                    batchNow, autoAfkSecs, autoKickSecs, out, count);
            if (rc != 0) {
                disable("decideAll returned " + rc);
                return null;
            }
            final byte[] view = new byte[count];
            System.arraycopy(out, 0, view, 0, count);
            return view;
        } catch (Throwable t) {
            disable(t.getClass().getSimpleName() + ": " + t.getMessage());
            return null;
        }
    }

    /** Players offered to this batch so far. */
    public int size() {
        return count;
    }

    private void ensureCapacity(int need) {
        if (need <= lastActivity.length) {
            return;
        }
        int cap = lastActivity.length;
        while (cap < need) {
            cap *= 2;
        }
        lastActivity = new long[cap];
        notAfk = new byte[cap];
        canAutoAfk = new byte[cap];
        kickExempt = new byte[cap];
        out = new byte[cap];
    }
}
