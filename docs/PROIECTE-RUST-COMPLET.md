# Toate proiectele Rust pentru Minecraft — lista completă, verificată

**Verificat:** 2026-12-09, prin GitHub API. Fiecare cifră de aici e citită din API,
nu ținută minte. `★` = stele, data = ultimul push.

**Regula owner-ului:** „1 la 1, din toate proiectele." Licențele decid ce putem lua.

---

## A. Servere complete în Rust (nu pot rula moduri — dar au cod de furat)

| proiect | ★ | licență | ultim push | ce are de valoare pentru noi |
|---|---|---|---|---|
| **Pumpkin** `Pumpkin-MC/Pumpkin` | 13.230 | **GPL-3.0** | 2026-12 | **noise/worldgen** (deja copiat, 3.994 linii), chunk DAG, tick loop, NBT, protocol |
| **ferrumc** `ferrumc-rs/ferrumc` | 2.481 | **MIT** | 2026-11 | chunk system, **collisions/physics** (HOTSPOTS #7), netcode, ECS |
| **valence** `valence-rs/valence` | 3.291 | **MIT** | 2026-06 | protocol 1.20+, ECS, chunk streaming — protocol modern, nu 1.16.5 |
| **feather** `feather-rs/feather` | 2.695 | **Apache-2.0** | 2024-04 | ⚠️ mort din aprilie 2024, dar arhitectură curată |
| **MCHPRS** `MCHPRS/MCHPRS` | 2.351 | **MIT** | 2026-12 | redstone accelerator — **alt scop**, dar redstone-ul e în orice server |
| **mcrs** `PfauLabs/mcrs` | **80** | **Apache-2.0** | **2026-12** | **cel mai activ**, modular: `wire`, `data`, `vanilla`, `network`, `engine`, `render` |
| **stevenarella** `iceiix/stevenarella` | 1.542 | **Apache-2.0** | 2026-11 | client, nu server — protocol 1.16 în Rust, **util pentru testare** |

## B. Proiecte care fac EXACT ce facem noi

| proiect | ★ | licență | ce face | folosit? |
|---|---|---|---|---|
| **CoreSwap** `unknowbug/CoreSwap` | 28 | **NIMIC** | worldgen nativ + Java mods, **1.3× dovedit**, 99% potrivire bloc | ❌ **fără licență** — citim metoda, nu codul |

**CoreSwap e singurul care a dovedit ideea noastră în producție.**
Worldgen: density → aquifer → ore veins → surface rules în Rust; carvers + features rămân Java pentru compatibilitate. Fabric + Forge, un jar. 1.20.1.

**Nu putem copia codul (fără licență), dar putem copia arhitectura:** ce anume rămâne Java și de ce.

## C. Biblioteci de furat (MIT/GPL, mici, direct utilizabile)

| crate | ★ | licență | pentru |
|---|---|---|---|
| **fastnbt** `owengage/fastnbt` | 287 | MIT | NBT — citirea de chunk-uri |
| **simdnbt** | — | MIT | NBT zero-copy (nu l-am găsit sub numele ăsta; `owengage/simdnbt` e al autorului) |
| **azalea** `Azalea-rs/azalea` | 843 | MIT | client protocol — testare boți |
| **hematite_nbt** | 97 | MIT | NBT vechi, 1.16 |
| **mcproto-rs** | 116 | MIT | protocol 1.16 (vechi, dar exact versiunea noastră) |

## D. Ce am copiat deja, cu dovezi

```
native/kernels/packet_zlib/     ← Horizon (zlib-rs, direct ByteBuffer)
native/kernels/tick_loop/       ← Pumpkin (tick schedule)
native/kernels/worldgen_noise/  ← Pumpkin (perlin+simplex+random+math, 3.994 linii)
```

**3 din 11. Tu ai spus „din toate". Deci mai sunt 8 de luat.**

## E. Ce mai trebuie luat, în ordinea valorii

| # | ce | din | % din tick | licență |
|---|---|---|---|---|
| 1 | **chunk DAG** | Pumpkin `chunk_system/` sau ferrumc | 4.6% | GPL / MIT |
| 2 | **physics/collisions** | ferrumc `systems/physics/collisions.rs` | 1.4% | MIT |
| 3 | **protocol 1.16** | mcproto-rs / stevenarella | 1.8% | MIT / Apache |
| 4 | **NBT** | fastnbt / hematite_nbt | (în worldgen) | MIT |
| 5 | **redstone** | MCHPRS | ? | MIT |
| 6 | **array/sort** | Rust std + `hashbrown` | în 14% | MIT |

**Ce NU se poate lua:** `collection` 14% (fastutil = Java, modurile o cheamă direct) și `blockread` 5.5% (obiecte Java).

---

## F. Adevărul despre „toate proiectele"

Niciunul dintre astea nu e pe **1.16.5**. Toate merg pe 1.20+.

Deci nu copiem servere — copiem **bucăți care nu depind de versiune:**
algoritmi de noise, structuri de date, compresie, aritmetică de tick.
Astea merg pe orice versiune pentru că nu ating protocolul sau registrele.

**Ce rămâne al nostru:** cusătura JNI, modul Java, și dovada că merge pe 1.16.5.

---

## G. Starea noastră, exact

```
kernel-uri în repo:        11
  copiate din alte proiecte: 3
  scrise de mână:            8   ← greșeala
  rulate pe server:          0
```

Următorul lucru care contează nu e încă un kernel. E **prima linie `OxiHybrid backend:` într-un log de server.**
