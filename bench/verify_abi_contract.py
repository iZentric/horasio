#!/usr/bin/env python3
"""
ABI_VERSION există în două locuri: Rust (ohi_abi_version) și Java
(BackendSelector.EXPECTED_ABI). Trebuie să fie egale.

De ce un script separat: dacă diferă, jar-ul refuză biblioteca și serverul
rulează pe Java pur. Adică NU crapă — doar merge încet, iar cineva se întreabă
de ce „optimizarea nu face nimic". Un bug care nu se plânge e cel mai scump.

De ce nu se verifică la compile-time: sunt două limbaje, două build-uri.
Singurul loc unde se pot compara e un pas care le citește pe amândouă.

Rulare: python3 bench/verify_abi_contract.py
"""

from __future__ import annotations

import pathlib
import re
import sys

RUST = pathlib.Path("native/kernels/spatial_hash/src/jni.rs")
# EXPECTED_ABI sta in BackendSelector; declaratia nativa sta in NativeProbe.
# Sunt doua fisiere diferite — prima versiune a scriptului le confunda.
JAVA_SELECTOR = pathlib.Path(
    "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/backend/BackendSelector.java"
)
JAVA_PROBE = pathlib.Path(
    "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/NativeProbe.java"
)


def main() -> int:
    problems = []

    if not RUST.exists():
        problems.append(f"{RUST} lipseste")
    if not JAVA_SELECTOR.exists():
        problems.append(f"{JAVA_SELECTOR} lipseste")
    if not JAVA_PROBE.exists():
        problems.append(f"{JAVA_PROBE} lipseste")
    if problems:
        for p in problems:
            print(f"FAIL  {p}")
        return 1

    rust_src = RUST.read_text(encoding="utf-8")
    java_src = JAVA_SELECTOR.read_text(encoding="utf-8")
    probe_src = JAVA_PROBE.read_text(encoding="utf-8")

    m_rust = re.search(r"pub const ABI_VERSION:\s*i32\s*=\s*(\d+)\s*;", rust_src)
    if not m_rust:
        print(f"FAIL  {RUST}: nu gasesc 'pub const ABI_VERSION: i32 = N;'")
        return 1

    m_java = re.search(r"EXPECTED_ABI\s*=\s*(\d+)\s*;", java_src)
    if not m_java:
        print(f"FAIL  {JAVA_SELECTOR}: nu gasesc 'EXPECTED_ABI = N;'")
        return 1

    rust_abi = int(m_rust.group(1))
    java_abi = int(m_java.group(1))

    # Exportul C trebuie să existe, altfel Java primește UnsatisfiedLinkError
    # și tratează biblioteca ca stricată — corect, dar inutil dacă e o simplă
    # uitare.
    if "fn ohi_abi_version" not in rust_src:
        problems.append(f"{RUST}: lipseste exportul 'ohi_abi_version'")

    if "nativeAbiVersion" not in probe_src:
        problems.append(f"{JAVA_PROBE}: lipseste declaratia 'nativeAbiVersion'")

    if rust_abi != java_abi:
        problems.append(
            f"ABI nu se potriveste: Rust={rust_abi}, Java={java_abi}. "
            f"Jar-ul ar refuza biblioteca si ar rula pe Java pur, fara sa spuna clar de ce."
        )

    if problems:
        for p in problems:
            print(f"FAIL  {p}")
        return 1

    print(f"PASS  ABI_VERSION consistent: Rust={rust_abi}, Java={java_abi}")
    print("PASS  exportul 'ohi_abi_version' exista in Rust si e declarat in Java")
    print()
    print("NEVERIFICAT AICI: ca Rust chiar compileaza si exporta simbolul.")
    print("Se vede in `cargo build --release` si in `nm` pe .so.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
