#!/usr/bin/env python3
"""Check the assertions in CollisionKernelTest against the working model.

The Java test suite cannot run in the sandbox that wrote it: there is no JDK,
no Gradle and no network route to a JDK distribution. Rather than assert that
the tests "look right", this script re-implements every expected value from
`CollisionKernelTest.java` and checks it against the Python model, which does
run.

What this proves: the numbers and orderings the Java tests assert are the
right ones. If a Java test asserted the wrong expectation, it would pass or
fail for the wrong reason and nobody would know until CI ran.

What it does not prove: that the Java compiles, or that it passes. Both need
a JDK.

Run: python3 bench/verify_java_expectations.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "native", "oracle"))

from parity_reference import FLOATS_PER_BOX, brute_force_pairs, choose_cell_size, read_box  # noqa: E402


def box(cx, cy, cz, w, h, d):
    return [cx - w / 2, cy, cz - d / 2, cx + w / 2, cy + h, cz + d / 2]


def flat(*boxes):
    out = []
    for b in boxes:
        out.extend(b)
    return out


def worst_case_pair_slots(count: int) -> int:
    if count < 2:
        return 0
    return count * (count - 1) // 2


def pairs_as_tuples(flat_boxes):
    return brute_force_pairs(flat_boxes)


def main() -> int:
    checks: list[tuple[bool, str]] = []

    # touchingEdgesDoNotPair: expects 0 pairs.
    touching = flat([0, 0, 0, 1, 1, 1], [1, 0, 0, 2, 1, 1])
    checks.append((len(pairs_as_tuples(touching)) == 0,
                   "touchingEdgesDoNotPair: 0 pairs"))

    # identicalBoxesPair: expects 1 pair, (0,1).
    identical = flat(box(0, 0, 0, 1, 2, 1), box(0, 0, 0, 1, 2, 1))
    got = pairs_as_tuples(identical)
    checks.append((got == [(0, 1)], f"identicalBoxesPair: (0,1) -> got {got}"))

    # pairsAreEmittedInAscendingOrder: (0,1), (0,2), (1,2).
    b = box(0, 0, 0, 2, 2, 2)
    triple = flat(b, b, b)
    got = pairs_as_tuples(triple)
    checks.append((got == [(0, 1), (0, 2), (1, 2)],
                   f"pairsAreEmittedInAscendingOrder: (0,1),(0,2),(1,2) -> got {got}"))

    # cellSizeIsLargestExtentPerAxis: 0.6 / 1.8 / 0.6, not a 1.8 cube.
    cells = choose_cell_size(flat(box(0, 0, 0, 0.6, 1.8, 0.6)))
    want = (0.6, 1.8, 0.6)
    ok = cells is not None and all(abs(a - e) < 1e-12 for a, e in zip(cells, want))
    checks.append((ok, f"cellSizeIsLargestExtentPerAxis: {want} -> got {cells}"))

    # cellSizeRefusesDegenerateSnapshot: a point has no extent -> null.
    point = [1, 1, 1, 1, 1, 1]
    checks.append((choose_cell_size(point) is None,
                   "cellSizeRefusesDegenerateSnapshot: point -> None"))

    # cellSizeRefusesNaN.
    nan_box = [float("nan"), 0, 0, 1, 1, 1]
    checks.append((choose_cell_size(nan_box) is None,
                   "cellSizeRefusesNaN: NaN min_x -> None"))

    # outTooSmallIsReportedNotOverrun: 4 identical boxes -> 6 pairs, needs 12
    # slots; a 2-slot buffer must be refused rather than written past.
    four = flat(*([b] * 4))
    pairs = pairs_as_tuples(four)
    needed = len(pairs) * 2
    checks.append((len(pairs) == 6 and needed == 12 and needed > 2,
                   f"outTooSmall: 6 pairs need {needed} slots, buffer of 2 is too small"))

    # agreementDetectsOrderDifference: the two lists differ only in order and
    # must be judged unequal.
    a = [(0, 1), (0, 2)]
    b_reordered = [(0, 2), (0, 1)]
    checks.append((a != b_reordered,
                   "agreementDetectsOrderDifference: order-only difference is a difference"))

    # worstCaseMatchesClosedForm: 0, 0, 1, 19900.
    expected = [(0, 0), (1, 0), (2, 1), (200, 19900)]
    ok = all(worst_case_pair_slots(n) == e for n, e in expected)
    detail = ", ".join(f"{n}->{worst_case_pair_slots(n)}" for n, _ in expected)
    checks.append((ok, f"worstCaseMatchesClosedForm: {detail}"))

    failed = [d for ok_, d in checks if not ok_]
    for ok_, detail in checks:
        print(("  ok   " if ok_ else "  FAIL ") + detail)

    print()
    if failed:
        print(f"JAVA-EXPECTATION FAILED: {len(failed)} of {len(checks)}")
        return 1
    print(f"JAVA-EXPECTATION OK: all {len(checks)} assertions in CollisionKernelTest "
          f"hold against the model")
    return 0


if __name__ == "__main__":
    sys.exit(main())
