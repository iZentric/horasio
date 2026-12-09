# Cod Rust folosit, nu citit

Regula pe care o ceruse proprietarul: **„doar folosește codul sursă la toate"**.
Până acum am citit șase servere Rust și am scris o pagină despre ele. Asta nu
folosește nimic. Documentul de față spune ce cod se **copiază**, ce se
**reimplementează** și ce se **refuză** — cu motivul, nu cu entuziasmul.

> Licența nu este o formalitate. Cod GPL-3.0 și AGPL-3.0 pus în interiorul
> unui server hibrid închis ar transforma tot proiectul. De aceea efortul de
> „furat idei" este ordonat după licență, nu după popularitate.

## Tabelul, ordonat după ce se poate lua legal

| proiect | ★ | licență | ce se ia | cum |
|---|---|---|---|---|
| **owengage/fastnbt** | 287 | **MIT** | NBT/Anvil: `Value`, `nbt!`, `Region`, `fastanvil` | **direct, ca dependență** |
| **MCHPR/MCHPRS** | 2 351 | **MIT** | redstone paralel pe fire independente | idee, reimplementată |
| **ferrumc-rs/ferrumc** | 2 483 | **MIT** | ECS fără lock, workeri pe inimi | idee |
| **Quozul/PicoLimbo** | 578 | **MIT** | handshake + status fără JVM | măsurat ca prag de latență |
| **azalea-rs/azalea** | 838 | **MIT** | client headless | **unealta de măsurare** |
| **valence-rs/valence** | 3 291 | **MIT** | API-ul de pluginuri | citit, nu copiat |
| **hyperion-mc/hyperion** | 1 096 | **Apache-2.0** | separarea „lume / rețea / tick" | idee |
| **feather-rs/feather** | 2 696 | Apache-2.0 | nimic — ultimul push **2024-04-12** | refuzat |
| **Pumpkin-MC/Pumpkin** | 13 194 | **GPL-3.0** | nimic textual | doar citit |
| **Shadowner/Infrarust** | 246 | **AGPL-3.0** | ideea de proxy | refuzat ca cod |
| **Lodestone-Team/lodestone** | 1 316 | **AGPL-3.0** | ideea de manager | refuzat ca cod |
| **timvisee/lazymc** | 889 | **GPL-3.0** | ideea de „doarme când e gol" | refuzat ca cod |

Binarele GPL/AGPL **pot** fi folosite ca unelte separate (lazymc rulează ca
proces în față, nu se linkează). Codul lor **nu** intră în arbore.

## Ce s-a luat efectiv în runda asta

### 1. `compat/kernels/net_stage.c` — biblioteca care se vinde, nu harness-ul

Până acum `net_stage` exista doar ca `bench/netstagesim.c`, care are `main()`,
ledger de malloc și JSON. Nimeni nu încorporează un harness.

Acum există `compat/kernels/net_stage.c`: sink-ul singur, șase funcții, zero
`malloc` după init, fără `stdio`. Compilat curat cu `-Wall -Wextra`.

**Contractul de octeți** (4 octeți lungime LE, payload, un octet sumă) e acum
verificat în **două** locuri:

- `bench/netstagesim.c` — cazurile golden + ledger-ul (72 000 → 2 alocări);
- `bench/netstage_parity.c` — **linkează fișierul vandabil** și re-verifică
  aceiași octeți pinuiți.

De ce două: sunt două copii ale aceleiași logici. Copiile de contract de octeți
diverg în tăcere. `bench/verify_kernels_c.py` are acum 4 mutații țintite direct
în fișierul vandabil (checksum șters, octet de lungime inversat, exact-fit
refuzat, garda de capacitate scoasă) — toate patru ucise.

### 2. `native/kernels/net_stage/Cargo.toml` — crate-ul care lipsea

`native/Cargo.toml` declara deja membru `kernels/net_stage`, dar directorul nu
avea `Cargo.toml`. Un membru fără manifest nu e un membru: `cargo build` ar fi
eșuat pe un workspace rupt. Scris acum, după modelul celorlalte trei
(`cdylib` + `rlib`, `edition 2021`, MIT).

**Nu s-a compilat.** `cargo` nu există pe mașina asta. Ce s-a putut verifica:
numele crate-ului, tipul de bibliotecă și faptul că `lib.rs` expune exact
funcțiile pe care le cheamă testele inline.

### 3. `bench/netstage_parity.c` — dovada că cele două copii sunt aceeași

Șase cazuri, dintre care cinci pinuiți pe octeți exacți:

| caz | octeți |
|---|---|
| payload `AA BB` | `02000000aabb65` |
| trei pachete într-un tick | `03…06 05…14 01…00` |
| payload gol | `0000000000` |
| exact fit (5 din 5) | `02000000414283` |
| unul peste (6 din 5) | refuzat, buffer neatins, 0 pachete |

Numărarea `packets_total` supraviețuiește lui `begin_tick` — asta e diferența
dintre „pe tick" și „de la conectare", și e ușor de pierdut la refactor.

## Ce am refuzat, explicit

- **Pumpkin (GPL-3.0).** 13 194 de stele, cel mai mare proiect Rust de
  Minecraft, și cel mai scump de atins: orice linie copiată infectează
  arborele. A fost citit pentru arhitectură, ca orice documentație.
- **`feather`.** Ultimul commit **2024-04-12**. Un server de la care iei idei
  trebuie să fi rezolvat problemele pe care le are 1.16.5, nu cele din 2024.
- **Infrarust / lodestone / lazymc ca sursă.** AGPL/GPL. Idée da, cod nu.
- **Orice server Rust ca înlocuitor.** Vezi `TOATE-PROIECTELE-RUST.md`: niciunul
  nu poate rula un mod Forge. Concluzia nu s-a schimbat; s-a adâncit.

## Ce rămâne de făcut, în ordine

1. `cargo test` pe `native/kernels/net_stage` — pe o mașină cu Rust. Singurul
   lucru din tot arborele care încă nu a rulat niciodată.
2. Un test de latență cu `PicoLimbo` (MIT) ca prag: cât costa un handshake
   fără JVM. E o măsurătoare, nu o integrare.
3. `fastnbt` ca dependență reală, în momentul în care un kernel atinge NBT.
   Astăzi niciunul nu atinge — deci nu se adaugă.

## Adăugare (runda 24): al doilea kernel care se poate vinde

`compat/kernels/packet_codec.c` + `native/kernels/net_stage/src/codec.rs`.
Codificarea VarInt și scrierea pachetului direct în sink. Măsurat: 10 000 de
pachete → **10 000 de alocări înainte, 0 după**.

Detalii și capcana shift-ului semnat: `docs/PACHETE-SI-VARINT.md`.

## „Tot ca ei, în Rust pur" — ce ar însemna concret

Owner-ul a cerut asta de trei ori. Răspunsul nu e o opinie, e o socoteală.

Un server Rust pur (Pumpkin, ferrumc, SteelMC) implementează **protocolul**. Ce
nu implementează, și nu poate implementa fără o JVM:

| mod Forge 1.16.5 atinge | Rust are |
|---|---|
| `net.minecraft.world.level.Level` | o lume proprie, cu altă semantică |
| `net.minecraft.world.entity.Entity` | alt model de entități |
| `ForgeRegistries`, `DeferredRegister` | nimic — registrele nu există |
| evenimente (`PlayerTickEvent`, …) | un API de pluginuri propriu, incompatibil |
| `TileEntity` (cuptoare, stove) | poate, dar cu alt tip |

Fiecare rând e o rescriere a modului, nu o portare. Farmer's Delight are 400+
clase. Și fiecare mod adăugat după aceea cere aceeași muncă.

**Deci:** „tot ca ei, în Rust pur" e posibil — ca **alt server**, cu **alte
moduri**. Nu e o optimizare a serverului pe care îl ai.

Pentru „cât mai mulți jucători pe un hibrid", calea rămâne cea din
`docs/TICK-SI-JUCATORI.md`: kernel-uri, nu rescriere.
