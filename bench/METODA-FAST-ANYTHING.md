# Ce spune fast-anything, și unde am greșit față de el

Am citit repo-ul (clonat, `skills/fast-anything/SKILL.md` + `README.md` +
`examples/fuzzy-dedupe-java`), nu rezumatul. Metoda are șase pași și fiecare are
un criteriu de acceptare. Mai jos: pasul, ce cere, ce am făcut noi.

## 1. Scan — profilează, alege doar ce e peste 2%

Cere: `fast-anything scan -- <comanda reală a aplicației>`, workload
reprezentativ, **nu testele**. Alege funcția marcată „port it". Sari peste orice
sub 2% — „porting it can't make a visible difference". Un rând cu total mare dar
self time mic e marcat „time is in callees/I/O": run-ul așteaptă baza de date,
rețeaua sau o librărie, și un port nu poate accelera asta.

Ce avem: `bench/profile/catserver/RAPORT.txt`, JFR real, 60 de boți, 90s,
`profile-catserver-20261210T051708Z.jfr`. **Asta e OK.** Top-ul real:

```
 4.07%  AbstractBlock$AbstractBlockState.func_204520   <- citire de bloc
 3.16%  org/objectweb/asm/ClassReader.readCode         <- JIT, nu se portează
 2.73%  NoiseChunkGenerator.func_230352_b_             <- worldgen
 2.36%  java/util/HashMap.getNode                      <- colecții
 2.25%  ImprovedNoiseGenerator.func_215458_a           <- worldgen
 1.98%  java/lang/Math.min                             <- o instrucțiune
```

## 2. Port — înregistrează apeluri reale, nu inventa semnături

Cere: `fast-anything port <id>` → până la **500 de apeluri reale** înregistrate,
un `TASK.md` cu fișierul de editat și valori reale de argumente/returnare.

Ce avem: **zero**. Niciun kernel nu a fost generat din apeluri înregistrate.
`worldgen_noise` a fost copiat 1:1 din Pumpkin și abia acum compilează; asta nu
e un port, e o copiere — utilă, dar netestată față de vanilla.

## 3. Scrie Rust-ul — semantică identică, nu „aproximativ"

Cere: aceleași codificări (UTF-16 pentru Java!), aceleași intervale de întregi,
aceeași ordine a operațiilor pe float, aceleași cazuri de eroare.

Ce am avut: `PacketCompressHook` compară doar **byte-identic la decompresie**.
Corect, dar incomplet față de cerință.

## 4. Verify — replay pe FIECARE apel înregistrat

Cere: `fast-anything verify <id>`. La nepotrivire, citești apelul care a picat,
repari, verifici din nou. **Niciodată nu editezi înregistrările.** Fiecare al
5-lea apel e ținut deoparte, ca portul să nu poată trișa exact pe ce a văzut.

Ce avem: teste scrise de mine pe cazuri alese de mine. Nu e același lucru: un
test pe care mi-l dau singur nu poate găsi cazul la care nu m-am gândit.

## 5. Enable — abia după ce verify trece

Cere: `fast-anything enable <id>`, apoi `bench` și `report`. Un port care nu a
trecut verify nu se activează. `FAST_ANYTHING_DISABLE=1` rulează originalul.

Ce avem: **0 porturi verificate, 0 active**. `packet_zlib` are un probe care
dovedește că funcționează, dar niciun call site. Asta e exact ce spune
`docs/TABEL-PROBLEME.md` la coloana `shipped`: **0 din 38**.

## 6. Spune speedup-ul end-to-end, per-call, și cum dai înapoi

Ce avem de spus azi: **1.93× pe compresie la 64 KiB, 0% end-to-end**, fiindcă
nimic nu e cablat.

---

## Unde e de fapt problema

Nu la fast-anything. La noi, în trei locuri concrete:

**a) Tabelul mințea prin vechime, nu prin conținut.** `docs/HOTSPOTS.csv` era
scris de mână și rămăsese la profilul vechi; `tools/ci/verify_tables.py` pica cu
9 erori, prima fiind `0.57% is not in the profile`. Generatorul
(`tools/ci/hotspots.py`) e corect și parsează profilul — dar nimeni nu-l rulase
după ultimul JFR. Regenérat acum: 38 de rânduri, **0 shipped**, și verificarea
trece 68/68.

**b) Am optimizat în ordinea în care-mi plăcea mie codul, nu în ordinea
profilului.** Am petrecut ore pe `worldgen_noise` — care e 2.73% + 2.25% cu totul
— în timp ce `ClassReader.readCode` (3.16%) și `HashMap.getNode` (2.36%) stau
neatinse, iar `Math.min` (1.98%) e o instrucțiune pe care nimeni nu o poate bate.

**c) `fast-anything` rulează, dar pe lucruri mici.** `.fast/state.json` are 20
de porturi, toate `.tmp*.loop.warm_loop` — micro-benchmark-uri temporare, niciun
`verified`, niciun `enabled`. Am folosit unealta pe jucării, nu pe server.

## Ce urmează, în ordinea profilului

| # | funcție | self % | de ce | stare |
|---|---|---|---|---|
| 1 | `NoiseChunkGenerator.func_230352_b_` + `ImprovedNoiseGenerator` | 4.98 | cel mai mare bloc portabil | kernel există, neverificat |
| 2 | `HashMap.getNode` + fastutil | 3.43 | măsurat respins la `long_map` (0.58×) | **nu se mai încearcă** |
| 3 | `ClassReader.readCode` | 3.16 | e JIT — un port nu ajută | exclus |
| 4 | `AbstractBlockState` | 4.07 | cere altă stocare a lumii | exclus prin kernel |
| 5 | `VoxelShapeSpliterator` | 1.02 | kernel scris | nechemat |

Ordinea corectă nu e „ce kernel am eu chef să scriu", e coloana `self %` din
profil, filtrată prin „se poate muta în Rust". După filtrul ăsta rămâne
**worldgen, ~5%**, și e singurul loc unde un port poate mișca cifra.
