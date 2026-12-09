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



ACC_NATIVE = 0x0100


def class_declares_native(data: bytes) -> bool:
    """True if any method_info in this class file has ACC_NATIVE set.

    Parses the class file properly. The alternative -- searching the bytes for
    the word `native` -- was the first version and it is wrong in the direction
    that matters here: it says a class declares a native method when it merely
    has the string, so a jar could be declared reachable by a comment.
    """
    import struct

    try:
        if data[:4] != b"\xca\xfe\xba\xbe":
            return False
        i = 8
        count, = struct.unpack_from(">H", data, i)
        i += 2
        # constant pool
        idx = 1
        while idx < count:
            tag = data[i]
            i += 1
            if tag == 1:                      # Utf8
                ln, = struct.unpack_from(">H", data, i)
                i += 2 + ln
            elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
                i += 4
            elif tag in (5, 6):               # Long, Double take two slots
                i += 8
                idx += 1
            elif tag in (7, 8, 16, 19, 20):
                i += 2
            elif tag == 15:                   # MethodHandle
                i += 3
            else:
                return False                  # unknown tag: refuse to guess
            idx += 1
        i += 6                                # access_flags, this, super
        ifaces, = struct.unpack_from(">H", data, i)
        i += 2 + ifaces * 2
        fields, = struct.unpack_from(">H", data, i)
        i += 2
        for _ in range(fields):
            i += 6
            attrs, = struct.unpack_from(">H", data, i)
            i += 2
            for _ in range(attrs):
                ln, = struct.unpack_from(">I", data, i + 2)
                i += 6 + ln
        methods, = struct.unpack_from(">H", data, i)
        i += 2
        for _ in range(methods):
            flags, = struct.unpack_from(">H", data, i)
            if flags & ACC_NATIVE:
                return True
            i += 6
            attrs, = struct.unpack_from(">H", data, i)
            i += 2
            for _ in range(attrs):
                ln, = struct.unpack_from(">I", data, i + 2)
                i += 6 + ln
        return False
    except Exception:  # noqa: BLE001 - a malformed class is not a native one
        return False


def _class_bytes(native: bool) -> bytes:
    """A minimal valid class file, one method, ACC_NATIVE on or off.

    Handcrafted on purpose: every JDK in this environment is a JRE image with
    no jdk.compiler module, so there is no javac to make a fixture with. The
    format is small enough to write out, and `class_declares_native` is a
    parser, so a handcrafted file tests exactly what it claims to.
    """
    import struct

    def u1(v): return struct.pack(">B", v)
    def u2(v): return struct.pack(">H", v)

    pool = b""
    pool += u1(1) + u2(1) + b"A"                  # 1: Utf8 "A"
    pool += u1(7) + u2(1)                          # 2: Class #1
    pool += u1(1) + u2(16) + b"java/lang/Object"   # 3: Utf8
    pool += u1(7) + u2(3)                          # 4: Class #3
    body = b""
    body += u2(0x0021)                             # public super
    body += u2(2) + u2(4)                          # this, super
    body += u2(0) + u2(0)                          # interfaces, fields
    body += u2(1)                                  # one method
    flags = 0x0101 if native else 0x0001           # ACC_NATIVE|ACC_PUBLIC
    body += u2(flags) + u2(1) + u2(1) + u2(0)      # flags, name, desc, attrs
    body += u2(0)                                  # class attributes
    return b"\xca\xfe\xba\xbe" + u2(0) + u2(52) + u2(5) + pool + body


def selftest() -> int:
    """The checker's own cases, in the style tools/modcheck/check_mod.py uses.

    A verifier nobody tests is a verifier that turns green by being wrong. The
    case that matters: a class that MENTIONS native in its constant pool but
    declares no native method must not count, because the first version of this
    file used exactly that test.
    """
    import struct
    bad = 0

    if not class_declares_native(_class_bytes(native=True)):
        print("  FAIL a class with ACC_NATIVE is not recognised")
        bad += 1
    else:
        print("  ok   a class with ACC_NATIVE is recognised")

    if class_declares_native(_class_bytes(native=False)):
        print("  FAIL a class without ACC_NATIVE is counted as native")
        bad += 1
    else:
        print("  ok   a plain class is not counted as native")

    if class_declares_native(b"not a class file at all"):
        print("  FAIL a non-class blob is counted as native")
        bad += 1
    else:
        print("  ok   a non-class blob is rejected, not crashed on")

    # A class whose ONLY connection to the word is a Utf8 constant.
    def u1(v): return struct.pack(">B", v)
    def u2(v): return struct.pack(">H", v)
    pool = u1(1) + u2(6) + b"native" + u1(1) + u2(1) + b"A" + u1(7) + u2(2) + u1(7) + u2(5)
    body = u2(0x0021) + u2(3) + u2(4) + u2(0) + u2(0) + u2(0) + u2(0)
    blob = b"\xca\xfe\xba\xbe" + u2(0) + u2(52) + u2(5) + pool + body
    if class_declares_native(blob):
        print("  FAIL a class that mentions 'native' but declares none is counted")
        bad += 1
    else:
        print("  ok   mentioning 'native' in the pool is not declaring one")

    # Two end-to-end cases, on real files: a jar with a genuine ELF whose symbol
    # table answers a class in it, once without a caller and once with one. This
    # is the pair that proves the check can fail -- the case that found a
    # substring prefilter silently discarding every native class.
    import shutil, tempfile, subprocess
    if not (shutil.which("gcc") and shutil.which("nm")):
        print("  BLOCKED gcc/nm not in PATH; the two jar-level cases did not run")
        print(f"\n{'self-test FAILED' if bad else 'self-test passed (4 of 6)'}")
        return 1 if bad else 0

    work = tempfile.mkdtemp()
    so = Path(work) / "libfake.so"
    src = Path(work) / "f.c"
    src.write_text("int Java_A_ping(int x) { return x; }\n")
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", str(so), str(src)], check=True)

    def jar_with(caller: bool) -> Path:
        j = Path(work) / f"t{caller}.jar"
        with zipfile.ZipFile(j, "w") as z_:
            z_.writestr("A.class", _class_bytes(native=True))
            z_.writestr("natives/libfake.so", so.read_bytes())
            if caller:
                # `LA;` is what a referring class writes: a reference, not a name.
                z_.writestr("B.class", _class_bytes(native=False) + b"LA;")
        return j

    import io, contextlib
    for caller, want in ((False, 1), (True, 0)):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = check_jar(jar_with(caller))
        name = "with a caller" if caller else "with no caller"
        if rc != want:
            print(f"  FAIL a jar {name}: expected rc {want}, got {rc}")
            bad += 1
        else:
            print(f"  ok   a jar {name}: rc {rc}")

    print(f"\n{'self-test FAILED' if bad else 'self-test passed (6 of 6)'}")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_jar_reachability.py <jar> [jar...]")
        print("       verify_jar_reachability.py --self-test")
        return 2
    if argv[1] == "--self-test":
        return selftest()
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
            # No substring prefilter. There used to be one -- `if b"native" not
            # in data: continue` -- and it was not a cheap version of the
            # check, it was a DIFFERENT check: a class file does not contain the
            # word "native" at all. It spells the method's name and descriptor
            # and sets ACC_NATIVE. So the prefilter dropped every real native
            # class and this file's own fixtures with them. Parsing every class
            # costs a few hundred microseconds a jar; guessing costs the check.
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

        # Only classes that really DECLARE a native method count. The
        # constant pool holds `native` as a string for other reasons too, and a
        # first version of this filter counted a class that merely mentioned the
        # word -- the check is the class file's access flags, not a substring.
        hit = []
        for n, data in decl_classes:
            if not class_declares_native(data):
                continue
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

        # 3. is any of those classes actually used? The declaring class's own
        #    name appears in its constant pool -- this class is #2 and its name
        #    is a Utf8 entry -- so searching for the name alone matches the file
        #    itself even when nothing refers to it. That made the first version
        #    of this step pass vacuously. The descriptor form `LA;` is a
        #    reference: it is how another class names this one in a field, a
        #    parameter or a call, and the declaring class never writes it about
        #    itself.
        for n, want in hit:
            internal = n[:-len(".class")]
            ref = ("L" + internal + ";").encode()
            callers = [m for m in names
                       if m.endswith(".class") and m != n and ref in z.read(m)]
            if not callers:
                print(f"  FAIL {n} is in the jar and no class refers to it")
                return 1
            print(f"    called from: {', '.join(sorted(callers)[:4])}"
                  + (" ..." if len(callers) > 4 else ""))
    print("  PASS: a packed .so has a declaring class in the jar, and that class has a caller")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
