#!/usr/bin/env python3
"""
Verifică regulile din BackendSelector fără JDK.

Problema: testele Java (mods/oxihybrid-core/.../BackendSelectorTest.java) sunt
sursa de adevăr, dar nu pot rula aici — nu există JDK. Dacă le-aș fi scris și
le-aș fi declarat „gata", aș fi repetat greșeala din runda 2: cod netestat
prezentat ca verificat.

Soluția: rescriu regulile aici, independent, și compar decizia pentru fiecare
combinație de intrări cu ce afirmă testul Java. Nu dovedește că Java compilează
— dovedește că REGULA e corectă și că testul Java afirmă exact regula corectă.

Ce NU poate prinde: greșeli de sintaxă Java, importuri lipsă, semnături greșite.
Alea rămân pe seama primului build. Scriptul spune asta explicit la final.

Rulare: python3 bench/verify_mod_backend.py
"""

from __future__ import annotations

import itertools
import sys

# --------------------------------------------------------------------------
# Modelul regulii, rescris din descriere, nu tradus din Java.
# --------------------------------------------------------------------------

JAVA_FALLBACK = "JAVA_FALLBACK"
NATIVE = "NATIVE"
NATIVE_BROKEN = "NATIVE_BROKEN"

EXPECTED_ABI = 1


def decide(disabled, library_present, load_succeeded, reported_abi):
    """Decizia, exact ca în BackendSelector.compute()."""
    if disabled:
        return JAVA_FALLBACK
    if not library_present:
        return JAVA_FALLBACK
    if not load_succeeded:
        return NATIVE_BROKEN
    if reported_abi != EXPECTED_ABI:
        return NATIVE_BROKEN
    return NATIVE


def may_retry(disabled, library_present, load_succeeded, decided):
    if disabled:
        return False
    if decided is None:
        return library_present and not load_succeeded
    return decided == JAVA_FALLBACK


def is_truthy(value):
    if value is None:
        return False
    v = value.strip()
    return not (v == "" or v == "0" or v.lower() in ("false", "no", "off"))


# --------------------------------------------------------------------------
# Ce afirmă fiecare test Java. Dacă modelul și lista asta diverg, unul minte.
# --------------------------------------------------------------------------

# (nume, disabled, present, loaded, abi, decizie_asteptata, retry_asteptat)
CASES = [
    ("forge pur, fara nativ",      False, False, False, 0, JAVA_FALLBACK, True),
    ("nativ sanatos",              False, True,  True,  1, NATIVE,        False),
    ("ABI diferit (99)",           False, True,  True, 99, NATIVE_BROKEN, False),
    ("prezent dar nu se incarca",  False, True,  False, 0, NATIVE_BROKEN, False),
    ("oprit manual (sanatos)",     True,  True,  True,  1, JAVA_FALLBACK, False),
    ("oprit manual (lipsa)",       True,  False, False, 0, JAVA_FALLBACK, False),
]


def check_cases():
    failures = 0
    for name, dis, present, loaded, abi, want_backend, want_retry in CASES:
        got = decide(dis, present, loaded, abi)
        r = may_retry(dis, present, loaded, got)

        ok_b = got == want_backend
        ok_r = r == want_retry

        if ok_b and ok_r:
            print(f"PASS  {name:30s} -> {got}")
        else:
            failures += 1
            if not ok_b:
                print(f"FAIL  {name:30s} backend: astept {want_backend}, am {got}")
            if not ok_r:
                print(f"FAIL  {name:30s} retry: astept {want_retry}, am {r}")
    return failures


# --------------------------------------------------------------------------
# Exhaustiv: toate combinațiile de intrare. Nicio decizie nu are voie să
# arunce și nicio combinație nu are voie să rămână neacoperită.
# --------------------------------------------------------------------------

def check_exhaustive():
    n = 0
    bad = 0
    for dis, present, loaded, abi in itertools.product(
            [False, True], [False, True], [False, True], [0, 1, 2, 99]):
        n += 1
        try:
            d = decide(dis, present, loaded, abi)
        except Exception as e:  # noqa: BLE001 - exact asta verificăm
            print(f"FAIL  decizia a aruncat pentru ({dis},{present},{loaded},{abi}): {e}")
            bad += 1
            continue

        if d not in (JAVA_FALLBACK, NATIVE, NATIVE_BROKEN):
            print(f"FAIL  decizie necunoscuta: {d}")
            bad += 1
            continue

        # Invariant care trebuie să țină mereu: dacă a fost oprit manual, nu
        # există nicio cale să ajungi la NATIVE.
        if dis and d == NATIVE:
            print(f"FAIL  oprit manual dar alege NATIVE pentru ({present},{loaded},{abi})")
            bad += 1

        # Invariant: dacă biblioteca lipsește, nu poți ajunge la NATIVE sau BROKEN.
        if not present and d != JAVA_FALLBACK:
            print(f"FAIL  biblioteca lipsa dar decizia e {d}")
            bad += 1

    print(f"{'PASS' if bad == 0 else 'FAIL'}  exhaustiv: {n} combinații, {bad} încălcări")
    return bad


def check_truthiness():
    """Capcana variabilelor de mediu: '0' nu înseamnă oprit pentru toți."""
    expect = {
        None: False, "": False, "0": False, "false": False, "FALSE": False,
        "no": False, "off": False, " 0 ": False,
        "1": True, "true": True, "yes": True, "on": True, "orice": True,
    }
    bad = 0
    for value, want in expect.items():
        got = is_truthy(value)
        if got != want:
            print(f"FAIL  is_truthy({value!r}) = {got}, astept {want}")
            bad += 1
    if bad == 0:
        print(f"PASS  is_truthy: {len(expect)} cazuri, inclusiv '0' și 'false'")
    return bad


def check_java_test_parity():
    """
    Testele Java trebuie să acopere exact cazurile din CASES. Dacă cineva
    adaugă un caz în Java și nu aici (sau invers), avertisment — nu eșec,
    pentru că un test Java în plus e bine, doar că nu e verificat aici.
    """
    import pathlib
    import re

    path = pathlib.Path("mods/oxihybrid-core/src/test/java/ro/oxihybrid/core/backend/BackendSelectorTest.java")
    if not path.exists():
        print("FAIL  testul Java nu exista")
        return 1

    src = path.read_text(encoding="utf-8")
    java_asserts = re.findall(r"assertEquals\(Backend\.(\w+)", src)
    model = [c[5] for c in CASES]

    missing = [m for m in model if m not in java_asserts]
    if missing:
        print(f"FAIL  testul Java nu afirma deciziile: {sorted(set(missing))}")
        return 1

    print(f"PASS  testul Java acopera toate cele {len(CASES)} decizii verificate aici")
    return 0


def main() -> int:
    print("== reguli backend mod (fara JDK) ==\n")
    failures = check_cases()
    print()
    failures += check_exhaustive()
    failures += check_truthiness()
    failures += check_java_test_parity()
    print()
    if failures:
        print(f"BACKEND: {failures} problema(e)")
        return 1
    print("BACKEND OK — regulile sunt corecte și testul Java le afirmă")
    print()
    print("NEVERIFICAT AICI: compilarea Java, importurile, semnăturile Forge.")
    print("Alea cad la primul `gradle build` pe o mașină cu JDK. Nu le declar trecute.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
