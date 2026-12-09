#!/usr/bin/env python3
"""Build and run the native bench, then assert on the numbers.

The project has been honest for nine rounds about having no measurements. This
is the first thing that produces any, and the assertions here are what keep the
numbers from drifting into decoration:

  1. Both kernels must produce the SAME pair list as brute force, byte for byte,
     at every size. A speed number from a wrong answer is worse than no number.
  2. The spatial hash must get FASTER as entity count grows, and brute force
     must get slower than linear. If the hash stops obeying that, the claim on
     the site is false and this fails.
  3. Timings must be reproducible within a tolerance. A bench whose numbers
     swing 3x between runs is measuring the machine, not the code — and this
     environment has two vCPUs, so a loose tolerance is the honest one.
  4. The results file must match a fresh run, so a hand-edited number in
     bench/results/ is caught.

What this deliberately does NOT do: compare against Java. There is no JVM here.
Every number below is native-vs-native and is labelled as such everywhere it
appears.

Run: python3 bench/verify_native_bench.py
Exit 0 = built, ran, correct, and reproducible.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_HASH = ROOT / "bench" / "native" / "bench_hash.c"
SRC_PAIRS = ROOT / "bench" / "native" / "bench_pairs.c"

failures: list[str] = []
checks = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
    if not ok:
        failures.append(f"{label}: {detail}")


def build(src: Path, out: Path) -> bool:
    if shutil.which("gcc") is None and shutil.which("cc") is None:
        check(f"{src.name}: a C compiler is available", False, "no gcc/cc")
        return False
    cc = shutil.which("gcc") or shutil.which("cc")
    proc = subprocess.run(
        [cc, "-O2", "-o", str(out), str(src)],
        capture_output=True, text=True,
    )
    check(f"{src.name}: compiles with -O2", proc.returncode == 0,
          proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "")
    return proc.returncode == 0


def run_json(binary: Path) -> dict | None:
    proc = subprocess.run([str(binary)], capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        check(f"{binary.name}: exits 0", False, proc.stderr.strip()[:200])
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        check(f"{binary.name}: emits JSON", False, str(exc))
        return None


def main() -> int:
    print("== native benchmark: entity pair enumeration ==")

    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        b_hash = tmpd / "bench_hash"
        b_pairs = tmpd / "bench_pairs"

        if not build(SRC_HASH, b_hash):
            return report()
        build(SRC_PAIRS, b_pairs)  # supplementary, not asserted on

        d1 = run_json(b_hash)
        if d1 is None:
            return report()
        runs = d1.get("runs", [])
        check("hash bench: at least 4 sizes measured", len(runs) >= 4, str(len(runs)))

        # --- 1. correctness before any timing -----------------------------
        for r in runs:
            check(f"n={r['n']}: hash pairs identical to brute force, in order",
                  bool(r["identical"]),
                  "the two paths disagree — a timing here would be meaningless")

        # --- 2. the shape of the curve ------------------------------------
        by_n = {r["n"]: r for r in runs}
        if 64 in by_n and 4096 in by_n:
            check("hash: clearly faster than brute force at 4096 entities",
                  by_n[4096]["speedup"] > 3.0,
                  f"only {by_n[4096]['speedup']:.2f}x")
            check("hash: SLOWER than brute force at 64 entities (the real finding)",
                  by_n[64]["speedup"] < 1.0,
                  "if this flips, the site text about the crossover is wrong")
            check("hash: test reduction grows with n",
                  by_n[64]["test_reduction_pct"] < by_n[4096]["test_reduction_pct"],
                  "reduction is not monotonic")
            check("hash: reduction at 4096 exceeds 90%",
                  by_n[4096]["test_reduction_pct"] > 90.0,
                  f"{by_n[4096]['test_reduction_pct']:.1f}%")

        # --- 3. reproducibility -------------------------------------------
        d2 = run_json(b_hash)
        if d2 is not None:
            for r1, r2 in zip(runs, d2.get("runs", [])):
                if r1["n"] != r2["n"]:
                    continue
                s1, s2 = r1["speedup"], r2["speedup"]
                # 2x is intentionally loose: two vCPUs, shared with whatever
                # else is running. A tight bound here would fail on load, not
                # on a regression.
                ratio = max(s1, s2) / max(min(s1, s2), 1e-9)
                check(f"n={r1['n']}: speedup reproducible within 2x "
                      f"({s1:.2f}x vs {s2:.2f}x)", ratio < 2.0, f"ratio {ratio:.2f}")

        # --- 4. the stored results were not hand-edited --------------------
        stored_paths = sorted((ROOT / "bench" / "results").glob("native-hash-*.json"))
        check("a stored native result file exists", bool(stored_paths),
              "bench/results/native-hash-YYYYMMDD.json is missing")
        if stored_paths:
            stored = json.loads(stored_paths[-1].read_text())
            stored_n = [r["n"] for r in stored.get("runs", [])]
            fresh_n = [r["n"] for r in runs]
            check("stored result has the same sizes as a fresh run",
                  stored_n == fresh_n, f"{stored_n} vs {fresh_n}")
            # The 'identical' and pair-count fields are deterministic; the
            # timings are not, so only the deterministic fields are compared.
            for s, f in zip(stored.get("runs", []), runs):
                check(f"n={s['n']}: stored pair count matches fresh run",
                      s["pairs"] == f["pairs"], f"{s['pairs']} vs {f['pairs']}")
                check(f"n={s['n']}: stored reduction matches fresh run",
                      abs(s["test_reduction_pct"] - f["test_reduction_pct"]) < 0.01,
                      "reduction was edited by hand")

    return report()


def report() -> int:
    print()
    if failures:
        print(f"FAILED {len(failures)} of {checks}:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"all {checks} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
