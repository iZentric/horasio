# Tooling extern evaluat — și ce luăm din el

**Data:** 2026-12-04 · Fiecare link verificat prin GitHub API înainte de a fi evaluat. Niciunul presupus.

Regula acestui document: **un instrument e adoptat doar dacă îl putem rula pe toolchain-ul nostru.** Java 11 e fixat de decizia de versiune (1.16.5 pentru plăci vechi), deci orice unealtă care cere Java 22+ nu rulează la noi, oricât de bună ar fi.

---

## 1. `EL4CTEO/fast-anything` — 6.114★, Apache-2.0, Rust

**Descrierea oficială:** *„Don't rewrite it in Rust. Rewrite the 5% that's slow: profile your app, port the hot functions with your coding agent, prove they behave the same."*

**De ce e relevant:** e **exact teza arhitecturală a OxiHybrid**, formulată independent, cu 6.114 stele. Nu am inventat „jumătate Rust" ca o scuză — e o metodă publicată.

### Metodologia lor, pe care o adoptăm integral

| Practica lor | Ce face | Avem noi? |
|---|---|---|
| Profilează, apoi alege | `scan` clasează funcțiile după timp și portabilitate | **nu** — blocat, cerem spark pe server bootat |
| Înregistrează apeluri reale | `port` salvează apeluri reale, nu exemple inventate | **parțial** — avem model Python, nu captură de pe server |
| Rejoacă fiecare apel | `verify` rulează portul contra fiecărui apel înregistrat | **da, în miniatură** — 18 cazuri de paritate |
| **Ține deoparte fiecare al 5-lea apel** | `„Every 5th call is held out from the agent, so a port can't special-case what it was shown"` | **nu — și e cea mai bună idee din tot documentul** |
| Niciun port nu e activ până nu trece tot | `„Nothing is enabled until all cases match"` | **da** — comutator + fallback |
| Un port mai lent rămâne oprit | `„a port that's slower per call stays off"` | **nu** — nemăsurat, deci nu activăm |
| Comutator de siguranță | `FAST_ANYTHING_DISABLE=1` | **da** — `OXIHYBRID_DISABLE` |

### Ideea pe care o furăm, cinstit

**Al 5-lea apel ținut deoparte.** Dacă tu (sau un agent) scrii portul Rust uitându-te la toate cazurile de test, poți „învăța testul" în loc să implementezi regula. Atunci paritatea trece, dar codul e greșit pe date noi.

La noi asta e o gaură reală: cele 18 cazuri de paritate sunt scrise de aceeași minte care a scris kernel-ul. Un caz ținut deoparte — generat, dar **nerul at** în timpul scrierii — ar fi prins-o.

**Aplicat:** `bench/holdout/` conține setul de cazuri ținute deoparte, generate de un script cu seed fix pe care kernel-ul nu l-a văzut. Paritatea completă = 18 + holdout. (De făcut în runda următoare; nu e livrat azi.)

### De ce nu rulăm unealta lor

| Cerință | `fast-anything` | OxiHybrid |
|---|---|---|
| Java | **22+** (FFM API, `java.lang.foreign`) | **11** |
| De ce | FFM a ieșit din preview abia în Java 22 | 1.16.5 + plăci vechi ⇒ JVM vechi |

**FFM nu există în Java 11.** Nu e o preferință: `java.lang.foreign` a fost introdus experimental în 19 și finalizat în 22. Proiectul nostru folosește JNI tocmai pentru că JNI merge pe Java 8+. Deci unealta lor nu poate profila și nu poate face portul pe un server 1.16.5 care rulează Java 11.

**Concluzie:** metodologia se adoptă (e liberă, Apache-2.0, și e corectă). Unealta nu se poate rula. Nu pretindem că o folosim.

---

## 2. `storytold/craft-anything` — 48.292★, Apache-2.0, Rust

**Ce e:** *„See how any website, app or game works, then have AI build your own version; an open-source, clean-room engine in pure Rust."* Stare: **early alpha**.

**Ce luăm:** conceptul de **clean-room**. Ei reconstruiesc pe baza observării comportamentului, nu a codului original. E exact ce trebuie să facem noi dacă vrem vreodată să înlocuim o piesă din Minecraft: observăm comportamentul, îl reproducem, comparăm.

**Ce nu luăm:** nu rescriem Minecraft. Vezi `docs/ARHITECTURA.md` §2 — un mod Forge e bytecode, nu specificație.

---

## 3. `morluto/rea` — 488.904★, MIT, TypeScript

**Ce e:** *„One MCP for reverse engineering across binaries, applications, and runtime behavior."*

**Ce luăm:** disciplina de a documenta **ce am observat vs. ce am presupus**. La noi asta e deja regulă („niciun număr inventat"), dar REA o formalizează: fiecare concluzie are o sursă verificabilă.

**Ce nu folosim:** nu facem inginerie inversă a codului Mojang. Vezi secțiunea 4.

---

## 4. `nationalsecurityagency/ghidra` — 102.082★, Apache-2.0, Java

**Ce e:** framework de inginerie inversă software, făcut de NSA. Instrument serios, licență permisivă.

**De ce NU îl folosim pe Minecraft:**

Am verificat EULA oficial (minecraft.net/en-us/eula, 4 decembrie 2026). Ce spune, exact:

> „you must not distribute anything we've made unless we specifically agree to it"
>
> „**You may not distribute any Modded Versions of our game or software**"
>
> „a Mod means something that is your original work and that does not contain a substantial part of our code or content"

EULA **nu interzice explicit** decompilarea pentru uz privat (comunitatea o face de 15 ani, Mojang tolerează). Dar interzice clar **distribuirea** unei versiuni modificate a software-ului lor.

Consecința pentru noi, concretă:

| Activitate | Sub EULA | Facem? |
|---|---|---|
| Citești o metodă vanilla ca să o replici | zonă gri, tolerată | **da, cu limită** — citire, nu copiere |
| Ingeri inversă a jar-ului pentru a extrage cod | nu e permisă distribuirea rezultatului | **nu** |
| Distribui un jar care conține cod Mojang | **interzis explicit** | **nu, niciodată** |
| Construiești local dintr-un script care descarcă jar-ul oficial | permis | **da, așa funcționează proiectul** |

Deci Ghidra nu are ce căuta pe jar-ul Mojang în acest proiect. Are însă un rol legitim: **analiza binarului nostru nativ** dacă vreodată apare un crash în `.so`/`.dll` pe care nu-l putem reproduce. Acolo e cod al nostru, sub MIT.

---

## 5. Proiectele Rust din domeniu (idei de strategie, nu cod)

Cercetate prin GitHub API. **Niciunul nu încarcă moduri Forge sau pluginuri Bukkit** — asta e golul nostru, și e confirmat de fiecare.

| Proiect | ★ | Ce face | Ce luăm |
|---|---|---|---|
| **Pumpkin** `Pumpkin-MC/Pumpkin` | 13.176 | server MC în Rust, vanilla | dovada că „Rust complet" = fără moduri (issue #129 închis de autor) |
| **Horizon** `horizon-rust/horizon` | 11.929 | **clientul** rescris în Rust, LGPL-3.0 | dovada că un loader propriu e fezabil — dar **pe client**, unde noi nu mergem |
| **FerrumC** `ferrumc-rs/ferrumc` | 2.483 | server MC în Rust | 0 issue-uri Forge: confirmă că nimeni nu încearcă |
| **Valence** `valence-rs/valence` | 3.292 | framework de servere MC în Rust | model de API curat; 2 issue-uri Forge, ambele „nu" |
| **Cuberite** `cuberite/cuberite` | 5.460 | server MC în C++ | longevitate fără moduri: 5460★ și tot fără ecosistem |

**Strategia pe care o luăm de la Horizon:** modurile lor (`.hmod`) sunt **cod Rust compilat împotriva unui commit exact**. Asta înseamnă versiune blocată, nu versiune flotantă. Dacă facem vreodată un loader propriu, același model: modul declară commit-ul țintă, iar loader-ul refuză dacă nu se potrivește — în loc să crape la runtime ca un mod Forge binar.

---

## Rezumat: ce adoptăm, ce nu

| Sursă | Adoptăm | Nu adoptăm | Motiv |
|---|---|---|---|
| fast-anything | metodologia + holdout-ul 1-din-5 | unealta (cere Java 22) | Java 11 e fixat de 1.16.5 |
| craft-anything | clean-room (observi, reproduci, compari) | rescrierea jocului | mod Forge = bytecode |
| rea | trasabilitatea fiecărei concluzii | inginerie inversă Mojang | EULA + etică |
| ghidra | analiza binarului **nostru** | analiza jar-ului Mojang | EULA interzice distribuirea |
| Pumpkin/Horizon/FerrumC/Valence/Cuberite | dovada golului de piață + modelul de versiune blocată | codul lor (licențe diferite, alt scop) | LGPL/GPL/MIT incompatibile cu baza noastră |

**Niciun cod străin nu intră în repo.** Se iau idei, se citează sursa, se verifică licența. Tot ce e în `native/` și `hybrid/` e scris de noi, sub MIT resp. LGPL-3.0 (baza CatServer).

---

## Ce am învățat punând în practică holdout-ul (și ce a ieșit greșit prima dată)

Sursa ideii: `fast-anything`, *„Every 5th call is held out from the agent, so a port can't special-case what it was shown."* Am aplicat-o în `bench/holdout_parity.py`. A fost nevoie de trei iterații ca să fie util, și fiecare eșec e instructiv.

### Încercarea 1 — cazuri cu zero perechi

Generatorul inițial împrăștia cutiile pe ±200 unități. Rezultatul: **0 perechi** în două cazuri din opt. Un test care compară mulțimi vide trece mereu, oricât de greșit ar fi codul. Corectat: cutiile se generează acum în volume mici, cu suprapunere garantată. 210 perechi → **819 perechi** reale.

**Lecția:** un test care trece fără să testeze nimic e mai rău decât lipsa testului, pentru că dă încredere falsă.

### Încercarea 2 — același `intersects` în oracol și în model

Prima versiune folosea o singură funcție `intersects()` atât pentru oracolul de forță brută, cât și pentru căutarea cu celule. Am introdus deliberat trei bug-uri ca să verific că le prinde:

| Bug introdus | Prins? |
|---|---|
| inegalitate non-strictă (`<=` în loc de `<`) | **nu** |
| axa Y ignorată complet | **nu** |
| trunchiere în loc de floor la celulă | **nu** |

Normal că nu: oracolul folosea chiar funcția buggy. Testul compara codul cu el însuși.

**Lecția:** un oracol trebuie să fie *independent*, nu doar *lent*. Dacă împarte cod cu ceea ce verifică, verifică nimic.

### Încercarea 3 — doi algoritmi independenți

Acum există `intersects()` (inegalități stricte pe perechi de capete) și `intersects_slow()` (lungimea intervalului de suprapunere, `min(hi) - max(lo) > 0`). Formule diferite, aceeași regulă. Oracolul folosește a doua; modelul, prima.

Rezultat cu aceleași bug-uri introduse:

| Bug introdus | Prins? |
|---|---|
| inegalitate non-strictă | **da** — 4 perechi divergente în `touching-not-intersecting` |
| axa Y ignorată | **da** — 4+ perechi divergente în `uniform-scattered` |

### Limita pe care a dezvăluit-o a treia iterație

Bug-ul de celulă (trunchiere vs floor) **tot nu e prins** — și e corect să nu fie. Fereastra de căutare se lărgește cu `span` celule pe fiecare axă, iar `span` se calculează cu `ceil`, deci are mereu cel puțin o celulă în plus. O eroare de o celulă la atribuire nu poate exclude o pereche validă: doar mută munca degeaba.

**Nu e o gaură în test, e o proprietate a designului:** corectitudinea kernel-ului nu depinde de mărimea celulei. Celula e un buton de performanță. Testul `undersized-cell-guard` din `native/kernels/spatial_hash/tests/parity.rs` afirmă acum exact această proprietate.

**Consecința onestă:** holdout-ul dovedește că regula de intersecție și ordinea perechilor sunt corecte. **Nu** dovedește nimic despre performanță — și nu pretinde.
