# UNDE MERGE PROIECTUL — și ce s-a optimizat până acum

Scris 2026-12-05, pe baza codului din repo și a cifrelor din `bench/results/`,
nu pe baza intențiilor. Fiecare număr de aici are o comandă care l-a produs,
iar comanda e citată lângă el. Ce nu are măsurătoare scrie **nemăsurat**.

---

## Partea 1 — Unde merge proiectul

### În trei propoziții

Un server de Minecraft **1.16.5** care arată, dinspre jucător, exact ca orice
server Forge+Bukkit obișnuit: client normal, jar-uri de moduri normale, pluginuri
Bukkit normale. Serverul același. Ce se schimbă e **ce rulează dedesubt**:
bucățile de calcul care se repetă de mii de ori pe secundă — coliziune de
entități, cuptoare, AFK, framing de pachete — ies din JVM și rulează în Rust,
pe buffere de primitive. Jucătorul nu observă nimic; GC-ul are mai puțin de
colectat.

### Regula care nu se negociază

```
Un jucător cu client Forge 1.16.5 normal și jar-urile de moduri normale
TREBUIE să poată intra. Mereu.

Rust poate schimba DOAR calculul de pe server.
Nu registrele. Nu ID-urile. Nu protocolul. Nu formatul de salvare.
Nu semnătura modurilor. Nu ce verifică clientul la login.

Dacă un mod ar avea nevoie de o schimbare pe client ca să meargă:
acel mod rămâne în Java. Nu se negociază pentru viteză.
```

### Ce se livrează, concret

```
server.jar        = hibrid 1.16.5 normal (Arclight), nerecompilat, nepatchat
mods/             = modurile tale normale + un patch mic pe sursa lor
plugins/          = pluginurile tale normale + un patch mic pe sursa lor
liboxihybrid.so   = Rust. Singurul lucru scris de la zero.
```

În Java, tot ce adaugă patch-ul e un `if`:

```java
if (OxiStoveBridge.available()) {
    return OxiStoveBridge.tick(...);   // Rust
}
// exact codul original de aici în jos, neschimbat
```

Fără librărie → `available()` e fals → rulează codul original, bit cu bit.
Asta înseamnă că o eroare în Rust nu strică serverul: îl face doar la fel de
rapid ca înainte.

### Ce NU promite proiectul, și de ce

| Promisiune | Stare | De ce |
|---|---|---|
| „server fără garbage collector" | **nu se poate** | un mod Forge creează obiecte Java; GC-ul e consecința, nu alegerea. Ce se poate: mai puține obiecte create pe tick |
| „de 2 ori mai mulți jucători" | **nemăsurat** | cere un profil pe server încărcat. Nu există încă |
| TPS / MSPT | **nemăsurat** | niciun număr de TPS sau MSPT nu există în proiect, fiindcă nu s-a profilat |
| „toate hibridele sunt viabile" | **fals** | 3 din 7 nume nu există pe GitHub, unul e arhivat din 2021 |

Un server care promite „fără GC" minte, pentru că nu poate rula moduri Forge.
Unul care promite 200 de jucători fără să fi rulat unul, la fel.

### Traseul, cu ce e făcut și ce nu

| # | Pas | Stare |
|---|---|---|
| 1 | Kernel Rust care compilează și trece testele | **făcut** (4 kerneluri, CI verde) |
| 2 | Paritate dovedită cu implementarea Java | **făcut** (oracol + holdout) |
| 3 | Mod pe un Forge pur, fără nimic de la noi pe client | **făcut** (structură verificată) |
| 4 | Hibrid care bootează: Forge + Bukkit în același proces | **făcut** (Arclight 1.16.5, în CI, la fiecare push) |
| 5 | Mod Forge + plugin Bukkit împreună, pe kernelul Rust | **făcut** (Farmer's Delight, în CI) |
| 6 | Profil pe server încărcat, 20+ jucători | **NEFĂCUT** ← următorul lucru real |
| 7 | Bazat pe profil, al doilea și al treilea kernel | **NEFĂCUT** (cere pasul 6) |

Deci proiectul e la capătul lui „funcțional". Ce lipsește nu e cod, e
**măsurătoare sub sarcină**.

### Ce urmează, în ordine

1. **Profil.** `spark` pe serverul din CI cu 20 de boți, 5 minute, cu lumea
   generată. Tabelul din `docs/HOTPATHS.md` e gol intenționat — se umple din
   profil, nu din presupuneri.
2. **Al doilea kernel, ales de profil.** Nu de entuziasm.
3. **Costul JNI, măsurat.** Câte apeluri pe tick × cost per apel. Un kernel
   bun chemat de 20 000 de ori pe tick poate ieși mai scump decât Java.
4. **MSPT înainte/după**, pe aceeași mașină, cu același număr de boți. Ăsta e
   singurul număr care poate susține sau contrazice „1-2× mai mulți jucători".

---

## Partea 2 — Ce s-a optimizat până acum, cu cifre

### A. Alocările pe tick — 1 000× mai puține

Comanda: `gcc -O2 -o /tmp/ledger bench/alloc_ledger.c && /tmp/ledger 20 1000`
(20 de jucători, 1000 de tick-uri = 50 de secunde de joc). Ambele forme dau
exact același răspuns (`same_answer: true`).

| | forma Java | forma Rust | câștig |
|---|---|---|---|
| alocări | 6 000 | **6** | **1 000×** |
| alocări / tick | 6,00 | 0,006 | |
| octeți / secundă | 6 400 | **6,4** | **1 000×** |
| vârf de memorie vie | 320 B | 320 B | egal |

La 200 de jucători: **64 000 octeți/s → 64 octeți/s**.

Ce înseamnă: ăsta e numărul de **intrare** al pauzei GC. Nu e pauza. Pauza
cere un JVM sub sarcină și nu a fost măsurată. Cine ar cita o pauză în
milisecunde din tabelul ăsta ar inventa-o.

### B. Coliziunea entităților — spatial hash

Comanda: `bench/native/bench_pairs.c` → `bench/results/native-hash-20261204.json`.
Comparație **nativ vs nativ**, același compilator, aceleași flaguri. **Nu** e o
comparație cu Java.

| entități | forța brută | spatial hash | teste evitate | viteză |
|---|---|---|---|---|
| 64 | 3,1 µs | 9,5 µs | 44% | **0,33× — hash-ul e de 3× mai LENT** |
| 256 | 44,5 µs | 68,1 µs | 78% | 0,65× — tot mai lent |
| 1024 | 638 µs | 419 µs | 91% | 1,52× mai rapid |
| 4096 | 9,1 ms | 1,7 ms | 97% | **5,36× mai rapid** |

Ăsta e rezultatul cel mai util din tot proiectul, și e util exact fiindcă
conține un rând prost: sub ~1000 de entități hash-ul **pierde**. Un proiect care
ar fi raportat doar rândul de 5,36× ar fi mințit prin omisiune. Consecința
practică: kernelul se folosește doar peste un prag, nu orbește.

Atenție la citire: „97% teste evitate" înseamnă iterații de buclă evitate, nu
timp economisit în tick.

### C. Dispunerea celulelor — 3,7× mai puține teste de perechi

Comanda: `bench/results/kernel-cells-2026-12-04.csv`. Pe 200 de mobi înghesuiți,
celulele per-axă reduc testele de perechi cu **85,74%** față de un cub
dimensionat după înălțime (47,10%).

### D. Setul de flaguri JVM — măsurat, nu recomandat

Comanda: `python3 tools/ci/ram_matrix.py --jar server/arclight.jar --dir server
--idle-seconds 45 --timeout 900 --only g1-default,g1-aikar,zgc-2g`
(rulează în CI la fiecare push; `VmRSS` din `/proc/<pid>/status`, 45 s de repaus
după `Done`).

| set | heap | RSS la repaus | RSS vârf |
|---|---|---|---|
| G1 implicit | `-Xmx2G` | **1803 MB** | 1803 MB |
| setul Aikar (G1) | `-Xmx2G` | **1605 MB** | 1935 MB |
| ZGC | `-Xmx2G` | **6494 MB** | 6494 MB |

**Concluzia, măsurată:** ZGC consumă de 3,6× mai mult RSS pentru pauze mai
scurte. Pe un heap mic costul e aproape patru la unu. Pentru „optimizează
RAM-ul", răspunsul e **G1**, nu ZGC — opusul sfatului standard de pe forumuri.
Setul Aikar dă cel mai mic repaus, cu vârf mai mare.

Ce NU spune tabelul: TPS, tick time, comportament cu jucători. Sunt cifre de
repaus și sunt etichetate ca atare.

### E. Compilatorul Java în WebAssembly — 2,01×

Comanda: `bench/results/java-vs-c-20261204.json`. Aceeași buclă de intersecții
AABB, 2000 de cutii, 200 de repetări, 241 de perechi identice în ambele.

| | timp median |
|---|---|
| C, `-O2` | 6,69 ms |
| Java pe TeaVM/Wasm | 13,45 ms |

**2,01× mai lent.** Nu e o comparație Java-vs-Rust și nu e HotSpot — e
TeaVM/Wasm, adică exact ce rulează în browser pe site. Cineva care ar cita
„Java e de 2× mai lent" din cifra asta ar cita altceva decât ce s-a măsurat.

### F. Ce s-a optimizat la infrastructura de verificare

Nu e performanță de server, dar e ce a făcut restul posibil:

- **CI complet verde** — `cargo test` + `clippy -D warnings` + `.so` de release,
  `javac` + JUnit pe JDK 11, boot Arclight 1.16.5, mod Farmer's Delight pe Rust
  și pe Java. Toate în aceeași rulare.
- **Rulările care nu pot minți**: o rulare cu zero joburi (YAML invalid) e
  prinsă de `bench/verify_workflows.py`, un test care numără alocările altui
  test e prins de contorul `thread_local`, un catalog care sare un release e
  prins de `verify_changelog.py` (110 verificări, cu auto-test prin mutații).
- **Uneltele fixate și verificate de registru**: `verify_tool_versions.py` a
  găsit că `java-wasm` era luat fără versiune — compilatorul de sub un test
  verde se putea schimba fără niciun commit.

---

## Partea 3 — Ce NU s-a optimizat, ca să nu se creadă altceva

| Ce | Stare | Ce ar debloca |
|---|---|---|
| TPS / MSPT pe server încărcat | **nemăsurat** | profil cu boți (pasul 6) |
| Costul JNI per tick | **nemăsurat** | primul profil real |
| Pauza GC în milisecunde | **nemăsurat** | JVM sub sarcină + GC logging |
| Al doilea kernel ales de profil | **neînceput** | tabelul din `HOTPATHS.md` completat |
| „1-2× mai mulți jucători" | **nemăsurat** | MSPT înainte/după, aceeași mașină |
| Parte de client a modurilor | **nu se atinge** | decizie de arhitectură, nu lipsă de efort |

Ultimul rând e cel important: partea de client **nu** se optimizează, fiindcă
rulează pe calculatorul jucătorului și clientul trebuie să rămână normal.
