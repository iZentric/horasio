# Unde se duce un tick, și ce înseamnă pentru numărul de jucători

Owner-ul: **„optimizează tot ce se poate, să ducem cu 1 sau 2 ori mai mulți jucători."**

Răspunsul cinstit are două părți: unde se duce memoria (măsurat), și de ce aia
**nu** se traduce direct în jucători (spus clar).

---

## 1. Unde se duce, numărat

`bench/tick_ledger.c` — un tick complet, cinci categorii, fiecare măsurată în
două forme: ce face un server azi (tablouri noi pe tick) și ce face după ce
bufferele se mută în Rust.

```bash
gcc -O2 -o /tmp/tick bench/tick_ledger.c
/tmp/tick 100 1200 150 1200    # 100 jucători, 1200 entități, 150 cuptoare, 1 minut
```

| Categorie | 50 juc. | 100 juc. | 300 juc. |
|---|---|---|---|
| perechi (coliziuni) | 58,0% | 44,2% | 22,6% |
| rețea (pachete) | 30,9% | **47,1%** | **72,3%** |
| snapshot entități | 5,8% | 4,4% | 2,3% |
| cuptoare | 4,9% | 3,7% | 1,9% |
| AFK (EssentialsX) | 0,4% | 0,6% | 0,9% |

Și totalul:

| Jucători | azi | după | câștig |
|---|---|---|---|
| 50 | 3,31 MB/s | 1,8 KB/s | ×1851 |
| 100 | 4,35 MB/s | 1,8 KB/s | ×2416 |
| 300 | 8,50 MB/s | 1,8 KB/s | ×4610 |

**Rata după e plată**: 1,8 KB/s indiferent de numărul de jucători, pentru că
bufferele se alocă o dată. Ăsta e testul care confirmă că modelul e corect, nu
doar că numerele sunt mari.

### Un artefact prins la timp

Prima versiune a modelului dimensiona bufferul de perechi la `entități²` —
cazul cel mai rău. Rezultatul: „perechi = 99,4% din tot". Era o proprietate a
**modelului meu**, nu a unui server. Am reparat, iar verificarea fixează acum
forma distribuției: nicio categorie peste 60%, rețeaua crește cu jucătorii,
perechile scad ca pondere.

---

## 2. Ce înseamnă asta pentru jucători — și ce nu

**Creșterea de alocări nu e creștere de performanță.** Sunt lucruri diferite, și
a le confunda e exact greșeala pe care owner-ul a refuzat-o în runda 12 când a
respins „de N ori mai rapid".

Ce știm sigur:

- ~4,35 MB/s de obiecte noi la 100 de jucători, în model. Pe un heap de 8 GB
  asta înseamnă un ciclu tânăr la fiecare ~30 de minute doar din tick, fără
  lume, fără chunk-uri, fără moduri.
- După mutare: 1,8 KB/s. Practic zero.

Ce nu știm:

- **Ce procent din MSPT e GC-ul.** Cere `spark` pe un server bootat.
- **Ce procent din MSPT e fiecare categorie de calcul.** La fel.
- **Câți jucători duce serverul acum.** Cere un soak test.

---

## 3. De ce „1-2× mai mulți jucători" e posibil dar nu e dovedit

Un server moare din trei motive, în ordine:

1. **MSPT peste 50** — tick-ul nu se mai termină la timp. Cauze: entități,
   chunk-uri, moduri.
2. **GC** — pauze care împing MSPT peste 50 câteva sute de ms.
3. **Memorie** — OOM, de obicei din cauza chunk-urilor încărcate, nu a tick-ului.

Mutarea bufferelor în Rust atacă **exclusiv** motivul 2, și doar partea din el
care vine din tick. Chunk-urile și entitățile rămân în heap-ul Java, pentru că
sunt obiecte pe care modurile le țin prin referință.

Pe 2 CPU / 12 GB, motivul 2 e probabil cel mai dureros — o pauză GC pe 2 nuclee
îngheață tot. Deci câștigul e real. Dar **cât** de real se măsoară, nu se deduce.

**Estimarea mea, marcată ca estimare:** 10–20% mai mulți jucători dacă GC-ul era
într-adevăr bottleneck-ul. Nu 2×. Cine promite 2× din mutarea a 5% din tick în
Rust fie n-a măsurat, fie vinde.

Drumul spre 2× e altul, și e mai lung: mai puține alocări **în toate** cele cinci
categorii, nu doar în cea mutată. Tabelul de mai sus arată unde: la 300 de
jucători, 72% e rețeaua. Acolo nu ajută Rust. Acolo ajută să nu construiești un
buffer nou de pachete pentru fiecare jucător la fiecare tick.

---

## 4. Ce urmează, în ordinea câștigului

1. **Rețeaua** — cea mai mare la mulți jucători. Buffer per conexiune, refolosit.
   Nu e Rust, e Java, și e cea mai mare victorie rămasă.
2. **Perechile** — a doua. Mutate deja în Rust; rămâne să nu se realoce lista.
3. **Snapshot-ul** — al treilea. `ArrayList` refolosit în loc de unul nou.
4. **Cuptoarele** — mici ca pondere, dar ×120000 ca raport. Ieftin de făcut.

Niciuna nu se poate valida fără un server bootat. Toate pot fi **scrise** acum.
