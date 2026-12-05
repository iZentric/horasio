# „Fără GC" — ce înseamnă cu adevărat, și ce am făcut

Ai spus: **„să nu mai aibă GC — sau, în loc să se ducă în GC, să se ducă în Rust."**

A doua parte e exact corectă, și e ce am construit. Prima parte nu se poate
promite, și e important să știi de ce.

---

## De ce „fără GC" nu se poate, la jumate Java

Un mod Forge **este** cod Java. Rulează în JVM. JVM alocă obiecte și le
colectează. Atât timp cât un mod rulează acolo, GC-ul rulează.

Dacă cineva îți promite „zero GC" și „modurile tale merg" în aceeași propoziție,
una dintre ele e falsă. Nu-ți vindem asta.

---

## Ce *se poate*, și e mai bun

Uită-te la ce face kernel-ul nostru de fapt:

```rust
pub fn decide_all(
    last_activity: &[i64], not_afk: &[u8], can_auto_afk: &[u8],
    kick_exempt: &[u8], n: usize, now: i64, afk_secs: i64, kick_secs: i64,
    out: &mut [u8],
) -> i32
```

Primitive intră, primitive ies. **Nu alocă nimic.** Kernel-ul nu a fost niciodată
sursa de gunoi.

Gunoiul era un nivel mai sus, în apelantul Java. În fiecare tick, ca să poată
chema kernel-ul, trebuia să-și construiască intrările:

```java
long[] last    = new long[players.size()];   // 1
byte[] notAfk  = new byte[players.size()];   // 2
byte[] canAfk  = new byte[players.size()];   // 3
byte[] exempt  = new byte[players.size()];   // 4
byte[] out     = new byte[players.size()];   // 5
byte[] scratch = new byte[players.size()];   // 6
```

Șase obiecte noi pe tick, 20 de tick-uri pe secundă, la infinit. Sunt
inaccesibile imediat ce apelul se întoarce. **Ăsta e tot gunoiul funcției** — și
există indiferent dacă se întâmplă ceva interesant sau nu.

---

## Soluția: `Arena`

`native/kernels/afk_idle/src/arena.rs`

Bufferele se alocă **o dată**, la pornirea serverului, dimensionate pentru numărul
maxim de jucători. Apoi sunt refolosite la fiecare tick. Nimic nu devine gunoi,
pentru că nimic nu e creat în timpul tick-ului.

JVM-ul nu vede memoria asta deloc: e deținută de `Vec` și atinsă prin pointeri
la granița JNI.

**Nu e „GC dezactivat". E GC-ul care nu are ce colecta** — singura versiune a
promisiunii care e adevărată cât timp jumătate din server e încă Java.

---

## Cifrele, numărate

`bench/alloc_ledger.c` — două forme aceleiași operații, ambele corecte, ambele
dau exact același rezultat (`same_answer: true`).

```bash
gcc -O2 -o /tmp/ledger bench/alloc_ledger.c
/tmp/ledger 20 1000     # 20 jucători, 1000 de tick-uri = 50 secunde de joc
```

| | forma Java | forma Rust | câștig |
|---|---|---|---|
| alocări | 6 000 | **6** | **1 000×** |
| alocări / tick | 6,00 | 0,006 | |
| octeți / secundă | 6 400 | **6,4** | **1 000×** |
| vârf de memorie vie | 320 B | 320 B | egal |

La 200 de jucători:

| | forma Java | forma Rust |
|---|---|---|
| octeți / tick | **3 200** | **3,2** |
| octeți / secundă | 64 000 | **64** |

Numărul ăsta — octeți pe secundă — e **intrarea** funcției de care depinde
pauza GC. Nu e pauza în sine: aia cere un JVM, și aici nu există. Cine ar cita o
pauză în milisecunde din măsurătoarea asta ar inventa-o.

---

## Dovada că nu alocă, ca aserțiune

`native/kernels/afk_idle/tests/no_alloc.rs`

Un alocator global care numără. Testul cere ca **10 000 de tick-uri să producă
zero alocări**. Dacă cineva adaugă un `Vec::new()` sau un `format!` în bucla
fierbinte, testul pică.

Și, ca să nu fie decor, are și contrariul: forma Java (șase buffere noi pe tick)
**trebuie** să producă cel puțin 100 de alocări pe 100 de tick-uri. Dacă
numărătorul nu vede nimic, testul „zero" nu valorează nimic.

**Nu a rulat.** Cere `cargo`, care lipsește. Rulează în momentul în care apare un
`rustc`. Până atunci, comportamentul lui `Arena` e testat prin transliterarea în
C din `bench/afksim.c` — 132 de verificări, exit 0.

---

## Bug-ul real găsit scriind asta

Prima versiune a lui `Arena::tick` lua steagurile per jucător ca **scalari**:

```rust
not_afk: u8,        // greșit
```

și umplea bufferul cu o singură valoare, pe presupunerea că „steagurile sunt de
obicei uniforme". Nu sunt. Vectorul de aur `batch_mixed_6` are
`not_afk = [1,1,1,1,1,0]`, iar versiunea scalară decidea `SET_AFK` pentru un
jucător care era deja AFK.

L-am prins **rulând** batch-ul prin arena în C, nu citind codul. Acum e blocat de
o mutație: dacă cineva reintroduce bug-ul, `verify_kernels_c.py` pică.

---

## Ce urmează, în ordine

1. `Arena` pentru celelalte două kernel-uri (`spatial_hash`, `stove_cook`) —
   aceeași formă, aceeași dovadă.
2. Bucla Java care cheamă arena, ținând propriul `long[]` — fără alocare pe tick.
3. `cargo test --test no_alloc`, când există un toolchain.
4. Abia apoi o cifră despre jucători. Nu înainte.

---

## Măsurat, nu recomandat (2026-12-05, GitHub Actions)

"Folosește ZGC și 4 GB" e sfat gratuit. Aici e o măsurătoare: același jar
Arclight 1.16.5, același world, 45 de secunde de repaus după `Done`, `VmRSS`
citit din `/proc/<pid>/status`. Comanda care le produce:

```
python3 tools/ci/ram_matrix.py --jar server/arclight.jar --dir server \
    --idle-seconds 45 --timeout 900 --only g1-default,g1-aikar,zgc-2g
```

| set | heap | RSS la repaus | ce spune |
|---|---|---|---|
| G1 implicit | `-Xmx2G` | **1741 MB** | referința. Collectorul pe care îl primești dacă nu scrii nimic |
| ZGC | `-Xmx2G` | **6469 MB** | **3.7× mai mult RSS** pentru pauze mai scurte, pe un heap de 2 GB |
| setul Aikar | `-Xmx2G` | — | prima rulare a picat: `G1NewSizePercent` e experimental pe 17 și `-XX:+UnlockExperimentalVMOptions` trebuie să vină primul. Corectat, de rulat din nou |

**Ce înseamnă pentru RAM:** ZGC nu economisește memorie, o consumă. Pe un heap
mic costul e aproape patru la unu. Pentru „optimizează RAM-ul", răspunsul
măsurat e G1, nu ZGC. ZGC cumpără pauze, și le plătește în RAM.

**Ce NU spune tabelul:** TPS, tick time, comportament cu jucători. Astea cer un
server încărcat și o mașină liniștită. Cifrele de mai sus sunt de repaus și
sunt etichetate ca atare.
