# Visul

Un hibrid care rezolvă problemele pe care le au toate hibridele din lume —
moduri Forge plus pluginuri Bukkit, fără crash-urile, fără lag-ul, fără
deconectările — și care e mai bun decât Forge însuși.

Scris aici ca să nu se piardă. Fiecare decizie din proiect se judecă după el.

---

## Problemele pe care le are orice hibrid, și unde se rezolvă

| Problema | Cine o are | Cauza reală | Se rezolvă |
|---|---|---|---|
| Pachet prea mare | Tenet #1950, CatServer #699 | buffer refăcut per jucător, per tick | **Rust** — `net_stage` |
| Conexiuni care cad | Tenet #1772 | pipeline de rețea | **Rust** |
| Cad prin apă | Arclight #1279 | coliziune Forge ≠ Bukkit | **Rust** — `spatial_hash` |
| Crash-uri dese | Arclight #1341 | liste partajate fără lock | **Rust** |
| Fiecare mob tick-uit | Arclight #990 | nu există entity activation range | **Rust** — `entity_cull` |
| Blocare după backup | Tenet #2255 | I/O blocant în firul de tick | **Rust** — async |
| 10 TPS la 50 jucători | CatServer #230 | totul pe un fir | **parțial** |
| Plugin moare cu jucătorul | Tenet #1643 | evenimente Bukkit pierdute | логика |
| Pluginuri cu NMS nu merg | Arclight #1325 | acces la clase interne | логика |
| Registrare dublă de materiale | Mohist FAQ | design-ul hibridului | логика |

**6 din 10 în Rust. 4 în logică.** Nu 10 din 10 — cine promite asta vinde ceva.

---

## Ce există și putem lua

Fiecare proiect a rezolvat ceva. Le luăm 1:1, cum cere REGULA.md.

| Proiect | ⭐ | Ce luăm |
|---|---|---|
| **Pumpkin** | 13 227 | protocolul, `PacketWrite` direct în sink, plugin API, 9 limbaje |
| **Horizon** | 11 925 | `horizon-protocol`, `horizon-mods`, `horizon-port-pack` (traducător) |
| **PatchBukkit** | 233 | **cum rulează pluginuri Bukkit pe un server Rust** |
| **Valence** | 3 290 | ECS pentru entități, framework |
| **FerrumC** | 2 481 | chunk-uri, lume |
| **FerrumMC** | 0 | dovada că Pumpkin + PatchBukkit + moduri e încercat |
| **ChunkEdge** | 35 | region files în Rust |
| **mixin_rust** | 1 | injectare de cod în servere Rust |
| anvil-region | 11 | format de chunk |
| Horizon-Translator | 34 | Java → Rust pentru moduri |

**Un proverb tehnic:** PatchBukkit e cheia. Fără el, pluginurile Bukkit în Rust
sunt o idee. Cu el, sunt un folder unde pui jaruri.

## Ce lipsește, și trebuie construit

Nimeni nu a făcut următoarele, oricât am căutat:

1. **Forge 1.16.5 mods running on a Rust server.** FerrumMC are ca țintă
   NeoForge, nu 1.16.5. Nimeni altcineva nu încearcă.
2. **Un traducător Forge → Rust.** Horizon-Translator face Fabric. Forge e alt
   format de mod, cu alt acces la joc (patch-uri, nu mixins curate).
3. **Bukkit API complet pe Rust.** PatchBukkit e „early" prin propria-i
   documentație.

Astea trei sunt visul. Restul e asamblare.

---

## Ordinea, ca să nu pierdem ani

**Faza 1 — hibridul de azi, mai bun.** Arclight sau CatServer + kernelurile
Rust legate. Rezolvă 4 din 10 probleme. Se poate livra.

**Faza 2 — pluginurile pe Rust.** Pumpkin + PatchBukkit. Pluginurile tale merg.
Modurile nu încă.

**Faza 3 — modurile pe Rust.** Traducătorul Forge → Rust. Aici e necunoscutul
mare, și de aceea e ultima.

Fiecare fază are valoare singură. Dacă faza 3 eșuează, fazele 1 și 2 rămân.

---

## Promisiunea, scrisă înainte de muncă

Nu voi spune că am reușit până nu am cifra. Nu voi spune că un proiect merge
până nu l-am pornit. Nu voi da un număr fără fișierul lângă el.
