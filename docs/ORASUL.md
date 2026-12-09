# De ce orașul tău are lag și după ce tai spawn și view distance

Owner-ul a pus întrebarea corectă: serverele RP taie spawn-ul mobilor, pun view
distance la minim, și **tot au lag**. Dacă au tăiat tot, ce mai rămâne?

Răspunsul: **orașul.** Și orașul nu se taie.

---

## Ce au tăiat, și cât valorează

Tăierea spawn-ului și a view distance atacă două categorii din profil:

| categorie | % din tick | ce taie tăierea |
|---|---|---|
| entități | **2.0%** | o parte — mobii care nu se mai spawn-ează |
| rețea | **1.8%** | o parte — jucătorii nu mai primesc entități îndepărtate |

**Sub 4% din tick.** Restul de 36%+ rămâne neatins, pentru că nu depinde de
mobi sau de distanță.

---

## Ce rămâne, și de ce nu scade

### 1. Block entities — mobilă, uși, mașini parcate, redstone

Fiecare bloc care are stare (furniture, cufere, cuptoare, semne, mașini) are un
`TileEntity` care primește `tick()` de 20 de ori pe secundă, **cât timp e
încărcat**. View distance nu ajută: dacă orașul e încărcat, tickuiește.

Un oraș RP are **mii** de astfel de blocuri. Nu pentru că modurile sunt prost
făcute — pentru că așa funcționează Minecraft 1.16.5.

### 2. getBlockState — 5.5% în profilul nostru, probabil mai mult în oraș

Fiecare citire de bloc trece prin `World.getBlockState` → chunk → secțiune →
paletă → obiect `AbstractBlockState`. Într-un oraș dens, numărul de citiri
crește cu densitatea. **Nu se poate muta în Rust** (graful de obiecte e al
Javăi), dar se poate **reduce numărul de citiri**.

### 3. Chunk tick — 4.6%

Random ticks, block ticks programate, fluid ticks. Orașul are redstone, uși,
mașini care se mișcă. Toate cer tick-uri programate.

### 4. Pluginurile — invizibile în profilul nostru

Fiecare eveniment (mișcare, plasare bloc, deschidere de ușă, chat) trece prin
lista de listeneri ai pluginurilor. WorldGuard verifică regiuni per mișcare.
EssentialsX verifică permisiuni. **Asta nu apare deloc în `HOTSPOTS.csv`.**

Categoriile din profil sunt: `collection, worldgen, chunk, blockread, entity,
net, jit, math, physics`. **Zero rânduri de block entities. Zero de pluginuri.**

---

## De ce profilul nostru nu vede problema ta

Profilul a fost făcut pe **60 de boți într-un vid**, nu pe orașul tău. Vid =
fără mobilă, fără pluginuri active, fără densitate.

Deci: **cea mai mare parte din ce arde la tine nu e în tabelul nostru.** Orice
optimizare bazată pe tabelul actual e ghicit — exact ce fac ceilalți, de aceea
au lag și după tăieri.

---

## Ce facem

### Pasul 1: măsurăm orașul real

**spark** (mod gratuit, Forge 1.16.5). Se pune în `mods/`, se pornește serverul,
se rulează 30 de secunde cu jucătorii în oraș:

```
/spark profiler start --timeout 30
```

Rezultatul e un link. Fișierul spune exact ce arde, în orașul tău, cu modurile
tale, cu pluginurile tale. **Fără el, tot ce urmează e presupunere.**

### Pasul 2: tăiem ce iese din profil

| ce iese | ce facem |
|---|---|
| block entities | tranziție batch în Rust — un apel per tick, nu per bloc |
| getBlockState | nu se mută; reducem numărul de apeluri |
| chunk tick | DAG de tick-uri programate (Pumpkin) |
| pluginuri | cache în Rust pentru verificări repetate (regiuni, permisiuni) |
| alocări | buffere refolosite — GC-ul nu mai are ce strânge |

### Pasul 3: măsurăm din nou, aceeași celulă

Nu „pare mai bine". **Același oraș, aceiași jucători, același spark, două
profiluri.** Diferența e răspunsul.

---

## Concluzia, fără înfrumusețare

Serverele RP au lag după tăieri pentru că **tăierea atinge 4% din tick**. Restul
e orașul, iar orașul e tot ce vrei tu să existe.

Nu se rezolvă tăind mai mult. Se rezolvă **mutând în Rust exact ce arde în
oraș** — și pentru asta trebuie să știm ce arde, nu să ghicim.
