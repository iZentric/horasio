# Toate hibridele Minecraft din lume — și care pot fi testate

Un **hibrid** = un server care înțelege și **moduri Forge**, și **pluginuri
Bukkit/Spigot**. Nu e hibrid dacă știe doar una.

Verificat pe 2026-12-08 prin `api.github.com`, un repo pe rând. Fiecare rând
spune **ce a răspuns GitHub**, nu ce cred eu. Unde scrie „nu", e pentru că
fișierul nu există, nu pentru că proiectul e prost.

## Hibrizi care POT fi testați la 1.16.5

| # | Hibrid | Repo | Jar | De unde |
|---|---|---|---|---|
| 1 | **Arclight** 1.0.25 | `IzzelAliz/Arclight` | da | release `1.16/1.0.25` |
| 2 | **Arclight** 1.0.24 | `IzzelAliz/Arclight` | da | release `1.16/1.0.24` |
| 3 | **CatServer** 1d8d6313 | `Luohuayu/CatServer` | da | asset `CatServer-1.16.5-1d8d6313-server.jar` |
| 4 | **Mohist** 1.16.5-36.2.39-1040 | `luckysexyqueen/mohist-1.16.5-installer` | **da** | installer 12 MB, commis în repo (2022-07-06). Nu e de la autorul original — MohistMC a dispărut — dar e un jar Mohist real pentru 1.16.5 |
| 5 | **Magma** 1.16.5-36.2.8 | `gmailcom11e234234324/magma-server-prebuilt` | **da** | `magma-1.16.5-36.2.8-5faa5ec-DEV-installer.jar` 11 MB |
| 6 | **Arclight** 1.0.23 | `IzzelAliz/Arclight` | da, dar | **crapă la pornire**: `ForgeInstaller.classpath(ForgeInstaller.java:185)` |

Toate șase intră în bătălie. Mohist și Magma sunt recuperări de la terți, și
asta se scrie pe față în tabelul de rezultate: jar-ul nu vine de la autor.

## Hibrizi care există, dar NU au jar de 1.16.5

| Hibrid | Repo | De ce nu | Dovada |
|---|---|---|---|
| **Tenet** | `TiangongCraft/Tenet` | branch `1.16.5` complet, dar release-ul `downloads` are `assets=0` | se poate **construi din sursă** (ForgeGradle 6, ~3 GB heap, decompilează Minecraft) |
| **SpongeForge** | `SpongePowered/SpongeForge` | nu e pe GitHub ca release de server; se distribuie prin site | necesită `forge-1.16.5-36.2.34` + jar Sponge |
| **Kettle** | `KettleFoundation/Kettle` | arhivat, doar 1.12.2 | repo `archived=true` |

## Hibrizi morți — verificați unul câte unul

| Hibrid | Repo | Stare | Dovada |
|---|---|---|---|
| **Thermos** | `CyberdyneCC/Thermos` | arhivat | `archived=true`, „NO LONGER DEVELOPED" |
| **Crucible** | `CrucibleMC/Crucible` | **doar 1.7.10** | toate release-urile: `Crucible-1.7.10-staging-*-server.jar` |
| **Cauldron** | `Techcable/Cauldron-Old` | mort | ultimul la 1.7.10 |
| **Contigo** | `gcallant/Contigo` | mort | fork Thermos, 1.7.10 |
| **LavaPowered** | `LavaPowered/Lava` | mort | 1.12.2 |
| **AtomMC** | `AtomMC/AtomMC` | mort | 1.12.2 |
| **CraftGX** | `viminio/CraftGX-Foundation` | arhivat | `archived=true` |
| **LoliServer** | `LoliServer-MC/LoliServer1.16` | **nu există** | repo-ul are un singur fișier, `README.MD` |
| **Mist** | — | **nu există** | căutarea pe GitHub nu întoarce niciun repo |

## Nu sunt hibride — sunt reper

Astea apar în tabele ca **plafon**, nu ca adversari. Nu pot găzdui un server
de roleplay cu modpack, dar arată cât costă minim o lume cu 30 de jucători.

| Server | Ce știe | Ce nu știe |
|---|---|---|
| **Paper** 1.16.5 | pluginuri | **zero moduri Forge** |
| **Fabric** 1.16.5 | moduri Fabric | fără Bukkit |
| **Forge** 36.2.34 | moduri Forge | fără Bukkit |

## Bătălia — cum o câștigăm

Regula jocului: **nu câștigă cel care ține 30 de boți**. Toți țin 30. Câștigă
cel care ține **cel mai mulți boți care chiar joacă** — se mișcă, sapă, pun
blocuri — pe 2 CPU, înainte să scadă sub 20 TPS.

Cine câștigă bătălia **acela primește optimizarea Rust**.

### Stadiul bătăliei

| Hibrid | Jar obținut | A pornit | Testat cu boți |
|---|---|---|---|
| Arclight 1.0.25 | da | **nu** (crapă la boot) | — |
| CatServer | da | **da**, 94 s | 30/30 ținuți |
| Mohist 1.16.5 | **da** (de la terț) | netestat | — |
| Magma 1.16.5 | **da** (de la terț) | netestat | — |
| Arclight 1.0.24 | da | netestat | — |
| Arclight 1.0.23 | da | **nu** (crapă la boot) | — |
| Tenet | **nu** | — | — |

CatServer e singurul hibrid care a trecut până acum. Asta nu îl face câștigător
— îl face singurul care a intrat în ring.
