# Ce spune lumea, și ce luăm de acolo

Cercetat 2026-12-08 pe r/feedthebeast, r/admincraft, GitHub și ghiduri de
hosting. Nu pareri generale: **proiecte cu licență, care se pot instala.**

---

## Descoperirea care contează

`tasgon/observable` — **127★, Kotlin, MPL-2.0**, ultimul push 2026-10-07.
Din firul Reddit r/feedthebeast:

> „Try the **observable mod** to see what is taking the most time each tick
> around you."

**Ce e:** un profiler în joc, care arată **în lume** ce consumă fiecare tick —
nu un stack trace de 400 de linii, ci „blocul X consumă 3 ms".

**De ce ne trebuie:** toate profilele noastre de până acum sunt `JFR` + `spark`,
adică **text**. Un om care se joacă nu citește un stack trace. `observable` dă
răspunsul în locul unde e problema.

**Licență MPL-2.0** = putem lua cod, cu obligația de a publica modificările
fișierelor MPL.

---

## Ce recomandă comunitatea pentru Forge 1.16.5

Din mai multe fire, aceleași nume. Toate server-side, toate de instalat:

| Mod | ★ | Licență | Ce face | Îl avem? |
|---|---|---|---|---|
| **FerriteCore** | 420 | — | **−40–50 % RAM** (deduplică block states) | ❌ |
| **ModernFix** | 261 | — | boot mai rapid, mai puțin RAM, bugfix-uri | ❌ |
| **EntityCulling** (tr7zw) | 347 | — | nu trimite entități pe care nu le vezi | ⚠️ **avem kernelul, nu modul** |
| **C2ME-forge** | 56 | **MIT** | chunk-uri pe mai multe nuclee | ❌ |
| **Overworld Two** | 34 | — | **+50 % viteză la încărcarea chunk-urilor** | ❌ |
| **AI Improvements** | — | — | mai puțin CPU pe pathfinding | ❌ **avem `spatial_hash` + `entity_cull`** |
| **Alternate Current** | — | — | redstone până la **95 % mai eficient** | ❌ |
| **Radon** | — | — | chunk gen + ticking | ❌ |
| **Starlight** | — | — | rescrie motorul de lumină | ❌ |

**Aproape niciunul nu e instalat.** Deci serverul nostru rulează cu **mult**
mai puțin decât poate.

---

## Cifre din comunitate, care ne contrazic sau ne confirmă

**Ne confirmă:**
> „Modded MC, at least in post 1.12.2, does not cooperate well with more than
> 5 players."

Noi am măsurat **100**. Deci hibridul nostru e deja **20× peste ce raportează
comunitatea** pe Forge simplu — și asta se vede în cifre: Forge simplu a căzut
la 60, hibrizii au ținut 100.

**Ne contrazice:**
> „piling on more sketchy performance mods won't help. The first and last place
> you should go for debugging performance issues is **a profiler**."

Corect. Și de asta `observable` + `spark` vin **înainte** de orice kernel nou.

---

## JVM: ce folosesc ei, ce folosim noi

Aikar's flags, recomandate universal pentru 12 GB:

```
-Xms10G -Xmx10G -XX:+UseG1GC -XX:+ParallelRefProcEnabled
-XX:MaxGCPauseMillis=200 -XX:+AlwaysPreTouch
-XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40
-XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20
-XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1
```

**Verificat:** rulările noastre de 100 de jucători aveau `GC: pauses 214 total
3059 ms`. **3 secunde de pauză GC la 120 de secunde de joc.** Cu Aikar's flags,
AIA e o cifră care trebuie să scadă.

---

## Ce facem, în ordine

1. **Instalez `FerriteCore` + `ModernFix`** — cele mai sigure, efect imediat pe
   RAM și boot. Le măsor.
2. **`observable`** — profil în lume, pe serverul plin.
3. **`C2ME-forge`** (MIT) — chunk-uri pe nuclee.
4. **`Overworld Two`** — +50 % la chunk loading, dacă e compatibil cu modurile.
5. **Aikar's flags** — și măsor din nou pauzele GC.

Fiecare pas: **MSPT înainte, MSPT după, aceeași mașină, aceiași 100 de boți.**
