# Arhitectura: de ce jumătate Rust, nu tot

**Data:** 2026-12-04 · **Stare:** decizie luată pe date, nu pe preferință

Documentul răspunde la patru întrebări, în ordine:

1. Care sunt problemele reale ale hibridele existente (cu numere din GitHub, nu impresii)
2. De ce „jumătate Java, jumătate Rust" și nu Rust complet
3. Cum arată loader-ul propriu din viitor și ce se întâmplă cu cine nu-l vrea
4. Ce nu avem voie să stricăm, sub nicio formă

---

## 1. Problemele hibridelor existente

Nu sunt probleme imaginare. Sunt issue-uri pe care le poți deschide acum.

### Volum

Interogări GitHub API, 4 decembrie 2026 (`search/issues`, `is:issue`):

| Proiect | Issue-uri care menționează `1.16.5` | Issue-uri care menționează `crash` | Issue-uri deschise |
|---|---|---|---|
| CatServer | 350 | 112 | 21 |
| Tenet | 1082 | 1713 | 768 |
| Arclight (orice 1.16) | 174 | — | — |

Tenet are 768 issue-uri deschise **pentru că e activ și primește rapoarte**. Nu e un verdict de calitate, e un verdict de volum: hibridul e greu, iar complexitatea se plătește în bug-uri.

### Categorii

Aceleași trei proiecte, număr de issue-uri care menționează termenul:

| Termen | CatServer | Tenet | Arclight |
|---|---|---|---|
| `mixin` | 19 | 123 | 273 |
| `chunk` | 56 | 206 | 164 |
| `classloader` | 19 | 78 | 85 |
| `packet` | 15 | 92 | 62 |
| `nms` (cod intern Mojang) | 11 | 35 | 19 |
| `reflection` | 5 | 10 | 8 |
| `remap` | 4 | 18 | 5 |

Șapte categorii, toate cu aceeași rădăcină: **hibridul e o cusătură între două lumi care nu au fost proiectate să conviețuiască.** Forge așteaptă un anumit classloader și nume de clase; Bukkit așteaptă altceva. Orice cusătură e un loc unde se poate rupe.

### Exemple concrete (issue-uri deschise pe CatServer, azi)

- **#767** — deadlock între firul principal și un worker: generarea unui chunk declanșează `BlockFormEvent`, CoreProtect citește tipul blocului, ceea ce declanșează încărcarea altui chunk. Două fire se blochează reciproc.
- **#850** — Clumps (plugin Bukkit) afectat de „geometria multithreaded" a CatServer: pluginul presupune un singur fir, serverul îi dă mai multe.
- **#444** — conflict MythicMobs + ProtocolLib: două pluginuri care modifică pachetele nu se înțeleg pe aceeași conductă.
- **#802** — nu poți invoca o entitate dintr-un mod: puntea Forge→Bukkit nu expune tipul.
- **#458** — Framed Blocks (mod Forge) crapă serverul.
- **#514** — mobii cad prin pământ.
- **#783** — nepotrivire la distrugerea unui bloc: clientul vede una, serverul alta.
- **#745** — `CraftBlock` raportează tipul greșit: obiectul Bukkit care învelește un bloc Forge nu reflectă starea reală.
- **#430** — PlotSquared cu fake players.
- **#624** — Citizens: NPC-urile dispar după restart.

### Clasificare după cauză

Nu le tratăm ca o listă de bug-uri de reparat unul câte unul. Le grupăm după cauză, pentru că fiecare grupă cere o soluție diferită:

| Cauză | Simptome | Se rezolvă prin |
|---|---|---|
| **A. Două classloadere, un singur tip** | obiect Bukkit care nu vede starea Forge (`#745`), entități de mod invizibile pentru pluginuri (`#802`) | punte de identitate: un singur registru de tipuri, nu două |
| **B. Fir de execuție presupus greșit** | deadlock-uri (`#767`), pluginuri care presupun un singur fir (`#850`) | contract explicit: ce e pe firul principal și ce nu; pluginurile primesc exact ce așteaptă |
| **C. Pipeline de pachete dublu** | conflicte ProtocolLib/MythicMobs (`#444`), pachete corupte | un singur punct de interceptare, ordonat determinist |
| **D. Remapare / nume de clase** | crash-uri cu `remap`, `NoSuchMethod`, `ClassNotFound` | remapper unic, verificat la build |
| **E. Stare care nu se salvează** | NPC-uri dispărute (`#624`), mobi care cad prin lume (`#514`) | model de stare unic, fără cache paralel |
| **F. Multithreading aplicat greșit** | „geometrie multithreaded" (`#850`) | paralelism doar unde e dovedit sigur, nu unde pare rapid |

**Ce e important aici:** niciuna dintre cele șase nu se rezolvă „punând Rust". Rust nu are nicio treabă cu un classloader, cu un pachet de rețea sau cu un deadlock între două fire Java. Astea sunt probleme de **arhitectură Java**, și se rezolvă în Java.

De aceea proiectul are două jumătăți distincte, cu obiective diferite:

- **Jumătatea Java** rezolvă grupele A–F. Nu e „partea plictisitoare" — e partea care decide dacă serverul e folosibil.
- **Jumătatea Rust** rezolvă **timpul de tick**. Nimic altceva.

Confuzia că Rust ar rezolva tot e cea mai scumpă greșeală posibilă în proiectul ăsta.

---

## 2. De ce jumătate-jumătate și nu Rust complet

### Argumentul care închide discuția

Un mod Forge 1.16.5 e un **fișier `.jar` cu bytecode Java**, compilat împotriva numelor de clase ale Minecraft-ului 1.16.5. Nu e cod sursă pe care îl poți recompila. Nu e o specificație. E bytecode care, la încărcare, caută `net.minecraft.entity.Entity` (sau numele remapat echivalent) și apelează metode pe el.

Un server scris complet în Rust nu are JVM. Deci nu are acele clase. Deci **modul nu se poate încărca — nu parțial, nu cu efort, deloc.** Nu e o limită de performanță, e o imposibilitate de limbaj.

Asta nu e o opinie a mea. E vizibilă în piață:

| Server | Limbă | ★ | Moduri Forge 1.16.5? | Pluginuri Bukkit? |
|---|---|---|---|---|
| **Pumpkin** | Rust | 13.176 | **nu** | **nu** (issue #1407, cerut, neexistent) |
| **ferrumc** | Rust | 2.483 | **nu** | **nu** |
| **valence** | Rust | 3.292 | **nu** (e framework, nu server) | **nu** |
| **Cuberite** | C++ | 5.460 | **nu** | **nu** (are API propriu) |

Pumpkin e cel mai serios proiect Rust din domeniu, cu 13.176 de stele, și README-ul lui spune explicit: *„Supports the latest Java & Bedrock Minecraft server version while adhering to vanilla game mechanics."* Vanilla. Fără moduri, fără pluginuri Bukkit.

Mai important: întrebarea a fost pusă direct, în issue **#129** — *„Forge/Fabric or any other modloader support?"* Răspunsul autorului (Snowiiii), închizând issue-ul:

> *„There are no plans to support any Java API in Rust (e.g. Fabric/Forge). However im free to add Certain Features when its Packet related."*

Nu e o lipsă de timp sau de bani. E o decizie de arhitectură: un server Rust nu poate găzdui un API Java, pentru că nu are JVM. Cel mai avansat proiect din domeniu a ajuns la aceeași concluzie și a închis întrebarea.

Licențe, pentru transparență: `horizon` e LGPL-3.0, `horizon-server` MIT, CatServer LGPL-3.0, Tenet LGPL-3.0. OxiHybrid pornește de la CatServer, deci rămâne LGPL-3.0 la nivel de bază, cu kernel-urile Rust sub MIT — separarea e legală exact pentru că nucleele sunt procese de calcul pure, apelate prin JNI, nu derivate din codul CatServer.

**Deci „Rust complet" = un alt joc.** Nu Minecraft 1.16.5 cu modurile tale. Un server vanilla cu mecanică vanilla, pe care modurile tale nu rulează.

### Al doilea argument: granița FFI costă

Chiar dacă ai vrea „cât mai mult Rust", granița dintre Java și Rust are un preț fix:

1. **Nu poți pasa obiecte Java în Rust.** Un `Entity` Java trăiește în heap-ul JVM, iar GC-ul îl poate muta. Ca să-l dai lui Rust trebuie fie să copiezi câmpurile în primitive (cost de copiere), fie să dai un pointer brut (nesigur sub GC). Deci kernel-ul Rust poate primi **doar date primitive, în batch-uri** — nu obiecte de joc.

2. **Fiecare apel JNI costă** zeci de nanosecunde. Un kernel apelat o dată per entitate per tick pierde mai mult pe traversarea graniței decât câștigă pe calcul.

Consecința e o regulă dură de proiectare: **un kernel Rust e admis doar dacă (a) primește primitive în batch mare, (b) e apelat rar, (c) are o variantă Java echivalentă cu care se compară.** Tot ce nu îndeplinește toate trei rămâne în Java — nu din conservatorism, ci pentru că ar fi mai lent.

### Al treilea argument: legea care nu se încalcă

Modificările de registru, ID-uri de bloc/item și protocol de rețea sunt interzise. Dacă le atingi, clientul se deconectează. Deci serverul trebuie să rămână, la nivel de protocol, **identic** cu ce așteaptă un client Forge 1.16.5 normal. Asta înseamnă că orice rescriere trebuie să fie strict internă și strict reversibilă.

### Deci ce iese din asta

Nu „50% Rust, 50% Java" ca procent de cod. Procentul nu are sens și nu-l vom raporta niciodată. Ce iese e un criteriu:

> Rust intră **doar** pe funcții pure, orientate pe date, apelate în batch, care ocupă ≥2% din timpul de tick măsurat, și **doar** cu variantă Java echivalentă și comutator.

Azi trece un singur candidat: coliziunea entităților (`spatial_hash`). Mâine, poate, selecția țintelor AI și propagarea luminii. Restul — probabil niciodată, și o să spunem de ce.

---

## 3. Loader-ul propriu: cine îl vrea, cine nu, și de ce nimeni nu trebuie să instaleze nimic

### Distincția care trebuie făcută o dată, clar

Există confuzia cea mai costisitoare din tot proiectul: **loader-ul e pe server, nu pe client.**

- **Horizon** e o rescriere a **clientului** în Rust. Ca să joci, instalezi ceva. Modurile lui (`.hmod`) sunt cod Rust compilat împotriva unui commit exact din Horizon — nu pot rula pe Forge, e alt motor.
- **OxiHybrid** e un **server**. Jucătorul deschide clientul Forge 1.16.5 normal, cel pe care îl are deja. Nu instalează nimic, niciodată, indiferent ce loader folosim noi în spate.

Deci întrebarea „ce fac cei care nu vor loader-ul nostru?" are un răspuns simplu: **nu au de ales, pentru că nu li se cere nimic.** Loader-ul e o decizie de arhitectură internă a serverului, nu o cerință pentru jucător.

### Traseul, în trei etape

**(1) Acum — hibrid Java + nuclee Rust.**
Server: CatServer 1.16.5. Moduri Forge + pluginuri Bukkit, fără nicio schimbare la client. Rust doar pe kernel-urile care trec criteriul de mai sus. Comutator pe fiecare. Zero dependență de un loader nou.
→ *Orice jucător cu client Forge 1.16.5 intră. Punct.*

**(2) Următor — loader propriu, dar server-side.**
Un încărcător scris de noi care știe să găzduiască aceleași pluginuri Bukkit (JVM embedded, doar pentru pluginuri) și, în plus, moduri native noi. Câștigul nu e la jucător, e la server: pornire mai rapidă, mai puține cusături între classloadere, grupele A–F din tabel atacate frontal.

**(3) Apoi — două căi, același protocol, aceeași lume.**
Serverul poate rula în două moduri: calea clasică (Forge + Bukkit, maximă compatibilitate) și calea nativă (loader propriu, moduri native, performanță mai bună). Se alege **pe server**. Jucătorul nu simte diferența, pentru că protocolul e identic.
→ *Modurile Forge 1.16.5 nu dispar niciodată. Calea clasică rămâne în produs, nu ca moștenire rușinoasă, ci ca garanție.*

### Regula care ține totul în picioare

**Nicio etapă nu are voie să rupă etapa anterioară.** Dacă loader-ul propriu nu poate rula un mod Forge, atunci calea clasică rămâne obligatorie pentru acel mod, iar serverul îl trimite acolo automat. Compatibilitatea nu se negociază pentru performanță.

---

## 4. Golul pe care îl umplem

Fiecare proiect Rust din domeniu are aceeași gaură:

| | Rust | Moduri reale | Pluginuri | 1.16.5 |
|---|---|---|---|---|
| Pumpkin | ✅ | ❌ | ❌ | ❌ (doar ultima) |
| ferrumc | ✅ | ❌ | ❌ | ❌ |
| Horizon | ✅ (client) | doar `.hmod`, alt format | ❌ | ❌ |
| CatServer / Tenet | ❌ | ✅ | ✅ | ✅ |

Nu există **niciun** proiect care să aibă Rust **și** modurile pe care le au oamenii deja. Asta e golul: nu „încă un server Rust", ci **Rust pus în slujba unui server care rulează codul existent**.

De asta „jumătate-jumătate" nu e o jumătate de măsură. E singura formă în care Rust și ecosistemul Forge pot exista în același produs. Orice altceva e un joc nou, cu zero moduri.

---

## 5. Ce testăm, în ordine, și ce înseamnă „gata"

Fiecare rând are un criteriu verificabil. Nimic nu se declară gata fără el.

| # | Test | Trecere | Stare |
|---|---|---|---|
| 1 | `cargo test` pe kernel | toate testele Rust verzi | **blocat** — fără toolchain |
| 2 | `gradle test` pe Java | 12 teste JUnit verzi | **blocat** — fără JDK |
| 3 | Paritate Python ↔ Rust ↔ Java | 18 cazuri, ordine identică | ✅ trece |
| 4 | Așteptările Java față de model | 9/9 | ✅ trece |
| 5 | CatServer bootează cu mod + plugin | log fără excepții, `/plugins` arată EssentialsX | **blocat** |
| 6 | Client Forge 1.16.5 normal intră | login reușit, fără mod pe client | **blocat** |
| 7 | Kernel oprit din variabilă de mediu | serverul bootează identic, fără librărie nativă | **cod scris, netestat** |
| 8 | Paritate în runtime pe server real | zero divergențe în soak | **blocat** |
| 9 | MSPT la 20 jucători simulați | cifră măsurată, cu și fără kernel | **blocat** |
| 10 | Soak 30 min | fără crash, fără divergență | **blocat** |

Rândurile 1, 2, 5, 6, 8, 9, 10 sunt blocate din același motiv: **mediul în care s-a scris codul nu are JDK, Rust sau Docker**, iar descărcarea unui toolchain e blocată la nivel de rețea. Nu e o scuză, e o constatare verificată (`docs/TOOLING-TESTED.md`).

Ce lipsește ca să se deblocheze, concret: o mașină cu JDK 11+, Rust 1.88+ și Gradle. Proprietarul are hardware-ul (i7-14700F, 32 GB). Odată ce există, ordinea de rulare e în `docs/REPORT.md`.

---

## 6. Ce nu facem, niciodată

1. **Nu modificăm registre, ID-uri sau protocol.** Client normal sau nimic.
2. **Nu cerem clientului să instaleze ceva.** Loader-ul e server-side.
3. **Nu raportăm un câștig nemăsurat.** Zero cifre inventate; unde nu e măsurătoare, scrie că nu e.
4. **Nu declarăm compilat ce nu a rulat.** Starea reală e în `docs/REPORT.md`.
5. **Nu punem Rust unde nu aparține.** Grupele A–F sunt probleme Java și rămân în Java.
6. **Nu lăsăm o piesă nativă fără comutator și fără variantă Java.** Altfel nu intră.
