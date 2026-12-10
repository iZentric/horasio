# OxiHybrid — 1.16.5 Forge, cu Rust pe căile fierbinți

Server de rol Minecraft **1.16.5 Forge** (CUANTIC, ~29 moduri) + Rust prin JNI.
Jucătorii intră cu client Forge normal. Modurile și pluginurile rămân instalate.

> **Regula acestui README:** fiecare propoziție de aici are o linie de log sau un
> fișier în spate. Ce nu e dovedit scrie „nemăsurat". Dacă un număr nu are dovadă,
> nu e în README.

---

## Ce e dovedit, azi

| # | Ce | Dovada | Fișier |
|---|---|---|---|
| 1 | Rust se încarcă pe serverul real și rulează | `OxiHybrid backend: nativ activ (ABI 1)` + `kernel apelat: 4 jucatori de proba` | `bench/hold/mf-2026-12-10T06-16-46Z.txt` |
| 2 | Serverul ține 100 de jucători cu jar-ul nostru în `mods/` | `ceruți 100, intrați 100, încă conectați 100` | același fișier |
| 3 | Kernelul de compresie comprimă octeți reali | `OK 65536 -> 45474 bytes native` | `bench/HOOK-PROOF.md` |
| 4 | Toate suitele Rust trec | `exit=0`, 18 suite `test result: ok` (165 teste) | `.live/rust-test.txt` |
| 5 | Nivelul 1 de compresie produce un stream citibil | `inflate(level 1 stream) == the original packet` | rulat în `build_mod.sh` la fiecare build |

## Ce NU e dovedit

| Ce | Stare |
|---|---|
| **Vreun câștig de viteză, în %** | **nemăsurat.** Niciun A/B cu jar contra fără jar nu a fost rulat până la capăt. |
| Kernelurile în `native/kernels/*` pe tick | 11 compilate, **niciunul pe o cale de tick**. Sunt scrise, testate, neconectate. |
| `worldgen_noise` paralel | kernel-ul despică volumele în benzi paralele și e dovedit bit-identic cu serialul (`bands_are_bit_identical_to_the_serial_loop ... ok`), dar **nu e pornit nicăieri**. |
| `packet_zlib` pe pachete reale | mixin-ul care l-ar chema e **oprit intenționat**: prima versiune comprima ieșirea JDK-ului în loc de payload, iar un zlib peste alt zlib e tot zlib valid — niciun fallback nu s-ar fi declanșat, iar jucătorii ar fi fost dați afară. Vezi `PacketCompressProof`. |

## Ce s-a măsurat despre servere, fără Rust

30 de jucători, aceeași mașină, Aikar flags, `bench/hold/srv-mf-2026-12-10T05-52-21Z.txt`:

| server | boot | CPU | RSS | GC |
|---|---|---|---|---|
| forge | 66 s | 2.5 nuclee | 1409 MB | 247 pauze / 2526 ms |
| arclight | 100 s | 2.8 nuclee | 1477 MB | 290 / 4198 ms |
| catserver | 106 s | 2.6 nuclee | 1461 MB | 245 / 2661 ms |

Arclight costă ~12% mai mult CPU și ~58% mai mult timp de GC decât Forge simplu, la aceiași jucători.

## Cum se rulează

Sunt **patru** workflow-uri, nu treizeci:

| workflow | ce face |
|---|---|
| `build.yml` | compilează kernelurile Rust + jar-ul modului, verifică ce e în jar |
| `hold.yml` | **testul real**: bootează fiecare server, bagă boți mineflayer, ține, scrie receipt |
| `kernel-bench.yml` | măsoară un kernel Rust cu criterion |
| `release.yml` | publică jar-ul |

`hold.yml` e singurul loc unde se află dacă ceva merge:

```
gh workflow run hold.yml -f jars=arclight-pack,oxihybrid -f players=60 -f ramp=30,60,100 -f heap=4G
```

`arclight-pack` = serverul cu moduri, fără Rust. `oxihybrid` = același server **plus**
`oxihybrid-core.jar`. Diferența dintre cele două rânduri, aceeași rulare, este
singurul număr care contează.

## Regulile proiectului

1. **Un client Forge 1.16.5 normal intră fără să instaleze nimic.** Rust nu atinge protocolul, registrele, ID-urile de bloc, handshake-ul.
2. **Ce nu bate Java stă oprit.** Fiecare kernel are comutator și fallback.
3. **Fără rescriere.** Java rămâne gazda. Rust preia doar funcții pure peste array-uri.
4. **Fără moduri de performanță de la alții** în serverul final. Se folosesc doar ca să vezi cât loc mai are Rust.

## Structura

```
mods/oxihybrid-core/   modul Forge: mixin-uri, JNI, decizia nativ/Java
native/kernels/        11 crate-uri Rust, fiecare cu teste de paritate
tools/ci/              build, mf_hold.sh, hold_pct.py (procentul), identity
bench/hold/            receipts: fiecare rulare reală, cu cifrele ei
```

Licența hibrizilor rămâne GPL. Nu se comit jar-uri de moduri, date de lume, IP-uri sau tokenuri.
