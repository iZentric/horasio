#!/usr/bin/env python3
"""Hostile-input tests under ASan+UBSan, and the C-versus-Rust contrast.

THE CLAIM UNDER TEST
--------------------
The owner said: "the chance it crashes is lower in Rust than in C". That is
correct, and it is usually asserted in prose. This script makes it an
assertion instead:

  §1  Our kernels — the C transliterations of the Rust — must survive every
      hostile input with a documented error code. Run under AddressSanitizer
      and UndefinedBehaviorSanitizer with `-fno-sanitize-recover=all`, so UB
      aborts instead of printing and carrying on.

  §2  The SAME logic WITHOUT the guards must FAIL under the same sanitizers.
      A test that only ran §1 would be satisfied by a checker that never
      fails. §2 is what proves the sanitizer was actually watching.

  §3  The sanitizer must also catch a planted bug in the kernel copy, to
      prove the flags reach the code we ship rather than only a toy in the
      harness. If deleting a real guard does not trip the sanitizer, then §1
      proves nothing about the path that guard protects.

WHAT THIS DOES **NOT** PROVE
----------------------------
  - That Rust is safe here in practice: there is still no `rustc` in this
    environment, so no Rust binary has ever run. The argument that Rust
    prevents these bugs is about the language, not about a measurement.
  - That a sanitizer equals Rust. ASan sees the inputs a test executes. Rust
    enforces its rules for every input, including the ones no test reaches.
    That difference is one of kind, and it is the honest answer to "is this
    as safe as Rust": no. It is *checked* to the same standard on the inputs
    we thought of, and unchecked on the rest.

Run: python3 bench/verify_safety.py
Exit 0 = guarded survives, unguarded dies, the planted bug is caught.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "bench"

# One flag list, used by every build here, so "it was sanitized" cannot be
# true for the harness and quietly false for the planted kernel.
SANITIZE = [
    "-O1", "-g",
    "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all",   # UB aborts; it cannot pass silently
    "-fno-omit-frame-pointer",
]


def main() -> int:
    checks = 0
    failures = 0
    msgs: list[str] = []

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal checks, failures
        checks += 1
        print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
        if not ok:
            failures += 1
            msgs.append(f"{label}: {detail}")

    print("== hostile inputs, under AddressSanitizer + UBSan ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    check("a C compiler exists", cc is not None)
    if cc is None:
        return report(checks, failures, msgs)
    print("         " + subprocess.run([cc, "--version"], capture_output=True,
                                       text=True).stdout.splitlines()[0])

    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)

        # ---------------------------------------------------------------- §1
        fuzz = tmpd / "fuzz"
        r = subprocess.run([cc, *SANITIZE, "-o", str(fuzz),
                            str(BENCH / "fuzz_kernels.c"), "-lm"],
                           capture_output=True, text=True, timeout=300)
        check("the hostile-input harness builds with sanitizers", r.returncode == 0,
              r.stderr[:400])
        if r.returncode == 0:
            run = subprocess.run([str(fuzz)], capture_output=True, text=True, timeout=300)
            check("it exits cleanly (no sanitizer abort, no leak)", run.returncode == 0,
                  (run.stderr or run.stdout)[-500:])
            data = None
            try:
                data = json.loads(run.stdout)
            except json.JSONDecodeError as e:
                check("it prints valid JSON", False, str(e))
            if data:
                check("every hostile case returned its documented code",
                      data["failures"] == 0, f"{data['failures']} of {data['checks']}")
                check("there are at least 25 hostile cases", data["checks"] >= 25,
                      f"only {data['checks']}")

                named = {c["case"]: c for c in data["cases"]}
                must = [
                    "stove/int_max_refused",
                    "stove/int_min_refused",
                    "stove/negative_current_time",
                    "afk/afk_secs_overflow_refused",
                    "afk/deadline_overflow_refused",
                    "spatial/nan_refused",
                    "spatial/inf_refused",
                    "spatial/bad_length_refused",
                    "spatial/output_too_small_refused",
                    "spatial/output_exhausted_exactly",
                ]
                for name in must:
                    # `ok` is emitted by C as the string "true"/"false", not a
                    # JSON boolean. The first version of this check used
                    # `is True` and failed on all ten cases while the kernel was
                    # perfectly correct — a test bug that looked like ten bugs.
                    got_ok = named.get(name, {}).get("ok")
                    check(f"named guarantee: {name}",
                          got_ok is True or got_ok == "true",
                          f"case missing or ok={got_ok!r}")

                # The inverse: a negative cooking total is legal Java and must
                # NOT be "helpfully" validated away.
                neg = named.get("stove/negative_total_accepted_not_sanitised", {}).get("ok")
                check("a negative cooking total is still accepted, not sanitised",
                      neg is True or neg == "true",
                      f"ok={neg!r}: a validation layer crept into the kernel")

        # ---------------------------------------------------------------- §2
        print("\n== the same logic without guards MUST fail ==")
        contrast = tmpd / "contrast"
        r = subprocess.run([cc, *SANITIZE, "-o", str(contrast),
                            str(BENCH / "fuzz_contrast.c"), "-lm"],
                           capture_output=True, text=True, timeout=300)
        check("the contrast harness builds with sanitizers", r.returncode == 0,
              r.stderr[:400])
        if r.returncode == 0:
            g = subprocess.run([str(contrast), "guarded"], capture_output=True,
                               text=True, timeout=300)
            check("the guarded version survives", g.returncode == 0,
                  (g.stderr or g.stdout)[-400:])
            u = subprocess.run([str(contrast), "unguarded"], capture_output=True,
                               text=True, timeout=300)
            out = u.stderr + u.stdout
            check("the UNGUARDED version is killed by the sanitizer", u.returncode != 0,
                  "the unguarded code passed — the sanitizer is not watching")
            check("the failure names the actual defect, not a random one",
                  "out of bounds" in out or "buffer-overflow" in out.lower()
                  or "overflow" in out.lower(),
                  out[:300])

        # ---------------------------------------------------------------- §3
        print("\n== the sanitizer must reach the KERNEL, not just a toy ==")
        # Plant the classic off-by-one in the harness copy of the shipped
        # spatial kernel: delete the output-capacity guard, which is the line
        # between a full buffer and a write past its end.
        src = (BENCH / "fuzz_kernels.c").read_text()
        needle = "if (w + 1 >= out_len) return SP_ERR_TOO_SMALL;"
        check("the plant target exists in the kernel copy", needle in src,
              "fuzz_kernels.c changed shape; update this test")
        if needle in src:
            planted = tmpd / "planted.c"
            planted.write_text(src.replace(needle, "", 1))
            exe = tmpd / "planted"
            r = subprocess.run([cc, *SANITIZE, "-o", str(exe), str(planted), "-lm"],
                               capture_output=True, text=True, timeout=300)
            check("the planted kernel still compiles", r.returncode == 0, r.stderr[:300])
            if r.returncode == 0:
                run = subprocess.run([str(exe)], capture_output=True, text=True,
                                     timeout=600)
                out = run.stderr + run.stdout
                check("removing the guard is caught by the sanitizer",
                      run.returncode != 0,
                      "no abort: no case fills the output buffer, so the write "
                      "path is untested and §1 does not cover it")
                check("it is caught as a buffer overflow, which is the bug",
                      "buffer-overflow" in out.lower(), out[:300])

    return report(checks, failures, msgs)


def report(checks: int, failures: int, msgs: list[str]) -> int:
    print()
    if failures:
        print(f"FAILED {failures} of {checks}:")
        for m in msgs:
            print(f"  - {m}")
        return 1
    print(f"all {checks} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
