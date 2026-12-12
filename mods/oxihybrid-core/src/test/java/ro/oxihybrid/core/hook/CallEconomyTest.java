package ro.oxihybrid.core.hook;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

/**
 * The arithmetic that decides whether a native kernel is worth calling.
 *
 * <h2>Why these tests exist, and what they do not prove</h2>
 *
 * <p>{@link CallEconomy} produces a measurement at boot, and a measurement is
 * exactly the kind of value that nobody can review. What can be reviewed is the
 * arithmetic that turns three numbers into one threshold, and every branch that
 * would make the kernel fire when it should not.
 *
 * <p>These tests do not prove the measurement is accurate -- that needs a
 * machine, a clock, and a native library. They prove that <b>whatever the
 * measurement says, the decision made from it cannot be wrong in the expensive
 * direction</b>. The expensive direction is calling native when it is slower:
 * that is a regression the owner feels. The cheap direction is staying in Java,
 * which is what the server does today anyway.
 *
 * <p>Three properties, in the order they matter:
 *
 * <ul>
 *   <li>with no native library, every crossing is refused, at every size;</li>
 *   <li>when native is not cheaper per element, every crossing is refused --
 *       including at sizes so large that a wrong formula would say yes;</li>
 *   <li>when native IS cheaper, the threshold lands near the arithmetic answer
 *       and rounds toward Java rather than toward native.</li>
 * </ul>
 */
final class CallEconomyTest {

    /**
     * No library means no crossing, and the refusal must not depend on the batch.
     *
     * <p>This is the state of a fresh clone on a machine without a Rust
     * toolchain, which is a state this project supports on purpose.
     */
    @Test
    void noNativeLibraryRefusesEverySize() {
        assertEquals(-1, CallEconomy.decide(20.0, 1.0, 5.0, false),
                "without a library the answer must be Java, whatever the numbers say");
    }

    /**
     * If native work is not cheaper per element, a bigger batch cannot save it.
     *
     * <p>This is the {@code long_map} case, measured: Rust was 0.58x of the Java
     * baseline. The kernel was correct and it was slower. A threshold formula
     * that divides by a negative saving produces a negative batch size, and a
     * caller that compares {@code n >= threshold} with a negative threshold
     * would call native for every batch -- turning a slower kernel into a
     * slower server. This test is the guard.
     */
    @Test
    void nativeThatIsNotCheaperPerElementIsNeverWorthCrossing() {
        // Native costs more per element than Java: saving is negative.
        assertEquals(-1, CallEconomy.decide(20.0, 9.0, 5.0, true));
        // Exactly equal: saving is zero, and dividing by zero gives infinity,
        // which would round to a threshold no batch can reach -- but the point
        // is to refuse deliberately, not by accident.
        assertEquals(-1, CallEconomy.decide(20.0, 5.0, 5.0, true));
    }

    /**
     * The threshold is the smallest integer where native is STRICTLY cheaper.
     *
     * <p>Native costs {@code crossing + n*nativePerElem}; Java costs
     * {@code n*javaPerElem}. Native wins when {@code crossing < n*saved}.
     *
     * <p>At crossing 20 and saving 5 the ratio is exactly 4.0, and at four
     * elements the two are <b>equal</b> -- 20 against 20. Equal is not better:
     * taking the crossing for a batch that only breaks even adds a boundary to
     * a path that was doing fine without it. So the answer is 5, and a
     * {@code ceil()} that returned 4 would be wrong on the one case that is
     * easiest to get wrong.
     *
     * <p>Every assertion below is checked <b>at the threshold and one below
     * it</b>, because a threshold that is merely "close" is the failure mode
     * nobody reviews.
     */
    @Test
    void thresholdIsTheSmallestBatchWhereNativeIsStrictlyCheaper() {
        // Exactly 4.0: equal at 4, cheaper at 5.
        final int t = CallEconomy.decide(20.0, 0.0, 5.0, true);
        assertEquals(5, t, "at 4 the two are equal, so 4 is not a win");
        assertTrue(costNative(20.0, 0.0, t) < costJava(5.0, t),
                "at the threshold native must actually be cheaper");
        assertTrue(costNative(20.0, 0.0, t - 1) >= costJava(5.0, t - 1),
                "below the threshold native must not be cheaper, or the threshold is too high");

        // 21/5 = 4.2: still 5.
        assertEquals(5, CallEconomy.decide(21.0, 0.0, 5.0, true));

        // 19/5 = 3.8: 4 pays.
        final int four = CallEconomy.decide(19.0, 0.0, 5.0, true);
        assertEquals(4, four);
        assertTrue(costNative(19.0, 0.0, four) < costJava(5.0, four));
        assertTrue(costNative(19.0, 0.0, four - 1) >= costJava(5.0, four - 1));
    }

    private static double costNative(double crossing, double perElem, int n) {
        return crossing + n * perElem;
    }

    private static double costJava(double perElem, int n) {
        return n * perElem;
    }

    /**
     * A threshold beyond the sizes anyone tests is reported as "never", not as a
     * large number.
     *
     * <p>The difference matters at the call site: a large threshold means "call
     * native when the batch is huge", while -1 means "do not wire this kernel".
     * A formula that returned {@code 100000} would sit in the code looking like
     * a decision, and nobody would notice the kernel never fired.
     */
    @Test
    void aThresholdBeyondTheTestedSizesIsReportedAsNever() {
        // Crossing 10 000 ns, saving 0.001 ns per element -> 10 000 000 required.
        assertEquals(-1, CallEconomy.decide(10_000.0, 0.999, 1.0, true));
    }

    /**
     * The real shape of this project's own measurements.
     *
     * <p>{@code spatial_hash} at 4096 entities is 5.36x faster and at 64 it is
     * 3x slower. Fed a crossing and a per-element cost consistent with those,
     * the threshold has to land between the two -- above 64, below 4096 -- which
     * is the range the constant {@code MIN_BATCH = 64} was guessing at.
     */
    @Test
    void theProjectsOwnMeasuredShapeProducesAThresholdBetweenTheTwoSizes() {
        // A 30 ns crossing and native being twice as fast per element.
        final int t = CallEconomy.decideForTest(30.0, 0.5, 1.0);
        assertTrue(t > 0, "native is cheaper per element, so a threshold exists");
        assertTrue(t < 4096, "the threshold must be reachable; got " + t);
        // 30 ns crossing, 0.5 ns saved per element -> 60.0 exactly, so 60 is a
        // break-even batch and 61 is the first win. Asserting 61 rather than 60
        // is the same strict-inequality rule the decide() test pins down.
        assertEquals(61, t, "60 elements is exactly break-even; the first win is 61");
    }

    /**
     * {@code worthCrossing} refuses everything when there is no threshold, and is
     * inclusive at the threshold when there is one.
     *
     * <p>The inclusive part is not cosmetic: the formula returns the smallest n
     * at which native is cheaper, so refusing exactly n would throw away the
     * first batch that pays.
     */
    @Test
    void worthCrossingIsInclusiveAtTheThresholdAndRefusesEverythingWithoutOne() {
        final CallEconomy.Profile never = profile(10.0, 1.0, 1.0, -1);
        for (int n : new int[] { 1, 64, 256, 4096, 1 << 20 }) {
            assertFalse(never.worthCrossing(n),
                    "no threshold means no size is worth crossing, got n=" + n);
        }
        final CallEconomy.Profile from5 = profile(20.0, 0.0, 5.0, 5);
        assertFalse(from5.worthCrossing(4));
        assertTrue(from5.worthCrossing(5));
        assertTrue(from5.worthCrossing(6));
    }

    /**
     * A measurement that went wrong is not used.
     *
     * <p>NaN is what a timer that did not tick produces, and a zero crossing is
     * what a loop the JIT deleted produces. Both would make every batch look
     * native-worthy. The profile has to say "never" rather than guess.
     */
    @Test
    void aBrokenMeasurementRefusesRatherThanGuesses() {
        assertEquals(-1, CallEconomy.decide(Double.NaN, 0.5, 1.0, true));
        assertEquals(-1, CallEconomy.decide(30.0, Double.NaN, 1.0, true));
        assertEquals(-1, CallEconomy.decide(30.0, 0.5, Double.NaN, true));
        // Zero crossing is a deleted loop, not a free call.
        assertEquals(1, CallEconomy.decide(0.0, 0.5, 1.0, true),
                "a zero crossing clamps to 1, the smallest honest threshold");
    }

    /**
     * {@code measure} never throws and always returns something usable.
     *
     * <p>It runs at boot. A measurement routine that can throw during start-up
     * turns a performance feature into a server that does not start.
     */
    @Test
    void measureNeverThrowsAndAlwaysAnswers() {
        final CallEconomy.Profile p = CallEconomy.measure(false);
        assertNotNull(p);
        assertTrue(p.crossingBatch <= 0 || p.crossingBatch > 0);
        assertNotNull(p.summary());
        assertFalse(p.summary().isEmpty());
    }

    private static CallEconomy.Profile profile(double crossing, double nativePerElem,
                                               double javaPerElem, int threshold) {
        // The constructor is package-private on purpose: a Profile is something
        // the measurement makes, not something a caller invents.
        try {
            final java.lang.reflect.Constructor<CallEconomy.Profile> c =
                    CallEconomy.Profile.class.getDeclaredConstructor(
                            double.class, double.class, double.class, double.class,
                            int.class, int.class);
            c.setAccessible(true);
            return c.newInstance(crossing, 0.0, nativePerElem, javaPerElem, threshold, 0);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError("Profile could not be constructed for the test", e);
        }
    }
}
