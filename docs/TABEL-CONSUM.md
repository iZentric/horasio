# Tabel: tot ce consumă, și ce lipsește din el

Generat din `docs/HOTSPOTS.csv` — profil real, 38 de metode, 40.5% din tick.
Profilul e pe **60 de boți într-un vid**, nu pe orașul owner-ului.

## Ce e în profil

| % | ce | exemplu | Rust? | unde |
|---|---|---|---|---|
| **14.0%** | hash maps | `Long2ObjectLinkedOpenHashMap.get` | **DA** | hashbrown |
| **6.8%** | generare lume | `NoiseChunkGenerator` | **DA** | Horizon |
| **5.5%** | citire blocuri | `AbstractBlockState` | **NU** | obiecte Java |
| **4.6%** | chunk tick | `ServerChunkProvider` | **DA** | ferrumc |
| **2.7%** | matematică | `Math.min` | **NU** | deja optimal |
| **2.0%** | entități | `ServerPlayerEntity` | **DA** | Ferrite |
| **1.8%** | JIT/ASM | `ClassReader.readCode` | **NU** | în JVM |
| **1.8%** | cripto | `GHASH` | **NU** | hardware |
| **1.4%** | fizică | `VoxelShapeSpliterator` | **DA** | Ferrite |

**Total în profil: 40.5%. Se poate atinge: 32.0%. Rămâne în JVM: 8.5%.**

## Ce NU e în profil, dar consumă pe serverul owner-ului

| ce | de ce lipsește | cât ar putea cântări |
|---|---|---|
| **block entities** (mobilă, uși, mașini) | boții stăteau în vid | **mare** — un oraș are mii |
| **pluginuri** (WorldGuard, EssentialsX) | nu rulau în test | **mare** — la fiecare eveniment |
| **redstone** | nu era în lumea de test | mediu |
| **rețea la 100+ jucători** | nu e CPU, e **memorie** | **47% la 100, 72% la 300** |
| **generare lume** | orașul e pre-generat | **~0** la owner |

## Ce înseamnă asta

Profilul de mai sus **nu e profilul serverului owner-ului.** E profilul unui vid cu boți.

Pe un oraș RP, topul se schimbă:
1. rețea + memorie
2. block entities (mobilă, mașini)
3. pluginuri
4. getBlockState (densitate)
5. hash maps

Generarea lumii, care e #2 în tabelul de sus, e **~0** la owner — orașul e pre-generat.

## Cum se închide golul

Un profil **spark** pe orașul real, cu jucători, 30 de secunde:

```
/spark profiler start --timeout 30
```

Fișierul care iese se pune în `docs/` și tabelul se regenerează din el. Până atunci,
coloana "cât ar putea cântări" e estimare, nu măsurătoare — și trebuie citită ca atare.
