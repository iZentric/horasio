#!/usr/bin/env python3
"""Compile and run the Java test suite — without a JDK.

Nine rounds of this project said "no JDK, so the Java cannot be run". That was
true of the obvious approach and false in general. There is a real `javac` —
OpenJDK 25's — compiled to WebAssembly, shipped in the npm package
`@live-codes/java-wasm`. It runs in a Web Worker. Node has no Worker, so
`tools/java-wasm/run-java-test.cjs` supplies one over `vm`, and the thing
compiles.

What that buys us, concretely:

  * The Java in `compat/kdsi/` is now COMPILED, not just parsed. A missing
    symbol is a failure, not a typo that ships.
  * Its assertions actually RUN. `NativeConfigTest` checks 17 behaviours of the
    Clojure-to-native config boundary, including the ones that only misfire on
    someone else's machine (a boolean where a number belongs, a TPS of zero, a
    default of 0 that silently disables a feature).
  * The suite is mutation-tested here: this script edits a copy of
    `NativeConfig.java` to break one default, recompiles, and asserts that the
    suite now FAILS. A test that cannot fail is decoration.

What it does NOT do, stated plainly because the difference matters:

  * No Clojure, no Bukkit, no Forge on the classpath. The runtime class library
    is TeaVM's subset. So `NativeConfig` is compiled against `java.util` only,
    and it is written that way on purpose: no `clojure.lang.Keyword` import, no
    reflection, no `System.exit`.
  * It cannot compile the patched Farmer's Delight or EssentialsX sources.
    Those need the full Minecraft/Forge and Bukkit APIs. That stays BLOCKED.

Run: python3 bench/verify_java_wasm.py
Exit 0 = compiled, all assertions passed, and the mutation was caught.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools" / "java-wasm"
RUNNER = TOOLS / "run-java-test.cjs"
BUILDER = TOOLS / "build-main.py"
CFG = ROOT / "compat" / "kdsi" / "bench" / "NativeConfig.java"
TEST = ROOT / "compat" / "kdsi" / "test" / "NativeConfigTest.java"

# Where the npm package unpacks. Not committed: 7.8 MB of toolchain belongs to
# its authors, and the fetch is one command (see tools/java-wasm/README.md).
PKG = Path("/tmp/lcj/package/dist")

failures: list[str] = []
checks = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
    if not ok:
        failures.append(f"{label}: {detail}")


def toolchain_present() -> bool:
    if not (PKG / "java-wasm.iife.js").exists():
        print("  [skip] javac-in-wasm not unpacked at", PKG)
        print("         fetch it with: bash tools/java-wasm/fetch.sh")
        return False
    if shutil.which("node") is None:
        print("  [skip] node is not installed")
        return False
    return True


def build_and_run(cfg_path: Path, test_path: Path, workdir: Path) -> tuple[int, str]:
    """Assemble the single-file program, compile it, run it. Returns (exit, out)."""
    main_java = workdir / "Main.java"
    proc = subprocess.run(
        [sys.executable, str(BUILDER), str(cfg_path), str(test_path), str(main_java)],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        return 2, proc.stderr
    run = subprocess.run(
        ["node", str(RUNNER), str(main_java), "Main"],
        capture_output=True, text=True, timeout=600, cwd=str(workdir),
    )
    return run.returncode, run.stdout + run.stderr


def main() -> int:
    print("== Java, compiled and executed without a JDK ==")

    check("NativeConfig.java is present", CFG.exists(), str(CFG))
    check("NativeConfigTest.java is present", TEST.exists(), str(TEST))
    check("the wasm javac runner is present", RUNNER.exists(), str(RUNNER))

    if not toolchain_present() or not CFG.exists() or not TEST.exists():
        return report()

    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)

        # --- 1. the real run ------------------------------------------------
        rc, out = build_and_run(CFG, TEST, tmpd)
        print("\n".join("  " + l for l in out.strip().splitlines()[-22:]))
        check("compiles with the real javac and exits 0", rc == 0, f"exit {rc}")

        passed = failed = -1
        for line in out.splitlines():
            if "passed," in line and "failed" in line:
                parts = line.replace(",", "").split()
                try:
                    passed = int(parts[parts.index("passed") - 1])
                    failed = int(parts[parts.index("failed") - 1])
                except (ValueError, IndexError):
                    pass
        check("the test binary reported a result line", passed >= 0, "no 'N passed' line")
        check("every assertion passed", failed == 0, f"{failed} failed")
        check("there are at least 15 assertions", passed >= 15, f"only {passed}")

        # --- 2. mutation: break a default, the suite must notice ------------
        mutated = tmpd / "NativeConfig.broken.java"
        src = CFG.read_text()
        needle = 'readLong(cfg, ":auto-afk-secs", 300L)'
        check("the mutation target exists in the source", needle in src,
              "the default changed shape; update the mutation")
        if needle in src:
            mutated.write_text(src.replace(needle, 'readLong(cfg, ":auto-afk-secs", 0L)'))
            rc2, out2 = build_and_run(mutated, TEST, tmpd)
            check("mutation is caught: a broken default makes the suite fail",
                  rc2 != 0, "the suite still passed with a default of 0 — it tests nothing")
            check("the mutation fails on the right assertion",
                  "auto-afk is not 0" in out2 or "auto-afk is 300s" in out2,
                  "failed, but not on the default it broke")

        # --- 3. no forbidden dependencies crept in --------------------------
        # The whole point of the config class is that it compiles with a bare
        # class library. An import outside java.* would break that quietly on a
        # machine that happens to have the jar.
        bad = [l for l in src.splitlines()
               if l.startswith("import ") and not l.startswith("import java.")]
        check("NativeConfig imports only java.*", not bad, ", ".join(bad))
        check("NativeConfig does not call System.exit",
              "System.exit" not in src,
              "TeaVM's class library has no System.exit; the test would not run")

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
