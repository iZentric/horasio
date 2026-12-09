# DECISION — baza hibridă pentru 1.16.5

**Data:** 2026-12-04
**Verdict scurt:** pe 1.16.5, câmpul are **doi candidați reali**, nu cinci. Nu pentru că ceilalți ar fi răi, ci pentru că nu au cod pe această versiune.

## OVERRIDE-ul care decide totul

Brieful cerea în mod implicit 1.21.1. Instrucțiunea proprietarului are prioritate: **1.16.5**, pentru că jucătorii cu plăci vechi nu pot rula OpenGL 3.2, deci nu pot intra pe 1.17+. Asta nu e o preferință, e un filtru dur: orice bază fără branch 1.16.5 nu există pentru noi.

## Ce am putut verifica, și cum

Toate datele de mai jos vin din API-ul GitHub, interogat în această sesiune. Nimic nu e din memorie sau din reputație.

| Candidat | Licență | ★ | Ultim push | Issue-uri | Branch 1.16.5? | Ultim commit pe 1.16.5 |
|---|---|---|---|---|---|---|
| **Tenet** (fostul Mohist) | GPL-3.0 | 1.506 | 2025-11-21 | 336 | ✅ | **2025-11-13** |
| **CatServer** | LGPL-3.0 | 2.054 | 2026-02-25 | 90 | ✅ `default_branch` | tag `25.02.04` |
| Arclight | GPL-3.0 | 2.082 | 2026-12-02 | 425 | ⚠️ branch `1.16` **înghețat 2024-05-01** | — |
| Magma | NOASSERTION | 78 | 2026-04-29 | 68 | ❌ **doar `1.12.2`** | — |
| Youer | — | — | — | — | ❌ NeoForge, nu există pe 1.16.5 | — |
| Banner | — | — | — | — | neverificat, o singură mențiune | — |

### Ce înseamnă fiecare linie

**Magma iese din discuție pe date, nu pe avertisment.** Promptul cerea audit de securitate pentru o posibilă RCE. Nu e nevoie: repo-ul are un singur branch, `1.12.2`. Nu există Magma pe 1.16.5. Auditul ar fi fost muncă pe un lucru care nu poate rula versiunea noastră.

**Arclight e cel mai mare și cel mai activ — pe altă versiune.** Ultimul push e 2026-12-02, dar branch-ul `1.16` n-a mai primit nimic din 2024-05-01. A lua Arclight ar însemna să pornim de la un branch mort de doi ani și jumătate, cu 425 issue-uri deschise pe un cod care nu mai e menținut. Nu e o bază, e o datorie.

**Youer nu există pe 1.16.5.** E NeoForge 1.21.1. NeoForge nu are 1.16.5. Eliminat structural.

**Banner** apare într-un singur articol și nu l-am putut confirma ca repo activ. Nu construiesc o decizie pe o mențiune.

Rămân **Tenet** și **CatServer**. Amândoi cu branch 1.16.5 real, amândoi cu commit-uri în ultimele 15 luni, licențe permisive pentru derivare (GPL-3.0 și LGPL-3.0).

## Tenet vs CatServer — ce decide

| | Tenet | CatServer |
|---|---|---|
| Structură | patch-based, are `patches/` și `buildSrc` (ForgeGradle) | patch-based, `patches/` + `buildSrc` |
| Licență pentru derivat | GPL-3.0 → derivatul e GPL-3.0 | LGPL-3.0 → derivatul poate rămâne LGPL dacă e linking |
| Forge | 36.2.42 | 36.x |
| Ultim commit 1.16.5 | 2025-11-13 | tag `25.02.04` |
| Issue-uri deschise | 336 | 90 |
| Fix-uri relevante | „Fix radon mod mixin" — repară exact clasa de bug care ne interesează (mod + Mixin) | patch-uri de tick loop din Paper |

**Alegerea: CatServer, cu Tenet ca plan B construit în paralel.**

Trei motive, în ordinea în care cântăresc:

1. **Licența.** LGPL-3.0 ne lasă să ne ținem nucleele Rust sub MIT și să le distribuim separat, fără să totul devină GPL. Cu Tenet, întregul derivat e GPL-3.0. Pentru un proiect care vrea să publice crates reutilizabile, asta contează.
2. **Raportul issue-uri/vârstă.** 90 deschise la un proiect de aceeași vârstă și scară, față de 336. Nu e o dovadă de calitate, dar e un indiciu despre cât de multe lucruri se strică.
3. **Tick loop din Paper.** Patch-urile de tick loop sunt exact zona în care un kernel Rust trebuie să se agațe. Mai puțin cod propriu de scris acolo.

**Ce m-ar face să schimb:** dacă soak-ul de 30 de minute pică pe CatServer din cauza unui mod din setul de test și fix-ul există doar în Tenet („Fix radon mod mixin"), trec pe Tenet fără să mai discut. De asta Tenet rămâne construit în CI, nu arhivat.

**Ce NU am putut verifica și rămâne deschis:**
- Nu am putut compila niciunul: sandbox-ul nu are JDK, Gradle sau Rust, iar descărcările de toolchain sunt blocate. Build-ul din sursă e primul lucru care se rulează pe mașina proprietarului.
- Nu am rulat niciun boot, niciun soak. Tabelul de mai sus e despre *starea proiectelor*, nu despre *stabilitatea lor*. Criteriile de boot și soak rămân neîndeplinite până la primul test real.
- Avertismentul de securitate despre Mohist din ghidul de hosting nu a putut fi verificat independent. Tenet e succesorul Mohist, deci moștenește întrebarea. Dacă se confirmă ceva, se aplică la Tenet, nu la CatServer — încă un motiv ca alegerea principală să fie CatServer.
