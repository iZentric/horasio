# Catalog: ce intră în server, și ce parte din el se mută în Rust

> **Pe scurt:** `server.jar` e CatServer **normal, nerecompilat`. Modurile și
> pluginurile sunt **ale tale, normale**. Singurul lucru scris de noi e un `.so`
> în Rust, plus un `if` de trei linii în codul lor. Vezi `docs/CE-SE-LIVREAZA.md`.

Owner-ul a spus regula într-o propoziție: **„îmi dai un mod sau un plugin și îl
faci special pentru serverul nostru, dar fără să refaci mecanicile — doar
părțile care pot sta în Rust."**

Ăsta e contractul. Mai jos e exact, nu filozofic.

---

## Regula, în trei propoziții

1. **Modul sau pluginul rămâne al lui.** Nu se rescrie, nu se fork-uiește, nu se
   „portează". Se ia versiunea lui oficială pentru 1.16.5 și se instalează.
2. **Doar o funcție, sau câteva, se mută în Rust** — cea care e *pură*: intră
   numere, ies numere. Fără lume, fără entități, fără evenimente, fără rețea.
3. **Restul rămâne în Java**, neatins. Dacă librăria Rust lipsește, modul rulează
   exact ca înainte. Nu există „modul nostru", există modul lui plus un `if`.

**Un mod nu e stricat dacă rezultatul e identic.** De aceea fiecare mutare are
vectori de aur transcriși din sursa Java, iar o diferență e un test picat, nu o
„îmbunătățire".

---

## Cum arată un candidat bun

| Criteriu | De ce |
|---|---|
| funcția e pură (intră/iese numere) | poate fi mutată fără să atingă lumea |
| e apelată des (pe tick, pe jucător) | altfel nu merită mutată |
| nu atinge Bukkit/Forge | altfel ai nevoie de o JVM în Rust |
| are o sursă lizibilă, cu licență clară | poți transcrie și poți publica diff-ul |

Exemple din ce e deja în catalog: bucla de numărare a unui cuptor
(Farmer's Delight), decizia de AFK (EssentialsX), perechile de coliziune,
scrierea unui pachet în buffer.

## Cum arată un candidat prost

- „ia tot modul și fă-l în Rust" — asta e rescriere, nu mutare;
- orice atinge `Level`, `Entity`, `TileEntity` cu date din lume;
- orice ascultă evenimente;
- orice desenează ceva pe client (nu se poate atinge deloc: clientul e al
  jucătorului).

---

## Ce e în catalogul de pe site

Secțiunea **Catalog** (`#catalog`) e structurată pe **cutii mici, una per
versiune**, exact ca `kernelos.org/changelogs`. Fiecare cutie:

- are un număr de versiune, un titlu scurt și **hash-ul commit-ului**;
- duce la versiunea întreagă, cu linii etichetate:
  `adăugat`, `măsurat`, `reparat`, `verificat`, `citat`, `hotărât`;
- e verificată de `bench/verify_changelog.py` (40 de verificări): hash-ul
  există, data e a commit-ului, cutiile sunt în aceeași ordine ca versiunile,
  iar **ultima versiune de pe pagină este chiar `HEAD`**.

O cutie nouă se adaugă la fiecare schimbare reală. Un catalog mai vechi decât
codul e un catalog care minte prin omisiune — de aceea verificarea pică, nu
avertizează.

---

## Ce urmează, în ordinea în care aș cere-o

1. **Tu dai lista de moduri și pluginuri** (nume + versiune + dacă au parte de
   client). Fără ea, catalogul rămâne la cele patru intrări de azi.
2. Pentru fiecare, eu scriu în catalog: ce funcție se mută, ce rămâne în Java,
   ce vectori de aur o verifică.
3. Doar ce trece pragul de 2% din tick se mută. Restul rămâne în Java, cu
   motivul scris — „nu merită" e un răspuns acceptat, dacă e argumentat.

Asta e tot ce înseamnă „special pentru serverul nostru": **nu un mod nou, ci un
mod al tău cu o bucată din el rulând în Rust.**
