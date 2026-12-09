# Ce consuma cel mai mult, si ce il reduce

Din `docs/HOTSPOTS.csv` — profil real, 38 de metode, 40.5% din tick.
Fiecare rand: cat consuma, solutia, si daca se poate lua din alt proiect.

| % | ce | metoda #1 | solutie |
|---|---|---|---|
| **14.0%** | collection (14) | `Long2ObjectLinkedOpenHashMap.get` | hashbrown (SwissTable) |
| **6.8%** | worldgen (5) | `NoiseChunkGenerator.func_230352_b_` | Horizon + mcrs-rewrite |
| **5.5%** | blockread (4) | `AbstractBlock$AbstractBlockState.f` | NU — getBlockState |
| **4.6%** | chunk (5) | `ServerChunkProvider.lambda$tickChu` | ferrumc + Horizon |
| **2.7%** | math (1) | `Math.min` | NU — intrinsic JVM |
| **2.0%** | entity (3) | `ServerPlayerEntity.func_175149_v` | Ferrite |
| **1.8%** | jit (2) | `ClassReader.readCode` | NU — ASM ruleaza in JVM |
| **1.8%** | net (3) | `GHASH.getLong` | NU — GHASH e hardware in JVM |
| **1.4%** | physics (1) | `VoxelShapeSpliterator.func_234878` | Ferrite (collider skip) |

## Ordinea de atac, de la cel mai mare castig

**1. collection — 14.0% — hashbrown (SwissTable)** — inlocuieste fastutil/HashMap
**2. worldgen — 6.8% — Horizon + mcrs-rewrite** — noise, deco, chunk identic vanilla
~~3. blockread — 5.5% — NU SE POATE: graful de obiecte e al Javai~~
**4. chunk — 4.6% — ferrumc + Horizon** — chunk tick, section, primer
~~5. math — 2.7% — NU SE POATE: deja optimal~~
**6. entity — 2.0% — Ferrite** — cramming, collider skip
~~7. jit — 1.8% — NU SE POATE: ASM ruleaza in JVM~~
~~8. net — 1.8% — NU SE POATE: GHASH e hardware-accelerat~~
**9. physics — 1.4% — Ferrite** — collider skip, deja scris

## Suma

- **Se poate atinge: 32.0%** din tick
- **Ramane in JVM: 8.5%** din tick
- Total in profil: 40.5%

Restul pana la 100% (stocare, I/O, cod care nu a aparut in esantion) nu e in tabel.
