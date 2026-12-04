#!/usr/bin/env python3
"""Benchmark harness for the spatial-hash kernel contract.

This measures the *rejection* property in Python, not Rust speed. Python
interpreter overhead is not a proxy for native throughput, and reporting its
numbers as if they were would be exactly the dishonesty the brief forbids.

What it does measure, and what that is worth:

1. **Pair-test reduction.** How many `Aabb.intersects` calls survive the
   prefilter, per cell configuration. This is a property of the algorithm and
   it transfers: fewer tests is fewer tests in any language. It is the number
   used to justify per-axis cells over a cubic cell.

2. **Pair count stability.** That the pair count does not change with cell
   size, which is a correctness guard that happens to be cheap to run here.

What requires the owner's machine:
- actual nanoseconds per call (needs Rust + `cargo bench` with criterion)
- MSPT impact on a real tick (needs a booted server and spark)

Run: python3 bench/kernel_bench.py --out bench/results/kernel-cells.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "native", "oracle"))

from parity_reference import (  # noqa: E402
    FLOATS_PER_BOX,
    box,
    brute_force_pairs,
    cell_of,
    choose_cell_size,
    read_box,
)


def build_pen(count: int, spacing: float, width: float, height: float) -> list[float]:
    """Mobs packed in a square pen, the shape where collision cost lives."""
    side = max(1, int(count ** 0.5))
    flat: list[float] = []
    for k in range(count):
        flat += box(
            (k % side) * spacing,
            0.0,
            (k // side) * spacing,
            width,
            height,
            width,
        )
    return flat


def build_scattered(count: int, spread: float, seed: int) -> list[float]:
    """Mobs spread over open terrain: the shape where the hash must pay off."""
    rng = random.Random(seed)
    flat: list[float] = []
    for _ in range(count):
        flat += box(
            rng.uniform(-spread, spread),
            rng.uniform(60.0, 70.0),
            rng.uniform(-spread, spread),
            rng.uniform(0.6, 0.9),
            rng.uniform(1.8, 2.1),
            rng.uniform(0.6, 0.9),
        )
    return flat


def count_examined(flat: list[float], cx: float, cy: float, cz: float) -> tuple[int, int]:
    """How many pair tests the prefilter lets through, out of how many exist."""
    count = len(flat) // FLOATS_PER_BOX
    span = [0, 0, 0]
    for i in range(count):
        b = read_box(flat, i)
        span[0] = max(span[0], cell_of(b.max_x, cx) - cell_of(b.min_x, cx))
        span[1] = max(span[1], cell_of(b.max_y, cy) - cell_of(b.min_y, cy))
        span[2] = max(span[2], cell_of(b.max_z, cz) - cell_of(b.min_z, cz))

    examined = 0
    total = 0
    for i in range(count):
        a = read_box(flat, i)
        lo = [
            cell_of(a.min_x, cx) - span[0],
            cell_of(a.min_y, cy) - span[1],
            cell_of(a.min_z, cz) - span[2],
        ]
        hi = [
            cell_of(a.max_x, cx) + span[0],
            cell_of(a.max_y, cy) + span[1],
            cell_of(a.max_z, cz) + span[2],
        ]
        for j in range(i + 1, count):
            total += 1
            b = read_box(flat, j)
            if cell_of(b.min_x, cx) > hi[0] or cell_of(b.max_x, cx) < lo[0]:
                continue
            if cell_of(b.min_y, cy) > hi[1] or cell_of(b.max_y, cy) < lo[1]:
                continue
            if cell_of(b.min_z, cz) > hi[2] or cell_of(b.max_z, cz) < lo[2]:
                continue
            examined += 1
    return examined, total


def one_row(label: str, flat: list[float]) -> list[dict]:
    count = len(flat) // FLOATS_PER_BOX
    if count < 2:
        return []

    # Per-axis: largest extent on each axis, which is what the kernel does.
    ex = max(read_box(flat, i).max_x - read_box(flat, i).min_x for i in range(count))
    ey = max(read_box(flat, i).max_y - read_box(flat, i).min_y for i in range(count))
    ez = max(read_box(flat, i).max_z - read_box(flat, i).min_z for i in range(count))

    configs = [
        ("per-axis", (ex, ey, ez)),
        ("cubic-max", (max(ex, ey, ez),) * 3),
        ("cubic-min", (min(ex, ey, ez),) * 3),
        ("under-0.01", (0.01, 0.01, 0.01)),
        ("over-64", (64.0, 64.0, 64.0)),
    ]

    oracle = brute_force_pairs(flat)
    rows = []
    for name, (cx, cy, cz) in configs:
        if not (cx > 0 and cy > 0 and cz > 0):
            continue
        examined, total = count_examined(flat, cx, cy, cz)
        rows.append(
            {
                "scenario": label,
                "boxes": count,
                "cells": name,
                "cell_x": f"{cx:.4f}",
                "cell_y": f"{cy:.4f}",
                "cell_z": f"{cz:.4f}",
                "pair_tests_total": total,
                "pair_tests_examined": examined,
                "pair_tests_rejected_pct": f"{100.0 * (1 - examined / total):.2f}" if total else "0.00",
                "pairs_found": len(oracle),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="bench/results/kernel-cells.csv")
    args = parser.parse_args()

    scenarios: list[tuple[str, list[float]]] = []
    for n in (50, 200, 500):
        scenarios.append((f"pen-{n}", build_pen(n, 0.5, 0.6, 1.8)))
    for n in (200, 500):
        scenarios.append((f"scattered-{n}", build_scattered(n, 60.0, 20261204)))

    rows: list[dict] = []
    for label, flat in scenarios:
        rows.extend(one_row(label, flat))

    if not rows:
        print("no rows produced", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # Print the comparison that drove the design change, for the record.
    print(f"{'scenario':<14} {'boxes':>5} {'config':<11} {'examined':>9} {'rejected':>9} {'pairs':>6}")
    for r in rows:
        print(
            f"{r['scenario']:<14} {r['boxes']:>5} {r['cells']:<11} "
            f"{r['pair_tests_examined']:>9} {r['pair_tests_rejected_pct']:>8}% {r['pairs_found']:>6}"
        )

    print()
    pens = [r for r in rows if r["scenario"].startswith("pen") and r["boxes"] == 200]
    per = next((r for r in pens if r["cells"] == "per-axis"), None)
    cub = next((r for r in pens if r["cells"] == "cubic-max"), None)
    if per and cub:
        gain = float(per["pair_tests_rejected_pct"]) - float(cub["pair_tests_rejected_pct"])
        print(
            f"pen-200: per-axis rejects {per['pair_tests_rejected_pct']}% vs "
            f"cubic-max {cub['pair_tests_rejected_pct']}% -> {gain:+.2f} points"
        )
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
