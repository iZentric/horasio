# Cum îmi dai un mod, și ce se întâmplă cu el

Ai cerut: *„îți dau modul ție, îl optimizezi pentru serverul în Rust, și funcționează
la fel, fără probleme."*

Asta se poate face. Are însă o condiție care decide totul, și e mai bine s-o știi
înainte să pierdem o săptămână: **modul trebuie să fie deja un mod de server.**
Multe nu sunt. Un mod care desenează ceva pe ecran nu are ce căuta în Rust, pentru
că Rust-ul nostru nu atinge clientul niciodată.

Mai jos e exact ce fac, în ordine, și unde se rupe lanțul dacă se rupe.

---

## Pasul 0 — aruncă jar-ul într-un folder

```bash
python3 mods/oxihybrid-core/tooling/check_mod.py /cale/catre/mod.jar
```

Îți spune, în două secunde, dacă modul e candidat. Citește `META-INF/mods.toml`,
semnătura jar-ului și configul de mixin-uri. Nu are nevoie de Java, de Forge sau
de server.

Trei rezultate posibile:

| Rezultat | Ce înseamnă | Ce fac |
|---|---|---|
| `BLOCKED` | jar semnat, sau nu e mod Forge, sau nu are `modId` | nu se poate atinge fără să strici ce verifică clientul la login |
| `CANDIDATE` + warning de mixin | are `*.mixins.json` | e primul de testat: hibrizii rescriu exact clasele pe care le petichește mixin-ul |
| `CANDIDATE` | curat | se poate lucra |

Comanda are `--self-test`, care construiește jar-uri false în memorie și verifică
că instrumentul spune lucrul corect despre fiecare. Un verificator care n-a fost
rulat niciodată e o părere.

---

## Pasul 1 — de ce nu pot doar „rescrie modul în Rust"

Pentru că modul tău trebuie să încarce **la tine pe client**. Forge verifică la
login ce moduri ai, cu ce ID-uri și ce versiuni. Dacă serverul trimite altceva,
te deconectează. Deci:

```
jar-ul original rămâne la tine, neatins.     ← obligatoriu
serverul rulează o versiune petichetă.       ← aici se poate lucra
```

Ce se poate muta în Rust: **doar calculul care rulează pe server și nu atinge
lumea.** Ce nu se poate muta, niciodată:

- randarea, sunetele, particulele, GUI-ul;
- orice citește sau scrie în lume direct (droppere, NBT, chunk-uri);
- registrele de blocuri, iteme, entități;
- orice schimbă ce trimite serverul către client ca date de mod.

Nu e o limită de efort. E o limită de contract: dacă partea din Rust calculează
altfel, clientul și serverul ajung în stări diferite, iar asta se vede ca
desincronizare, nu ca eroare.

---

## Pasul 2 — găsește metoda, nu ghici

Ordinea corectă e: **pornește serverul, profilează, abia apoi alege.**

```bash
# cu spark (plugin/ mod)
/spark profiler start
# joacă 60 de secunde normal, cu modul tău activ
/spark profiler stop
```

Te uiți la ce procent din tick consumă fiecare metodă. **Pragul nostru e 2%.** Sub
2%, mutarea în Rust nu se simte — costul trecerii prin JNI e comparabil cu
câștigul, și adaugi un mod de eșec nou pentru zero beneficiu.

Asta nu e o regulă inventată. Măsurătoarea de coliziuni din `bench/results/`
arată exact fenomenul invers, și e cel mai bun argument pentru prag:

| Entități | brute force (C) | spatial hash (C) | rezultat |
|---|---|---|---|
| 64 | 3,1 µs | 9,5 µs | **hash-ul e de 3× mai LENT** |
| 256 | 44,5 µs | 68,1 µs | hash-ul e mai lent |
| 1024 | 638 µs | 419 µs | 1,52× mai rapid |
| 4096 | 9,1 ms | 1,7 ms | 5,36× mai rapid |

Dacă am fi livrat „optimizarea" fără să măsurăm, pe un server mic ar fi fost o
regresie de trei ori. De aceea nu promit nimic înainte de `spark`.

---

## Pasul 3 — ce arată lucrul finit

Pentru fiecare metodă mutată, există **patru** lucruri, nu unul:

1. **Kernel-ul Rust**, cu semnătură pe primitive. Zero obiecte Java traversează
   granița. Vezi `native/kernels/stove_cook/` — 130 de linii, zero dependențe.
2. **Un patch care aplică pe sursa upstream reală.** Nu un fișier nou peste, un
   `git apply` care trece. Vezi `patches/farmers-delight/`.
3. **Un `if` în fața codului Java original.** Dacă librăria lipsește, dacă ABI-ul
   nu corespunde, dacă kernel-ul întoarce orice cod de eroare — se rulează Java-ul
   de dinainte, cuvânt cu cuvânt. Nu există cale în care serverul să nu pornească
   din cauza Rust-ului.
4. **Vectori de aur transcriși din Java de mână**, nu generați din kernel. Dacă
   îi generezi din kernel, testul devine tautologic: verifici că codul face ce
   face.

Ce s-a dovedit deja, fără `rustc`:

| Kernel | Vectori | Rezultat |
|---|---|---|
| `stove_cook` (Farmer's Delight) | 9 lit + 4 cool | **13/13** |
| `afk_idle` (EssentialsX) | 14 | **14/14** |
| `spatial_hash` (coliziuni) | 17 cazuri | **17/17**, inclusiv o cutie de 40 de blocuri |

Toate prin transliterare în C, pentru că `gcc` există și `rustc` nu. Ce înseamnă
asta și ce **nu** înseamnă e scris în capul fiecărui fișier din `bench/`:
înseamnă că logica e corectă, nu că Rust-ul compilează.

---

## Pasul 4 — ce îți cer înapoi

Ca să nu lucrăm pe presupuneri:

1. **jar-ul**, exact cum îl ai tu.
2. **modul în care îl folosești**: mod solo, mod de server public, sau mod care
   cere și clientul modificat.
3. **dacă ai `spark` pe server**, un profil de 60 de secunde cu modul activ.
   Fără el, primul pas e să obținem unul.
4. **versiunea de Forge** pe care o rulezi (`36.2.42` = 1.16.5 ultima).

---

## Ce NU promit

- Că orice mod se poate accelera. Multe n-au ce accelera.
- Că cifrele de mai sus se traduc în MSPT. Nu se traduc singure; un tick are
  sute de lucruri în el.
- Că Rust-ul compilează. N-a fost compilat niciodată aici — vezi `HANDOFF.md`,
  secțiunea „Ce NU există".
- Că un hibrid e stabil cu orice mod. Lista de probleme cunoscute e în
  `docs/PROBLEME-HIBRIDE.md`, verificată pe sursă, nu pe forumuri.

---

## Rezumat într-o propoziție

**Dă-mi jar-ul, îl trec prin `check_mod.py`, pornim serverul, măsurăm cu `spark`,
și dacă o metodă trece de 2% o mutăm — cu fallback, cu vectori de aur, și cu
cifra măsurată înainte și după.**
