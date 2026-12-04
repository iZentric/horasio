# EssentialsX — pluginul de test #1

**De ce acesta:** l-ai zis „essentials sau altceva, ce consumă cât de cât”. EssentialsX e cel mai folosit plugin Bukkit din lume, rulează pe fiecare server, și e exact tipul de plugin care crapă pe hibrizi dacă stratul Bukkit e incomplet. Deci e testul cel mai sever, nu cel mai ușor. Perfect pentru început.

## Date verificate (GitHub API, 4 dec. 2026)

| Câmp | Valoare |
|---|---|
| Sursă | `EssentialsX/Essentials` |
| Ultima lansare | **`2.22.0`** (2026-05-31) |
| Licență | GPL-3.0 (verifică la momentul descărcării) |
| Compatibilitate | Spigot/Paper, inclusiv versiuni vechi |

## De ce e testul sever

EssentialsX atinge aproape tot ce poate rupe un hibrid:
- comenzi înregistrate prin `plugin.yml` (conflict cu comenzile Forge)
- permisiuni (LuckPerms/Vault)
- teleportare și warp-uri (acces la lume din alt fir decât main thread)
- economie (Vault)
- chat și formatare (event-uri Bukkit)
- semne, paturi, spawn-uri (API-uri care diferă pe hibrizi)
- `EssentialsXSpawn`, `EssentialsXChat` ca module separate

**Dacă EssentialsX merge, majoritatea pluginurilor merg.** Dacă nu merge, avem cel mai clar mesaj de eroare posibil, devreme.

## Plan de test

| Pas | Ce verifică | Criteriu |
|---|---|---|
| 1 | Boot cu EssentialsX singur | `/essentials:ess` răspunde |
| 2 | `/spawn`, `/home`, `/warp` | teleportarea funcționează |
| 3 | `/kit`, permisiuni | permisiunile se aplică |
| 4 | Chat formatat | `/me`, prefixe |
| 5 | Cu Farmer's Delight încărcat | fără conflict de comenzi |
| 6 | Salvare + restart | warp-urile și casele persistă |
| 7 | 25 boți dau comenzi | fără deadlock, fără excepție pe main thread |

## Descărcare

De pe pagina oficială de release a proiectului (`EssentialsX/Essentials`, release `2.22.0`), **nu** de pe mirror-uri. Înregistrează SHA-256 în `docs/MATRIX.md` la descărcare.

## Regulă

Nu modificăm jar-ul. Dacă e nevoie de compatibilitate, fixul se face **la noi**: config, shim, sau patch pe hibrid. Niciodată redistribuire de jar modificat.
