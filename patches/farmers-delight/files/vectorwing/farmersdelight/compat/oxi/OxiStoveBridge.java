package vectorwing.farmersdelight.compat.oxi;

import java.util.Optional;
import java.util.ServiceLoader;

/**
 * Optional bridge from Farmer's Delight to the OxiHybrid native kernels.
 *
 * <p>Everything here is written so that the mod still builds and runs against
 * <em>nothing but Farmer's Delight</em>. There is no compile-time dependency on
 * OxiHybrid, no reflection into another mod's classes, no service file that has
 * to exist. The lookup is a {@link ServiceLoader} call in a static initialiser;
 * on a pure Forge server it returns no providers and {@link #active()} stays
 * {@code false} for the lifetime of the process.
 *
 * <p>The contract, in one line: <strong>if any doubt, return
 * {@link Optional#empty()} and the caller runs the original Java.</strong>
 *
 * <p>Three failure modes are covered, and they are the only three this class
 * has to care about:
 *
 * <ol>
 *   <li>The service is absent (pure Forge, or OxiHybrid's jar removed). The
 *       loader returns zero providers on the first call, we cache that, and
 *       never look again.</li>
 *   <li>The service is present but its ABI does not match what this class was
 *       compiled against. {@link OxiStoveKernel#abiVersion()} returns a number;
 *       a mismatch disables the bridge with one log line instead of throwing
 *       from inside a ticking tile entity.</li>
 *   <li>Any {@link Throwable} from the bridge, including
 *       {@link UnsatisfiedLinkError} when the shared library fails to load.
 *       Caught once, bridge disabled permanently, tile entity keeps ticking in
 *       Java.</li>
 * </ol>
 *
 * <p>Note the deliberate absence of a retry. A tile entity that retried a
 * failing native call every tick would turn one broken {@code .so} into a
 * permanent 20 Hz exception source, which is worse than the slowness the kernel
 * was meant to fix.
 */
public final class OxiStoveBridge {

    /** The ABI this class was compiled against. Bump both sides together. */
    public static final int EXPECTED_ABI = 1;

    private static final boolean VERBOSE =
            Boolean.parseBoolean(System.getProperty("oxihybrid.verbose", "false"));

    private enum State { UNCHECKED, ENABLED, DISABLED }

    private static volatile State state = State.UNCHECKED;
    private static volatile OxiStoveKernel kernel;
    private static volatile String disabledReason;

    private OxiStoveBridge() {
    }

    /**
     * Provider interface. OxiHybrid ships an implementation; nothing else does.
     *
     * <p>Arrays are {@code int[]} and {@code byte[]} rather than slices because
     * that is what the JNI code pins, and allocating a view per tick would cost
     * more than the kernel saves.
     */
    public interface OxiStoveKernel {
        /** Returns {@link #EXPECTED_ABI} when compatible. */
        int abiVersion();

        /**
         * One lit-stove tick, in place.
         *
         * @return 0 on success, a negative code on refusal. On any non-zero
         *         return the caller MUST treat the arrays as unspecified and
         *         run the Java path.
         */
        int cookStep(int[] times, int[] totals, byte[] occupied, byte[] ready, int n);

        /** One unlit-stove cooling tick, in place. Same return contract. */
        int coolStep(int[] times, int[] totals, int n);
    }

    /** True when the native path is known-good and may be called. */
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
        synchronized (OxiStoveBridge.class) {
            if (state != State.UNCHECKED) {
                return state == State.ENABLED;
            }
            try {
                Optional<OxiStoveKernel> found = loadFirst();
                if (!found.isPresent()) {
                    disable("no provider on the service path");
                    return false;
                }
                OxiStoveKernel k = found.get();
                int abi = k.abiVersion();
                if (abi != EXPECTED_ABI) {
                    disable("ABI mismatch: provider " + abi + ", expected " + EXPECTED_ABI);
                    return false;
                }
                kernel = k;
                state = State.ENABLED;
                if (VERBOSE) {
                    System.out.println("[OxiHybrid/FD] native stove kernel enabled (ABI " + abi + ")");
                }
                return true;
            } catch (Throwable t) {
                // Catch Throwable, not Exception: UnsatisfiedLinkError is an
                // Error and is exactly the case this guard exists for.
                disable(t.getClass().getSimpleName() + ": " + t.getMessage());
                return false;
            }
        }
    }

    private static Optional<OxiStoveKernel> loadFirst() {
        for (OxiStoveKernel k : ServiceLoader.load(OxiStoveKernel.class, OxiStoveBridge.class.getClassLoader())) {
            return Optional.of(k);
        }
        return Optional.empty();
    }

    private static void disable(String why) {
        disabledReason = why;
        state = State.DISABLED;
        log("native stove kernel disabled: " + why + " — falling back to Java");
    }

    /**
     * Writes one line to {@code System.out}.
     *
     * <p>Deliberately not the mod's logger: this class can be reached from a
     * tile entity's field initialiser, i.e. before Farmer's Delight's logger
     * exists, and a null dereference here would be reported as a Farmer's
     * Delight crash rather than as our problem.
     */
    private static void log(String msg) {
        if (VERBOSE) {
            System.out.println("[OxiHybrid/FD] " + msg);
        }
    }

    /** Why the bridge is off, or {@code null} if it is on or never checked. */
    public static String disabledReason() {
        return disabledReason;
    }

    // ---- convenience wrappers: null-safe, never throw -----------------------

    /**
     * Calls the kernel if it is active. Returns {@code false} when the caller
     * must run the Java path, which includes every failure mode above.
     */
    public static boolean cookStep(int[] times, int[] totals, byte[] occupied, byte[] ready, int n) {
        if (!active()) {
            return false;
        }
        try {
            return kernel.cookStep(times, totals, occupied, ready, n) == 0;
        } catch (Throwable t) {
            disable(t.getClass().getSimpleName() + ": " + t.getMessage());
            return false;
        }
    }

    /** Cooling counterpart. See {@link #cookStep}. */
    public static boolean coolStep(int[] times, int[] totals, int n) {
        if (!active()) {
            return false;
        }
        try {
            return kernel.coolStep(times, totals, n) == 0;
        } catch (Throwable t) {
            disable(t.getClass().getSimpleName() + ": " + t.getMessage());
            return false;
        }
    }
}
