# Tabelul: ce e lent, ce fac proiectele Rust, ce facem noi

Cerut de owner pe 2026-12-09: „un tabel cu cele mai mari probleme ale serverelor
Minecraft normale și în Rust", plus ce facem la fiecare. Trei tabele, toate
generate din fișiere măsurate, nu scrise de mână.

| Fișier | Ce e | Cine îl generează |
|---|---|---|
| `docs/HOTSPOTS.csv` | 38 de hot spot-uri măsurate, cu procent, clasa și răspunsul Rust pentru fiecare | `tools/ci/hotspots.py`, din `bench/profile/catserver/RAPORT.txt` |
| `docs/HIBRIZI-PROBLEME.csv` | 4 hibrizi măsurați, cu costul per jucător și defectul principal | `tools/ci/hybrid_problems.py`, din `bench/lineup/*/raw.csv` |
| `docs/PROBLEMS.csv` | 15 promisiuni rupte, fiecare cu fișierul care o dovedește | `tools/ci/problems.py` |

Niciun procent din tabelele astea nu e scris de mine. Profilul e citit linie cu
linie; dacă metoda nu apare în profil, nu primește rând. Un rând fără sursă nu
se scrie — și exact asta a ieșit la iveală mai jos, la coloana `shipped`.

---

## 1. Hot spot-urile, pe clase

38 de metode, 100% din timpul propriu al tick-ului. Suma pe clase, din
`docs/HOTSPOTS.csv`:

| Clasă | % din tick | Ce e | Rust ajută? |
|---|---|---|---|
| **colecții** (`Long2ObjectLinkedOpenHashMap.get` 5.93, `HashMap.getNode` 1.47, `HashBiMap` 1.32, `Int2ObjectLinked` 0.84, `Long2IntLinked` 0.42, restul sub 0.5) | **14.03%** | hărți fastutil, Guava, stream-uri | **măsurat și respins.** Vezi `bench/long_map/VERDICT.md` |
| **citire de bloc** (`AbstractBlockState` 3.47+0.57, `IWorldReader` 0.57, `World` 0.84) | **5.45%** | obiectul de stare per bloc | **nu prin kernel.** Cere altă stocare a lumii |
| **worldgen** (`NoiseChunkGenerator` 4.13, `LazyArea` 1.08, `Heightmap` 0.60, `WorldGenRegion` 0.60, `DefaultSurfaceBuilder` 0.42) | **6.83%** | zgomot Perlin/simplex | **da, dar e cel mai mare port din proiect** |
| **chunk** (`tickChunks` 1.71, `ChunkSection` 1.05, `ChunkPrimer` 0.72, `ArrayPalette` 0.51, `ServerTickList` 0.60) | **4.59%** | palete, secțiuni, lista de tick | **parțial** |
| **matematică** (`Math.min` 2.67) | **2.67%** | deja o instrucțiune | **nu.** Regula fast-anything |
| **fizică** (`VoxelShapeSpliterator` 1.38) | **1.38%** | baleiaj AABB | **da** — kernel scris, necheamat |
| **entități** (`WorldEntitySpawner` 1.17, `ServerPlayerEntity` 0.81) | **1.98%** | spawn, activation range | **da, dar `entityculling` e client-only** |
| **JIT/ASM** (`ClassReader` 1.80) | **1.80%** | Forge recitește clase | **nu.** FerriteCore + ModernFix sunt deja instalate |
| **rețea** (`GHASH.getLong` 0.78, `EntityDataManager` 0.51, `PoolChunk.initBuf` 0.48) | **1.77%** | AES-GCM, datasync, Netty | **`net_stage` scris, nechemat** |
| restul (sub 0.42 fiecare) | ~1% | | |

Două lucruri sar în ochi, și amândouă contrazic ce credeam la început:

**Jumătate din top 10 nu poate fi atinsă de un kernel.** `Math.min` e o
instrucțiune. `AbstractBlockState` e un obiect Java pe care modurile îl cheamă —
nu poți pune altceva în loc fără să schimbi ce returnează `getBlockState`. ASM
citește clase în JVM. Total: **~10% din tick e inaccesibil prin JNI**, oricât de
bun ar fi Rust-ul.

**Ce a rămas din rețea e 1.77%, și jumătate e criptografie.** `GHASH.getLong`
(0.78) e AES-GCM din handshake-ul de criptare, nu buffer-ul de pachete;
`PoolChunk.initBuf` (0.48) e Netty propriu-zis. Marea promisiune a
proiectului — „rețeaua e 72% din problemă" — vine din `bench/tick_ledger.c`, un
model C, nu dintr-un profil JVM. Pe serverul real, cu 60 de boți pe aceeași
mașină, rețeaua nu apare în top. Modelul poate avea dreptate la 300 de jucători
și tot nu schimbă faptul că **nu a fost măsurat pe un JVM**.

---

## 2. Ce fac proiectele Rust, și ce e de fapt de furat

Am citit codul, nu descrierile. Fiecare rând are fișierul în tabel.

| Proiect | Fișierul care contează | Ce face, concret | Merită la noi? |
|---|---|---|---|
| **ferrumc** (MIT) | `src/bin/src/systems/physics/collisions.rs` | coliziune împărțită în sisteme separate (collisions, gravity, drag, velocity), baleiajul AABB rulează doar pentru entitățile care s-au mișcat | **da** — `VoxelShapeSpliterator` 1.38% e exact baleiajul ăsta |
| **ferrumc** | `src/lib/net/src/compression.rs` | compresie `yazi` într-un cadru refolosit, task tokio per conexiune | **da**, dar pentru memoria per tick, nu pentru CPU |
| **ferrumc** | `src/lib/performance/src/tick.rs` | istoric de tick în `VecDeque` cu durată, număr de entități, număr de rulări | **nu** — avem deja asta în `spark` |
| **Pumpkin** (GPL-3.0) | `crates/pumpkin-world/src/chunk_system/dag.rs` | chunk-urile ca DAG de stagii cu dependențe, ordonat o dată | **idee, nu cod.** Licența nu permite copiere |
| **Pumpkin** | `crates/pumpkin-world/src/lighting/engine.rs` | lumina ca trait peste un cache de chunk, nu ca pass separat | **deja rezolvat de Starlight**, fără Rust |
| **Pumpkin** | `crates/pumpkin-world/src/generation/generation_cache.rs` | cache de generație, ca un chunk să nu fie generat de două ori | **da, ca idee** — `NoiseChunkGenerator` 4.13% |
| **valence** (MIT) | `crates/valence_protocol` | protocol ca tipuri, encode/decode generate | nu se aplică: noi nu scriem protocolul, îl moștenim de la Forge |
| **MCHPRS** (MIT) | redstone multithreaded | redstone paralel pe regiuni | **nu la 1.16.5**, ar cere rescrierea motorului de redstone |
| **Paper/Folia** (Java) | regions | lumea tăiată în regiuni cu tick independent | **nu pe hibrid**: Folia nu suportă Forge |

**Concluzia despre „furat":** din șapte proiecte, două au cod pe care licența îl
permite și care se potrivește pe un hot spot măsurat (ferrumc: fizică și rețea).
Restul sunt fie GPL (idei, nu cod), fie rezolvă probleme pe care un server care
moștenește `net.minecraft.*` nu le are.

---

## 3. Hibrizii, măsurați

Din `docs/HIBRIZI-PROBLEME.csv`, mediane pe mai multe rulări, 50 de boți,
zero moduri (singura excepție: CatServer, care are și o rulare cu moduri):

| Hibrid | mspt p50 fără Rust | cu Rust | delta | bootează cu modurile tale? | Verdict |
|---|---|---|---|---|---|
| **CatServer** | 4.372 | **2.575** | **−41%** | **da** — 60 boți, 90 s, 10 moduri | **folosește** |
| forge-plain | 6.248 | 5.055 | −19% | nu e hibrid, zero pluginuri | referință |
| Arclight 1.0.25 | 1.149 | 2.159 | **+88%** | **nu** — `Critical injection failure` | blocat |
| oxihybrid (= Arclight + modul nostru) | 1.999 | 2.185 | +9% | nu | blocat |

Trei lucruri pe care tabelul le spune și pe care nu le-am spus destul de tare
până acum:

**Arclight e cel mai ieftin per jucător și singurul care nu pornește.** 1.149
mspt e cel mai bun număr din tot tabelul. Nu contează: cu modurile owner-ului
crapă la injecție, și asta e o barieră de arhitectură, nu de configurare.

**„Cu Rust" e mai scump pe Arclight (+88%) și mai ieftin pe CatServer (−41%).**
Aceeași variabilă, semne opuse. Asta nu e o optimizare, e zgomot plus un mod care
nu face nimic util pe un server care nu are unde să cheme kernelul. Cifra de
−41% pe CatServer e singura care merită urmărită, și **nu e încă o dovadă**: 7
rulări, iar p95 se mișcă invers față de mediană (1.042 fără, 2.066 cu). O
mediană mai bună cu o coadă mai rea nu e o victorie.

**Doar un hibrid din patru e utilizabil.** Restul nu e „aproape": nu bootează.

---

## 4. Ce lipsește, și de ce tabla nu poate fi mai bună azi

Coloana `ours_state` din `docs/HOTSPOTS.csv` are patru valori. Distribuția
spune totul despre unde e proiectul:

| Stare | Rânduri | Ce înseamnă |
|---|---|---|
| `shipped` | **0** | kernel scris + paritate + **chemat din Java** |
| `written-not-wired` | 7 | kernel scris și testat, zero puncte de apel |
| `measured-rejected` | 17 | măsurat, mai lent sau imposibil, cu dovada scrisă |
| `not-started` | 14 | neatins |

**Zero la începutul zilei de 9 decembrie.** Ăsta era rezultatul, și era mai
important decât orice cifră de mai sus. `REZULTAT-FINAL.md` o spunea deja pe 8
decembrie: „kernelurile scrise nu sunt apelate de nicio clasă Java".

### Ce s-a schimbat azi, și de ce `shipped` tot nu e 1

Verificând de ce coloana e goală am găsit cauza, și nu era „nu am scris punctul de
apel". Era mai rău: **cinci metode native erau imposibil de apelat**.

`native/kernels/{clumps_xp,tick_loop,tick_budget}` exportă nume C
(`oxi_clumps_pick`), pentru că `bench/` le cheamă direct. Java declara
`clumpsPick`. JNI caută un singur nume —
`Java_ro_oxihybrid_core_NativePerf_clumpsPick` — nu îl găsea, arunca
`UnsatisfiedLinkError`, iar `catch`-ul de la fiecare punct de apel îl raporta ca
„kernelul a refuzat". Deci serverul rula Java pur, iar logul spunea „nativ activ".

Reparat: fiecare kernel exportă acum și numele JNI, ca o funcție de o linie lângă
intrarea C, iar Java declară metoda exact sub acel nume. `verify_jni_names.py`
citește ambele părți și pică la orice nepotrivire — dovedit prin redenumirea unei
singure funcții înapoi: iese roșu cu „1 of 23 declarations have no symbol".

Verificatorul care ar fi trebuit să prindă asta avea două găuri, ambele reparate:
tăia corpul clasei la prima acoladă (iar `{@code ...}` din Javadoc e o acoladă),
și accepta un nume C oarecare ca dovadă pentru orice declarație.

**Ce mai lipsește pentru `shipped`:** un mixin care să cheme efectiv kernelul din
`net.minecraft.*`. Legarea e reparată; consumatorul încă nu există.

Motivul nu e tehnic și nu e o scuză: un punct de apel cere un mixin care să
înlocuiască o metodă din `net.minecraft.*` la runtime, iar asta cere ca modul să
se încarce ca mod Forge cu `META-INF/mods.toml`, nu doar ca jar cu clase. Modul
există (`mods/oxihybrid-core`), butonul de `NativePerf.pickOrRefuse` există, dar
nimeni nu îl apasă.

---

## 5. Ce se poate optimiza nativ, în ordine

Nu după entuziasm, după raportul dintre procent și risc. Toate au deja kernel sau
au o cale clară:

| Ordine | Hot spot | % | De ce acum | Blocaj |
|---|---|---|---|---|
| **1** | fizică / AABB | 1.38 | `spatial_hash` are paritate + 819 cazuri holdout, codul e scris | un mixin pe `VoxelShapeSpliterator` |
| **2** | entități / activation range | 1.98 | `entity_cull` scris; Paper are deja ideea | același mixin problemă |
| **3** | chunk / palete | 4.59 | `ArrayPalette`, `ChunkSection` sunt structuri simple | cere acces la câmpuri private |
| **4** | worldgen | 6.41 | cel mai mare câștig rămas | **cel mai mare port**, nu e pentru runda asta |
| — | rețea | 0.48 profilat, 72% în model | `net_stage` scris, byte-identic | modelul nu e validat pe JVM |

Primele două sunt singurele unde amândouă condițiile sunt îndeplinite: **cod
scris și procent măsurat**. Restul e plan.

---

## 6. Ce nu se poate, și e scris ca să nu fie reîncercat

Trei lucruri pe care le-am încercat sau le-am evaluat și care nu merg, cu
motivul în fișier:

1. **Un server Rust pur care rulează modurile tale.** Nu e o problemă de efort.
   Un mod Forge e bytecode care cheamă `net.minecraft.*`; un server Rust nu are
   acele clase. Pumpkin, ferrumc, SteelMC spun explicit că nu suportă API Java.
   `docs/TOT-RUST-PUR.md`.
2. **`long_map` ca înlocuitor pentru harta din profil.** Măsurat de nouă ori:
   0.58–0.72x. fastutil ține valorile pe 32 de biți, de două ori mai multe intrări
   pe linia de cache. `bench/long_map/VERDICT.md`.
3. **`entity_cull` ca răspuns la `entityculling`.** `entityculling` e client-only,
   nu e pe server, deci kernelul nu are cu ce să se bată. `SERVER-REAL.md` o
   spunea înainte ca kernelul să fie scris.

---

## 7. Ce urmează, în ordinea care contează

1. **Un punct de apel.** Un mixin pe `VoxelShapeSpliterator` care cheamă
   `spatial_hash`, cu fallback la Java dacă kernelul refuză. Fără asta, tot ce e
   mai sus e teoretic, și e primul lucru care face un `shipped` să existe.
2. **40 de jucători, trei rulări, cu modurile reale.** Profilul de azi e 60 de
   boți pe 10 moduri; serverul owner-ului are 36 de moduri și 14 pluginuri.
3. **Alocările.** Profilul încă nu are coloana `alloc`: Java 11 nu înregistrează
   `ObjectAllocationSample`, trebuie `async-profiler --alloc`. Fără ea, „Rust
   câștigă la alocări" rămâne o presupunere, și e chiar argumentul central al
   proiectului.
