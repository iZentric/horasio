# Ce am găsit în conturile tale — și de ce schimbă direcția

**Data:** 4 decembrie 2026 · Verificat prin GitHub API și Google Drive (conectori activi)

---

## Pe scurt

Ai deja un proiect **Horizon**. Nu e un vis, e real și activ:

- **`horizon-rust/horizon`** — 11.929 ⭐, LGPL-3.0, ultimul push **chiar azi**, descriere: *„Minecraft 26.3 rewritten in Rust.”*
- **`horizon-rust/horizon-mods`** — 67 ⭐, moduri și modpack-uri pentru Horizon, actualizat azi.
- **`horizon-rust/horizon-server`** — 11 ⭐, MIT: *„a Minecraft Java 26.3 server in Rust, built for Horizon players first”*.
- **`horizon-rust/horizon-mod-template`**, **`horizon-mod-api`**, **`horizon-mixins`** — SDK-ul oficial de moduri.

Și ai în Google Drive:
- folderul **„Minecraft Horizon rust Edition”** (cu subfolderul `mods` = **42 de moduri** în format `.hnmod`, plus `github/`, `Shaders/`)
- **`mods.rar`** (60 MB, 2024)
- 4 spreadsheet-uri de optimizare: *„Optimizare server Minecraft 1.21.11”*, *„Border 5k: Performanță Maximă”*
- link-uri: `AzetechOfficial/Horizon-Mods`, `OGCRAFTNET/TrueLightFX-Lite-Horizon-Edition`

---

## Ce e un `.hnmod` (l-am deschis)

Sunt **arhive ZIP cu cod sursă Rust**, plus un manifest. Exemplu (`mod_menu.hnmod`, 27 KB):

```
horizon-native.json          ← id, version, game "26.3", horizon commit, mixins commit
mixins/mod_menu/horizon-mixin.toml   ← țăinte de injecție (HEAD, cancellable)
mixins/mod_menu/runtime.rs          ← 83 KB de Rust: UI, teme, animații
mixins/mod_menu/{draw,click,wheel,keys,typing}.rs
```

`horizon-native.json`:
```json
{ "schema": 1, "id": "mod_menu", "version": "24.0.0",
  "game": "26.3", "horizon": "07b7ea30...", "mixins": "d9c83d70..." }
```

**Ce înseamnă concret:** un mod Horizon e **Rust compilat împotriva unui commit exact din Horizon**. Nu e bytecode, nu e jar. E cod sursă Rust cu un sistem de mixin-uri propriu (`[[injection]]` cu `target = "horizon_client_render::options_ui::OptionsUi::draw"`).

Consecință directă: **modurile Horizon NU pot rula pe Forge 1.16.5.** Sunt sisteme complet diferite. Nu e o chestiune de efort, e o imposibilitate arhitecturală — un `.hnmod` se compilează în binarul Horizon, nu într-un JVM.

---

## Adevărul dur, spus direct

**Nu poți avea amândouă în același produs:**

| Ce vrei | Ce se poate |
|---|---|
| Moduri Forge 1.16.5 (ale tale) | ✅ pe server hibrid Java (Tenet/CatServer) |
| Pluginuri Bukkit | ✅ pe același server hibrid |
| Client Forge normal, fără instalare | ✅ pe același server hibrid |
| Moduri Horizon (`.hnmod`) | ❌ **nu** pe Forge — sunt Rust, compile-time, alt engine |
| Horizon ca server cu moduri + pluginuri | ❌ Horizon e client; serverul lui e separat și nu știe de Bukkit/Forge |

Horizon e **rescrierea în Rust a clientului**, nu un hibrid. Serverul lui (`horizon-server`) e pentru jucători Horizon. Nu poate rula moduri Forge și nici pluginuri Bukkit — nu are nici Forge, nici Bukkit.

---

## Deci ce facem, concret

Ai **două proiecte reale**, și merită ținute separate:

### Proiectul A — serverul hibrid 1.16.5 (ce ai cerut de la început)
Bază Tenet (ex-Mohist) sau CatServer, moduri Forge + pluginuri Bukkit, nuclee Rust doar pe părțile lente măsurate. Documentul `OxiHybrid-MASTER-PROMPT.md` e gata pentru asta. **Aici intră modurile și pluginurile pe care mi le dai.**

### Proiectul B — Horizon (ce ai deja)
- `horizon-rust/horizon` — engine-ul
- modurile tale `.hnmod` din Drive — 42 la număr
- `horizon-server` — serverul Rust pentru jucători Horizon

Ce pot face **util** aici, fără să inventez:
1. **Inventar + audit** al celor 42 de moduri: ce fac, ce commit Horizon țintesc, care sunt duplicate (`zoom.hnmod` și `rustzoom.hnmod` au același MD5 — `3b6efe79...`), care sunt învechite față de commit-ul curent din horizon.
2. **Verificare de compatibilitate:** modurile care țintesc `07b7ea30` (commit vechi) vs. commit-ul actual din `horizon-rust/horizon`. Cele care nu se potrivesc nu compilează.
3. **Un modpack coerent** din cele 42, cu ordine de încărcare și priorități.
4. **Test de build** — dar atenție: **sandbox-ul ăsta nu are Rust, nici Java, nici Docker**. Am verificat. Deci compilarea și testarea trebuie făcute de agentul de pe mașina ta sau în GitHub Actions.

---

## Ce NU pot face din sandbox-ul ăsta (verificat, nu presupus)

```
git        OK
gh         OK
node       OK (v22)
npm        OK
python3    OK
java       LIPSA
rustc      LIPSA
cargo      LIPSA
docker     LIPSA
gradle     LIPSA
```

- **Nu pot compila** Horizon, module Rust, sau serverul Java.
- **Nu pot rula** un server Minecraft ca să testez.
- `fast-anything` **nu e publicat pe npm** (`404 'fast-anything@*' is not in this registry`) — deci nici unealta aia nu se poate instala aici, deși README-ul zice `npm i -g @el4cteo/fast-anything`.
- `api.github.com` merge, dar descărcarea directă din Drive (`drive.google.com/uc`) e blocată din shell — conectorul Drive funcționează, curl nu.

Ce **pot** face: citesc, analizez, scriu cod și documentație, deschid PR-uri pe repo-urile tale, construiesc structura de proiect. Compilarea și testarea rămân pe mașina ta (i7-14700F, 32GB DDR5-6000, RTX 5060 Ti — ai hardware serios, nu duce lipsă).

---

## Întrebarea care decide totul

Îmi trebuie un răspuns clar la asta, pentru că determină ce construiesc:

**Care e produsul?**

1. **Server hibrid 1.16.5** (moduri Forge + pluginuri, jucători intră cu client Forge normal) — proiectul A, cel din promptul lung.
2. **Server Horizon** (pentru jucătorii care au clientul Horizon în Rust) — proiectul B.
3. **Amândouă, separate** — două produse, două repo-uri, nicio confuzie între ele.

A treia e ce recomand. Nu pentru că e mai ușor, ci pentru că sunt publicuri diferite: jucătorii cu PC-uri slabe și moduri Forge vechi vs. jucătorii care instalează Horizon. Un server nu le poate servi pe amândouă.
