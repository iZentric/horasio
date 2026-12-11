#!/usr/bin/env python3
"""Jurnalul de soak trebuie să fie o dovadă, nu un text.

Un jurnal în care nu ai încredere e mai rău decât niciunul: te uiți la el,
vezi "+5.8%", și iei o decizie. Dacă rândul acela are o coloană în plus,
procentul e calculat din altă coloană și nimeni nu află.

Ce verifică, în ordine:
  1. headerul are exact coloanele declarate (ordinea contează, pentru că e
     citită pozițional de awk/python)
  2. fiecare rând are exact numărul de coloane al headerului
  3. fiecare rulare are un commit -- altfel nu știi ce cod a produs cifrele
  4. pantele sunt numere reale, nu nan/inf/None
  5. scara (ore + eșantioane) e consecventă cu numărul de eșantioane

Rulează în CI la fiecare build. Nu cere un jurnal existent: proiectul care nu
a rulat încă 24h nu are ce înregistra, iar asta nu e o eroare.
"""
import sys
import os

LEDGER = "bench/history/runs.tsv"

COLS = [
    "data_utc", "commit", "ore", "esantioane",
    "tick_prim_ms", "tick_ultim_ms", "tick_max_ms", "panta_pct",
    "rss_prim_mb", "rss_ult_mb", "rss_panta_pct",
    "gc_pauze", "gc_ms", "gc_pct_timp", "scara",
]


def fail(msg, fails):
    fails.append(msg)
    print("  FAIL  " + msg)


def main():
    if not os.path.exists(LEDGER):
        print("  goaled: nu exista %s -- nicio rulare de 24h inca." % LEDGER)
        print("  Nu e o eroare: un proiect care nu a rulat 24h nu are ce inregistra.")
        return 0

    fails = []
    with open(LEDGER) as f:
        rows = [l.rstrip("\n").split("\t") for l in f if l.strip()]

    if not rows:
        fail("jurnal gol dar existent", fails)
        return 1

    head, data = rows[0], rows[1:]
    if head != COLS:
        fail("header diferit de schema: %d coloane vs %d asteptate" % (len(head), len(COLS)),
             fails)
        # nu continuăm cu o schemă necunoscută: comparațiile ar fi pe altă coloană
        for m in fails:
            print("  " + m)
        return 1

    if not data:
        print("  OK: header corect, nicio rulare inregistrata (inca)")
        return 0

    idx = {c: i for i, c in enumerate(head)}
    for n, r in enumerate(data, start=2):
        if len(r) != len(head):
            fail("randul %d: %d coloane, headerul are %d" % (n, len(r), len(head)), fails)
            continue
        if not r[idx["commit"]]:
            fail("randul %d: fara commit -- nu se stie ce cod a produs cifrele" % n, fails)
        for col in ("panta_pct", "rss_panta_pct", "gc_pct_timp"):
            v = r[idx[col]].strip()
            if v:
                try:
                    x = float(v)
                except ValueError:
                    fail("randul %d: %s=%r nu e numar" % (n, col, v), fails)
                    continue
                if x != x or x in (float("inf"), float("-inf")):
                    fail("randul %d: %s=%r nu e finit" % (n, col, v), fails)
        # scara declarată trebuie să corespundă eșantioanelor
        scara = r[idx["scara"]].strip()
        n_es = r[idx["esantioane"]].strip()
        if scara and n_es and scara.rstrip("esant").strip() != n_es:
            fail("randul %d: scara %r nu se potriveste cu %r esantioane"
                 % (n, scara, n_es), fails)

    # ordinea cronologică: un jurnal în care timpul merge înapoi înseamnă că
    # cineva a rescris rânduri în loc să adauge
    stamps = [r[idx["data_utc"]] for r in data if len(r) == len(head)]
    if stamps != sorted(stamps):
        fail("rândurile nu sunt în ordine cronologică -- s-a rescris, nu s-a adăugat", fails)

    if fails:
        print("\n  %d probleme. Jurnalul nu e o dovada pana nu trece." % len(fails))
        return 1

    print("  OK: %d rulari, %d coloane, scara consecventa, ordine cronologica"
          % (len(data), len(head)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
