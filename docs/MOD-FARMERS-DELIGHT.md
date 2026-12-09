# Farmer's Delight 1.16.5-0.6.0 — primul mod luat pe rând

**Ales de owner.** Mod de fermă și gătit, MIT, 493★, branch `1.16.5` încă
întreținut.

## Versiunea, citită din sursă

```
gradle.properties (branch 1.16.5):
  mod_version=0.6.0
  mc_version=1.16.5
  forge_version=36.1.0

mods.toml:
  modId="farmersdelight"
  version="1.16.5-0.6.0"
  license="MIT License"
```

Deci versiunea reală e **`1.16.5-0.6.0`**, nu `0.6.0`. Forge compară exact
acest șir. Serverul nostru se va prezenta cu **același șir**, din același
`mods.toml`, nemodificat.

## Contractul de intrare

Owner-ul a formulat regula, și e corectă:

> „aceeași versiune care am modificat-o, dacă cineva o are, poate intra pe server"

Da, pentru că:

| Ce compară Forge | Se schimbă? |
|---|---|
| `modId` | **nu** — `farmersdelight` |
| `version` | **nu** — `1.16.5-0.6.0` |
| registru blocuri/itemi | **nu** |
| protocol | **nu** |
| format NBT | **nu** — `CookingTimes`, `CookingTotalTimes` rămân `int[]` |
| codul metodei | **da** — asta mutăm |

Primul rând din tabel e tot ce vede clientul. Ultimul e tot ce schimbăm.

## Ce s-a mutat în Rust

`native/kernels/stove_cook/`, din `tile/StoveTileEntity.java`, verificat
linie cu linie față de sursa de pe GitHub:

```java
// cookAndOutputItems(), linia 114
++cookingTimes[i];
if (cookingTimes[i] >= cookingTimesTotal[i]) { /* recipe, output */ }

// tick(), linia 100 — ramura stinsă
if (cookingTimes[i] > 0)
    cookingTimes[i] = MathHelper.clamp(cookingTimes[i] - 2, 0, cookingTimesTotal[i]);
```

Mutate: **aritmetica întreagă per slot**. Rămân în Java: căutarea rețetei,
`ItemStack`, particulele, ramura „blocat deasupra".

## Comportamentul care trebuie păstrat, nu „reparat"

Java **nu** resetează `cookingTimes[i]` când un item termină. Golește slotul și
lasă contorul peste limită până când `addItem()` scrie `0` la următoarea
inserare. Dacă portul l-ar reseta, un cuptor care a gătit 200 de itemi ar
reîncepe fiecare item de la zero — o *îmbunătățire*, deci o schimbare de
comportament. Nu o facem.

## Stadiul, fără machiaj

- ✅ versiune și licență verificate în sursă
- ✅ kernelul Rust scris, transliterat în C și **rulat**: `stove_cook` 13/13
  vectori de aur, `bench/verify_kernels_c.py` 132 verificări, exit 0
- ✅ portul corespunde liniei cu linie sursei GitHub
- ❌ **jar-ul nu a fost descărcat**
- ❌ **modul nu a fost încărcat pe niciun server**
- ❌ **niciun client nu a intrat cu el**

Ultimele trei cer un JDK. Nu există aici.

## Următorul pas

1 din 3 metode mutate. Următoarele candidate, în ordinea câștigului:
`CookingPotTileEntity` (aceeași formă, alt inventar), apoi `RiceGrowth`/
`CropBlock` (tick pe culturi — cel mai mare consum al modului).
