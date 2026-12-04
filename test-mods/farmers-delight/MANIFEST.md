# Farmer's Delight — modul de test #1

**De ce acesta:** l-ai propus tu, există pe 1.16.5, e open source, și are suficientă logică (tick-uri de bloc, crafting, efecte) ca să producă un profil real în loc de un benchmark gol.

## Date verificate (GitHub API, 4 dec. 2026)

| Câmp | Valoare |
|---|---|
| Sursă | `vectorwing/FarmersDelight` |
| Stele | 492 |
| Ultimul push | 2026-09-17 |
| Licență | **MIT** (permite patch-uri, cu notice) |
| Limbaj | Java, ~10 MB sursă |
| Branch pentru noi | **`1.16.5`** |
| `mod_version` | `0.6.0` |
| `mc_version` | `1.16.5` |
| `forge_version` | `36.1.0` |
| Mappings | `parchment 2021.10.17-1.16.5` |
| Build | ForgeGradle `5.1.+`, plugin `parchmentmc.librarian.forgegradle` |
| Mixin-uri proprii | 5 + `accessors`: `CampfireBaleMixin`, `CanvasSignMaterialMixin`, `HideBlockBreakProgressMixin`, `KeepRichSoilMixin`, `SoupItemMixin` |

## Pachete (directoare sub `src/main/java/vectorwing/farmersdelight/`)

```
advancement  blocks  client  crafting  data  effects  enchantments
entity  integration  items  loot  mixin  registry  setup  tile
```

## De ce e util pentru proiect

1. **Are `tile`** → block entities care ticesc (cuptor de gătit, cratiță). Exact genul de cod care apare în profil ca hotspot de tick.
2. **Are `mixin`** → dacă hibridul nostru atinge aceleași metode, apare conflict. Ăsta e testul de compatibilitate real, nu unul inventat.
3. **Are `integration`** → hook-uri către alte moduri (JEI, CraftTweaker declarați în `gradle.properties`). Testează dacă hibridul rupe integrarea.
4. **Licență MIT** → putem livra un patch ca diff, legal, fără să redistribuim jar-ul.

## Plan de test pentru acest mod

| Pas | Ce verifică | Criteriu de trecere |
|---|---|---|
| 1 | Build din sursă | iese `farmersdelight-1.16.5-0.6.0.jar` |
| 2 | Încarcă pe Tenet singur | „Done” în log, fără stack trace |
| 3 | Încarcă pe CatServer singur | idem |
| 4 | Încarcă + EssentialsX împreună | fără conflict de comenzi/registre |
| 5 | Pune o cratiță, gătește, salvează | lumea se salvează și reîncarcă |
| 6 | Profil cu 25 boți lângă 30 de cratițe | `tile` apare în spark cu % |
| 7 | Verdict kernel | dacă `tile` > 2% din tick → candidat Rust |

## Comenzi

```bash
git clone --branch 1.16.5 https://github.com/vectorwing/FarmersDelight
cd FarmersDelight
./gradlew build
```

Rezultat așteptat: `build/libs/farmersdelight-1.16.5-0.6.0.jar`

## Note

- Verifică `gradle.properties` local: dacă `forge_version=36.1.0` nu se potrivește cu baza (Tenet 1.16.5 e pe 36.2.42), Forge tolerează de obicei, dar trebuie **confirmat la boot**, nu presupus.
- Modul folosește Parchment mappings. La patch-uri, păstrează aceleași mappings sau numele se schimbă și diff-ul devine ilizibil.
