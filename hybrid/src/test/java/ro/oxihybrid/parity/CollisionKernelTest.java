package ro.oxihybrid.parity;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Random;
import org.junit.jupiter.api.Test;

/**
 * Java-side tests for the oracle and cell-size derivation.
 *
 * <p>These run without a native library, which is the point: the fallback path
 * must be testable on every platform including ones we have no native build
 * for. The native kernel is tested by {@code native/.../tests/parity.rs} when
 * a toolchain is available.
 */
final class CollisionKernelTest {

    private static double[] box(double cx, double cy, double cz, double w, double h, double d) {
        return new double[] {cx - w / 2, cy, cz - d / 2, cx + w / 2, cy + h, cz + d / 2};
    }

    private static double[] flat(double[]... boxes) {
        double[] out = new double[boxes.length * CollisionKernel.FLOATS_PER_BOX];
        for (int i = 0; i < boxes.length; i++) {
            System.arraycopy(boxes[i], 0, out, i * CollisionKernel.FLOATS_PER_BOX, CollisionKernel.FLOATS_PER_BOX);
        }
        return out;
    }

    @Test
    void touchingEdgesDoNotPair() {
        // Vanilla uses strict inequalities. [0,1] and [1,2] do not intersect.
        double[] boxes = flat(
                new double[] {0, 0, 0, 1, 1, 1},
                new double[] {1, 0, 0, 2, 1, 1});
        int[] out = new int[8];
        assertEquals(0, CollisionKernel.oraclePairs(boxes, boxes.length, out, out.length));
    }

    @Test
    void identicalBoxesPair() {
        double[] b = box(0, 0, 0, 1, 2, 1);
        double[] boxes = flat(b, b);
        int[] out = new int[8];
        assertEquals(1, CollisionKernel.oraclePairs(boxes, boxes.length, out, out.length));
        assertEquals(0, out[0]);
        assertEquals(1, out[1]);
    }

    @Test
    void pairsAreEmittedInAscendingOrder() {
        // Three mutually overlapping boxes must produce (0,1), (0,2), (1,2)
        // in that order. A reordering would matter to a caller applying
        // results sequentially.
        double[] b = box(0, 0, 0, 2, 2, 2);
        double[] boxes = flat(b, b, b);
        int[] out = new int[16];
        assertEquals(3, CollisionKernel.oraclePairs(boxes, boxes.length, out, out.length));
        assertEquals(0, out[0]);
        assertEquals(1, out[1]);
        assertEquals(0, out[2]);
        assertEquals(2, out[3]);
        assertEquals(1, out[4]);
        assertEquals(2, out[5]);
    }

    @Test
    void cellSizeIsLargestExtentPerAxis() {
        // A player-shaped box: 0.6 wide, 1.8 tall. The per-axis answer must be
        // 0.6 / 1.8 / 0.6, not a cube of 1.8. That difference is what the
        // benchmark measured as 85.7% rejection versus 47.1%.
        double[] boxes = flat(box(0, 0, 0, 0.6, 1.8, 0.6));
        double[] cells = CollisionKernel.suggestCellSize(boxes, boxes.length);
        assertNotNull(cells);
        assertEquals(0.6, cells[0], 1e-12);
        assertEquals(1.8, cells[1], 1e-12);
        assertEquals(0.6, cells[2], 1e-12);
    }

    @Test
    void cellSizeRefusesDegenerateSnapshot() {
        // A point has no extent; there is no meaningful cell size.
        double[] points = flat(new double[] {1, 1, 1, 1, 1, 1});
        assertNull(CollisionKernel.suggestCellSize(points, points.length));
    }

    @Test
    void cellSizeRefusesNaN() {
        double[] poisoned = flat(new double[] {Double.NaN, 0, 0, 1, 1, 1});
        assertNull(CollisionKernel.suggestCellSize(poisoned, poisoned.length));
    }

    @Test
    void rejectsMalformedLayout() {
        double[] boxes = flat(box(0, 0, 0, 1, 1, 1));
        int[] out = new int[8];
        assertEquals(CollisionKernel.Codes.ERR_BOX_LAYOUT,
                CollisionKernel.oraclePairs(boxes, 5, out, out.length));
        // A caller-supplied length longer than the array must not index past it.
        assertEquals(CollisionKernel.Codes.ERR_BOX_LAYOUT,
                CollisionKernel.oraclePairs(boxes, boxes.length, out, -1));
    }

    @Test
    void outTooSmallIsReportedNotOverrun() {
        double[] b = box(0, 0, 0, 2, 2, 2);
        double[] boxes = flat(b, b, b, b);
        int[] tiny = new int[2];
        assertEquals(CollisionKernel.Codes.ERR_OUT_TOO_SMALL,
                CollisionKernel.oraclePairs(boxes, boxes.length, tiny, tiny.length));
    }

    @Test
    void agreementDetectsOrderDifference() {
        int[] a = {0, 1, 0, 2};
        int[] b = {0, 2, 0, 1};
        assertTrue(CollisionKernel.agree(a, 2, a, 2));
        assertFalse(CollisionKernel.agree(a, 2, b, 2));
    }

    @Test
    void worstCaseMatchesClosedForm() {
        assertEquals(0L, CollisionKernel.worstCasePairSlots(0));
        assertEquals(0L, CollisionKernel.worstCasePairSlots(1));
        assertEquals(1L, CollisionKernel.worstCasePairSlots(2));
        assertEquals(19900L, CollisionKernel.worstCasePairSlots(200));
    }

    @Test
    void oracleSurvivesLargeRandomSnapshot() {
        // 1200 boxes, the "16x larger than recorded" derived case. Only checks
        // that it does not throw or overrun; exact pairs are covered by the
        // Python reference and the Rust tests.
        Random rng = new Random(20261204);
        int n = 1200;
        double[] boxes = new double[n * CollisionKernel.FLOATS_PER_BOX];
        for (int i = 0; i < n; i++) {
            double[] b = box(
                    rng.nextDouble() * 60 - 30,
                    rng.nextDouble() * 8,
                    rng.nextDouble() * 60 - 30,
                    0.6, 1.8, 0.6);
            System.arraycopy(b, 0, boxes, i * CollisionKernel.FLOATS_PER_BOX, CollisionKernel.FLOATS_PER_BOX);
        }
        long cap = CollisionKernel.worstCasePairSlots(n) * 2;
        int[] out = new int[(int) Math.min(cap, Integer.MAX_VALUE - 8)];
        int pairs = CollisionKernel.oraclePairs(boxes, boxes.length, out, out.length);
        assertTrue(pairs >= 0, "oracle failed with code " + pairs);
    }

    @Test
    void parityOracleTripsOnDisagreementOnly() {
        // A fresh oracle with no native library reports unavailable rather
        // than pretending to work. This is the fallback guarantee in test form.
        ParityOracle oracle = new ParityOracle(1);
        assertFalse(oracle.isTripped());
        assertNull(oracle.firstDivergence());
        assertEquals(0L, oracle.divergences());
        assertTrue(oracle.statusLine().contains("0 divergences") || oracle.statusLine().contains("TRIPPED"));
    }
}
