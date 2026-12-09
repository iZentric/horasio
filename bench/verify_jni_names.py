#!/usr/bin/env python3
"""Check that every `native` method Java declares has a symbol Rust exports.

WHY THIS EXISTS
---------------
A JVM does not bind native methods by name at compile time, and it does not
bind them by "whatever looks close" at load time. It computes one exact
symbol name from the *declaring class and method*:

    native int Foo.nativeAbiVersion()   ->  Java_Foo_nativeAbiVersion

If that string is not in the shared object, `System.load` still succeeds --
the library is fine -- and then the first *call* throws
`UnsatisfiedLinkError`. Every one of our call sites catches `Throwable` and
falls back to Java, by design. So the failure mode is not a crash:

    the server boots, everything works, and the native path is never used.

That is the most expensive kind of bug: nothing is broken, the optimisation
is just zero. `bench/verify_abi_contract.py` checks that the ABI *number*
matches; it cannot see this, because it never compares a Java declaration to a
Rust symbol name. This script compares exactly that.

Wired into CI as the `jni-wiring` job. It is expected to fail until the
symbols are renamed or registered; the failure is the finding, not noise.

Run: python3 bench/verify_jni_names.py [--explain]
Exit 0 only when every Java declaration has a matching export.
"""

from __future__ import annotations

import pathlib
import re
import sys
from typing import Dict, List, Tuple

ROOT = pathlib.Path(".").resolve()

# Trees that ship. `bench/` and `compat/` hold test oracles and are excluded
# on purpose: a C file there is a reference implementation, not a shipped
# declaration.
SHIPPING = ["mods", "hybrid", "patches"]


def java_declarations() -> List[Tuple[str, str, str, str]]:
    """-> [(source, mangled_symbol, class, method)]"""
    out = []
    for tree in SHIPPING:
        for f in (ROOT / tree).rglob("*.java"):
            src = strip(f.read_text(encoding="utf-8", errors="replace"))
            pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", src, re.M)
            pkg = pkg.group(1) if pkg else ""
            for cls, body in _classes(src):
                full = f"{pkg}.{cls}" if pkg else cls
                for m in re.finditer(
                    r"\bnative\s+(?:@\w+\s+)*[\w$.<>\[\], ]+?\s+(\w+)\s*\(", body
                ):
                    name = m.group(1)
                    mangled = "Java_" + full.replace(".", "_") + "_" + name
                    out.append((str(f.relative_to(ROOT)), mangled, full, name))
    return out


def strip(src: str) -> str:
    """Drop comments and string literals.

    Not cosmetics: the first version of this script matched `class` and
    `native ... (` inside prose in a javadoc comment and reported a class
    called `referring`, then reported it as a missing symbol. A verifier that
    invents findings is worse than no verifier.
    """
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    src = re.sub(r'"(?:\\.|[^"\\])*"', '""', src)
    return src


def _classes(src: str) -> List[Tuple[str, str]]:
    """(class name, body) for every top-level-ish class, nesting included.

    Brace matching, not a regex for `class X {`, because a native method can
    sit inside an inner class or an interface, and the JVM mangles the name
    with the *declaring* class, not the file name.
    """
    # A Javadoc `{@code {...}}` used to count as a brace, so the body of a class
    # whose comment mentioned `{@code ...}` was cut short and every native method
    # after it disappeared from this checker without a word. `NativePerf` was
    # invisible for exactly that reason, which is how five unreachable methods
    # passed CI. Comments are stripped in `strip()`, so this counts real braces.
    found = []
    for m in re.finditer(r"\b(?:class|interface|enum)\s+(\w+)[^{]*\{", src):
        start = m.end()
        depth = 1
        i = start
        while i < len(src) and depth:
            if src[i] == "{":
                depth += 1
            elif src[i] == "}":
                depth -= 1
            i += 1
        found.append((m.group(1), src[start:i]))
    return found


def rust_exports() -> Dict[str, str]:
    """-> {symbol name: file} for every exported Rust symbol.

    Two forms, both real:
      * `#[no_mangle] pub ... fn NAME` exports NAME;
      * `#[no_mangle] #[export_name = "SYM"] pub ... fn NAME` exports SYM.
    The second form is how the kernels get their JVM names without renaming
    the Rust functions, so it must be parsed or this checker would report
    "missing" for every symbol it had just been given.
    """
    out: Dict[str, str] = {}
    for f in (ROOT / "native").rglob("*.rs"):
        src = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(
            # `#[export_name = "..."]` on its own (it implies no_mangle, and
            # using both is a compile error in this edition), or `#[no_mangle]`
            # alone, which exports the Rust name.
            r'(?:#\[export_name\s*=\s*"(?P<sym>[^"]+)"\]|#\[no_mangle\])'
            r'\s*pub\s+(?:unsafe\s+)?extern\s+"[Cc]"\s+fn\s+(?P<name>\w+)',
            src,
        ):
            symbol = m.group("sym") or m.group("name")
            out[symbol] = str(f.relative_to(ROOT))
    return out


def main() -> int:
    explain = "--explain" in sys.argv
    decls = java_declarations()
    exports = rust_exports()

    print(f"Java `native` declarations in the shipping trees: {len(decls)}")
    for src, mangled, cls, name in decls:
        print(f"  {cls}.{name}   (want symbol {mangled})")
    print(f"\nRust `#[no_mangle]` exports: {len(exports)}")
    for sym, src in sorted(exports.items()):
        print(f"  {sym}   ({src})")

    missing = [(s, m, c, n) for (s, m, c, n) in decls if m not in exports]

    # THE BARE-NAME FALLBACK IS NOT FREE, AND ASSUMING IT NEARLY SHIPPED A BUG.
    #
    # JNI tries `Java_a_b_C_foo` and then, as a second attempt, `foo`. So a
    # library that exports `foo` does satisfy a declaration named `foo` without
    # the mangled form -- but only through RegisterNatives, which this repo calls
    # nowhere. Worse, the original version of this check counted a bare-name
    # export as a match for ANY declaration, so when five methods in NativePerf
    # were declared as `clumpsPick` while the kernel exported `oxi_clumps_pick`,
    # the check printed PASS. The methods were unreachable: every call threw
    # UnsatisfiedLinkError, the call site caught it, and the server ran Java
    # while the log said the native path was active.
    #
    # The rule below is what actually decides reachability: a declaration is
    # satisfied only by its own mangled symbol. `--explain` prints the rename,
    # which is the fix that needs no C shim and no JNI_OnLoad.
    if not missing:
        print("\nPASS: every declared native method has an exported symbol.")
        return 0

    print(f"\nMISMATCH: {len(missing)} of {len(decls)} declarations have no symbol.")
    print("The library will load, every call will throw UnsatisfiedLinkError,")
    print("every call site will catch it, and the server will run pure Java.")
    if explain:
        print("\nFix: rename each Rust export to the mangled name, or call")
        print("RegisterNatives from a JNI_OnLoad. Renaming is smaller.")
        for src, mangled, cls, name in missing:
            want = mangled
            print(f"  {src}: {cls}.{name} -> {want}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
