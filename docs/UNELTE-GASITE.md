# Unelte găsite pe GitHub, care se pot folosi acum

Căutate 2026-12-08, prin API-ul GitHub, pe stele. Fiecare rând are licența
**citită din API**, nu presupusă, și ce am lua concret din ea.

Regula rămâne: **luăm cod doar cu licență permisivă**. GPL/AGPL = idei, nu cod.

---

## 1. Boți — asta deblochează tot restul

Aici e blocajul de azi. Botul nostru e scris de mână, iar serverul îl dă afară.

| Proiect | ★ | Licență | Ce e |
|---|---|---|---|
| `PrismarineJS/mineflayer` | 7 851 | **MIT** | client 1.16.5 complet, matur, 6 ani |
| `PrismarineJS/node-minecraft-protocol` | 1 422 | **BSD-3** | protocolul, bucată cu bucată |
| `PrismarineJS/prismarine-nbt` | 128 | — | NBT |
| `node-minecraft-protocol-forge` | 66 | — | **handshake Forge** |
| `PrismarineJS/mineflayer-pathfinder` | 318 | **MIT** | mers realist |

**De ce e mai bun decât al nostru:** al nostru scrie octeți de mână și a picat
la 50 de boți. `node-minecraft-protocol` e biblioteca pe care o folosesc mii de
boți în producție. **MF-Hold folosește deja JS** — deci nu e un limbaj nou.

**Alternativa Java:** `PureGero/minecraft-stress-test` (156★, MIT),
`crpmax/mc-bots` (548★, MIT), `TuxCoding/LambdaAttack` (291★, MIT).

**Alternativa TypeScript:** `soulfiremc-com/SoulFire` (635★, **AGPL** — idei).

---

## 2. Profilare — unde se duce timpul

| Proiect | ★ | Licență | Ce e |
|---|---|---|---|
| `lucko/spark` | 1 352 | **GPL-3** | **deja folosit** — doar citit |
| `l4nternnn/spark-analyzer` | 3 | — | parsează output spark |
| `birdflop/performance-dataset` | 5 | — | **set de date de referință** |

**Ce luăm:** din `performance-dataset`, cifre de comparație pentru Arclight și
Paper, ca să știm dacă măsurătoarea noastră e plauzibilă.

---

## 3. Optimizări reale, cu licență curată

| Proiect | ★ | Licență | Ideea de furat |
|---|---|---|---|
| `Gegy/tic-tacs` | 146 | **LGPL-3** | chunk loading pe mai multe thread-uri, cu dovezi de scalare |
| `RelativityMC/C2ME-forge` | 56 | **MIT** | chunk-uri vecine prelucrate pe nuclee diferite |
| `virgil698/Aki-Async` | 43 | **MIT** | optimizări async prin Mixin, fără să atingi codul |

**`C2ME-forge` e MIT și e pentru Forge.** Ăsta e cel mai direct: aceeași
problemă (încărcare de chunk-uri), aceeași platformă, licență permisivă.

**`tic-tacs` e LGPL** — nu putem lua cod, dar putem lua **ideea de măsurare**:
ei documentează câte tick-uri se câștigă și la câți jucători. Aia e dovada
pe care trebuie s-o producem și noi.

---

## 4. Protocol — de la cine citim specificația

| Proiect | ★ | Licență | Ce e |
|---|---|---|---|
| `Quozul/PicoLimbo` | 582 | **MIT** | cel mai curat client 1.16.5 neterminat din Rust |
| `eihwaz/minecraft-protocol` | 26 | — | protocol în Rust |
| `wurstmineberg/rust-anvil` | 3 | **MIT** | formatul de regiune/Anvil |

`PicoLimbo` are 582★ și e MIT: **handshake-ul și login-ul scrise corect, în
Rust, citibile**. E cel mai bun loc din care să verifici un packet id.

---

## 5. Ce NU folosim, și de ce

| Proiect | Motiv |
|---|---|
| `Pumpkin` (13 194★) | **GPL-3** — idei, nu cod |
| `FerrumC` (2 481★) | MIT, dar **Fabric**, nu Forge 1.16.5 |
| `SoulFire` (635★) | AGPL — idei |
| `portablemc` (568★) | launcher, nu server |
| `PommeMC/Client` (300★) | client, nu server |

---

## Ordinea în care le folosim

1. **`node-minecraft-protocol`** — reparat boții. Deblochează tot.
2. **`spark`** — profil pe server încărcat.
3. **`C2ME-forge`** — prima optimizare cu licență MIT.
4. **`PicoLimbo`** — verificare protocol, când un packet pare greșit.
