# Problemele hibridelor — și ce facem la fiecare

**Data:** 2026-12-04 · Sursa fiecărei probleme e un issue public pe GitHub, nu o presupunere.

Regula acestui document: **fiecare problemă are un fix propus, un test care dovedește fix-ul, și o stare onestă.** Dacă un fix nu poate fi testat în mediul curent, starea e „blocat", nu „gata".

---

## Grupa A — Două classloadere, un singur tip

**Problema.** Un obiect Bukkit (`CraftBlock`, `CraftEntity`) e o învelitoare subțire peste obiectul Forge. Când cele două classloadere nu sunt de acord asupra tipului, învelitoarea minte.

**Dovezi:**
- CatServer **#745** — `CraftBlock` raportează tipul greșit.
- CatServer **#802** — nu poți invoca o entitate dintr-un mod: puntea nu expune tipul.
- CatServer **#812** — nu poți afla numele real al unui proiectil.
- Tenet: 78 issue-uri care menționează `classloader`.

**Fix propus.** Un **registru unic de identitate**: fiecare obiect de joc are un singur înregistrator canonic, iar învelitorile Bukkit sunt *view-uri* peste el, nu copii. Nu două hărți care trebuie sincronizate.

**Test care dovedește fix-ul.** Pentru fiecare mod încărcat, iterează toate entitățile vii prin API-ul Bukkit și compară `entity.getType()` cu tipul raportat de API-ul Forge. Orice nepotrivire = eșec. Se rulează pe modul de test (Farmer's Delight) plus un mod care adaugă cel puțin o entitate.

**Stare:** fix proiectat, netestat. Cere server bootat.

---

## Grupa B — Fir de execuție presupus greșit

**Problema.** Pluginurile Bukkit au trăit 15 ani cu un singur fir. Hibridele adaugă fire. Rezultatul e deadlock sau corupție de stare.

**Dovezi:**
- CatServer **#767** — deadlock real: generare chunk → `BlockFormEvent` → CoreProtect citește bloc → se încarcă alt chunk → firul principal și worker-ul se așteaptă reciproc.
- CatServer **#850** — Clumps, „afectat de geometria multithreaded de experiență".
- Tenet **#598** — crash în `SERVER_STOPPING`.
- CatServer: 39 issue-uri care menționează `async`.

**Fix propus.** **Contract explicit de threading**, documentat și aplicat: ce rulează pe firul principal, ce nu, și ce se întâmplă când un plugin apelează ceva ce nu are voie. Pluginurile primesc exact modelul cu un singur fir pe care îl așteaptă — nu „aproape", ci exact. Paralelismul rămâne în interior, invizibil pentru API-ul public.

**Test care dovedește fix-ul.** Un plugin de test care, din handler-ul de eveniment, apelează 10 operații de lume și verifică că toate se execută pe firul principal. Plus un soak de 30 min cu generare de chunk-uri concurentă și un plugin care scrie în lume — zero deadlock-uri, zero `ConcurrentModificationException`.

**Stare:** fix proiectat, netestat.

---

## Grupa C — Pipeline de pachete dublu

**Problema.** ProtocolLib și MythicMobs vor amândouă să modifice pachetele. Fiecare își instalează propriul interceptor. Ordinea nu e deterministă.

**Dovezi:**
- CatServer **#444** — MythicMobs + ProtocolLib: conflict documentat.
- Tenet **#1950** — `Badly compressed packet — size of 4376076 is larger than maximum of 2097152`.
- Tenet **#1772** — probleme de conexiune.
- Tenet: 92 issue-uri care menționează `packet`.

**Fix propus.** **Un singur punct de interceptare**, cu ordine deterministă și priorități explicite — ca un pipeline de middleware, nu ca niște hook-uri care se calcă pe picioare.

**Test care dovedește fix-ul.** Două pluginuri de test care modifică același tip de pachet; verifică că ordinea e aceeași la 1000 de rulări și că niciun pachet nu iese corupt. Plus un client bot care se conectează și primește 10.000 de pachete fără eroare de decompresie.

**Stare:** fix proiectat, netestat.

---

## Grupa D — Remapare și nume de clase

**Problema.** Forge remapează numele claselor. Bukkit așteaptă numele Mojang. Când remapper-ul ratează un caz, apare `NoSuchMethodError` la runtime, nu la compilare.

**Dovezi:** CatServer 4 issue-uri `remap`, Tenet 18, Arclight 5. Plus 273 issue-uri `mixin` pe Arclight — cea mai mare categorie din toate trei.

**Fix propus.** Remapper unic, rulat la build, cu un **test de acoperire**: după remapare, fiecare clasă Bukkit expusă trebuie să rezolve toate metodele pe care le declară. Verificarea se face la build, nu la runtime.

**Test care dovedește fix-ul.** Scanare reflexivă a tuturor claselor publice Bukkit expuse: pentru fiecare metodă declarată, verifică existența țintei. Zero `NoSuchMethod` la încărcare.

**Stare:** fix proiectat, netestat.

---

## Grupa E — Stare care nu se salvează

**Problema.** Entitățile create prin puntea Bukkit nu ajung în formatul de salvare Forge. La restart, dispar.

**Dovezi:**
- CatServer **#624** — NPC-urile Citizens dispar după restart.
- CatServer **#514** — mobii cad prin pământ.
- Tenet **#1643** — ultimul build rupe pluginurile când moare jucătorul.
- Tenet **#1511** — bug de generare.

**Fix propus.** **Un singur model de stare**, serializat o dată, fără cache paralel. Ce vede Bukkit și ce salvează Forge trebuie să fie același obiect, nu două copii care se pot desincroniza.

**Test care dovedește fix-ul.** Ciclu complet: creează 100 de entități prin API-ul Bukkit, salvează, oprește serverul, repornește, numără. Trebuie 100. Apoi încarcă aceeași lume într-un server Forge pur — trebuie să se încarce fără eroare (formatul de lume rămâne valid).

**Stare:** fix proiectat, netestat.

---

## Grupa F — Multithreading aplicat greșit

**Problema.** „Mai multe fire = mai rapid" e fals când firele se contrazic. Hibridele au adăugat paralelism unde nu era sigur.

**Dovezi:** CatServer **#850** (Clumps), **#767** (deadlock), Tenet **#598**.

**Fix propus.** Paralelism **doar** unde e dovedit sigur prin test, nu unde pare rapid. Iar unde se aplică, se aplică în afara API-ului vizibil pluginurilor.

**Test care dovedește fix-ul.** Rulare cu `-Doxihybrid.threads=1` și `=N`: rezultatul jocului trebuie să fie **identic** (aceleași poziții de entități, aceleași rezultate de evenimente). Dacă diferă, paralelismul e nesigur și se scoate.

**Stare:** fix proiectat, netestat.

---

## Ce NU rezolvă Rust din toate astea

**Niciuna.** Toate cele șase grupe sunt probleme de arhitectură Java: classloadere, fire de execuție, pachete, remapare, serializare. Rust nu are acces la niciuna dintre ele și nu le poate atinge.

Asta e distincția centrală a proiectului, și e scrisă în `docs/ARHITECTURA.md`:

- **Jumătatea Java** rezolvă A–F. Decide dacă serverul e folosibil.
- **Jumătatea Rust** rezolvă timpul de tick. Nimic altceva.

Un proiect care ar promite „Rust rezolvă tot" ar minți, iar minciuna s-ar vedea la primul mod care nu se încarcă.

---

## Ordinea în care le atacăm

Nu toate deodată. Ordinea e dictată de ce poate fi dovedit:

| Prioritate | Grupa | De ce acum | Blocant |
|---|---|---|---|
| 1 | **B** (threading) | deadlock-ul e singurul bug care oprește serverul complet | cere server bootat |
| 2 | **E** (stare) | pierderea de date e mai rea decât un crash | cere server bootat |
| 3 | **A** (identitate) | blochează cele mai multe pluginuri | cere server bootat |
| 4 | **C** (pachete) | afectează pluginurile populare | cere server bootat |
| 5 | **D** (remapare) | se rezolvă la build, parțial deja | cere build |
| 6 | **F** (paralelism) | cel mai riscant, cel mai puțin urgent | cere soak |

Toate șase au același blocant: **un server care bootează.** Până atunci, fiecare rând din tabelul de mai sus e o intenție documentată, nu o reparație livrată. Spunem asta explicit pentru că diferența dintre „am rezolvat" și „am proiectat cum se rezolvă" e exact diferența dintre un proiect credibil și unul care se laudă.


---

## CatServer, măsurat pe 2026-12-06 (nu citit din issue-uri)

`bench/verify_hybrid_choice.py` întreabă API-ul și răspunde la o întrebare pe
care documentul de mai sus o presupunea: **câte hibride pot fi chiar pornite?**

| hibrid | branch 1.16.5 | jar publicat | verdict |
|---|---|---|---|
| Arclight | 2024-05-01 | **da**, `arclight-forge-1.16.5-1.0.25.jar` | candidat |
| CatServer | 2024-04-21 | **da**, `CatServer-1.16.5-1d8d6313-server.jar` | candidat |
| Tenet | 2025-11-13 | **nu** | fără jar: fiecare rulare ar plăti un build Gradle |
| Mohist | 2025-11-13 | **nu** | idem |
| Crucible, Magma, Kettle | — | — | branch absent / arhivat |
| Youer | — | — | fără branch de versiune |

Deci „testează fiecare" înseamnă, concret, **două**, nu opt. Ambele sunt acum
pornite în CI, fiecare cu jobul lui:

- `boot Arclight 1.16.5 ... and prove both halves are up` — **gate**: dacă nu
  are ambele jumătăți, build-ul e roșu, fiindcă pe el se sprijină tot restul.
- `boot CatServer 1.16.5 (the runner-up)` — **raport**, nu gate. Întrebarea
  lui e „pornește pe acest runner, și cu ce jumătăți", iar răspunsul e un
  rezultat, nu o regresie a acestui repo.

### Ce a ieșit la iveală din prima rulare reală

1. **CatServer a ajuns la `Done`** pe runner (380 de linii de log), dar
   verificatorul l-a declarat ne-hibrid: `BUKKIT_MARK` nu știa bannerul
   CatServer. Marker corectat.
2. **Markerul Forge era fals-pozitiv**: un `FML` simplu apare în linii
   obișnuite, deci un server fără niciun mod putea „dovedi" o jumătate Forge.
   Strâns — și apoi s-a dovedit **prea strâns**: rularea Arclight a tipărit
   bannerul ei, dar nicio linie Forge, așa că un hibrid real a picat.
3. **Dovada nu trebuie să fie vocabular.** Acum jumătatea Forge se dovedește
   **de pe disc**: `libraries/net/minecraftforge/.../*.jar` există doar dacă
   un Forge a rulat. Iar jumătatea Bukkit răspunde la `version` cu numele ei.
   Textul rămâne acceptat, dar nu e singura dovadă.

> Lecția care se aplică și la kerneluri: un verificator care se satisface cu un
> substring e un verificator care poate minți. Al doilea care nu se satisface
> cu nimic e un verificator care dă roșu pe un server sănătos. Dovada
> structurală nu are niciuna dintre probleme.
