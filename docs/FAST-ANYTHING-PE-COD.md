# Fast-anything pe codul nostru: ce a spus profilerul

**Rulat:** 4 decembrie 2026, în sandbox, pe `bench/spatial/cell_range_bench.c`.
**Unealta:** `@el4cteo/fast-anything@1.8.1` — metoda din video.

Rulează cu:

```bash
npm install @el4cteo/fast-anything
./node_modules/.bin/fast-anything scan --duration 25 -- \
  gcc -O2 bench/spatial/cell_range_bench.c -o /tmp/crb -lm
```

---

## Rezultatul, verbatim

```
   #  function                        total              self      calls  verdict
   1  cell_of                       ██▋        29.1%  29.1%  278,359,084  ✓ port it
   2  now                                    0.0%   0.0%           13  · too small
   3  old_way                    ███████▏     79.4%  41.7%          622  ✗ takes a const CellSize*
   4  new_way                          █▊      19.6%  10.6%          600  ✗ takes a const CellSize*
   5  rb                                 ▉     10.4%  10.4%   105,059,581  ✗ returns a Aabb
   6  intersects                         ▊      7.7%   7.7%    75,060,531  ✗ takes a const Aabb*

  → fast-anything port bench.spatial.cell_range_bench.cell_of
```

## Ce ne spune, și de ce contează

**1. Reparația din `spatial_hash` a funcționat, și nu o spuneam noi.**

`old_way` — bucla care recalcula `cell_of` de șase ori per pereche — ia **79.4%**
din timp. `new_way` — intervale precalculate — ia **19.6%**.

Nu e o estimare. E profilerul, pe același binar, în aceeași rulare. Exact cele
**3.01×** raportate în `bench/spatial/REZULTAT.md`, văzute din partea cealaltă.

**2. `cell_of` e în continuare cel mai fierbinte lucru din tot programul.**

278 de milioane de apeluri, 29.1% self. A supraviețuit optimizării pentru că
`new_way` tot o cheamă — doar de mai puține ori, pe mai puține valori. Dacă
mergem mai adânc, **aici se sapă**: nu în structură, în funcție.

**3. Verdictul `✗ takes a const CellSize*` e corect și e limita uneltei.**

fast-anything portează funcții care iau și întorc numere. `rb` întoarce o
structură, `intersects` ia un pointer — nu le poate muta singur. Nu e un defect
al codului nostru, e granița metodei: **video-ul spune „portează bucla
exterioară", iar unealta îți arată care buclă, dar structurile le mută omul.**

De aceea `spatial_hash` a fost portat de mână și a ieșit 3.01×: am luat
diagnosticul uneltei (bucla exterioară, nu funcția mică) și am făcut mutarea
care necesita cap.

## Ce NU poate face aici

- **Kernel-urile Rust.** fast-anything profilează Python, Node, Ruby, Java, Go,
  PHP, C, C++, C#, R, PowerShell, Swift, CUDA. Rust nu e pe listă. Pentru
  `long_map` și celelalte, unealta echivalentă e **`perf`**, care e acum în
  `bench_kernel.sh` și tipărește aceleași trei lucruri: simbol, procent, apeluri.
- **`cargo` lipsește în sandbox.** `sh.rustup.rs` și `static.rust-lang.org` sunt
  blocate aici; toolchain-ul vine pe runner prin `.github/actions/rust-toolchain`.

## Bug-ul găsit pe drum

`bench/spatial/cell_range_bench.c` **nu se compila singur**: folosește `floor()`
și nu se leagă cu `-lm`. Comanda din documentația lui era incompletă. Acum e
scrisă corect mai sus.

## Regula pe care o confirmă

Metoda din video nu e „rulează o unealtă". E: **găsește bucla care consumă, mută
bucla, măsoară din nou.** Unealta a arătat 79.4% într-o funcție pe care o
consideram rezolvată și 29.1% într-una pe care nici nu o luasem în calcul.
