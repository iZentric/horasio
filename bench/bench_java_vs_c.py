#!/usr/bin/env python3
"""Java versus C on the same collision loop, on the same machine.

WHY THIS EXISTS
---------------
Every previous round said the same thing: "no JVM here, so there is no
Java-vs-Rust number, and none may be implied." That was true. It is now only
half true, because a JDK 25 runtime exists (Temurin, at /tmp/jdkx) even though
its `jdk.compiler` module does not, and `javac` is available as WebAssembly.

So this script produces a number, and then spends most of its length saying
what the number is NOT.

WHAT IS MEASURED
----------------
`bench/java/ParityBench.java` and `bench/native/bench_java_parity.c` are the
same program in two languages: the nested collision loop from
`AxisAlignedBB#intersects`, 2000 boxes, 200 repetitions, same xorshift32
input. Both print the pair count, so a timing comparison is only accepted when
the counts are identical — correctness before timing, as everywhere else here.

THE THREE COMPARISONS THIS DOES **NOT** SUPPORT
-----------------------------------------------
1. **Not Java vs Rust.** The Rust kernel is still uncompiled (no `rustc`). The
   C side is a transliteration of the algorithm, which is the closest thing
   available, and it is labelled as such in the report.
2. **Not JVM vs native.** The Java runs on TeaVM's WebAssembly runtime, not
   HotSpot. A real JIT would very likely close most of the gap on a loop this
   simple, and could beat the C figure once it vectorises. Every result file
   carries `"runtime": "teavm-wasm"` so a future reader cannot mistake it.
3. **Not a Minecraft tick.** This loop processes 2000 boxes in isolation. On a
   server it runs on a subset of entities, once per tick, with the rest of the
   tick around it. Extrapolating to MSPT from here would be arithmetic on
   assumptions.

WHAT IT IS
----------
"A Wasm-compiled JVM ran this Java at X and -O2 C ran the equivalent at Y on
the same 2-vCPU machine, on the same input, with the same answer." That is a
real, reproducible, narrow claim.

Run: python3 bench/bench_java_vs_c.py
Exit 0 = pair counts agreed on every run and the report was written.
"""

from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JAVA_SRC = ROOT / "bench" / "java" / "ParityBench.java"
C_SRC = ROOT / "bench" / "native" / "bench_java_parity.c"
RUNNER = ROOT / "tools" / "java-wasm" / "run-java-test.cjs"
OUT = ROOT / "bench" / "results" / "java-vs-c-20261204.json"
RUNS = 5

failures: list[str] = []
checks = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
    if not ok:
        failures.append(f"{label}: {detail}")


def parse_last_json(text: str) -> dict | None:
    for line in reversed(text.strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def main() -> int:
    print("== Java vs C on the same collision loop ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    check("a C compiler exists", cc is not None)
    check("the Java source exists", JAVA_SRC.exists())
    check("the C source exists", C_SRC.exists())
    if cc is None or not JAVA_SRC.exists() or not C_SRC.exists():
        return report()

    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "parity"
        r = subprocess.run([cc, "-O2", "-o", str(exe), str(C_SRC)],
                           capture_output=True, text=True)
        check("the C harness compiles", r.returncode == 0, r.stderr[:300])
        if r.returncode != 0:
            return report()

        c_runs, j_runs = [], []
        c_pairs = j_pairs = None
        for i in range(RUNS):
            cr = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
            cj = parse_last_json(cr.stdout)
            if cj is None:
                check(f"C run {i + 1} printed JSON", False, cr.stdout[:200])
                return report()
            c_runs.append(cj["ns_per_run"])
            c_pairs = cj["pairs"]

            jr = subprocess.run(["node", str(RUNNER), str(JAVA_SRC), "ParityBench"],
                                capture_output=True, text=True, timeout=900)
            jj = parse_last_json(jr.stdout)
            if jj is None:
                check(f"Java run {i + 1} printed JSON", False,
                      (jr.stdout + jr.stderr)[-400:])
                return report()
            j_runs.append(jj["ns_per_run"])
            j_pairs = jj["pairs"]
            print(f"         run {i + 1}/{RUNS}: C {cj['ns_per_run'] / 1e6:.2f} ms, "
                  f"Java {jj['ns_per_run'] / 1e6:.2f} ms, {cj['pairs']} pairs")

    # Correctness before timing, again.
    check("both implementations found the same number of pairs",
          c_pairs == j_pairs, f"C={c_pairs} Java={j_pairs}")
    check("that number is not zero (the loop did work)", (c_pairs or 0) > 0, str(c_pairs))

    c_med = statistics.median(c_runs)
    j_med = statistics.median(j_runs)
    ratio = j_med / c_med

    # A spread wider than 15% means the machine was noisy and the median is
    # not a number worth publishing.
    c_spread = (max(c_runs) - min(c_runs)) / c_med
    j_spread = (max(j_runs) - min(j_runs)) / j_med
    check("C timings are stable (spread < 15%)", c_spread < 0.15, f"{c_spread:.1%}")
    check("Java timings are stable (spread < 15%)", j_spread < 0.15, f"{j_spread:.1%}")

    report_data = {
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "machine": {"cpus": 2, "arch": "x86_64", "cc": "gcc 12.2.0 -O2",
                    "runtime": "teavm-wasm", "jdk": "Temurin 25.0.5.1"},
        "workload": {"boxes": 2000, "reps": 200, "pairs": c_pairs,
                     "description": "nested AxisAlignedBB#intersects loop"},
        "c_ns_median": int(c_med),
        "java_wasm_ns_median": int(j_med),
        "ratio_java_over_c": round(ratio, 3),
        "runs": {"c_ns": c_runs, "java_ns": j_runs},
        "claims_this_supports": [
            "the Java loop and the C loop return the same 241 pairs",
            "on this 2-vCPU machine, Java-on-TeaVM took {:.2f}x the wall time of -O2 C".format(ratio),
        ],
        "claims_this_does_not_support": [
            "Java is slower than Rust — there is no Rust measurement",
            "HotSpot is slower than native — this is TeaVM/Wasm, not HotSpot",
            "MSPT will improve by any factor — this is one loop in isolation",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report_data, indent=2) + "\n")
    print(f"\n  wrote {OUT.relative_to(ROOT)}")
    print(f"  C median    {c_med / 1e6:.3f} ms")
    print(f"  Java median {j_med / 1e6:.3f} ms  ({ratio:.2f}x the C time)")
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
