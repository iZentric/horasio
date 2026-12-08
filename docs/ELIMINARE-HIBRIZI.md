# Ce hibride pot duce modpack-ul CUANTIC — și ce eliminăm

Regula: un hibrid intră în discuție doar dacă **poate rula Forge 36.2.42 cu
modurile tale pe server**. Restul e timp pierdut, indiferent cât de bun ar fi.

## Cerințele reale ale pack-ului

| Cerință | Valoare | Sursă |
|---|---|---|
| Minecraft | **1.16.5** | `modrinth.index.json` |
| Forge | **36.2.42** | la fel |
| Moduri pe server | 11 din 15 (4 sunt client-only) | manifest |

Un hibrid care nu poate rula **Forge 36.2.42** nu poate duce pack-ul. Nu e
preferință, e cerință.

## ELIMINATE — imposibil, nu „greu"

| Hibrid | De ce nu poate | Dovada |
|---|---|---|
| **Thermos** | Forge 1.7.10 | `archived=true`, „NO LONGER DEVELOPED" |
| **Cauldron** | Forge 1.7.10 | ultimul release 1.7.10 |
| **Contigo** | Forge 1.7.10 | fork Thermos |
| **Crucible** | Forge 1.7.10 | toate release-urile `Crucible-1.7.10-*` |
| **Kettle** | Forge 1.12.2 | arhivat |
| **LavaPowered** | Forge 1.12.2 | 1.12.2 |
| **AtomMC** | Forge 1.12.2 | 1.12.2 |
| **Magma (oficial)** | **Forge 1.12.2** | singurul branch: `1.12.2` |
| **CraftGX** | arhivat, fără release | `archived=true` |
| **LoliServer** | nu există | un fișier: `README.MD` |
| **Mist** | nu există | zero rezultate pe GitHub |

**Unsprezece eliminate.** Forge 1.7.10 sau 1.12.2 nu poate rula un mod scris
pentru 1.16.5. Nu e o problemă de efort — e o problemă de versiune de bytecode.

## ELIMINATE — timp pierdut, nu imposibil

| Hibrid | De ce | Ce ar costa |
|---|---|---|
| **Tenet** | branch `1.16.5` complet, dar **zero assets** în release | build din sursă: ForgeGradle 6, 3 GB heap, decomilare Minecraft. ~40 min CI per încercare, și poate eșua |
| **SpongeForge** | se distribuie de pe site, nu GitHub | descărcare manuală + `forge-36.2.42` + config. Fezabil, dar nu azi |

Astea **pot** funcționa. Doar nu sunt gata de testat.

## RĂMÂN ÎN BĂTAIE

| Hibrid | Forge | Jar | Stare |
|---|---|---|---|
| **Arclight 1.0.25** | 36.2.x | da | testat: 78 s, ține 30 |
| **Arclight 1.0.24** | 36.2.x | da | se testează |
| **CatServer** | 36.2.x | da | testat: 103 s, ține 30 |
| **Mohist 1.16.5** | 36.2.39 | da (terț) | se testează |
| **Magma 1.16.5** | 36.2.8 | da (terț) | se testează |

Observație: Mohist cere **36.2.39** și Magma **36.2.8**, nu 36.2.42. Dacă
modurile tale cer exact 36.2.42, diferența poate conta. Se vede la test.

## Deci: 11 morți, 2 în așteptare, 5 în ring

Din 18 identificate. Asta e eliminarea cerută.
