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
CONSTANT_CLASS = 7
CONSTANT_UTF8 = 1


def class_info(data: bytes):
    """-> (declares_native, {class names this class references as constants}).

    One parse, two answers, both from the same table. The interesting part is
    the second: a class file does not write `LA;` when it calls A. It writes a
    CONSTANT_Class entry whose name_index points at the ASCII name `A`. The
    descriptor form appears in field and method DESCRIPTORS, so searching for
    `LA;` finds signatures and misses invocations -- which is how this checker
    once reported that NativeSelfTest does not call NativeLibrary, a call it
    makes on line 99.

    Returns (False, set()) for anything that is not a class file: refusing to
    guess is the only safe direction here.
    """
    import struct

    try:
        if data[:4] != b"\xca\xfe\xba\xbe":
            return False, set()
        i = 8
        count, = struct.unpack_from(">H", data, i)
        i += 2
        utf8, class_idx = {}, []
        idx = 1
        while idx < count:
            tag = data[i]
            i += 1
            if tag == CONSTANT_UTF8:
                ln, = struct.unpack_from(">H", data, i)
                i += 2
                utf8[idx] = data[i:i + ln].decode("utf-8", "replace")
                i += ln
            elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
                i += 4
            elif tag in (5, 6):               # Long, Double take two slots
                i += 8
                idx += 1
            elif tag in (7, 8, 16, 19, 20):
                v, = struct.unpack_from(">H", data, i)
                if tag == CONSTANT_CLASS:
                    class_idx.append(v)
                i += 2
            elif tag == 15:                   # MethodHandle
                i += 3
            else:
                return False, set()           # unknown tag: refuse to guess
            idx += 1

        refs = {utf8[v] for v in class_idx if v in utf8}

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
                return True, refs
            i += 6
            attrs, = struct.unpack_from(">H", data, i)
            i += 2
            for _ in range(attrs):
                ln, = struct.unpack_from(">I", data, i + 2)
                i += 6 + ln
        return False, refs
    except Exception:  # noqa: BLE001 - malformed input is not a native class
        return False, set()


DEBT = Path(__file__).resolve().parent / "unwired-native.txt"


def _debt_register() -> dict[str, str]:
    """Classes allowed to have no caller, with the reason. Parsed, not grepped.

    A line without a reason is rejected here rather than accepted quietly: the
    only thing worse than an exception list is one whose exceptions nobody has
    to explain.
    """
    if not DEBT.is_file():
        return {}
    out: dict[str, str] = {}
    for raw in DEBT.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[1].strip()) < 20:
            raise SystemExit(
                f"{DEBT.name}: '{line}' has no reason. "
                "An exception without one is a lie with a filename."
            )
        out[parts[0]] = parts[1].strip()
    return out


def class_declares_native(data: bytes) -> bool:
    """Kept as its own name because the self-test reads better with it."""
    return class_info(data)[0]


def _class_bytes(native: bool, ref: str | None = None) -> bytes:
    """A minimal valid class file: one method, ACC_NATIVE on or off, and
    optionally one CONSTANT_Class entry naming `ref`.

    Handcrafted on purpose: every java on this machine is a JRE image without
    jdk.compiler, so there is no javac to build a fixture with. The format is
    small enough to write out, and the checker is a parser, so a handcrafted
    file tests exactly what it claims to.

    `ref` is how a real class names another one it calls -- a CONSTANT_Class
    entry, which is what `invokestatic`, `new` and `catch` all compile to. The
    first version of this fixture appended the bytes `LA;` instead, which is a
    descriptor and not a reference; it made the check look right while the
    check itself could not see a single real call site.
    """
    import struct

    def u1(v): return struct.pack(">B", v)
    def u2(v): return struct.pack(">H", v)

    pool = b""
    n = 0
    pool += u1(1) + u2(1) + b"A"; n += 1          # 1: Utf8 "A"
    pool += u1(7) + u2(1); n += 1                  # 2: Class #1
    pool += u1(1) + u2(16) + b"java/lang/Object"; n += 1   # 3
    pool += u1(7) + u2(3); n += 1                  # 4: Class #3
    if ref is not None:
        b = ref.encode()
        pool += u1(1) + u2(len(b)) + b; n += 1
        pool += u1(7) + u2(5); n += 1              # 6: Class #5
    body = b""
    body += u2(0x0021)                             # public super
    body += u2(2) + u2(4)                          # this, super
    body += u2(0) + u2(0)                          # interfaces, fields
    body += u2(1)                                  # one method
    flags = 0x0101 if native else 0x0001           # ACC_NATIVE|ACC_PUBLIC
    body += u2(flags) + u2(1) + u2(1) + u2(0)      # flags, name, desc, attrs
    body += u2(0)                                  # class attributes
    return b"\xca\xfe\xba\xbe" + u2(0) + u2(52) + u2(n + 1) + pool + body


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

    # A reference is a CONSTANT_Class entry, not a descriptor. Pin it here so a
    # future rewrite of the search cannot quietly go back to substring
    # matching: ci run 48300999659 failed on exactly this, reporting that
    # NativeLibrary has no caller when NativeSelfTest calls it on line 99.
    if "A" not in class_info(_class_bytes(native=False, ref="A"))[1]:
        print("  FAIL a CONSTANT_Class reference to A is not seen as a reference")
        bad += 1
    else:
        print("  ok   a CONSTANT_Class reference is seen as a reference")

    # A class's OWN name is in its constant pool (this_class is a Class entry),
    # so `refs` always contains itself. That is why check_jar must skip the
    # file it is asking about and cannot just ask "does anyone name A". Assert
    # the premise, since the rest of the check depends on it.
    if "A" not in class_info(_class_bytes(native=True))[1]:
        print("  FAIL a class's own name is missing from its constant pool")
        bad += 1
    else:
        print("  ok   a class names itself, so callers must be counted elsewhere")

    # A class whose ONLY connection to the word is a Utf8 constant.
    def u1(v): return struct.pack(">B", v)
    def u2(v): return struct.pack(">H", v)
    pool = u1(1) + u2(6) + b"native" + u1(1) + u2(1) + b"A" + u1(7) + u2(2) + u1(7) + u2(5)
    body = u2(0x0021) + u2(3) + u2(4) + u2(0) + u2(0) + u2(0) + u2(0)
    blob = b"\xca\xfe\xba\xbe" + u2(0) + u2(52) + u2(6) + pool + body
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
        print(f"\n{'self-test FAILED' if bad else 'self-test passed (6 of 8)'}")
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
                # A CONSTANT_Class entry naming A, which is what a real call
                # site compiles to. See _class_bytes for why `LA;` was wrong.
                z_.writestr("B.class", _class_bytes(native=False, ref="A"))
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

    print(f"\n{'self-test FAILED' if bad else 'self-test passed (8 of 8)'}")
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
        refs_by_class = {}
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
            declares, refs = class_info(data)
            refs_by_class[n] = refs
            if declares:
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
            # Not automatically a failure: NativeProbe is the ABI witness and is
            # called through its own class name, so a jar can be correct with a
            # different set of wired classes. But a jar where NOTHING declares a
            # symbol the .so exports (the old shape) has no reachability at all.
            print("  FAIL every .so is packed and no class in the jar can call it")
            return 1
        wired = [n for n, _w in hit if n not in _debt_register()]
        if not wired:
            print("  FAIL every native-declaring class in the jar is on the debt register;"
                  " nothing is wired")
            return 1

        # 3. is any of those classes actually used? Three wrong ways, then this
        #    one, in that order:
        #
        #      a. search for the class NAME in every file -> matches the class
        #         itself, whose constant pool contains its own name. Vacuous.
        #      b. search for the DESCRIPTOR `LA;` -> that is how a signature
        #         names a type, not how a call site does. NativeSelfTest calls
        #         NativeLibrary on line 99 and writes no `L...;` of it, so this
        #         reported 'no caller' for a class with a caller.
        #      c. trust a substring either way.
        #
        #    The reference that matters is a CONSTANT_Class entry whose name is
        #    the target's internal name. That is what the verifier emits for
        #    `new X`, `X.foo()`, `invokestatic X.m` and the `catch` table alike.
        debt = _debt_register()
        for n, want in hit:
            internal = n[:-len(".class")]
            callers = [m for m in names
                       if m.endswith(".class") and m != n
                       and internal in refs_by_class.get(m, set())]
            if not callers:
                if n in debt:
                    print(f"    UNWIRED (declared debt): {n}")
                    print(f"      {debt[n]}")
                    continue
                print(f"  FAIL {n} is in the jar and no class refers to it,")
                print(f"        and it is not in {DEBT.name} with a reason")
                return 1
            print(f"    called from: {', '.join(sorted(callers)[:4])}"
                  + (" ..." if len(callers) > 4 else ""))
        # A register that never shrinks is a register that stopped meaning
        # anything. Say how long it is on every run so the number is visible.
        if debt:
            print(f"    {len(debt)} unwired class(es) on the debt register, each with a reason")
    wired = [n for n, _w in hit if n not in debt]
    print(f"  PASS: {len(wired)} of {len(hit)} native-declaring class(es) in the jar have a caller"
          + (f"; {len(hit) - len(wired)} on the debt register" if len(hit) - len(wired) else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
