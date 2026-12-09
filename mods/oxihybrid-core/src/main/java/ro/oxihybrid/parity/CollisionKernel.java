package ro.oxihybrid.parity;

import java.util.Objects;

/**
 * The Java implementation of the collision-pair kernel, and the parity oracle
 * that guards the native one.
 *
 * <p>This class holds three things that must stay consistent with the Rust:
 * the pair ordering contract, the cell-size derivation, and the rejection
 * test. Any divergence between this file and
 * {@code native/kernels/spatial_hash/src/lib.rs} is a bug in whichever one
 * changed last.
 *
 * <p>The oracle design: {@link #oraclePairs} is the reference. The native
 * kernel is checked against it on a sampled share of real ticks, not on every
 * tick, because running both every tick would erase the gain being measured.
 * When a divergence is seen, {@link ParityOracle} counts it and trips a
 * disable flag; it does not silently continue.
 */
public final class CollisionKernel {

    /** Floats per box, matching {@code AxisAlignedBB} field order. */
    public static final int FLOATS_PER_BOX = 6;

    private CollisionKernel() {
    }

    /**
     * Reference implementation. Pairs are emitted in ascending {@code (i, j)}
     * order, exactly as the native kernel emits them.
     *
     * <p>Deliberately the naive loop. It is the oracle; if it were clever it
     * could share a bug with the thing it is checking.
     *
     * @return number of pairs written, or a negative error code
     */
    public static int oraclePairs(double[] boxes, int boxesLen, int[] out, int outLen) {
        if (!layoutOk(boxesLen, outLen) || boxes.length < boxesLen || out.length < outLen) {
            return Codes.ERR_BOX_LAYOUT;
        }
        int count = boxesLen / FLOATS_PER_BOX;
        int w = 0;
        for (int i = 0; i < count; i++) {
            int bi = i * FLOATS_PER_BOX;
            for (int j = i + 1; j < count; j++) {
                int bj = j * FLOATS_PER_BOX;
                if (intersects(boxes, bi, bj)) {
                    if (w + 1 >= outLen) {
                        return Codes.ERR_OUT_TOO_SMALL;
                    }
                    out[w] = i;
                    out[w + 1] = j;
                    w += 2;
                }
            }
        }
        return w / 2;
    }

    /**
     * Vanilla {@code AxisAlignedBB.intersects} on two flat boxes.
     *
     * <p>The argument order is preserved as written. In exact arithmetic the
     * comparison is symmetric, but in floating point, {@code a < b} and
     * {@code b > a} are the same test, while swapping which operand supplies
     * which half is not automatically safe to reason about. Keeping the
     * vanilla order removes the question.
     */
    public static boolean intersects(double[] b, int ai, int bi) {
        return b[ai] < b[bi + 3]
                && b[ai + 3] > b[bi]
                && b[ai + 1] < b[bi + 4]
                && b[ai + 4] > b[bi + 1]
                && b[ai + 2] < b[bi + 5]
                && b[ai + 5] > b[bi + 2];
    }

    /**
     * Per-axis cell size: the largest extent on each axis.
     *
     * @return {@code {minX, minY, minZ, maxX, maxY, maxZ}}-independent triple
     *         {@code {cellX, cellY, cellZ}}, or {@code null} when the snapshot
     *         has no usable extent
     */
    public static double[] suggestCellSize(double[] boxes, int boxesLen) {
        if (boxesLen <= 0 || boxesLen % FLOATS_PER_BOX != 0 || boxes.length < boxesLen) {
            return null;
        }
        int count = boxesLen / FLOATS_PER_BOX;
        double ex = 0.0;
        double ey = 0.0;
        double ez = 0.0;
        for (int i = 0; i < count; i++) {
            int b = i * FLOATS_PER_BOX;
            double dx = boxes[b + 3] - boxes[b];
            double dy = boxes[b + 4] - boxes[b + 1];
            double dz = boxes[b + 5] - boxes[b + 2];
            if (!Double.isFinite(dx) || !Double.isFinite(dy) || !Double.isFinite(dz)) {
                return null;
            }
            if (dx < 0 || dy < 0 || dz < 0) {
                return null;
            }
            if (dx > ex) {
                ex = dx;
            }
            if (dy > ey) {
                ey = dy;
            }
            if (dz > ez) {
                ez = dz;
            }
        }
        if (ex <= 0 || ey <= 0 || ez <= 0) {
            return null;
        }
        return new double[] {ex, ey, ez};
    }

    /** Worst-case pair slots needed for {@code count} boxes. */
    public static long worstCasePairSlots(int count) {
        if (count < 2) {
            return 0L;
        }
        return (long) count * (count - 1) / 2;
    }

    static boolean layoutOk(int boxesLen, int outLen) {
        return boxesLen > 0 && boxesLen % FLOATS_PER_BOX == 0 && outLen >= 0;
    }

    /**
     * Compare a native result against the oracle result.
     *
     * <p>Compares set <em>and</em> order. An order difference would matter to
     * a caller that applies pairs sequentially, so it counts as a divergence
     * even when both lists contain the same pairs.
     */
    public static boolean agree(int[] oracle, int oracleN, int[] nativeOut, int nativeN) {
        if (oracleN != nativeN) {
            return false;
        }
        if (oracleN < 0) {
            return oracleN == nativeN;
        }
        // Arrays.equals(a, from, to, b, from, to) is Java 9. This class ships
        // in a jar built with --release 8, because a 1.16.5 server can be
        // running JDK 8. A range compare in a loop costs an array-length check
        // and no allocation, and it is the only version that loads there.
        final int n = oracleN * 2;
        if (oracle.length < n || nativeOut.length < n) {
            return false;
        }
        for (int i = 0; i < n; i++) {
            if (oracle[i] != nativeOut[i]) {
                return false;
            }
        }
        return true;
    }

    /** Error codes, matching {@code native::code}. */
    public static final class Codes {
        public static final int OK = 0;
        public static final int ERR_BOX_LAYOUT = -1;
        public static final int ERR_OUT_TOO_SMALL = -2;
        public static final int ERR_NON_FINITE = -3;
        public static final int ERR_PANIC = -4;
        public static final int ERR_NULL = -5;
        public static final int ERR_BAD_CELL = -6;

        private Codes() {
        }

        /** True when a native return value means "do not use this result". */
        public static boolean isFailure(int code) {
            return code < 0;
        }

        public static String describe(int code) {
            switch (code) {
                case OK: return "OK";
                case ERR_BOX_LAYOUT: return "ERR_BOX_LAYOUT";
                case ERR_OUT_TOO_SMALL: return "ERR_OUT_TOO_SMALL";
                case ERR_NON_FINITE: return "ERR_NON_FINITE";
                case ERR_PANIC: return "ERR_PANIC";
                case ERR_NULL: return "ERR_NULL";
                case ERR_BAD_CELL: return "ERR_BAD_CELL";
                default: return "UNKNOWN(" + code + ")";
            }
        }
    }

    /**
     * Equality helper used by tests that want a readable diff instead of a
     * bare {@code false}.
     */
    public static String describeDivergence(int[] oracle, int oracleN, int[] nativeOut, int nativeN) {
        Objects.requireNonNull(oracle);
        Objects.requireNonNull(nativeOut);
        if (oracleN != nativeN) {
            return "pair count " + oracleN + " vs " + nativeN;
        }
        for (int k = 0; k < oracleN * 2; k++) {
            if (oracle[k] != nativeOut[k]) {
                return "first difference at pair " + (k / 2) + ": oracle (" + oracle[k & ~1]
                        + "," + oracle[(k & ~1) + 1] + ") vs native (" + nativeOut[k & ~1]
                        + "," + nativeOut[(k & ~1) + 1] + ")";
            }
        }
        return "no divergence";
    }
}
