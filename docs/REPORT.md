# OxiHybrid — raport de stare

**Data:** 2026-12-04 · **Versiune țintă:** Minecraft 1.16.5 + Forge · **Plan livrat:** A (hibrid), în construcție
**Nume proiect:** OxiHybrid. „Rustlight" din brief era luat pe GitHub (motor de randare, 74★); `oxihybrid` e liber.

## Verdict într-un paragraf

Ideea funcționează pe hârtie și are acum un schelet real, dar **nu a fost încă dovedită pe un server care bootează**. Ce există: un kernel de coliziune cu contract de paritate dovedit executabil (18 cazuri, brute-force == hashed, ordine identică), un loader JNI cu fallback care nu poate împiedica boot-ul, un oracol de paritate care oprește kernel-ul la prima divergență, și o decizie de bază luată pe date din API, nu pe reputație. Ce nu există: un build compilat, un boot, un profil, un MSPT. Sandbox-ul în care s-a lucrat nu are JDK, Gradle sau Rust, iar descărcarea unui toolchain e blocată la nivel de rețea. Toate numerele din acest raport vin din fișiere comise în `bench/results/`; tot ce nu a putut fi măsurat e marcat ca atare, nu estimat.

## Baza: CatServer, cu Tenet ca plan B

Pe 1.16.5 câmpul are doi candidați reali, nu cinci. Detaliile și dovezile sunt în `docs/DECISION.md`. Pe scurt:

- **Magma** are un singur branch, `1.12.2`. Nu există pe versiunea noastră. Eliminat pe date, nu pe avertismentul de securitate.
- **Arclight** e cel mai activ proiect, dar branch-ul `1.16` e înghețat din 2024-05-01. Ar fi o datorie, nu o bază.
- **Youer** e NeoForge 1.21.1; NeoForge nu are 1.16.5.
- **Tenet** (1.506★, GPL-3.0, commit pe 1.16.5 din 2025-11-13) și **CatServer** (2.054★, LGPL-3.0, tag `25.02.04`) rămân amândoi în cursă.
- Aleg **CatServer** pentru licență (ne lasă nucleele Rust sub MIT), raport issue-uri/vârstă (90 vs 336) și patch-uri de tick loop din Paper. **Tenet rămâne construit în CI**: dacă soak-ul pică pe un mod care are fix doar în Tenet, trec pe Tenet fără discuție.

## Tabel de kernel-uri

| Kernel | Implicit | Câștig whole-tick | Paritate | Stare |
|---|---|---|---|---|
| `spatial_hash` (coliziune entități) | **oprit** | **nemăsurat** — cere server bootat | 18/18 cazuri, ordine identică | cod scris, necompilat |

Câștigul whole-tick nu e măsurat, deci nu e raportat. Ce s-a măsurat e munca redusă: pe 200 de mobi înghesuiți, celulele per-axă reduc testele de perechi cu 85,74% față de un cub dimensionat după înălțime (47,10%). A 3,7× mai puține iterații de buclă nu înseamnă a 3,7× mai puțin timp — asta ar cere nanosecunde măsurate, care cer Rust compilat.

## Benchmark

Nu există un tabel de MSPT/TPS. Nu există pentru că nu există server. Ce există e `bench/results/kernel-cells-2026-12-04.csv`, generat de `bench/kernel_bench.py`, reproductibil cu o comandă.

## Compatibilitate

`docs/COMPAT.md` nu are încă rânduri testate. Modul de test (Farmer's Delight 0.6.0, MIT, branch 1.16.5) și pluginul de test (EssentialsX 2.22.0, GPL-3.0) sunt identificate și verificate în repo-urile lor, dar nu au fost încărcate pe nimic.

## Ce a eșuat, și de ce

1. **Fără compilare Rust.** `rustup` și `static.rust-lang.org` sunt inaccesibile; pachetul npm `rustc` descarcă tot de acolo. Codul Rust e scris, testele Rust sunt scrise, niciuna nu a rulat.
2. **Fără compilare Java.** Niciun JDK obținubil. `CollisionKernelTest` are 12 teste scrise, zero rulate. În schimb, cele 9 așteptări numerice din ele au fost verificate independent contra modelului Python (`bench/verify_java_expectations.py`) — dacă un test aștepta valoarea greșită, s-ar fi văzut.
3. **Fără Actions.** Token-ul disponibil e de tip GitHub App cu permisiuni doar pe repo-uri existente: `POST /user/repos` dă 403, `/actions/workflows` dă 404. Workflow-ul `ci.yml` e scris și va rula la primul push cu un token normal.
4. **Un test a picat și a avut dreptate.** Prima versiune a testului `undersized-cell-guard` aștepta ca o celulă prea mică să rupă paritatea. Nu o rupe: fereastra de căutare e lărgită cu span-ul maxim, deci corectitudinea nu depinde de mărimea celulei. Testul a fost rescris să afirme proprietatea adevărată.
5. **O măsurătoare a schimbat designul.** A doua versiune a testului de eficiență a arătat că celula cubică respinge doar 52,3%, pentru că înălțimea de 1,8 dictează cubul iar înghesuiala e pe X/Z. Celulele per-axă resping 85,9%. Kernel-ul a fost rescris.

## Cum se rulează

Pe mașina proprietarului:

```bash
# tot ce nu cere toolchain (rulează și aici, și în CI)
./scripts/verify-all.sh

# Rust: cere 1.88+
./scripts/build-native.sh

# Java: cere JDK 11
gradle -p hybrid test
```

## Cum se raportează un bug

Trimite: liniile `[oxihybrid]` din `latest.log`, `oxihybrid.toml`, versiunea Minecraft, lista de moduri și pluginuri, și ce s-a întâmplat. Fără primele două, un raport de crash e o ghicitoare.

## Arhitectura: de ce jumătate Rust (docs/ARHITECTURA.md)

Întrebarea „de ce nu Rust complet?" are un răspuns verificabil, nu unul de principiu: un mod Forge
e bytecode Java care caută clasele Minecraft la încărcare. Un server fără JVM nu le are, deci modul
nu se încarcă. Autorul Pumpkin (13.176★, cel mai avansat server MC în Rust) a închis întrebarea în
issue #129: *„There are no plans to support any Java API in Rust (e.g. Fabric/Forge)."* ferrumc,
valence și Cuberite sunt în aceeași situație.

Consecința e o separare de responsabilitate, nu un procent de cod:

- **Jumătatea Java** rezolvă cele șase grupe de probleme ale hibridelor (A–F, în
  `docs/PROBLEME-HIBRIDE.md`). Niciuna nu se rezolvă cu Rust — sunt classloadere, fire de execuție,
  pachete, remapare, serializare.
- **Jumătatea Rust** rezolvă timpul de tick. Nimic altceva.

Loader-ul propriu, când va exista, e **server-side**: jucătorul nu instalează nimic, iar calea
clasică Forge rămâne în produs pentru totdeauna. Detalii în `docs/ARHITECTURA.md`, secțiunea 3.

## Marketing — ce spune site-ul și de ce

Pagina publică (`site/index.html`, live la `oxihybrid-status.vercel.app`) e construită ca o
pagină de prezentare, nu ca un panou de stare. Ordinea argumentelor:

1. **Durerea, în cuvintele jucătorului.** „Mod sau plugin?", „Nu-mi merge jocul", „serverul moare
   la 20 de jucători". Fiecare e o problemă pe care o recunoști fără să știi ce e un tick.
2. **Promisiunea într-o propoziție.** Modurile tale + pluginurile tale + un singur server.
   Zero lucruri de instalat pe client.
3. **Comparația cu hibridele existente, nu cu un server imaginar.** Un tabel cu patru coloane:
   Forge pur / hibrid obișnuit (CatServer, Tenet) / OxiHybrid. Varianta anterioară punea
   „server normal" fără Bukkit, ceea ce era fals — CatServer are Bukkit. Un tabel care câștigă
   prin comparație cu ceva inexistent se întoarce împotriva noastră la primul cititor informat.
   Sub tabel scrie explicit că nu vindem o listă de funcții pe care CatServer nu o are.
3b. **Răspunsul la întrebarea reală.** „Și de ce nu folosesc direct CatServer?" — cu răspunsul
   onest în primele două propoziții: dacă vrei doar moduri plus pluginuri, folosește CatServer.
   OxiHybrid are sens doar dacă te interesează timpul de tick.

4. **Regula care nu se încalcă.** Intri și joci. Asta vinde mai mult decât orice cifră de TPS.
5. **Ce NU promitem.** Cea mai importantă secțiune comercială din pagină: RAM mai puțin, câștig
   pe orice, client modificat — toate respinse explicit. Într-o nișă plină de servere care promit
   1000 TPS cu 50 de pluginuri, singurul mod de a fi crezut e să refuzi să exagerezi.
6. **Jurnalul, cu date reale.** Ce e gata, ce e acum, ce urmează — inclusiv faptul că nu avem
   încă server care bootează.

Regula de aur: **niciun număr de performanță pe site nu e estimat.** Nu există „până la 3x mai
rapid" pentru că n-am măsurat 3x. Când vom avea MSPT real, va apărea — și atunci va fi credibil
exact pentru că acum lipsește.

## Următorii pași, în ordinea câștigului

1. **Build CatServer 1.16.5 din sursă și boot.** Cost: 1-2 ore pe i7-14700F. Deblochează absolut tot restul.
2. **Profil spark la 20 de boți pe spawn gol.** Cost: o oră. Completează `docs/HOTPATHS.md` cu prima pondere reală și decide dacă `spatial_hash` merită sau rămâne oprit.
3. **`cargo test` pe kernel.** Cost: 5 minute. Prima dovadă că Rust-ul scris compilează.
4. **`gradle test` pe Java.** Cost: 5 minute. Aceleași teste, pe JDK real.
5. **Soak de 30 de minute cu Farmer's Delight + EssentialsX.** Cost: 1 oră. Primul rând din `docs/COMPAT.md`.

## Blocant de acces GitHub — ce trebuie schimbat

Token-ul disponibil în această sesiune e de tip **GitHub App installation**, cu permisiuni doar pe repo-urile deja existente:

| Operație | Rezultat |
|---|---|
| `POST /user/repos` (creare repo) | **403** Resource not accessible by integration |
| `GET /repos/iZentric/horasio/actions/workflows` | **404** |
| `gh workflow run` | **404** |
| `GET /installation/repositories` | **403** |
| push, commit, issue, PR pe `iZentric/horasio` | ✅ funcționează (admin) |

**Ca să deblochezi**, în setările GitHub App (sau în permisiunile de instalare):

1. **Repository permissions → Administration: Read & write** — permite crearea de repo-uri noi (proiectul `oxihybrid` separat).
2. **Repository permissions → Actions: Read & write** — permite citirea workflow-urilor și pornirea lor.
3. **Repository permissions → Workflows: Read & write** — permite commit-uri care ating `.github/workflows/`.
4. Dacă vrei repo nou sub contul `iZentric` și nu sub App: instalează App-ul pe noul repo după ce îl creezi manual.

Până atunci, tot codul stă în `iZentric/horasio`, pe branch-ul `arena/2d96bd1f-horasio`, iar CI-ul scris în `.github/workflows/ci.yml` va rula la primul push făcut cu un token care are dreptul pe Actions.
