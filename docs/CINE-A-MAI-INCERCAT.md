# Cine a mai încercat ce încercăm noi

Cercetare făcută în decembrie 2026. Întrebarea era simplă și e cea corectă:
**a mai făcut cineva asta, și ce a învățat?** Răspunsul e „da, de trei ori, în
trei feluri diferite", și fiecare fel spune ceva despre ce facem noi.

---

## 1. Rescriere completă în Rust — Pumpkin

[Pumpkin](https://docs.pumpkinmc.org/) e cel mai serios efort: 28 de luni de
dezvoltare, beta public din august 2026, server scris de la zero în Rust.

**Cifrele lor** (propriile măsurători, MC 26.3):

| | Pumpkin | Paper | Folia |
|---|---|---|---|
| Boot la rece | **9,6–12,9 ms** | 3.707–4.905 ms | 3.707–4.905 ms |
| RAM la idle | **60 MiB** | 2,4–4,4 GiB | 10,8–11,7 GiB (Aikar 10G) |
| 250 jucători, 2 vCPU | **20,0 TPS** | sub 16 TPS | sub 16 TPS |
| 8 regiuni, 600 jucători | **2,05 GiB** | 100 jucători, 11,26 GiB | — |

**Dar**, și e un „dar" pe care ei înșiși îl scriu:

- **72% din itemii urmăriți** implementați; entitățile la **31%**
- **pistoanele sunt rupte** (marcate așa de maintaineri), dispenserele lipsesc
- pluginurile Bukkit **nu rulează** — au API propriu, pluginuri WASM
- pagina lor de benchmark **spune singură că comparația e nedreaptă**, pentru că
  Pumpkin implementează mai puține mecanici
- testul a folosit **jucători nemișcați și 8 chunk-uri încărcate**
- 1.0 nu are dată; Alpha 1 nu fusese tăiat

**Lecția pentru noi:** rescrierea dă cifre spectaculoase pe un server care nu
joacă încă Minecraft complet. Și durează 28 de luni și încă nu s-a terminat.

## 2. Accelerare nativă într-un fork Paper — paper-mc-native-engine

[xxvw/paper-mc-native-engine](https://github.com/xxvw/paper-mc-native-engine) e
**cel mai apropiat lucru de ce facem noi**, și e aproape identic ca metodă:

> „A minimal Paper fork for measured, opt-in C11/JNI chunk acceleration while
> preserving the generated-world semantics of the pinned, unmodified Paper."

Adică: fork Paper, accelerare C11/JNI pe **chunk generation**, opt-in, cu
baseline Java păstrat ca fallback. Exact arhitectura noastră (Java + kernel
nativ + fallback), doar că pe chunk generation în loc de collision sweeps.

**Starea lor, citată din README:**

- 0 stele, 0 forks, ultimul commit octombrie 2026
- „Phase 0 local acceptance passed"
- **„No performance improvement is claimed."**
- „A compiled JAR is not a qualified release."

**Lecția:** cineva cu aceeași idee a ajuns la faza de infrastructură — lock de
upstream, teste diferențiale, șase platforme — și **încă nu a publicat o cifră de
performanță**. Asta ne spune ce costă partea grea: nu kernelul, ci dovada.

## 3. Mixin pe Paper fără fork — PaperMixin

[AzisabaNetwork/PaperMixin](https://github.com/AzisabaNetwork/PaperMixin):
mixin-uri pe server Paper, fără să fork-ezi serverul. Exact mecanismul nostru de
Mixin — și documentează o constrângere pe care noi am lovit-o:

> „You'll need **JetBrains Runtime**... Other Java Runtime environments do not
> allow adding or removing methods. However, JetBrains Runtime allows it."
>
> Necesită `-XX:+AllowEnhancedClassRedefinition`.

**Lecția:** mixin-urile care doar modifică metode merg pe orice JVM; cele care
**adaugă** metode cer JetBrains Runtime. Nu e cazul nostru (nu adăugăm metode pe
clase vanilla), dar explică de ce unele lucruri care „ar trebui să meargă" nu merg
pe un JDK obișnuit.

## 4. Alte servere Rust — context

| Proiect | Ce e | Stare |
|---|---|---|
| [Valence](https://github.com/valence-rs/valence) | framework pe Bevy ECS, model Minestom | 3.277 stele, „early", ultimul commit iunie 2026 |
| FerrumC | server Rust, clean-room | 1.21.8, protocol 772, fără metodologie publicată |

---

# Verdictul: ce înseamnă asta pentru noi

## Unde suntem singuri

**Nimeni nu a publicat un A/B dovedit pentru un kernel nativ într-un server
Minecraft care păstrează tot restul** — adică exact ce avem noi:

- 13 kerneluri + host, 8.446 linii Rust, 170 teste
- A/B: **69,2 s vs 169,1 s**, heap **993,7 MB vs 2.394,0 MB**
- modul care rulează pe server real, cu fallback Java la fiecare apel

Ceilalți trei au ales: rescriere (Pumpkin), fork (mcne), sau mixin (PaperMixin).
Noi am ales **mod peste serverul existent, cu dovadă**. Asta e poziția cea mai
puțin populată și cea mai greu de copiat.

## Unde suntem în urmă — și e onest să spunem

| Ce are Pumpkin | Ce avem noi |
|---|---|
| 400–700 jucători pe un singur proces | nelivrat — soak-ul n-a rulat niciodată |
| 60 MiB la idle | nimic măsurat la idle |
| 0,1% CPU la idle | nimic măsurat |
| 28 de luni de dezvoltare | câteva săptămâni |

Cifrele lor sunt pe un server incomplet. Ale noastre sunt pe un server complet,
dar cu **un singur kernel activ** și fără soak.

## Avertismentul tehnic pe care trebuie să-l știm

Cifrele JMH pentru apeluri native (surse: zakgof/java-native-benchmark, Glavo,
Minborg):

| Cale | Cost | Față de apel Java |
|---|---|---|
| Apel Java→Java | **~0,8 ns** | 1× |
| FFM / Panama (`critical`) | ~4,5–12,5 ns | **5,6×** |
| JNI tradițional | **~14,2–17,5 ns** | **~17,7×** |

**Un kernel care economisește mai puțin de ~14 ns per apel e mai lent decât
Java pur.** Asta e regula care decide ce merită mutat în Rust și ce nu, și e
motivul pentru care 8 din 13 kerneluri nu rulează pe server: nu din lene, ci
pentru că apelul ar costa mai mult decât munca.

---

# Ce merită copiat, concret

1. **De la mcne: „No performance improvement is claimed."** Onestitatea asta
   într-un README de fork e mai valoroasă decât o cifră. Noi o avem deja în
   `PARITY-RUST.md` la secțiunea soak.

2. **De la Pumpkin: benchmark-ul care își declară propria nedreptate.** Pagina
   lor de benchmark spune că e nedreaptă. A noastră trebuie să spună la fel când
   e cazul — și acum, cu soak-ul cu două brațe, poate.

3. **De la PaperMixin:** dacă vreodată un mixin are nevoie să **adauge** metode
   (nu doar să modifice), e nevoie de JetBrains Runtime, nu de JDK normal.

4. **Nimic de la FerrumC.** Nu publică metodologie. O cifră fără metodă nu e o
   dovadă.

## Concluzia într-o propoziție

Am ales singura cale care **nu necesită rescrierea jocului** și **produce o
dovadă comparabilă** — dar dovada aia e exact partea pe care n-am terminat-o, și
e aceeași parte la care mcne s-a oprit. Următorul pas nu e mai mult Rust; e un
soak care rulează.
