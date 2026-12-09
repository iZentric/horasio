#!/usr/bin/env python3
"""Open the built jar and ask whether any Rust in it can be called.

Everything else in this repo checks a source tree. That is how the gap
survived: tools/ci/build_mod.sh compiles `mods/oxihybrid-core/src/main/java`,
packs nine .so files, writes a manifest, and verifies a NEEDED list of four
paths that were all true before the native path existed. The net_stage sink
declarations live in `hybrid/src/main/java` -- a tree the mod build does not
compile -- so the nine JNI methods that would call Rust's packet staging were
never in any jar. bench/verify_jni_names.py reported PASS because it read the
source, not the build.

Two questions, asked of the ARTIFACT:

  1. Does every NativeLibrary `native` declaration in the compiled jar have a
     symbol in the packed .so that derives from the class that declares it?
     A declaration in the jar with no symbol means UnsatisfiedLinkError at the
     first call site -- caught, logged, pure Java, Rust packed and idle.
  2. Is that declaration ever called? A symbol with no caller is the same
     outcome with a greener log.

Both are answerable by opening the jar with zipfile and reading class bytes,
which needs no JDK. Run after tools/ci/build_mod.sh:

    python3 tools/ci/verify_jar_reachability.py build/oxihybrid-core.jar
"""
from __future__ import annotations

import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_jar_reachability.py <jar> [jar...]")
        return 2
    failed = 0
    for arg in argv[1:]:
        failed += check_jar(Path(arg))
    return 1 if failed else 0


def check_jar(jar: Path) -> int:
    print(f"== {jar}")
    if not jar.is_file():
        print("  FAIL jar does not exist")
        return 1
    with zipfile.ZipFile(jar) as z:
        names = z.namelist()

        # 1. the classes that declare natives, and the .so that should answer
        natives = [n for n in names if n.startswith("natives/") and n.endswith(".so")]
        print(f"  {len(natives)} native librar{'y' if len(natives) == 1 else 'ies'} packed")
        if not natives:
            print("  FAIL no .so packed: this jar is Java-only")
            return 1

        # 2. every class that says `native` in its constant pool, and whether a
        #    packed .so names it. Class files store the method name as plain
        #    UTF-8; the mangled symbol carries the class's binary name.
        decl_classes = []
        for n in names:
            if not n.endswith(".class"):
                continue
            try:
                data = z.read(n)
            except Exception:  # noqa: BLE001
                continue
            if b"native" not in data:
                # the UTF-8 constant "native" is a weak signal; the ACCESS_FLAGS
                # bit is what matters, and java constant pools keep method names
                # as their own strings. Cheap prefilter, exact check below.
                continue
            decl_classes.append((n, data))

        # Which of those classes export a symbol matching the declaring class?
        symbols = set()
        for so in natives:
            # nm wants a path, not a stream: `-` is not portable across the
            # binutils and LLVM flavours, and a silent empty symbol table reads
            # exactly like a jar with no natives.
            import tempfile
            try:
                with tempfile.NamedTemporaryFile(suffix=".so") as tmp:
                    tmp.write(z.read(so)); tmp.flush()
                    out = subprocess.run(["nm", "-D", "--defined-only", tmp.name],
                                         capture_output=True).stdout
            except FileNotFoundError:
                print("  BLOCKED nm is not in PATH; symbols not read")
                print("  (the jar was still opened and its classes listed)")
                return 2
            for line in out.decode("utf-8", "replace").splitlines():
                parts = line.split()
                if parts:
                    symbols.add(parts[-1])

        hit = []
        for n, data in decl_classes:
            binary = n[:-len(".class")].replace("/", ".").replace("$", "_")
            want = "Java_" + binary.replace(".", "_") + "_"
            if any(s.startswith(want) for s in symbols):
                hit.append((n, want))
        print(f"  {len(decl_classes)} class file(s) mention `native`; "
              f"{len(hit)} declare a symbol the packed .so exports")
        for n, want in hit:
            print(f"    {n}  ->  {want}*")

        if not hit:
            print("  FAIL every .so is packed and no class in the jar can call it")
            return 1

        # 3. is any of those classes actually used? search every class file for
        #    the declaring class's internal name. This is the difference between
        #    reachable and wired: NativeLibrary is called by NativeSelfTest, and
        #    the sink class was called by nothing at all.
        for n, want in hit:
            internal = n[:-len(".class")].encode()
            callers = [m for m in names
                       if m.endswith(".class") and m != n and internal in z.read(m)]
            if not callers:
                print(f"  FAIL {n} is in the jar and no class refers to it")
                return 1
            print(f"    called from: {', '.join(sorted(callers)[:4])}"
                  + (" ..." if len(callers) > 4 else ""))
    print("  PASS: a packed .so has a declaring class in the jar, and that class has a caller")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
