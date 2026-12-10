# Modurile tale. Toate. Pe serverul real.

Scris 2026-12-08, din `CUANTIC-Client-1.7.7.mrpack` (Drive, id `16eAqdqyApLUrVvULqIQC8y59zLYORjZ8`).

Proprietarul a spus: „să nu îmi meargă toate modurile mele și să trecem și pe Rust pe ele".
Asta cere un singur lucru mai întâi: **o listă exactă**. Nu aproximativă. Nu din memorie.

---

## Ce e în pack

**29 de moduri.** `vanilla` = 0. Nu 14, cum părea la prima citire: un `.mrpack` are
două jumătăți, iar prima citire a văzut doar una.

| Jumătate | Unde | Câte |
|---|---|---|
| `overrides/mods/` | în arhivă, livrate direct | **14** |
| `files[]` | descărcate de Modrinth la instalare | **15** |

**Total 123 MB.** Loader: **Forge 36.2.42**, MC **1.16.5**.

### Cele 14 locale (grele)

| Jar | MB | modId |
|---|---|---|
| `Pizzaland_v68.jar` | 60.0 | `pizzamod` |
| `Modernxl 1.16.5.jar` | 20.6 | `minecraftmodernxl` |
| `vehicle-mod-0.45.2` | 3.6 | `vehicle` |
| `modernlife-1.16.5-1.15` | 3.1 | `modernlife` |
| `cfm-7.0.0pre22` | 1.9 | `cfm` (mobilă) |
| `cgm-1.2.6` | 1.5 | `cgm` (arme) |
| `additional-guns-0.7.1` | 0.8 | `additionalguns` |
| `pamhc2foodcore-1.16.3` | 0.3 | `pamhc2foodcore` |
| `obfuscate-0.6.3` | 0.1 | `obfuscate` |
| `connectivity-2.4` | 0.1 | `connectivity` |
| `Clumps-6.0.0.28` | 0.0 | `clumps` |
| `entitycollisionfpsfix` | 0.0 | `entitycollisionfpsfix` |
| `lazydfu-0.1.3` | 0.0 | `lazydfu` |
| `out_of_sight-1.16.4` | 0.0 | `out_of_sight` |

### Cele 15 de pe Modrinth

`mapperbase`, `supplementaries`, `TextruesRubidiumOptions`, `modernfix`,
`player-animation-lib`, `ferritecore`, `emotecraft`, `roadstuff`, `rubidium`,
`oculus`, `selene`, `voicechat`, `radon`, `entityculling`, `rubidium-extra`.

---

## Client-only vs server

Asta e partea care decide totul. **Un mod client-only instalat pe server nu strică
nimic — dar nici nu ajută.** Și mai rău: dacă îl pui pe server și el cere o clasă
care nu există acolo, serverul **crapă la boot**.

| Mod | Unde merge | De ce |
|---|---|---|
| `rubidium` | **doar client** | renderer OpenGL; serverul nu desenează |
| `oculus` | **doar client** | shadere |
| `rubidium-extra` | **doar client** | setări de render |
| `TextruesRubidiumOptions` | **doar client** | meniu de setări |
| `entityculling` | **doar client** | decide ce **desenează** clientul |
| `out_of_sight` | **doar client** | optimizare de randare |
| `selene` | **doar client** | bibliotecă de config UI |
| `lazydfu` | **doar client** | boot mai rapid al clientului |
| restul (21) | **server + client** | ating lumea, nu ecranul |

**Consecință directă pentru Rust:** `entity_cull` din proiectul nostru face exact ce
face `entityculling`. Dar `entityculling` rulează **pe client**, iar kernelul nostru
ar rula **pe server**. Nu se bat cap în cap — sunt pe planșe diferite. Asta e o
veste bună care nu se vedea din listă.

---

## Cele 12 care se pot muta în Rust

Astea sunt modurile de performanță din pack. Fiecare are un înlocuitor Rust posibil,
și fiecare are un risc propriu:

| Mod | Ce face | Poate fi Rust? | Risc |
|---|---|---|---|
| `radon` (Phosphor) | lumină | da, dar greu | mediu — lumina se vede |
| `ferritecore` | memorie | **deja e în JVM** | mic |
| `modernfix` | boot + memorie | parțial | mic |
| `Clumps` | grupează XP | **da, ușor** | **zero** |
| `lazydfu` | boot client | nu (client) | — |
| `connectivity` | login | da | mic |
| `entitycollisionfpsfix` | coliziune | da | **mare** — atinge coliziunea |
| `out_of_sight` | randare | nu (client) | — |
| `entityculling` | randare | nu (client) | — |
| `rubidium` | randare | nu (client) | — |
| `oculus` | shadere | nu (client) | — |
| `selene` | UI | nu (client) | — |

**Doar 5 din 12 sunt candidați reali.** Restul sunt client-only și rămân Java
pentru totdeauna — ceea ce e bine, pentru că nu consumă serverul.

---

## Ordinea de lucru, hotărâtă acum

1. **Boot cu toate 21 server-side.** Fără Rust. Dacă nu bootează, nu are rost
   nimic altceva. Ăsta e testul care lipsește de la început.
2. **Boot cu `Pizzaland_v68`** — 60 MB, cel mai greu. Dacă el merge, restul merg.
3. **`Clumps` în Rust.** Risc zero, se vede imediat.
4. **`connectivity` în Rust.** Risc mic.
5. **`entitycollisionfpsfix` — ultimul, dacă ever.** Atinge coliziunea, adică
   exact ce poate rupe vehiculele și mobila.

**Ordinea nu e negociabilă: de la risc zero în sus.** Nu invers.
