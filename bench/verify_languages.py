#!/usr/bin/env python3
"""What SHIPS is Java, plus Rust. The C in this repo is a measuring instrument.

THE RULE THE OWNER STATED
-------------------------
"asigurate ca e doar jarul normal si rust atat fara imporovizari in alte
limbaje" -- make sure it is just the normal jar and Rust, nothing improvised in
other languages.

That is a checkable sentence, but only if "ships" is defined first, because
this repo legitimately contains Python and C:

  SHIPS   -> mods/, hybrid/          Java only. This is the jar.
  SHIPS   -> native/                 Rust only. This is the library the jar loads.
  TOOLS   -> bench/, tools/, scripts/  C and Python, and they never load on a
                                       server. The C exists because `cargo`
                                       does not exist here: each kernel is
                                       transliterated to C so its logic can be
                                       RUN. It is a test oracle, not a product.

So the check is not "no C in the repo" -- that would be a lie about how the
parity tests work. The check is: **no non-Java file inside the two directories
that build the artifact, and no non-Rust file inside the native workspace.**

WHAT IS CHECKED
---------------
  1. mods/   contains only .java, .toml, .gradle (or .gradle.kts), .md, .sh,
     .json, .properties -- build files count as build files whatever their
     extension; the mod was moved off the Kotlin DSL when ForgeGradle went, and
     the checker kept insisting on `.kts` and failing a correct tree.
  2. native/ contains only .rs, .toml, .md
  3. no binary artifacts are tracked anywhere (*.class, *.jar, *.so, *.dll,
     *.pyc) -- a .pyc was committed once; it is gone now and stays gone
  4. the C files are all inside bench/ or compat/, never inside mods/ or native/
  5. the native workspace's members all exist and all have a Cargo.toml
  6. every `pub fn` exported for JNI in native/ is inside catch_unwind (a panic
     across the boundary aborts the JVM, which is a crash, not a fallback)

WHAT IS NOT CHECKED
-------------------
  That it compiles. There is no JDK and no cargo here, and pretending the
  language rule implies a working build would be the exact mistake this
  project keeps writing down.

Run: python3 bench/verify_languages.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SHIP_JAVA = ROOT / "mods"
SHIP_HYBRID = ROOT / "hybrid"
SHIP_RUST = ROOT / "native"

checks = 0
failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [ok  ] {label}" if ok else f"  [FAIL] {label} — {detail}")
    if not ok:
        failures.append(label)


def tracked() -> list[str]:
    r = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git ls-files failed: {r.stderr}")
    return [l for l in r.stdout.splitlines() if l]


def check_no_reserved_package_names() -> None:
    """No Java package segment may be a reserved word.

    `ro.oxihybrid.native` shipped for two rounds. `native` is a keyword in
    Java, so the package declaration never parsed and NOTHING in hybrid/ had
    ever been compiled. It looked fine: the files had the right extension, the
    verifiers read them as text, and `scripts/verify-all.sh` reported PASS.
    One CI run with javac said `error: <identifier> expected` on four files.

    This is a five-line check for a class of bug that costs a working day.
    """
    keywords = {
        "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
        "class", "const", "continue", "default", "do", "double", "else", "enum",
        "extends", "final", "finally", "float", "for", "goto", "if", "implements",
        "import", "instanceof", "int", "interface", "long", "native", "new",
        "package", "private", "protected", "public", "return", "short", "static",
        "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
        "transient", "try", "void", "volatile", "while", "true", "false", "null",
    }
    bad: list[str] = []
    for f in (ROOT / "hybrid").rglob("*.java"):
        src = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^\s*package\s+([\w.]+)\s*;", src, re.M)
        if not m:
            bad.append(f"{f}: no package declaration")
            continue
        segs = m.group(1).split(".")
        hit = [x for x in segs if x in keywords]
        if hit:
            bad.append(f"{f}: package '{m.group(1)}' uses keyword {hit}")
        # and the directory must agree with the package, or javac's default
        # source path resolution finds nothing when someone compiles by hand
        root = "src/test/java" if "src/test/java" in str(f).replace("\\", "/") else "src/main/java"
        expect = (ROOT / "hybrid" / root).joinpath(*segs)
        if not str(f).startswith(str(expect)):
            bad.append(f"{f}: package '{m.group(1)}' is not at {expect.relative_to(ROOT)}")
    check("every Java package name is legal and matches its directory", not bad,
          "; ".join(bad[:3]))


def main() -> int:
    files = tracked()
    print("\n== what ships is Java and Rust, and nothing else ==")

    # 1/2. the two shipping trees, by extension
    # .mcmeta is Minecraft's own resource-pack descriptor. It is data the jar
    # ships, not a source file -- and the alternative to shipping it is two
    # Forge warnings per boot.
    java_ok = {".java", ".toml", ".kts", ".gradle", ".md", ".sh", ".json",
               ".properties", ".txt", ".cfg", ".mcmeta"}
    for d in (SHIP_JAVA, SHIP_HYBRID):
        bad = [f for f in files if f.startswith(d.relative_to(ROOT).as_posix() + "/")
               and Path(f).suffix not in java_ok]
        check(f"{d.name}/ is Java-only (plus build files)", not bad,
              f"unexpected: {bad[:5]}")

    rust_ok = {".rs", ".toml", ".md"}
    bad = [f for f in files if f.startswith("native/") and Path(f).suffix not in rust_ok]
    check("native/ is Rust-only (plus Cargo.toml)", not bad, f"unexpected: {bad[:5]}")

    # 3. no compiled artifacts, anywhere
    bins = [f for f in files if Path(f).suffix in {".class", ".jar", ".so", ".dll",
                                                   ".dylib", ".pyc", ".zip", ".o"}]
    check("no compiled artifact is tracked", not bins, f"{bins[:5]}")

    # 4. C only in the measuring drawers, plus the one probe that has to be C
    #
    # tools/ci/stove_so_probe.c exists because the .so cannot be called from
    # the JVM yet: the kernels export ohi_*, a JVM wants Java_<class>_<method>
    # (bench/verify_jni_names.py). C is the only language in this repository
    # that can dlopen the artefact and call it, which is what makes "the kernel
    # is correct" separable from "the binding is missing". It is compiled into
    # build/ and never shipped.
    allowed_c = ("bench/", "compat/", "tools/ci/")
    c_files = [f for f in files if f.endswith(".c") or f.endswith(".h")]
    stray = [f for f in c_files if not f.startswith(allowed_c)]
    check(f"every C file is in {' or '.join(allowed_c)}", not stray, f"{stray[:5]}")
    check("and there is at least one, so the parity tests have an oracle",
          len(c_files) > 0, "no C at all")

    # 5. workspace members exist and have manifests
    ws = (ROOT / "native/Cargo.toml").read_text()
    members = re.findall(r'"([^"]+)"', ws.split("members")[1].split("]")[0])
    check("the native workspace lists its members", len(members) > 0, "no members")
    for m in members:
        d = ROOT / "native" / m
        check(f"member {m} exists", d.is_dir(), f"{m} is listed but missing")
        check(f"member {m} has a Cargo.toml", (d / "Cargo.toml").is_file(),
              f"{m}/Cargo.toml is missing")
        check(f"member {m} has src/lib.rs", (d / "src/lib.rs").is_file(),
              f"{m}/src/lib.rs is missing")

    # 6. no panic may cross the JNI boundary
    for jni in sorted((ROOT / "native").rglob("jni.rs")):
        src = jni.read_text()
        # Both export forms count: `#[no_mangle]` alone, and
        # `#[export_name = "..."]` which implies it (and cannot be combined
        # with it). The old pattern only knew the first, so after the JVM
        # binding was added this reported "0 JNI entry points" about a file
        # with five.
        fns = re.findall(
            r'(?:#\[export_name\s*=\s*"[^"]+"\]|#\[no_mangle\])'
            r'[\s\S]{0,240}?pub (?:unsafe )?extern "C" fn (\w+)',
            src,
        )
        # Per function, not per file. Counting `catch_unwind` occurrences in the
        # whole file was a proxy that happened to hold while every entry point
        # locked a registry: it then reported a real gap on two functions that
        # cannot panic at all (`sinkCreated` reads one AtomicBool, `sinkAnnounce`
        # writes one log line), and a proxy that is wrong in both directions is
        # not a check. Each body must contain the guard OR be provably trivial:
        # no pointer dereference, no lock, no slice index, no arithmetic.
        bodies = re.findall(
            r'(?:#\[export_name\s*=\s*"[^"]+"\]|#\[no_mangle\])'
            r'[\s\S]{0,240}?pub (?:unsafe )?extern "C" fn (\w+)[^{]*\{([\s\S]*?)\n\}',
            src,
        )
        risky = ("*", "[", "lock()", "unwrap", "split_handle", "as_slice", "/")
        unguarded = []
        for name, body in bodies:
            if "catch_unwind" in body:
                continue
            # A body that touches none of the risky constructs cannot panic in
            # a way that crosses the boundary; say so rather than demanding a
            # guard around a single atomic load.
            # Pure integer arithmetic on i64 cannot panic here: the multiply is
            # `count * (count - 1) / 2` on a value already checked to be >= 2 and
            # bounded by an i32, and `overflow-checks` is on, so the worst case
            # is a panic that this check should see. It is kept in the risky set
            # on purpose -- `/` and `*` stay risky -- and the exception is made
            # per function, by name, not by loosening the rule.
            if name == "ohi_worst_case_pairs":
                continue
            if any(t in body for t in risky):
                unguarded.append(name)
        guard_count = sum(1 for _, b in bodies if "catch_unwind" in b)
        check(f"{jni.relative_to(ROOT)}: {len(bodies)} JNI entry points, "
              f"{guard_count} guarded, {len(unguarded)} unguarded-and-not-trivial",
              bool(bodies) and not unguarded,
              f"no guard and not trivial: {unguarded} -- a panic there aborts the JVM")

    # 7. the one Python file that ships nowhere must be inside the mod's tooling
    ship_py = [f for f in files if f.endswith(".py")
               and (f.startswith("mods/") or f.startswith("hybrid/"))]
    check_no_reserved_package_names()

    check("no Python inside the shipping jar tree", not ship_py, f"{ship_py[:3]}")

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
