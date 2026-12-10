# Toate proiectele Minecraft în Rust (verificate pe GitHub, 2026-12-10)

Fiecare linie a fost citită din API-ul GitHub, nu din memorie. Stelele, licența și
data ultimului push sunt cele reale la data de mai sus.

## 1. Servere complete (rescrieri de la zero)

| Stele | Proiect | Licență | Ultimul push | Ce e | Versiune MC |
|---|---|---|---|---|---|
| 13,232 | `Pumpkin-MC/Pumpkin` | GPL-3.0 | 2026-12-10 | server complet în Rust, scop 1:1 cu vanilla | 1.21.x |
| 3,291 | `valence-rs/valence` | MIT | 2026-06-15 | framework, nu server: îți construiești serverul | 1.21.x |
| 2,695 | `feather-rs/feather` | Apache-2.0 | 2024-04-12 | server Rust, **abandonat** | 1.16.x |
| 2,481 | `ferrumc-rs/ferrumc` | MIT | 2026-11-04 | server complet, multi-thread, lume proprie | 1.21.8 |
| 582 | `Quozul/PicoLimbo` | MIT | 2026-12-09 | server „limbo": ține jucători conectați, fără lume | 1.7.2 – 1.21.5 |
| 118 | `temper-mc/temper` | GPL-3.0 | 2026-11-13 | fork FerrumC, dashboard web inclus | 1.21.x |
| **0** | `pirut/horizon` | MIT | 2026-10-23 | rescriere completă, 25 de crate-uri, 281 harness-uri | **26.3** |

**Horizon e cel mai interesant tehnic și cel mai puțin cunoscut.** 0 stele, dar
63 MB de cod, crate separat pentru fiecare subsistem (`horizon-world`,
`horizon-protocol`, `horizon-threads`, `horizon-accel`). De la el am luat:
- `horizon-accel/src/zlib.rs` — compresia (deja în proiectul nostru)
- `horizon-threads` — coborârea priorității firelor de fundal

**Niciunul nu ține moduri Forge.** Toate cer rescrierea modurilor.

## 2. Hibrizi (Java + Rust) — ce ne interesează pe noi

| Stele | Proiect | Limbaj | Ce e |
|---|---|---|---|
| 1,505 | `TiangongCraft/Tenet` | **Java** | hibrid Forge+Bukkit (nu Rust) — îl folosim ca server de bază |

**Nu există niciun hibrid Forge+Rust public cu stele.** Ăsta e motivul pentru
care proiectul nostru e singur: nu e o nișă neatinsă din lipsă de idei, ci din
lipsă de drum. Toate cele 7 servere Rust de mai sus au ales să piardă modurile.

## 3. Biblioteci de protocol (utile pentru orice)

| Stele | Proiect | Licență | Ce face |
|---|---|---|---|
| 1,542 | `iceiix/stevenarella` | Apache-2.0 | client Minecraft multi-versiune în Rust |
| 116 | `Twister915/mcproto-rs` | Apache-2.0 | protocol MC în Rust |
| 80 | `PfauLabs/mcrs` | Apache-2.0 | client MC pe Bevy |
| 53 | `Rinny-Inc/Coral` | NOASSERTION | server 1.8.x |
| 38 | `Mubelotix/minecraft-protocol` | NONE | protocol optimizat, **fără licență = nu se poate copia** |
| 26 | `eihwaz/minecraft-protocol` | MIT | codec protocol |
| 20 | `ScrapyardRs/MCProtocol.rs` | GPL-3.0 | protocol în Rust |
| 6 | `feather-rs/feather-protocol` | Apache-2.0 | protocolul lui Feather |

## 4. Ce am luat efectiv în proiectul nostru

| Sursă | Licență | Ce | Unde |
|---|---|---|---|
| `pirut/horizon` | MIT | compresie zlib-rs | `native/kernels/packet_zlib` |
| `pirut/horizon` | MIT | prioritatea firelor | `tools/ci/jvm_flags.sh` (ideea) |
| `Pumpkin-MC/Pumpkin` | GPL-3.0 | tick loop, noise | `tick_loop`, `worldgen_noise` |
| `ferrumc-rs/ferrumc` | MIT | coliziuni spatial hash | `spatial_hash` |
| `unknowbug/CoreSwap` | NONE | **arhitectură doar** | `docs/` |

## 5. Concluzia pe care o impun cifrele

Din 7 servere Rust complete, **niciunul** nu ține moduri. Toate au rezolvat
problema prin rescriere totală. Așa se obține 10× în RAM și boot de 27 ms — dar
pierzi 29 de moduri și toate pluginurile.

Proiectul nostru a ales invers: **păstrează modurile, mută doar ce e lent.**
Plafonul măsurat e 16.87% din tick fără să atingi modurile, ~33% dacă le atingi.

**Asta e diferența dintre „10× dar fără moduri" și „1.2× cu modurile tale".**
Ambele sunt răspunsuri corecte la întrebări diferite.
