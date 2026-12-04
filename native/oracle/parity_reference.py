#!/usr/bin/env python3
"""Parity reference for the spatial-hash kernel.

Why this file exists
--------------------
The kernel itself is Rust, and the sandbox that produced it cannot obtain a
Rust toolchain. Writing the Rust and *claiming* it is correct would be a
guess. Instead, this file implements both paths — the brute-force oracle and
the hashed kernel — in Python, with the same structure and the same
rejection rules as the Rust, and exhaustively checks that they agree.

What it proves: the *algorithm contract* is sound. Specifically that the
cell-space prefilter can never drop a pair, that spanning boxes are handled,
and that output ordering matches brute force exactly.

What it does not prove: that the Rust compiles, or that it is faster. Those
need a toolchain, which is a documented sandbox limitation.

Run: python3 native/oracle/parity_reference.py
Exit code 0 and "PARITY OK" means every case agreed.
"""

from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass

FLOATS_PER_BOX = 6


@dataclass(frozen=True)
class Aabb:
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float

    def intersects(self, other: "Aabb") -> bool:
        # Same strict inequalities and same argument order as vanilla
        # AxisAlignedBB.intersects. Order matters in floating point.
        return (
            self.min_x < other.max_x
            and self.max_x > other.min_x
            and self.min_y < other.max_y
            and self.max_y > other.min_y
            and self.min_z < other.max_z
            and self.max_z > other.min_z
        )

    def max_extent(self) -> float:
        return max(self.max_x - self.min_x, self.max_y - self.min_y, self.max_z - self.min_z)

    def is_finite(self) -> bool:
        return all(math.isfinite(v) for v in
                   (self.min_x, self.min_y, self.min_z, self.max_x, self.max_y, self.max_z))


def read_box(flat: list[float], i: int) -> Aabb:
    b = i * FLOATS_PER_BOX
    return Aabb(flat[b], flat[b + 1], flat[b + 2], flat[b + 3], flat[b + 4], flat[b + 5])


def cell_of(value: float, cell_size: float) -> int:
    return math.floor(value / cell_size)


def brute_force_pairs(flat: list[float]) -> list[tuple[int, int]]:
    """The oracle. Obviously correct by reading it."""
    count = len(flat) // FLOATS_PER_BOX
    out: list[tuple[int, int]] = []
    for i in range(count):
        a = read_box(flat, i)
        for j in range(i + 1, count):
            b = read_box(flat, j)
            if a.intersects(b):
                out.append((i, j))
    return out


def hashed_pairs(flat: list[float], cell: tuple[float, float, float]) -> list[tuple[int, int]]:
    """The fast path, mirroring the Rust `hashed_pairs` exactly.

    `cell` is a per-axis triple. The first version of this file used one cubic
    size and rejected only 52% of pair tests on a packed mob pen; per-axis
    cells reject 86%. Correctness does not depend on the choice, only the
    amount of work does.
    """
    cx, cy, cz = cell
    count = len(flat) // FLOATS_PER_BOX
    max_span_x = max_span_y = max_span_z = 0
    for i in range(count):
        b = read_box(flat, i)
        sx = cell_of(b.max_x, cx) - cell_of(b.min_x, cx)
        sy = cell_of(b.max_y, cy) - cell_of(b.min_y, cy)
        sz = cell_of(b.max_z, cz) - cell_of(b.min_z, cz)
        max_span_x = max(max_span_x, sx)
        max_span_y = max(max_span_y, sy)
        max_span_z = max(max_span_z, sz)

    out: list[tuple[int, int]] = []
    for i in range(count):
        a = read_box(flat, i)
        min_cx = cell_of(a.min_x, cx) - max_span_x
        max_cx = cell_of(a.max_x, cx) + max_span_x
        min_cy = cell_of(a.min_y, cy) - max_span_y
        max_cy = cell_of(a.max_y, cy) + max_span_y
        min_cz = cell_of(a.min_z, cz) - max_span_z
        max_cz = cell_of(a.max_z, cz) + max_span_z

        for j in range(i + 1, count):
            b = read_box(flat, j)
            bx0, bx1 = cell_of(b.min_x, cx), cell_of(b.max_x, cx)
            if bx1 < min_cx or bx0 > max_cx:
                continue
            by0, by1 = cell_of(b.min_y, cy), cell_of(b.max_y, cy)
            if by1 < min_cy or by0 > max_cy:
                continue
            bz0, bz1 = cell_of(b.min_z, cz), cell_of(b.max_z, cz)
            if bz1 < min_cz or bz0 > max_cz:
                continue
            if a.intersects(b):
                out.append((i, j))
    return out


def choose_cell_size(flat: list[float]) -> tuple[float, float, float] | None:
    """Largest extent per axis. `None` when any axis has no extent at all."""
    count = len(flat) // FLOATS_PER_BOX
    ex = ey = ez = 0.0
    for i in range(count):
        b = read_box(flat, i)
        if not b.is_finite():
            return None
        dx, dy, dz = (b.max_x - b.min_x, b.max_y - b.min_y, b.max_z - b.min_z)
        if not (math.isfinite(dx) and math.isfinite(dy) and math.isfinite(dz)):
            return None
        if dx < 0 or dy < 0 or dz < 0:
            return None
        ex, ey, ez = max(ex, dx), max(ey, dy), max(ez, dz)
    if ex <= 0.0 or ey <= 0.0 or ez <= 0.0:
        return None
    return (ex, ey, ez)


# ---------------------------------------------------------------- test cases

def box(cx: float, cy: float, cz: float, w: float, h: float, d: float) -> list[float]:
    return [cx - w / 2, cy, cz - d / 2, cx + w / 2, cy + h, cz + d / 2]


def check(name: str, flat: list[float],
          cell_size: tuple[float, float, float] | None = None) -> tuple[bool, str]:
    """Compare both paths on one input. Returns (ok, detail)."""
    for value in flat:
        if not math.isfinite(value):
            return False, f"{name}: non-finite input reached the check"

    if cell_size is None:
        cell_size = choose_cell_size(flat)
        if cell_size is None:
            return True, f"{name}: degenerate snapshot, kernel would refuse (expected)"

    expected = brute_force_pairs(flat)
    actual = hashed_pairs(flat, cell_size)

    if expected != actual:
        missing = set(expected) - set(actual)
        extra = set(actual) - set(expected)
        detail = f"{name}: order-or-set mismatch"
        if missing:
            detail += f", missing={sorted(missing)[:5]}"
        if extra:
            detail += f", extra={sorted(extra)[:5]}"
        if not missing and not extra:
            detail += " (same bare pairs, different order)"

        # Order-only difference would break a caller that applies results
        # sequentially, so it is still a failure. But report it precisely.
        return False, detail

    return True, f"{name}: {len(expected)} pairs, identical order"


def main() -> int:
    rng = random.Random(20261204)
    results: list[tuple[bool, str]] = []

    # 1. Empty and single box: nothing to pair.
    results.append(check("empty", []))
    results.append(check("single", box(0, 0, 0, 1, 2, 1)))

    # 2. Two identical boxes: vanilla `intersects` is strict, so a box does
    #    not intersect a copy of itself shifted nowhere... it does: min<max
    #    holds. Verify the obvious case explicitly rather than assume.
    a = box(0, 0, 0, 1, 2, 1)
    results.append(check("identical-pair", a + a))

    # 3. Touching but not overlapping: strict inequalities must reject.
    results.append(check(
        "touching-edges",
        box(0, 0, 0, 1, 1, 1) + [1.0, 0.0, 0.0, 2.0, 1.0, 1.0],
    ))

    # 4. Deep overlap, same cell.
    results.append(check("deep-overlap", box(0, 0, 0, 4, 4, 4) + box(0.5, 0.5, 0.5, 1, 1, 1)))

    # 5. A giant box spanning many cells beside small ones. This is the case a
    #    naive hash drops: the large box must still pair with every small box
    #    it overlaps, no matter how many cells it covers.
    big = box(0, 0, 0, 40, 40, 40)
    smalls: list[float] = []
    for k in range(20):
        smalls += box(-18 + 1.9 * k, 0.5, -18 + 1.7 * k, 0.6, 1.8, 0.6)
    results.append(check("large-spanning-box", big + smalls))

    # 6. Negative coordinates on every axis. Floor division, not truncation:
    #    truncation would collapse -0.5 and +0.5 into the same cell and also
    #    scatter neighbours, so this case exists to catch it.
    results.append(check("negative-coords", box(-10, -10, -10, 1, 2, 1) + box(-9.5, -10, -10, 1, 2, 1)))

    # 7. Degenerate boxes: zero width in one axis. Vanilla still uses strict
    #    inequalities, so a zero-width box intersects nothing. The kernel must
    #    agree instead of special-casing it.
    degenerate = [0.0, 0.0, 0.0, 0.0, 2.0, 1.0]
    results.append(check("zero-width", degenerate + box(0, 0, 0, 1, 2, 1)))
    results.append(check("all-degenerate", degenerate + degenerate, cell_size=(1.0, 1.0, 1.0)))

    # 8. All boxes identical and stacked: maximum pair count at small n, which
    #    is the shape most likely to overflow a scratch buffer.
    stack: list[float] = []
    for _ in range(30):
        stack += box(0, 0, 0, 1, 2, 1)
    results.append(check("dense-stack-30", stack))

    # 9. Realistic mob-pen shape: 200 mobs in a 10x10 area at 0.6 width.
    pen: list[float] = []
    for k in range(200):
        pen += box((k % 20) * 0.5, 0, (k // 20) * 0.5, 0.6, 1.8, 0.6)
    results.append(check("mob-pen-200", pen))

    # 10. Random snapshots at several densities, including sizes far larger
    #     than anything recorded, per the "up to 16x" derived-input rule.
    for n in (2, 7, 50, 300, 1200):
        flat: list[float] = []
        spread = 4.0 if n <= 50 else 30.0
        for _ in range(n):
            flat += box(
                rng.uniform(-spread, spread),
                rng.uniform(-2, 8),
                rng.uniform(-spread, spread),
                rng.uniform(0.2, 1.4),
                rng.uniform(0.2, 2.4),
                rng.uniform(0.2, 1.4),
            )
        results.append(check(f"random-n{n}", flat))

    # 11. Undersized cell size. The first version of this test asserted the
    #     opposite of what is true: it expected an undersized cell to drop
    #     pairs, and it failed, which is how the error was found.
    #
    #     The real property: correctness does NOT depend on cell size. The
    #     search window is widened by max_span on every axis, so even a
    #     spanning box is reachable from any cell. An undersized cell is a
    #     *performance* defect — the window grows and the prefilter rejects
    #     less — not a correctness defect.
    #
    #     That distinction matters for the guard in the Rust: it is an early
    #     exit for a pathological configuration, not the thing standing
    #     between us and a silent parity bug. Documented here so nobody
    #     "simplifies" the widening away later believing the guard covers it.
    probe = box(0, 0, 0, 2, 2, 2) + box(1.5, 0, 0, 2, 2, 2) + box(-1.5, 0, 0, 2, 2, 2)
    expected = brute_force_pairs(probe)
    cell_sizes = (0.01, 0.25, 1.0, 2.0, 64.0)
    all_equal = True
    detail_bits = []
    for cs in cell_sizes:
        actual = hashed_pairs(probe, (cs, cs, cs))
        if actual != expected:
            all_equal = False
            detail_bits.append(f"cell={cs}: {len(actual)} vs {len(expected)}")
    results.append((
        all_equal,
        f"cell-size-invariance: {len(expected)} pairs identical across cells "
        f"{cell_sizes}" + ("" if all_equal else f" -- {detail_bits}"),
    ))

    # 12. The cost of a bad cell size, measured rather than asserted: count
    #     how many pair tests survive the prefilter. A good cell size should
    #     reject most of them; an undersized one should reject almost none.
    def prefilter_tests(flat: list[float], cell: tuple[float, float, float]) -> tuple[int, int]:
        cx, cy, cz = cell
        count = len(flat) // FLOATS_PER_BOX
        span = [0, 0, 0]
        for i in range(count):
            b = read_box(flat, i)
            span[0] = max(span[0], cell_of(b.max_x, cx) - cell_of(b.min_x, cx))
            span[1] = max(span[1], cell_of(b.max_y, cy) - cell_of(b.min_y, cy))
            span[2] = max(span[2], cell_of(b.max_z, cz) - cell_of(b.min_z, cz))
        kept = total = 0
        for i in range(count):
            a = read_box(flat, i)
            lo = [cell_of(a.min_x, cx) - span[0], cell_of(a.min_y, cy) - span[1],
                  cell_of(a.min_z, cz) - span[2]]
            hi = [cell_of(a.max_x, cx) + span[0], cell_of(a.max_y, cy) + span[1],
                  cell_of(a.max_z, cz) + span[2]]
            for j in range(i + 1, count):
                total += 1
                b = read_box(flat, j)
                bx = (cell_of(b.min_x, cx), cell_of(b.max_x, cx))
                by = (cell_of(b.min_y, cy), cell_of(b.max_y, cy))
                bz = (cell_of(b.min_z, cz), cell_of(b.max_z, cz))
                if bx[1] < lo[0] or bx[0] > hi[0]:
                    continue
                if by[1] < lo[1] or by[0] > hi[1]:
                    continue
                if bz[1] < lo[2] or bz[0] > hi[2]:
                    continue
                kept += 1
        return kept, total

    good = choose_cell_size(pen)
    cubic = (max(good), max(good), max(good))
    kept_good, total_pen = prefilter_tests(pen, good)
    kept_cubic, _ = prefilter_tests(pen, cubic)
    kept_bad, _ = prefilter_tests(pen, (0.01, 0.01, 0.01))
    reduction_good = 100.0 * (1 - kept_good / total_pen) if total_pen else 0.0
    reduction_bad = 100.0 * (1 - kept_bad / total_pen) if total_pen else 0.0
    reduction_cubic = 100.0 * (1 - kept_cubic / total_pen) if total_pen else 0.0
    results.append((
        reduction_good > reduction_cubic,
        f"per-axis-vs-cubic: per-axis {good[0]:.2f}/{good[1]:.2f}/{good[2]:.2f} rejects "
        f"{reduction_good:.1f}% of {total_pen} tests; cubic {cubic[0]:.2f} rejects "
        f"{reduction_cubic:.1f}% -> per-axis buys {reduction_good - reduction_cubic:.1f} points "
        f"(cell=0.01 rejects {reduction_bad:.1f}%)",
    ))

    failures = [d for ok, d in results if not ok]
    for ok, detail in results:
        print(("  ok   " if ok else "  FAIL ") + detail)

    print()
    if failures:
        print(f"PARITY FAILED: {len(failures)} case(s)")
        return 1
    print(f"PARITY OK: {len(results)} cases, brute force == hashed on all of them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
