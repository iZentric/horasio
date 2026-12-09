package ro.oxihybrid.parity;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Random;
import org.junit.jupiter.api.Test;

/**
 * What the seam must never do: claim to be native while running Java.
 *
 * <p>The failure this guards is not a wrong number. It is a right number from
 * the wrong place, printed under the word "rust". That happened here: every
 * with-rust row in the table matched the stock row because nothing called the
 * kernel, and the table said "no measurable difference" about a kernel that
 * had never been entered. A test that only checks the pairs are correct would
 * have passed that whole time.
 *
 * <p>So these tests check the counters as carefully as the results: whichever
 * path ran, exactly one of {@code nativeCalls}/{@code fallbackCalls} moved.
 */
final class PairSeamTest {

    /** Two boxes that overlap, in the kernel's layout: 6 doubles per box. */
    private static double[] overlapping() {
        // box 0: x 0..1,  y 0..1,  z 0..1
        // box 1: x 0.5..1.5, y 0.5..1.5, z 0.5..1.5  -> intersects
        return new double[] {
            0.0, 0.0, 0.0, 1.0, 1.0, 1.0,
            0.5, 0.5, 0.5, 1.5, 1.5, 1.5,
        };
    }

    /** Two boxes far apart: no pair. */
    private static double[] disjoint() {
        return new double[] {
            0.0, 0.0, 0.0, 1.0, 1.0, 1.0,
            100.0, 100.0, 100.0, 101.0, 101.0, 101.0,
        };
    }

    @Test
    void overlappingBoxesProduceOnePair() {
        int[] out = new int[16];
        int n = PairSeam.pairs(overlapping(), 12, out, out.length);
        assertEquals(1, n, "two overlapping boxes are one pair");
        assertEquals(0, out[0]);
        assertEquals(1, out[1]);
    }

    @Test
    void disjointBoxesProduceNone() {
        int[] out = new int[16];
        assertEquals(0, PairSeam.pairs(disjoint(), 12, out, out.length));
    }

    @Test
    void theSeamAgreesWithTheOracleOnRandomInput() {
        // The seam is allowed to be native or Java; it is not allowed to be
        // different from the oracle either way. Randomised so a lucky layout
        // cannot hide an indexing disagreement.
        Random rnd = new Random(20260808L);
        for (int trial = 0; trial < 200; trial++) {
            int count = 2 + rnd.nextInt(18);
            double[] boxes = new double[count * CollisionKernel.FLOATS_PER_BOX];
            for (int i = 0; i < count; i++) {
                double x = rnd.nextDouble() * 20 - 10;
                double y = rnd.nextDouble() * 20 - 10;
                double z = rnd.nextDouble() * 20 - 10;
                int b = i * CollisionKernel.FLOATS_PER_BOX;
                boxes[b] = x;
                boxes[b + 1] = y;
                boxes[b + 2] = z;
                boxes[b + 3] = x + rnd.nextDouble() * 3;
                boxes[b + 4] = y + rnd.nextDouble() * 3;
                boxes[b + 5] = z + rnd.nextDouble() * 3;
            }
            int slots = (int) CollisionKernel.worstCasePairSlots(count) * 2 + 2;
            int[] viaSeam = new int[slots];
            int[] viaOracle = new int[slots];
            int nSeam = PairSeam.pairs(boxes, boxes.length, viaSeam, slots);
            int nOracle = CollisionKernel.oraclePairs(boxes, boxes.length, viaOracle, slots);
            assertEquals(nOracle, nSeam,
                    "trial " + trial + ": seam and oracle disagree on the count");
            assertTrue(CollisionKernel.agree(viaOracle, nOracle, viaSeam, nSeam),
                    "trial " + trial + ": seam and oracle disagree on the pairs");
        }
    }

    @Test
    void aCallIsCountedAsExactlyOneOfNativeOrFallback() {
        // THIS IS THE TEST THAT WOULD HAVE CAUGHT THE DEAD KERNEL. A rust row
        // is only a rust row if nativeCalls moved; a stock row is only stock
        // if nativeCalls did not. A seam that quietly fell back forever would
        // fail here on the native side and be caught, instead of printing a
        // plausible tick time under the wrong label.
        long nativeBefore = PairSeam.nativeCalls();
        long fallbackBefore = PairSeam.fallbackCalls();

        int[] out = new int[16];
        PairSeam.pairs(overlapping(), 12, out, out.length);

        long nativeAfter = PairSeam.nativeCalls();
        long fallbackAfter = PairSeam.fallbackCalls();
        long nativeDelta = nativeAfter - nativeBefore;
        long fallbackDelta = fallbackAfter - fallbackBefore;

        assertEquals(1, nativeDelta + fallbackDelta,
                "one call must be counted exactly once");
        if (PairSeam.nativeActive()) {
            assertEquals(1, nativeDelta, "the seam said native; it must have gone native");
            assertEquals(0, fallbackDelta);
        } else {
            assertEquals(0, nativeDelta, "the seam said Java; it must not have gone native");
            assertEquals(1, fallbackDelta);
        }
    }

    @Test
    void aDeclinedInputFallsBackInsteadOfFailing() {
        // A layout the kernel cannot accept (fewer doubles than one box) must
        // come back as an error code from the Java path, not as a crash and not
        // as a zero that reads like "no pairs".
        int[] out = new int[16];
        int rc = PairSeam.pairs(new double[] {1.0, 2.0}, 2, out, out.length);
        assertTrue(rc < 0, "a bad layout must be an error code, got " + rc);
    }

    @Test
    void describeSaysWhichPathIsLive() {
        String line = PairSeam.describe();
        assertTrue(line.contains("Rust") || line.contains("Java"),
                "the boot line must name the path: " + line);
        if (!PairSeam.nativeActive()) {
            assertFalse(line.contains("apeluri native 1"),
                    "a disabled kernel must not claim calls: " + line);
            assertNotEquals("", line);
        }
    }
}
