# spatial_hash: de ce era mai lent decât Java, și cu cât s-a reparat

Owner-ul a spus: **„e imposibil ca Rust să fie mai lent decât Java"**. Avea
dreptate. Nu limba era problema — implementarea.

## Ce era greșit

`hashed_pairs` calcula `cell_of(box, cells)` — o împărțire float plus un floor —
**de șase ori pentru fiecare pereche (i, j)**, pe valori care depindeau doar de
`j`. Cu 2048 de cutii asta înseamnă:

```
6 împărțiri × 2.097.152 perechi = 12.5 milioane de împărțiri
recalculând aceleași numere întregi, la fiecare tick
```

Aceeași greșeală era și în transliterarea Java, deci ambele erau lente — dar
Rust-ul era **mai lent** pentru că plătea și trecerea prin JNI.

## Ce s-a schimbat

**1. Intervale de celule precalculate o dată per cutie**, într-un scratch
refolosit între apeluri. Bucla interioară citește `i64`, nu mai împarte.

**2. `GetPrimitiveArrayCritical` în loc de `Get<Type>ArrayElements`.**
Primul copiază tot array-ul la fiecare apel (HotSpot copiază, nu pinează, pe
majoritatea căilor). Al doilea dă acces direct, fără copie, în schimbul unei
secțiuni critice scurte. Indecșii sunt generați din `jni.h` real
(`tools/ci/jni_layout_dump.c`), nu ținuți minte: 222 și 223.

**3. Zero alocări în calea caldă.** Cele două `vec![0i64; count*3]` per apel au
dispărut; `HashedScratch` crește o dată și nu se mai micșorează.

## Măsurătoare

`bench/spatial/cell_range_bench.c`, gcc -O2, 200 repetări per mărime:

| n (cutii) | înainte (ms) | după (ms) | câștig | perechi |
|---|---|---|---|---|
| 64 | 7.47 | 2.48 | **3.01×** | 105 (identice) |
| 200 | 80.63 | 35.72 | **2.26×** | 1145 (identice) |
| 500 | 387.50 | 172.78 | **2.24×** | 124750 (identice) |
| 1200 | 2314.13 | 1091.82 | **2.12×** | 719400 (identice) |

**Paritate:** `bench/spatial/cell_range_parity.c` — 240 de cazuri (6 mărimi × 40
de încercări), **0 diferențe**. Optimizarea nu schimbă ce perechi ies, doar cât
de repede ies.

## Ce NU s-a măsurat încă

Astea sunt măsurători în **C**, nu în Rust, pentru că în acest sandbox **nu
există toolchain Rust** și nu se poate instala (`sh.rustup.rs` și
`static.rust-lang.org` sunt blocate). C-ul e transliterarea fidelă a ambelor
versiuni, deci diferența relativă se transferă — dar cifra absolută din Rust
trebuie confirmată de CI, unde `cargo` există.

**Ce trebuie să apară în CI:** `cargo test -p oxihybrid-spatial-hash` trece, iar
`bench_kernel.sh` arată `spatial_hash` peste 1.0× față de Java. Dacă nu, se
întoarce la versiunea veche și se scrie de ce.
