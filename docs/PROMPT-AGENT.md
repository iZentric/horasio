# Prompt pentru un agent care preia proiectul

Scris pentru a fi dat unui agent nou, fara context. Fiecare cifra de aici
a fost masurata in acest repo sau citita dintr-un log de pe hardware-ul
owner-ului. Ce nu e masurat, scrie ca nu e masurat.

---

## Ce e proiectul

Server Minecraft **1.16.5 hibrid** (moduri Forge + pluginuri Bukkit) cu
partile fierbinti mutate in Rust prin JNI. Nu rescrie Minecraft. Nu
rescrie nici hibridul. Inlocuieste bucati, una pe zi, si pastreaza doar
ceea ce e mai rapid decat varianta Java -- masurat, nu presupus.

Owner-ul a ales 1.16.5 intentionat: intra si jucatorii cu hardware slab,
unde 1.17+ cere un OpenGL pe care multi nu-l au.

## Ce s-a dovedit deja, cu numere

**Alegerea hibridului.** 127 de rulari pe aceeasi masina, 100 de boti
mineflayer, aceleasi moduri:
- forge-plain 1671 ms -- dar `BROKE at 100`, a tinut 60 din 100
- **CatServer 1771 ms -- `HELD all 100`**
- oxyhybrid 2153 ms, Arclight 2290 ms

CatServer e cu 6% mai lent decat Forge pur si e singurul care tine 100 de
jucatori. Alte hibrid-uri (Mohist, Magma, Arclight) sunt fie legacy pe
1.16.5, fie instabile pe combinatii reale de moduri.

**Kernel-urile Rust.** Doar unul e dovedit mai rapid:
- `spatial_hash`: Java 12.7704 ms vs Rust 10.1784 ms (**~20% mai rapid**,
  aceleasi 1321 rezultate)
- `long_map`: Rust e **1.24-1.54x mai LENT** decat fastutil. Ramane ca
  paritate, nu ca optimizare. O ipoteza infirmata costa o zi; o ipoteza
  nedumerita costa un an.
- `batch_matches_java_per_player_loop`, `single_player_cases_match_java`,
  `zero_players_is_a_valid_tick` -- teste de echivalenta, nu de viteza

**Profilul serverului** (CatServer, 29 moduri, 0 pluginuri -- deci NU
descrie serverul real):
```
3.54%  NoiseChunkGenerator.func_230352_b_   <- kernel worldgen_noise exista, necablat
3.15%  HashMap.getNode                       <- neoptimizat
2.61%  Math.min
1.95%  VoxelShapeSpliterator.func_234878     <- spatial_hash, singurul cablat+rapid
1.86%  AbstractBlockState.func_204520...
1.68%  LazyArea
1.37%  ServerTickList
1.11%  Long2IntLinkedOpenHashMap.get
```

**Costul punții Bukkit<->Forge: NEMASURAT.** Toate cifrele de mai sus sunt
de pe un server cu ZERO pluginuri. Cand pluginurile ruleaza, fiecare
eveniment e tradus de doua ori. Asta e intrebarea owner-ului
("pluginuri si moduri impreuna consuma mai mult?") si nu are inca un
raspuns in cifre.

## Ce NU s-a dovedit, si de ce nu se face

**Nu retargeta mixin-ul VoxelShapeSweepMixin.** Tinta lui
(`VoxelShapes.func_241457_a_`) nu apare in profil. Hotspotul real e
`VoxelShapeSpliterator.func_234878`, o functie privata dintr-o clasa
interioara -- tinta fragila. A costat saptamani de "nativ activ, zero
chemat".

**Nu cabla `worldgen_noise` pana nu are oracol Java bit-exact.** Are un
singur test (paralel == serial), zero vectori de referinta. Generarea de
lume care difera cu un bit rupe lumi existente.

**Nu adauga unelte de build speculative.** Owner-ul a primit o
recomandare (Blaze + Mr Boxington + huacnlee/cargo) de la un post de pe X.
Verificat aici:
- build-ul Rust al proiectului: **11-49 secunde** (36 crate-uri, release)
- Blaze: 46 issue-uri deschise, compilare incrementala la nivel de functie
  -- pentru un build de 14 secunde, castigul e sub zgomot
- huacnlee/cargo: fork al Cargo, 353 stele -- inlocuieste compilatorul pe
  un proiect care livreaza binarul serverului
- Mr Boxington: 934 stele, curata discul si partajeaza cache intre
  worktree-uri -- **util pentru igiena, nu pentru viteza serverului**

Distinctia care conteaza: uneltele de dezvoltare nu fac serverul mai
rapid. Ele fac dezvoltarea mai rapida. Bugetul de performanta e in alt
loc.

## Arhitectura, asa cum e

```
CatServer 1.16.5 (Forge + Bukkit)
  |
  +-- mods/oxihybrid-core/ (Java, 5 mixin-uri + hook-uri)
  |     |
  |     +-- org.oxihybrid.jni.NativeLoader  -- singurul punct de intrare
  |           |
  |           +-- cdylib Rust (native/) -- kernel-uri pure, fara alocari
  |
  +-- plugins/ (Bukkit, 13 pe serverul live)
```

Reguli care nu se incalca:
- Kernel-ul Rust e **pur**: primeste primitive si buffere, nu atinge
  obiecte Java. Un `JNIEnv` tinut peste un tick e un crash care apare
  peste trei zile.
- Pin-urile pe `GetPrimitiveArrayCritical` sunt interzise in sloturile
  critice 222/223 -- un test le prinde (`verify_arg_counts.py`,
  `stove_so_probe.c`).
- Orice kernel nou are nevoie de un **test de echivalenta** cu varianta
  Java inainte de unul de viteza. `long_map` a fost mai lent si a fost
  scos din productie exact asa.

## Ce urmeaza, in ordine de valoare

1. **Masura costul puntii.** A/B pe acelasi jar: cu `plugins/`, fara.
   Alt port (25599), lumea live neatinsa. Cifra nu exista in proiect.
2. **Cablaza `hashmap.getNode`** (3.15%) -- al doilea hotspot, fara
   oracol complicat: e o structura de date, nu generare de lume.
3. **Soak de 24h cu jucatori.** `bench/history/runs.tsv` e gol. Fara el,
   "creste performanta pe zi" nu are baza de comparatie.
4. **Abia apoi** `worldgen_noise`, si numai cu vectori de referinta.

## Cum se lucreaza aici

- Orice cifra vine dintr-un log din `bench/live/`. Cifrele locale
  imbatranesc; adevarul e in CI, pe hardware-ul owner-ului.
- Cand un pas esueaza, **motivul se scrie intr-un fisier din repo**
  (`BUILD-FAILED.md`, `WHY-NOT-DONE.md`), nu doar in log. `gh run view
  --log` a dat gol de patru ori pe repo-ul asta.
- Un contor numara **ce a ajuns**, nu ce s-a incercat. Prima versiune a
  raportat "14 pluginuri" in timp ce serverul raporta "Loaded 0".
- `*.jar` e in `.gitignore`, cu o exceptie pentru pluginurile de server.
  Orice lucru de care depinde un build trebuie sa fie in git sau sa aiba
  un URL cu hash. A fost greseala repetata de doua ori.
- Nu se pune nimic live pana nu se vede in log ca functioneaza.
