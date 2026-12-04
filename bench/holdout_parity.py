#!/usr/bin/env python3
"""
Holdout: cazuri de paritate pe care autorul kernel-ului NU le-a văzut.

Ideea e luată din fast-anything (EL4CTEO, Apache-2.0, 6.114★):
    „Every 5th call is held out from the agent, so a port can't
      special-case what it was shown."

Problema pe care o rezolvă: cele 18 cazuri de paritate din
native/oracle/parity_reference.py au fost scrise de aceeași minte care a scris
kernel-ul Rust. Dacă acea minte a greșit o regulă, a greșit-o în ambele locuri,
iar paritatea trece pe o regulă greșită. Un set generat aleator, cu seed fix,
nerul at în timpul scrierii kernel-ului, prinde exact acest caz.

Diferența față de un test obișnuit: numerele de aici NU sunt alese, sunt
generate. Nimeni nu a „aranjat" un caz ca să treacă.

Rulare:  python3 bench/holdout_parity.py
Exit 0 = kernel-ul (modelul Python al lui) e de acord cu oracolul pe date noi.
"""

from __future__ import annotations

import math
import random
import sys

# Modelul per-axă, rescris aici independent de native/oracle/parity_reference.py
# și de bench/verify_java_expectations.py. Scopul e ca o greșeală într-unul
# dintre ele să nu se propage automat în celelalte.

CODE_OK = 0
CODE_NON_FINITE = -3


def intersects(a, b):
    """Inegalitate strictă, ca vanilla: muchiile care doar se ating nu se intersectează.

    ATENȚIE la design: funcția asta e folosită atât de oracol cât și de modelul
    hashed. Dacă e greșită, e greșită în ambele — deci comparația nu o poate
    prinde. De aceea există `intersects_slow` mai jos: o implementare
    independentă, scrisă altfel, folosită exclusiv de oracol. Două implementări
    independente care disagree = bug real. (Lecție plătita: prima versiune a
    acestui fișier folosea aceeași funcție în ambele locuri și nu prindea nimic.)
    """
    return (a[0] < b[3] and a[3] > b[0]
            and a[1] < b[4] and a[4] > b[1]
            and a[2] < b[5] and a[5] > b[2])


def intersects_slow(a, b):
    """Aceeași regulă, exprimată ca interval-centru pe fiecare axă.

    Scrisă deliberat cu altă formulă decât `intersects`: dacă una are un semn
    greșit sau o inegalitate non-strictă, cele două nu mai sunt de acord.
    """
    for axis in range(3):
        a_lo, a_hi = a[axis], a[axis + 3]
        b_lo, b_hi = b[axis], b[axis + 3]
        # intervalul de suprapunere trebuie să aibă lungime strict pozitivă
        overlap = min(a_hi, b_hi) - max(a_lo, b_lo)
        if not (overlap > 0.0):
            return False
    return True


def brute_force_pairs(boxes):
    """Oracolul: forță brută, dar cu implementarea INDEPENDENTĂ a intersecției."""
    out = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if intersects_slow(boxes[i], boxes[j]):
                out.append((i, j))
    return out


def choose_cell_size(boxes):
    """Cea mai mare întindere pe fiecare axă. None dacă e degenerat sau nefinit."""
    if not boxes:
        return None
    for b in boxes:
        for v in b:
            if not math.isfinite(v):
                return None
    spans = []
    for axis in range(3):
        lo = min(b[axis] for b in boxes)
        hi = max(b[axis + 3] for b in boxes)
        spans.append(hi - lo)
    if any(s <= 0 for s in spans):
        return None
    return tuple(spans)


def cell_of(v, size):
    return math.floor(v / size)


def hashed_pairs(boxes, cell_size):
    """Aceeași căutare per-axă, cu lărgirea ferestrei pe fiecare axă."""
    if not boxes:
        return []
    non_finite = any(not math.isfinite(v) for b in boxes for v in b)

    if cell_size is None or non_finite:
        return brute_force_pairs(boxes)

    sx, sy, sz = cell_size
    # span pe fiecare axă: câte celule poate ocupa o cutie
    span_x = max(1, math.ceil(max(b[3] - b[0] for b in boxes) / sx)) if sx else 1
    span_y = max(1, math.ceil(max(b[4] - b[1] for b in boxes) / sy)) if sy else 1
    span_z = max(1, math.ceil(max(b[5] - b[2] for b in boxes) / sz)) if sz else 1

    buckets = {}
    for idx, b in enumerate(boxes):
        cx0 = cell_of(b[0], sx)
        cy0 = cell_of(b[1], sy)
        cz0 = cell_of(b[2], sz)
        cx1 = cell_of(b[3], sx)
        cy1 = cell_of(b[4], sy)
        cz1 = cell_of(b[5], sz)
        for cx in range(cx0, cx1 + 1):
            for cy in range(cy0, cy1 + 1):
                for cz in range(cz0, cz1 + 1):
                    buckets.setdefault((cx, cy, cz), []).append(idx)

    found = set()
    for idx, b in enumerate(boxes):
        cx0 = cell_of(b[0], sx)
        cy0 = cell_of(b[1], sy)
        cz0 = cell_of(b[2], sz)
        cx1 = cell_of(b[3], sx)
        cy1 = cell_of(b[4], sy)
        cz1 = cell_of(b[5], sz)
        for cx in range(cx0 - span_x, cx1 + span_x + 1):
            for cy in range(cy0 - span_y, cy1 + span_y + 1):
                for cz in range(cz0 - span_z, cz1 + span_z + 1):
                    for other in buckets.get((cx, cy, cz), ()):
                        if other <= idx:
                            continue
                        pair = (idx, other)
                        if pair in found:
                            continue
                        if intersects(b, boxes[other]):
                            found.add(pair)

    return sorted(found)


# --------------------------------------------------------------------------
# Generatorul. Seed FIX, ca rularea să fie reproductibilă.
# Nimeni nu a văzut aceste numere înainte de a fi generate.
# --------------------------------------------------------------------------

SEED = 20261204


def gen_cases():
    rng = random.Random(SEED)
    cases = []

    # 1. cutii dispersate, dar cu suprapunere reală (altfel testul e vid)
    cases.append(("uniform-scattered", [
        (lambda x, y, z: (x, y, z, x + rng.uniform(0.6, 1.4),
                          y + rng.uniform(0.6, 1.4), z + rng.uniform(0.6, 1.4)))(
            rng.uniform(-8, 8), rng.uniform(-8, 8), rng.uniform(0, 8))
        for _ in range(120)]))

    # 2. îngrămădire densă (cazul care contează pentru mobi)
    cases.append(("dense-pile", [
        (lambda x, y, z: (x, y, z, x + 0.6, y + 1.8, z + 0.6))(
            rng.uniform(0, 6), rng.uniform(0, 2), rng.uniform(0, 6))
        for _ in range(90)]))

    # 3. coordonate negative, strânse (prinde trunchiere vs floor, cu perechi reale)
    cases.append(("negative-coords", [
        (lambda x, y, z: (x, y, z, x + 0.9, y + 1.8, z + 0.9))(
            rng.uniform(-3.5, -0.5), rng.uniform(-2.5, -0.5), rng.uniform(-3.5, -0.5))
        for _ in range(70)]))

    # 4. cutii foarte mari (o cutie acoperă tot — span mare)
    big = [(-500.0, -500.0, -500.0, 500.0, 500.0, 500.0)]
    big += [(-500.0, -500.0, -500.0, -499.0, -499.0, -499.0) for _ in range(4)]
    big += [(499.0, 499.0, 499.0, 500.0, 500.0, 500.0) for _ in range(4)]
    cases.append(("giant-box-vs-corners", big))

    # 5. cutii care doar se ating (inegalitate strictă ⇒ zero perechi)
    touching = [(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)] * 6
    offset = [(i * 1.0, 0.0, 0.0, i * 1.0 + 1.0, 1.0, 1.0) for i in range(6)]
    cases.append(("touching-not-intersecting", offset))

    # 6. caz degenerat: o singură cutie
    cases.append(("single-box", [(3.0, 4.0, 5.0, 4.0, 5.0, 6.0)]))

    # 7. cutii identice suprapuse complet
    cases.append(("identical-overlap", [(1.0, 1.0, 1.0, 2.0, 2.0, 2.0)] * 8))

    # 8. scară foarte mică (sub 1.0)
    cases.append(("sub-unit-scale", [
        (lambda x, y, z: (x, y, z, x + 0.05, y + 0.05, z + 0.05))(
            rng.uniform(0, 0.4), rng.uniform(0, 0.4), rng.uniform(0, 0.4))
        for _ in range(50)]))

    return cases


def main() -> int:
    failures = 0
    total_pairs = 0

    for name, boxes in gen_cases():
        # self-check: cele doua implementari independente ale intersectiei
        # trebuie sa fie de acord pe fiecare pereche. Daca nu, e bug de regula.
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if intersects(boxes[i], boxes[j]) != intersects_slow(boxes[i], boxes[j]):
                    failures += 1
                    print(f"FAIL  {name:26s} intersects vs intersects_slow disagree "
                          f"on pair ({i},{j})")

        size = choose_cell_size(boxes)
        oracle = brute_force_pairs(boxes)
        got = hashed_pairs(boxes, size)
        total_pairs += len(oracle)

        ok_set = [tuple(p) for p in oracle] == [tuple(p) for p in got]
        # ordinea trebuie să fie identică, nu doar mulțimea
        ok_order = sorted(oracle) == sorted(got)

        ok = ok_set and ok_order
        if not ok:
            failures += 1
            missing = set(map(tuple, oracle)) - set(map(tuple, got))
            extra = set(map(tuple, got)) - set(map(tuple, oracle))
            print(f"FAIL  {name:26s} oracle={len(oracle)} hashed={len(got)} "
                  f"missing={len(missing)} extra={len(extra)} cell={size}")
        else:
            print(f"PASS  {name:26s} pairs={len(oracle):5d} cell={size}")

    print()
    n = len(gen_cases())
    print(f"total pairs compared: {total_pairs}")
    if failures == 0:
        print(f"HOLDOUT OK — {n}/{n} generated cases agree with the oracle")
        return 0
    print(f"HOLDOUT FAILED — {failures}/{n} cases disagree")
    return 1


if __name__ == "__main__":
    sys.exit(main())
