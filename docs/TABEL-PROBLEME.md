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
| **colecții** (`HashMap.getNode 2.36`, `Long2IntLinkedOpenHashMap.get 1.07`, `HashBiMap.seekByValue 0.75`) | **7.40%** | hărți fastutil/Guava — **măsurat și respins** |
| **restul** (`ImprovedNoiseGenerator.func_215458_a 2.25`, `IWorldWriter.func_180501_a 0.75`, `String.equals 0.59`) | **6.86%** | metode fără clasă proprie; fiecare sub 2.3% |
| **worldgen** (`NoiseChunkGenerator.func_230352_b_ 2.73`, `LazyArea.func_202678_a 1.55`, `Heightmap.func_202270_a 0.75`) | **6.26%** | zgomot Perlin/simplex — **da, dar e cel mai mare port** |
| **citire de bloc** (`AbstractBlock$AbstractBlockState.func_204520 4.07`, `IWorldReader.func_217348_a 0.59`, `AbstractBlock$AbstractBlockState.func_204519 0.54`) | **5.20%** | obiect de stare per bloc — **nu prin kernel** |
| **JIT/ASM** (`ClassReader.readCode 3.16`, `IAreaTransformer1.func_2027 0.54`, `ClassReader.readUtf 0.48`) | **4.18%** | Forge recitește clase — **nu**, ModernFix/FerriteCore deja acolo |
| **matematică** (`Math.min 1.98`) | **1.98%** | `Math.min` e deja o instrucțiune — **nu** |
| **chunk** (`ServerChunkProvider.func_217233_c 0.75`, `ServerChunkProvider.lambda$tickChunks 0.75`, `ChunkPrimer.func_177436_a 0.48`) | **1.98%** | palete, secțiuni, lista de tick — **parțial** |
| **rețea** (`GHASH.getLong 1.02`, `EntityDataManager.func_187225_a 0.54`) | **1.56%** | AES-GCM + datasync — **`net_stage` scris, nechemat** |
| **fizică** (`VoxelShapeSpliterator.func_234878 1.02`) | **1.02%** | baleiaj AABB — **kernel scris, nechemat** |
| **lumină** (`IForgeBlockState.getLightVa 0.96`) | **0.96%** | Starlight deja instalat |
| **entități** (`IEntityReader.func_217366_a 0.64`) | **0.64%** | spawn — **`entityculling` e client-only** |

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

Din `docs/HIBRIZI-PROBLEME.csv`. **30 din 54 de rulări măsurate sunt
inutilizabile**, și asta e primul lucru care trebuie spus despre tabelul de jos.

### De ce 24 de rulări nu sunt măsurători

Pe 8 decembrie, la fiecare nivel și pe fiecare server, 30–50 de boți s-au
conectat și **aproape toți au fost dați afară**:

```
"joined": 50, "still_connected": 1, "ticks_sent": 2397 din 120000
errors: "kicked after join: DecoderException:
         java.lang.IndexOutOfBoundsException: Index 5 out of bounds"
```

Clientul nostru de boți nu decodează corect pachetele de joc, serverul îl
deconectează, iar rularea continuă și scrie un timp de tick măsurat pe un server
care se golește. Un astfel de rând nu e „serverul ține N jucători". E un server
gol cu un număr lângă el.

Pe 7 decembrie lucrurile stau altfel: **30 din 30 conectați, 150 de secunde** —
dar boții nu citeau pachetele de joc deloc (nu exista `play`), deci stăteau pe loc.
Asta e o sarcină reală, dar una mai mică decât joacă un om.

**Niciunul dintre cele două seturi nu e „30 de jucători jucând".** Tabelul de mai
jos folosește doar rândurile în care jucătorii ceruți erau încă conectați la
sfârșit, și spune câte au fost.

### Tabelul, doar din rulările utilizabile

| Hibrid | mspt fără Rust | cu Rust | delta | statistică | kernel chemat | rulări utilizabile | Verdict |
|---|---|---|---|---|---|---|---|
| forge-plain | 7.743 | 5.785 | — | medie | 0/4 | 4/7 | referință |
| **CatServer** | 4.721 | 4.355 | — | medie | 0/4 | 4/7 | **folosește** |
| Arclight 1.0.25 | 3.644 | 4.084 | — | medie | 0/3 | 4/7 | blocat (nu bootează cu moduri) |
| oxihybrid | 3.583 | 4.325 | — | medie | 0/3 | 3/6 | blocat |

**Coloana delta e goală, și e cea mai importantă schimbare din tot documentul.**
Până acum aici scria −25.3%, −7.8%, +12.1% și +20.7%. Toate patru sunt inutile,
din două motive care s-au suprapus:

1. **Rust nu a fost chemat niciodată în rândurile astea.** Toate 30 de rulări
   măsurate pe 7 decembrie au în note lipsa lui `kernel apelat`. Backendul se
   numea „rust", dar kernelul nu era pe calea de tick. Deci comparația e Java
   contra Java, cu o etichetă mincinoasă pe una dintre coloane.
2. **Coloana a avut două definiții.** Pe 7 decembrie conținea *media* pe care o
   tipărește Paper (`Mean tick time`). Pe 8 decembrie conținea *mediana* a 40 de
   ferestre de 5 secunde. Fișierul le-a pus împreună, iar media dintre o medie și
   o mediană nu e nici una, nici alta.

Pe 8 decembrie — singura zi în care kernelul chiar a rulat — boții au fost
deconectați (1 din 50 a rămas), deci rândurile nu trec filtrul de utilizabilitate.
Iar acolo unde se suprapun valorile individuale, diferența dintre variante e sub
zgomotul dintre rulările aceleiași variante: 0.064–0.858 ms pe oxihybrid cu Rust
față de 0.145–0.768 fără.

Asta e concluzia onestă: **niciun experiment de până acum nu a măsurat efectul
Rust asupra tick-ului.** Nu pentru că Rust ar fi rău, ci pentru că nu a fost
conectat la calea de tick în timpul măsurătorilor, iar când a fost, jucătorii
cădeau. Următoarea rulare care poate produce un delta are nevoie de amândouă
deodată: kernel chemat *și* boți care rămân conectați.

### Ce s-a schimbat față de cifrele de ieri

Ieri am raportat **−41% pe CatServer și +88% pe Arclight**. Ambele erau greșite:
proveneau din mediane calculate peste toate rândurile, inclusiv cele 24 în care
serverul era gol. Serverul gol are mspt mai mic pentru că nu are ce ticka, iar
amestecul a produs diferențe care nu există.

**Nici „câștig", nici „pierdere", ci „nemăsurat".** Pe 7 decembrie diferența dintre
rulările aceleiași configurații e mult mai mare decât orice diferență între
variante: CatServer fără Rust are 4.372, 4.469, 4.973, 6.347 — o întindere de 2 ms.
Un efect mai mic decât zgomotul propriei măsurători nu e un efect, iar aici efectul
nici măcar nu putea exista, fiindcă kernelul nu rula.

**Arclight nu bootează cu modurile owner-ului,** deci orice cifră a lui e o
curiozitate, nu o alegere.

### Ce ar trebui să facă un om cu tabelul ăsta

Un singur lucru e dovedit: **CatServer e singurul hibrid care bootează și ține cu
modurile reale.** Nu s-a dovedit nimic despre Rust, în nicio direcție, pentru că
niciun experiment nu a avut kernelul pe calea de tick *și* jucătorii conectați
în același timp. Până atunci, alegerea între „cu" și „fără" nu se poate face din
date, și orice cifră care sugerează altceva e o eroare de metodă.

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

1. **Boții trebuie să decodeze pachetele de joc.** 24 din 54 de rulări sunt
   inutilizabile pentru că clientul nostru de boți ia `DecoderException` la
   `IndexOutOfBoundsException` imediat după login. Până nu se repară, orice
   măsurătoare cu jucători e un server gol cu un număr lângă el. Ăsta e primul
   loc, înaintea oricărui kernel.
2. **Un punct de apel.** Mixin-ul pe `VoxelShapeSpliterator` există acum
   (`VoxelShapeSweepMixin`), dar numără, nu înlocuiește: îi lipsește uniunea de
   forme. Contorul spune dacă merită scrisă.
3. **40 de jucători, trei rulări, cu modurile reale.** Profilul de azi e 60 de
   boți pe 10 moduri; serverul owner-ului are 36 de moduri și 14 pluginuri.
4. **Alocările.** Profilul încă nu are coloana `alloc`: Java 11 nu înregistrează
   `ObjectAllocationSample`, trebuie `async-profiler --alloc`. Fără ea, „Rust
   câștigă la alocări" rămâne o presupunere, și e chiar argumentul central al
   proiectului.
