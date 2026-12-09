# Toate serverele de Minecraft în Rust — verificate, cu ce se poate lua din ele

Owner-ul: „verifică toate proiectele în Rust, fură metodele și stilul lor de
optimizare, dar Minecraft să rămână 1 la 1 cu vanilla, și cât mai mulți jucători
pe un hibrid."

Toate cifrele de mai jos sunt citite din API-ul GitHub la 5 decembrie 2026.

---

## Tabelul

| Proiect | ★ | Limbaj | Ultim push | Licență | Versiune MC | Moduri Java? |
|---|---|---|---|---|---|---|
| `Pumpkin-MC/Pumpkin` | 13 194 | Rust | 2026-12-05 | GPL-3.0 | latest Java+Bedrock | **NU** |
| `ferrumc-rs/ferrumc` | 2 483 | Rust | 2026-11-04 | MIT | 1.21.8 | **NU** |
| `valence-rs/valence` | 3 291 | Rust | 2026-06-15 | MIT | latest | **NU** |
| `feather-rs/feather` | 2 696 | Rust | **2024-04-12** | Apache-2.0 | vechi | NU |
| `Steel-Foundation/SteelMC` | 1 030 | Rust | 2026-12-05 | AGPL-3.0 | — | **NU, explicit** |
| `MCHPR/MCHPRS` | 2 351 | Rust | 2026-12-02 | MIT | redstone only | NU |
| `MohistMC/Mohist` | 1 505 | Java | 2026-11-21 | — | **1.16.5** | **DA** |
| `IzzelAliz/Arclight` | 2 082 | Java | 2026-12-02 | — | 1.21+ | DA, dar **nu 1.16.5** |

---

## Dovada că niciun server Rust nu poate rula moduri Forge

Nu e o presupunere. E scris de autorul celui mai mare proiect, în
`Pumpkin-MC/Pumpkin#129`, răspuns de la `Snowiiii`:

> **„There are no plans to support any Java API in Rust (e.g. Fabric/Forge)."**

Și `Steel-Foundation/SteelMC`, în propriul README:

> **„Paper, Bukkit, Fabric, Forge, and NeoForge extensions are not compatible."**
> **„Plugins are not available yet."**

Și `Pumpkin`, în README:

> Compatibility: latest Java & Bedrock. Extensibility: „provides a foundation for
> plugin development" — adică un API de pluginuri **nou, în Rust**
> (`pumpkin-plugin-api`, `pumpkin-plugin-wit`), nu cel Java.

### De ce, tehnic

Un mod Forge este **bytecode Java** care se încarcă într-o JVM și apelează
`net.minecraft.*` prin injecție. Ca să rulezi un mod Forge ai nevoie de:

1. o JVM,
2. clasele Minecraft **exact cum le așteaptă modul** (MCP/Forge mappings),
3. evenimentele Forge, la momentul la care le așteaptă modul.

Un server Rust nu are niciuna dintre ele, și nu poate avea: Rust nu execută
bytecode Java. Orice „punte" ar fi o JVM ascunsă înăuntru — adică exact un
server Java, cu un strat de Rust deasupra care încetinește.

**Concluzie: „totul în Rust" și „modurile tale merg" nu pot fi adevărate simultan.**
Nu e o alegere de efort. E o contradicție.

---

## Ce merită furat din ele, concret

Chiar dacă nu le putem folosi ca server, fiecare are o idee bună:

| Proiect | Ce furi | Unde se aplică la noi |
|---|---|---|
| **ferrumc** | „completely multithreaded, utilizes all available CPU cores, instead of a single main thread" + Bevy ECS lockless | Modelul de workeri pe care îl putem pune lângă tick-ul Java, nu în locul lui |
| **ferrumc** | Pluginuri Rust prin FFI | Exact ce facem deja cu JNI, dar confirmă direcția |
| **Pumpkin** | Sistemul lor de „foundation for plugin development" — plugin nou, nu compatibil | Ne spune ce **nu** promitem: nu înlocuim API-ul Bukkit |
| **valence** | Bevy ECS, modularitate ca pluginuri opționale | Structura de kernel-uri independente pe care o avem deja |
| **MCHPRS** | „multithreaded server built for redstone" — paralelizează un domeniu care pare serial | Redstone e candidatul următor, dar **nu** în 1.16.5 |
| **Paper/Folia** | Folia împarte lumea în regiuni cu tick-uri independente | Singura cale reală spre 2× jucători, și e Java |
| **lazymc** | Serverul doarme când e gol | Ieftin, imediat, fără risc |

### Despre Folia, pentru că e singura promisiune realistă de 2×

Folia nu e „Rust", e **arhitectură**: lumea e tăiată în regiuni, fiecare cu
propriul tick, pe nuclee diferite. 4 812★, întreținut, de la PaperMC.

**Dar:** Folia nu suportă moduri Forge. Deci nu se aplică pe un hibrid.

Ce se poate lua din ea **fără** să o folosim: ideea că două regiuni care nu se
ating nu trebuie să aștepte una după alta. Aplicabil la noi doar în kernel-uri
pure (coliziuni, gătit) — nu la tick-ul lumii, care trebuie să rămână serial
pentru ca jocul să fie 1:1 cu vanilla.

---

## Unde suntem față de „1 la 1 cu vanilla"

Owner-ul a cerut ca Minecraft să rămână identic cu vanilla. Asta ne obligă la o
regulă pe care o avem deja scrisă, dar merită repetată aici:

**Tot ce mutăm în Rust trebuie să dea exact același rezultat, bit cu bit.**
Nu „aproximativ". Nu „mai bine". Vectorii de aur din `bench/golden/` sunt
transcriși manual din sursa Java, iar `bench/verify_kernels_c.py` (164 de
verificări, 10 mutații) pică dacă un singur bit diferă.

Când un port ar fi „mai corect" decât Java — cum ar fi resetarea contorului de
gătit — **nu îl reparăm**. Divergența ar fi o schimbare de gameplay.

---

## Ce rămâne de făcut, în ordine

1. **Rețeaua** — făcută în Rust. 72% din problemă.
2. **Regiuni independente** — ideea din Folia, aplicată doar kernel-urilor pure.
3. **Redstone** — ideea din MCHPRS. Candidat serios, dar nu pentru 1.16.5 fără
   rescriere.
4. **`lazymc`** — serverul doarme când e gol. Zero risc, câștig imediat.

Niciuna nu se poate **valida** fără un server bootat cu `spark`. Toate pot fi
**scrise** acum.

## Adăugare (runda 23): licențele decid ce se poate lua

Am spus „fură idei". Verificat acum, pe fiecare proiect, **ce permite licența**:

MIT și Apache-2.0 — se poate lua cod, cu atribuire: **fastnbt** (NBT/Anvil,
287★), **MCHPRS** (redstone paralel), **ferrumc**, **PicoLimbo**, **azalea**,
**valence**, **hyperion**.

GPL-3.0 și AGPL-3.0 — se pot lua **idei**, nu cod, dacă serverul rămâne
închis: **Pumpkin** (13 194★), **lazymc**, **Infrarust**, **lodestone**.

Deci cel mai mare proiect Rust de Minecraft este și cel mai scump de atins. Am
citit Pumpkin ca documentație, nu ca sursă. Detaliile, în
`docs/COD-RUST-FOLOSIT.md`.
