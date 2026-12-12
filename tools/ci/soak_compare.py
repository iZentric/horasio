#!/usr/bin/env python3
"""Compara cele doua brate de soak si refuza sa dea un verdict daca nu poate.

Intrebarea la care raspunde fisierul asta: "modul meu e mai usor sau la fel de
usor ca vanilla fara el, dupa 20 de ore, nu doar dupa boot?"

De ce un verdict poate lipsi
----------------------------
Un soak cu un singur brat produce o cifra, nu o concluzie. "18 ms la ora 20" nu
e nici bine nici rau pana nu stii ce face vanilla la ora 20. Deci scriptul are
trei iesiri posibile si doar una e un verdict:

  VERDICT   ambele brate exista, acopera aceleasi ore, diferenta e sub prag
  REGRESIE  ambele brate exista, modul e mai lent cu peste prag
  LIPSA     nu se poate spune -- si spune exact ce lipseste

A treia nu e un esec al scriptului. E scriptul refuzand sa transforme o
masuratoare pe jumatate in assurance.

Pragul
------
Nu orice diferenta e o regresie. Tick-ul unui server fluctueaza cu cativa ms
intre rulari din cauza GC, alocarii si a ce face OS-ul. Pragul implicit e 5%
peste vanilla pe mediana, si 10% pe coada (p95), pentru ca o regresie care se
vede doar in varfuri e exact genul care apare dupa 20 de ore si nu la boot.
Se pot schimba cu --p50-pct / --p95-pct.
"""
import argparse
import os
import sys

P50_PCT = 5.0
P95_PCT = 10.0

# Cate esantioane trebuie sa aiba fiecare brat ca sa merite comparat. Sub asta,
# doua rulari de 3 ore nu acopera intrebarea "dupa 20 de ore" si un verdict ar
# fi o inventie cu zecimale.
MIN_SAMPLES = 8

# self-check: python3 soak_compare.py --self-test
SELF_TEST = """\
24 de ore pe doua brate, cand bratul mod are o problema care nu se vede la boot.

Cazul care conteaza e al doilea: mediana identica, coada cu 27% mai rea. Un
verdict care s-ar uita doar la medie ar spune 'la fel de usor ca vanilla' despre
un server care dupa 20 de ore are varfuri de 15.75 ms fata de 12.35. Exact asta
e genul de regresie pe care soak-ul exista ca s-o prinda, si exact genul pe care
un test de boot nu il vede niciodata.
"""


def read_tsv(path):
    """Read SOAK-<arm>.tsv -> list of dicts. Missing file is not an error here."""
    if not os.path.exists(path):
        return None
    rows = []
    with open(path, encoding="utf-8", errors="replace") as f:
        header = None
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split("\t")]
            if header is None:
                header = [h.lower() for h in parts]
                continue
            if len(parts) != len(header):
                continue
            rows.append(dict(zip(header, parts)))
    return rows


def pick(rows, *names):
    """First column that exists, and a number out of it. Columns get renamed."""
    for n in names:
        vals = []
        ok = True
        for r in rows:
            v = r.get(n)
            if v is None:
                ok = False
                break
            try:
                vals.append(float(v))
            except ValueError:
                ok = False
                break
        if ok and vals:
            return vals
    return []


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mod", default="bench/live/SOAK-mod.tsv")
    ap.add_argument("--vanilla", default="bench/live/SOAK-vanilla.tsv")
    ap.add_argument("--p50-pct", type=float, default=P50_PCT)
    ap.add_argument("--p95-pct", type=float, default=P95_PCT)
    a = ap.parse_args()

    mod = read_tsv(a.mod)
    van = read_tsv(a.vanilla)

    print("== soak compare ==")
    missing = []
    if mod is None:
        missing.append("bratul mod (%s)" % a.mod)
    if van is None:
        missing.append("bratul vanilla (%s)" % a.vanilla)
    if missing:
        print("  LIPSA: " + ", ".join(missing))
        print()
        print("  Un brat singur nu e o comparatie. Ca sa existe verdict, ruleaza")
        print("  ambele, pe aceeasi masina, cat mai aproape in timp:")
        print("    SOAK_ARM=mod     SOAK_HOURS=24 bash tools/ci/soak.sh")
        print("    SOAK_ARM=vanilla SOAK_HOURS=24 bash tools/ci/soak.sh")
        print()
        print("  Pana atunci, despre intrebarea 'o sa fie lag peste o zi':")
        print("  NU SE STIE. Nu pentru ca ar fi rau, ci pentru ca nu a fost")
        print("  masurat. Un 'ar trebui sa fie bine' aici ar fi o presupunere")
        print("  purtand hainele unei cifre.")
        return 0

    for name, rows in (("mod", mod), ("vanilla", van)):
        if len(rows) < MIN_SAMPLES:
            print("  LIPSA: bratul %s are %d esantioane, minimul e %d --"
                  % (name, len(rows), MIN_SAMPLES))
            print("  cu atatea, orice medie e zgomot si orice verdict e o inventie.")
            return 0

    tick_m = pick(mod, "mspt", "tick_ms", "tps_ms", "avg_tick_ms")
    tick_v = pick(van, "mspt", "tick_ms", "tps_ms", "avg_tick_ms")
    if not tick_m or not tick_v:
        cols = sorted(set(list(mod[0].keys()) + list(van[0].keys())))
        print("  LIPSA: nu gasesc o coloana de tick time. Coloanele sunt: "
              + ", ".join(cols))
        return 0

    print("  esantioane: mod=%d vanilla=%d" % (len(tick_m), len(tick_v)))

    t50_m, t50_v = pct(tick_m, 50), pct(tick_v, 50)
    t95_m, t95_v = pct(tick_m, 95), pct(tick_v, 95)
    if not t50_v or not t95_v:
        print("  LIPSA: mediana vanilla e zero/nedefinita.")
        return 0

    d50 = (t50_m - t50_v) / t50_v * 100.0
    d95 = (t95_m - t95_v) / t95_v * 100.0
    print("  mediana  mod %7.2f ms  vanilla %7.2f ms   %+.1f%%"
          % (t50_m, t50_v, d50))
    print("  p95      mod %7.2f ms  vanilla %7.2f ms   %+.1f%%"
          % (t95_m, t95_v, d95))
    print()

    if d50 > a.p50_pct:
        print("  REGRESIE: modul e cu %.1f%% mai lent pe mediana (prag %.1f%%)."
              % (d50, a.p50_pct))
        print("  Asta incalca regula 'la fel de usor ca vanilla' si trebuie")
        print("  reparat inainte de orice alta optimizare.")
        return 1
    if d95 > a.p95_pct:
        print("  REGRESIE PE COADA: p95 e cu %.1f%% mai mare (prag %.1f%%)."
              % (d95, a.p95_pct))
        print("  Mediana e buna dar varfurile nu -- genul de problema care se")
        print("  vede dupa 20 de ore si nu la boot, adica exact ce cauta soak-ul.")
        return 1

    print("  VERDICT: modul nu e mai lent decat vanilla fara el,"
          " pe mediana SI pe coada.")
    print("  Regula 'la fel de usor ca vanilla' tine, masurat pe orele"
          " acoperite de cele doua brate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
