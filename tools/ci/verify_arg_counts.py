#!/usr/bin/env python3
"""Fiecare `#[allow(clippy::too_many_arguments)]` trebuie să acopere o funcție
care chiar are prea multe argumente.

De ce e nevoie de scriptul ăsta: `#[expect]` ar face asta singur, refuzând să
compileze dacă lint-ul nu apare. Dar `expect` are o problemă mai gravă decât
lipsa verificării — se poate declanșa pe un motiv care nu are legătură cu
argumentele (o funcție care deleagă, un mod compilat altfel, un clippy mai
vechi) și atunci oprește build-ul pe un lucru care nu e greșit. Am lovit asta
de trei ori la rând.

`allow` nu are cum să fie neîndeplinit. Verificarea se mută aici, unde știu
exact ce număr aștept.

Ce verifică:
  1. fiecare allow e urmat de o funcție (nu de un mod sau alt atribut)
  2. numărul real de argumente e peste limita clippy (7)
  3. semnătura chiar se termină unde cred eu (paranteze echilibrate)

Rulare: python3 tools/ci/verify_arg_counts.py
"""
import glob
import re
import sys

LIMIT = 7


def arg_count(lines, start):
    """Numără parametrii funcției a cărei `fn nume(` e la linia `start`."""
    first = lines[start]
    open_paren = first.find("(")
    if open_paren < 0:
        return None
    buf = first[open_paren + 1:]
    i = start
    while buf.count("(") > buf.count(")") or ")" not in buf:
        i += 1
        if i >= len(lines):
            return None
        buf += "\n" + lines[i]
    inner = buf[: buf.rfind(")")]
    if not inner.strip():
        return 0
    depth = 0
    n = 1
    for ch in inner:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        elif ch == "," and depth == 0:
            n += 1
    return n


def main():
    files = sorted(glob.glob("native/kernels/*/src/*.rs"))
    files += sorted(glob.glob("native/kernels/*/src/**/*.rs", recursive=True))
    files = sorted(set(files))

    checked = 0
    fails = []

    for path in files:
        with open(path) as f:
            lines = f.read().split("\n")
        for i, line in enumerate(lines):
            if "clippy::too_many_arguments" not in line:
                continue
            if not line.strip().startswith("#["):
                continue
            # de la allow în jos, sar peste atribute până la fn
            j = i + 1
            while j < len(lines) and re.match(r"\s*#\[", lines[j]):
                j += 1
            if j >= len(lines):
                fails.append("%s:%d  allow fara functie dupa el" % (path, i + 1))
                continue
            m = re.match(r"\s*(?:pub )?(?:const )?(?:unsafe )?(?:extern \"C\" )?fn\s+(\w+)\s*\(", lines[j])
            if not m:
                fails.append("%s:%d  allow nu e urmat de o functie: %r"
                             % (path, i + 1, lines[j].strip()[:60]))
                continue
            n = arg_count(lines, j)
            if n is None:
                fails.append("%s:%d  %s: semnatura nu se inchide" % (path, j + 1, m.group(1)))
                continue
            if n <= LIMIT:
                fails.append("%s:%d  %s are %d argumente, sub limita %d -- allow-ul nu e justificat"
                             % (path, j + 1, m.group(1), n, LIMIT))
                continue
            checked += 1

    if fails:
        for f in fails:
            print("  FAIL  " + f)
        print("\n  %d probleme. Un allow nejustificat ascunde un lint care ar fi fost real." % len(fails))
        return 1

    print("  OK: %d exceptii, toate acopera functii cu peste %d argumente" % (checked, LIMIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
