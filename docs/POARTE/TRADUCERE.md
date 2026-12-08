# Traducerea Java → Rust. Ce există, ce nu, și de ce.

Scris 2026-12-08. Întrebarea proprietarului:
**„caută toate fork-urile și traducătoarele Horizon, ei sunt singuri care au făcut tot."**

A fost o intuiție bună. Există, și e mare. Dar are o limită care nu se vede din
README, și trebuie spusă înainte de orice entuziasm.

---

## Ce există

### `merenotnoonereal/Horizon-Translator` — 34 ★

**17 000 de linii Java.** Cel mai mare traducător Java→Rust public.

| Fișier | Linii | Ce face |
|---|---|---|
| `RustTranslator.java` | **8 912** | mapare Java → Rust |
| `JavaParser.java` | 1 195 | parser |
| `Analyzer.java` | — | scor de portabilitate |
| `HookList.java` | — | puncte de hook |
| `Licenses.java` | — | verifică licența înainte să decomplieze |

**Traduce:** `int`, `long`, `array`, `enum`, `atomic`, `classref`, `comparator`,
`duration`, `entry`, `exec`... **Constructii generice, nu Fabric.**

**Are CLI:** `java -jar horizon-port.jar analyze <mod.jar>`

## Limita care oprește tot

Din propriul lor README, secțiunea „Licences and sharing":

> *This repository doesn't have a licence file yet. Until one is added, the default
> is **all rights reserved**.*

**Fără licență = toate drepturile rezervate.** Nu pot copia `RustTranslator.java`
în proiectul nostru.

Am încercat. Am șters ce luasem. **Regula din `REGULA.md` e „fură 1:1", dar „fură"
înseamnă cod liber, nu cod fără licență.**

### Ce e legal: să-l RULEZI

Un program instalat nu e cod copiat. Se poate executa ca unealtă externă:

```bash
java -jar horizon-port.jar analyze mod.jar --json --out report/
```

**Dar:** e Fabric → Horizon. Noi avem Forge 1.16.5 → JNI. **Nu se potrivește.**

Al doilea traducător, `GUNNA-at/horizon-mod-translator` (9 ★, Rust), e NeoForge →
Horizon. **Tot nu se potrivește.**

## Al doilea lucru care oprește tot: versiunea

**Horizon e Minecraft 26.3.** Noi avem **1.16.5**.

Zece versiuni diferență. Clasele pe care le traduce un traducător Horizon nici nu
există în 1.16.5, și invers.

**Un traducător pentru altă versiune nu e un traducător lent. E un traducător
greșit.**

---

## Ce rămâne adevărat, și e util

**Metoda lor e corectă și o folosim:**

1. **Verifică licența modului** înainte să decomplieze. (`Licenses.java`)
2. **Decompilează** cu Vineflower.
3. **Parsează** Java-ul într-un AST.
4. **Mapează** tipurile și expresiile pe echivalente Rust.
5. **Generează** proiect Rust + bundle.
6. **Raportează** ce n-a putut traduce, explicit. (`PORTING.md`)

**Pașii 1-4 și 6 sunt ce facem și noi.** Diferența e pașii 5 și limbajul țintă.

---

## Ce facem de fapt, hotărât

| Mod | Licență | Metodă |
|---|---|---|
| `Clumps` | **MIT** | ✅ portat 1:1, cu linia |
| `RoadRunner`/Lithium | **LGPL** | ✅ portat 1:1, cu linia |
| `Pumpkin` | **GPL** | ✅ citit și portat algoritmul |
| `FastFurnace` | de verificat | la fel, dacă e liber |
| `FastWorkbench` | de verificat | la fel |
| `AI-Improvements` | de verificat | la fel |

**Traducerea automată nu există pentru cazul nostru.** Nu pentru că nimeni n-a
încercat — Horizon-Translator chiar a încercat, 17 000 de linii — ci pentru că:

- versiunea e alta (26.3 vs 1.16.5),
- loaderul e altul (Fabric/NeoForge vs Forge),
- ținta e altă (Horizon nativ vs JNI în Forge).

**Trei diferențe, fiecare suficientă singură.**

---

## Ce rămâne de făcut, și e mai puțin decât pare

Profilul spune **care 5-10 funcții** ard timpul. Pentru fiecare:

1. Citesc sursa Java (modul e liber, sau algoritmul e public)
2. Scriu Rust echivalent, cu linia în comentariu
3. `cargo test` — dovada că aritmetica e identică
4. `hyperfine` — dovada că e mai rapid
5. Leg cu fallback

**Un mod de 20 KB are 2-3 funcții fierbinți.** Nu 17 000 de linii de traducător.

**Asta e diferența dintre „traduc tot" și „traduc ce arde".**
