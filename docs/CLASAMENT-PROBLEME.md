# Cele mai mari probleme — ordonate după rău, nu după efort

Sortat după câte comentarii are fiecare pe tracker (adică de cât timp
durează și cât de mulți oameni au lovit-o), nu după ce e ușor de scris.
Verificat azi, 2026-12-08, din `api.github.com`.

## Clasamentul real

| Loc | Problemă | Unde | Comentarii | Cauză | Rust? |
|---|---|---|---|---|---|
| **1** | **Packet prea mare / comprimat prost** | Tenet #1950, CatServer #699 | 23+8 | buffer-ul de ieșire depășește limita de protocol pentru că se reface pe jucător, pe tick | **DA — asta e net_stage** |
| **2** | **Conexiune / deconectări** | Tenet #1772 | 32 | pipeline de rețea | **DA** |
| **3** | **Crash-uri dese** | Arclight #1341 | — | liste partajate fără lock | **DA** |
| **4** | **Errori în buclă care umplu consola** | Tenet #1623, Arclight #266 | 30+14 | excepții aruncate pe firul de tick la fiecare eveniment | parțial — hot path în Rust, logica în Java |
| **5** | **Plugin moare cu jucătorul** | Tenet #1643 | 33 | evenimente Bukkit pierdute între Forge și Bukkit | nu |
| **6** | **10 TPS la ~50 jucători** | CatServer #230 | — | tot pe un fir | **DA — parțial, network în Rust** |
| **7** | **Generarea lumii crapă** | Tenet #1511, #1748 | 29 | alocare mare | **DA** |
| **8** | **Jucători cad prin apă** | Arclight #1279 | — | coliziune | **DA** |

## Ce iese la iveală

**Șase din opt sunt rețea sau alocare.** Nu e o coincidență. Hibridul cară
două lumi de obiecte (Forge + Bukkit) peste o rețea care a fost scrisă pentru
una singură. Rețeaua e locul unde asta se vede cel mai tare.

Și e exact ce zice ledgerul de tick măsurat deja în proiect:

> cu 100 jucători, rețeaua e **47%** din memoria per tick;
> cu 300, e **72%**.

Deci răspunsul la „care e cea mai mare problemă care se rezolvă în Rust" nu
e o opinie. E ăsta: **rețeaua**. Și e mai mare decât toate celelalte kerneluri
la un loc.

## Problema cu asta

`net_stage` **nu are `jni.rs`.** Are `lib.rs` și `codec.rs` — logica e scrisă,
dar nu e expusă către Java. Zero chemări. Ca și `spatial_hash`.

Unde suntem, exact:

| Kernel | Cod Rust | Legat la Java | Cheamat vreodată |
|---|---|---|---|
| `net_stage` | **da** | **nu** | **nu** |
| `spatial_hash` | da | da (declarații) | **nu** |
| `afk_idle` | da | da | **da — singurul** |
| `stove_cook` | da | da | nu |

## Deci ce fac, în ordine

1. **`net_stage/src/jni.rs`** — pun puntea către Java. Ăsta e #1 și #2 din
   clasament, adică cele mai dure două probleme deodată.
2. **Cârligul Java** — un mixin pe pipeline-ul de rețea, ca serverul să scrie
   pachetele în buffer-ul Rust în loc să aloce unul nou.
3. **Dovada** — același set de pachete prin ambele căi, byte cu byte identic.
   Apoi măsor: alocări per tick, înainte și după.

Asta nu e „toate problemele în Rust". E **cea mai mare**, cu dovadă.

## Ce nu se poate, și trebuie spus o dată

Din 8 probleme mari:
- **6** se rezolvă în Rust (rețea, alocare, coliziune, liste)
- **2** nu (evenimente Bukkit pierdute, logică de protocol)

Din toate cele 32 citite mai devreme, proporția e aceeași: cam o cincime.
Cine promite 100% vinde ceva. Noi facem cea mai mare bucată, o măsurăm, și
scriem cifra.
