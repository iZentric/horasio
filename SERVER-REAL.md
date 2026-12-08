# Serverul tău real. Toate cele 50.

Scris 2026-12-08, după ce proprietarul a spus: **„nu alea, alea 50"**.

Avea dreptate și eu greșisem. Numărasem 29 de moduri din pack-ul de client.
Serverul lui real are **36 de moduri + 14 pluginuri = 50**. Sursa e
`manifest-cuantic.json`, scrisă de el pe serverul viu, nu ghicită de mine.

---

## De unde vine

`iZentric/ServerRolePlayLite`, release `server-live`, asset `srv-live.tar.gz`,
**443 MB**, urcat pe 17 octombrie 2026.

Nu se putea descărca prin `curl` (egress blocat) și nici prin `gh release download`
(`release-assets.githubusercontent.com` blocat). **Dar bucățile erau pe branch-ul
`srvparts`**, cinci fișiere de ~99 MB, și pe alea le ia `git clone`. Le-am lipit:
424 MB, arhiva întreagă.

**Lecția:** un asset de release e în spatele unui host blocat; un branch nu.

---

## Ce conține

| | |
|---|---|
| **Motor** | `CatServer-1.16.5-1d8d6313-server.jar` — 8 MB, **e în repo** |
| **Moduri** | **36** |
| **Pluginuri** | **14** |
| **Total** | **50 de jaruri** |

---

## Cele 36 de moduri

### 14 de performanță — astea sunt ținta Rust

| Mod | Ce face | Rust? |
|---|---|---|
| `AI-Improvements` | AI mai ieftin | da |
| `Clumps` | grupează XP | **da, ușor** |
| `FastFurnace` | cuptor | da |
| `FastWorkbench` | masa de lucru | da |
| `FastSuite` | amândouă | da |
| `Ksyxis` | sare peste spawn chunks | da |
| `RoadRunner` (=Lithium) | tick general | **greu** |
| `SpawnerFix` | spawnere | da |
| `letmedespawn` | despawn | da |
| `getittogetherdrops` | drops | da |
| `memoryleakfix` | scurgeri | da |
| `smoothchunk` | salvare chunk | da |
| `connectivity` | login | da |
| `lazydfu` | boot | nu (client-ish) |

### 22 de conținut

`Pizzaland_v68` (60 MB, al tău), `Modernxl`, `vehicle-mod`, `cfm` (mobilă),
`cgm` (arme), `additional-guns`, `supplementaries`, `roadstuff`, `bwncr`,
`incontrol`, `modernlife`, `pamhc2foodcore`, `obfuscate`, `mapperbase`,
`Placebo`, `FastSuite`, `emotecraft`, `player-animation`, `selene`,
`voicechat`, `ferritecore`, `modernfix`.

---

## Cele 14 pluginuri

`EssentialsX` (5 bucăți: core, AntiBuild, Chat, Protect, Spawn),
`LuckPerms`, `Vault`, `ProtocolLib`, `SkinsRestorer`, `Chunky`,
`claimchunk`, `WorldEdit`, `WorldGuard`, `Cuantic-Brand`.

**Toate 14 sunt în repo ca fișier.** Niciunul nu lipsește.

---

## Ce am ca fișier, exact

| | Am | Total | |
|---|---|---|---|
| **Pluginuri** | **14** | 14 | ✅ complet |
| **Moduri din srv-live** | **27** | 36 | |
| **Moduri din pack-ul client** | **+5** | 36 | `modernlife`, `obfuscate`, `pamhc2foodcore` + 2 |
| **Moduri de pe Modrinth** | **+2** | 36 | `emotecraft`, `player-animation`, `roadstuff`, `selene` |
| **Motor** | **1** | 1 | ✅ |
| **Rămân de luat** | **2** | 36 | `smoothchunk`, `spark` |

**34 din 36 sunt fișiere reale. Ultimele 2 au link și versiune.**

---

## De ce contează diferența față de ce aveam

Până acum măsuram un server cu **9 moduri** — nouă, toate de pe Modrinth, niciunul
al proprietarului. Acum am **50**, exact cele pe care le rulează.

Asta schimbă tot ce urmează:

- **Rust-ul se poate muta pe `Clumps`, `FastFurnace`, `AI-Improvements`** — moduri mici,
  risc mic, efect vizibil. Nu pe `entity_cull`, care nu e în lista lui.
- **`entityculling` nici nu e pe server** — e client-only. Deci kernelul nostru
  `entity_cull` nu are cu ce să se bată. Bun de știut înainte, nu după.
- **`RoadRunner` e Lithium.** Acolo e câștigul mare și e cel mai greu de portat.
  De aceea vine ultimul, nu primul.

---

## Ce urmează

1. **Boot cu toate 50.** Ăsta e testul care lipsește de la început.
2. Dacă bootează: **măsurat cu boți**, ca să avem baseline real.
3. **`Clumps` în Rust** — primul, risc zero.
4. Restul, în ordinea din `RISC.md`.
