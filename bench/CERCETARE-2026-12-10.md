# Ce am găsit pe Reddit și GitHub — și de ce schimbă planul

Cercetare făcută pe 2026-12-10, după ce am primit cele trei videoclipuri.
Nu e rezumat de tutorial. E ce spun oamenii care au măsurat.

---

## 1. Pumpkin: 250 de jucători pe 2 vCPU, 700 pe 8 vCPU, 20 TPS

[Benchmarks Pumpkin](https://docs.pumpkinmc.org/about/benchmarks), versiunea 26.3:

| | Pumpkin | Paper | Folia |
|---|---|---|---|
| boot | **12.9 ms** | 4,650 ms | 4,905 ms |
| RAM la idle | **60 MiB** | 1,589–2,457 MiB | 1,614–1,859 MiB |
| 400–700 jucători | **1.38–1.74 GiB** | 2.4–4.4 GiB | 10.8–11.7 GiB (Aikar 10G) |
| MSPT la 50 jucători | **2.31 ms** | 10.18 ms | 10.45 ms |
| capacitate, 1 regiune | **250 pe 2 vCPU** | 150 | 150 |

**Cum au ajuns acolo:** „parallelizes player movement broadcasting, packet
encoding, entity tracker updates, chunk ticks, and disjoint **Entity Islands**
across Rayon worker threads".

Toate cele patru lucruri pe care le-am scris în Rust ca apeluri per-element
(broadcast poziții, encoding pachete, tracker, chunk ticks) sunt exact ce
paralelizează ei. Diferența: ei au rescris tick-ul ca să poată, eu am pus JNI
peste el.

**Capcana, din aceleași date:** la 100 de boți, Horizon (scris de la zero, face
toată simularea vanilla) are tick-ul la jumătate față de Pumpkin — 82.0 vs 156.6
MSPT — pentru că Pumpkin implementează 72% din propriul checklist vanilla și e
„slab la entități" (31%). **Un server Rust mai rapid cu mecanici lipsă nu e
aceeași comparație.**

---

## 2. Partea de care nimeni nu vorbește la `swap_remove`: ordinea e comportament

Videoclipul promovează `swap_remove` (7.000× mai rapid). Are dreptate, și e
inutilizabil aici.

Tick-ul nostru iterează liste de entități, secțiuni de chunk și actualizări de
fluid. **Ordinea iterației e observabilă**: cine se ciocnește primul, ce explozie
atinge ce, ce redstone se propagă înaintea cui. Minecraft nu promite ordinea în
documentație, dar fiecare farm de pe serverul ownerului depinde de ea.

`swap_remove` pe o listă de entități ar fi 7.000× mai rapid și ar strica fiecare
farm construită în ultimii trei ani. **Regula mea:** swap_remove e permis doar pe
structuri a căror ordine nu iese niciodată din kernel — un buffer temporar, un
scratch. Niciodată pe ceva ce devine un pachet.

Asta e diferența dintre micro-benchmark și server de producție, și de asta
„7.000×" nu s-a tradus în niciun procent.

---

## 3. Locul unde Rust chiar nu poate intra: pe HotSpot, cu moduri

`jdk.internal.misc.Unsafe`, `sun.misc.Unsafe`, `jdk.internal.*` și utilitarele
HotSpot sunt **opace pentru bytecode-ul instrumentat de spark**; nu au entry
points JNI. Un kernel Rust nu poate fi chemat din ele pentru că nu există de unde
să chemi. Plus: la `-Xcomp`/tiered, metodele fierbinți sunt **inlined** — nu mai
există un call site pe care să pui un `@Redirect`.

Aici e teorema: **cu cât o metodă e mai fierbinte, cu atât e mai probabilă
inlined, deci cu atât e mai puțin cablabilă.** Top 6 al profilului nostru
(`AbstractBlockState` 4.07, `HashMap.getNode` 2.36, `Math.min` 1.98,
`ClassReader` 3.16) e exact acea zonă.

---

## 4. Partea pe care am ratat-o complet: pack-ul are deja modurile greșite

Am citit `bench/lineup/2026-12-10/manifest-cuantic.json`. 36 de jar-uri. Ce e
înăuntru ca „optimizare":

```
AI-Improvements, Clumps, FastFurnace, FastSuite, FastWorkbench, Ksyxis,
getittogetherdrops, lazydfu, letmedespawn, memoryleakfix, ferritecore,
modernfix, modernlife, Placebo, bwncr, smoothchunk, spark
```

**Ce NU e acolo** — și fiecare e citat mai jos:

| mod | ce face | de ce contează aici |
|---|---|---|
| **Lithium** | rescrie AI, physics, block ticking: „**30–50% faster game logic**" | nu e în pack, deloc |
| **C2ME** | paralelizează chunk loading + worldgen: „**up to 70% faster**" | nu e în pack; worldgen e 6.26% din tick-ul nostru |
| **Krypton** | stack de rețea: „**up to 40% less CPU** from networking" | nu e în pack; avem antrenat un compresor pentru 1.56% |
| **Starlight** | motor de lumină rescris | receipt-ul zice „Starlight: DA", dar jar-ul nu e în manifest |
| **ServerCore** | mob caps, activation range, view distance dinamic | nu e în pack |
| **Alternate Current** | redstone „up to 95% more efficient" | nu e în pack |

Un singur mod din lista de sus — **Lithium la 30–50% pe logica de joc** — e mai
mult decât tot ce poate da un kernel Rust pe profilul nostru, fiindcă Lithium
rescrie *algoritmul*, nu *implementarea*.

**Și e exact ce spune fast-anything:** nu rescrie în Rust ce poți face mai bine
cu o schimbare de algoritm. Noi am scris 10.854 de linii de Rust ca să atacăm
6.26% (worldgen), în timp ce pack-ul nu are niciunul dintre cele șase moduri care
atacă aceleași procente cu mai puțin efort și mai puțin risc.

---

## 5. Ce spune fast-anything, aplicat corect

Metoda: `scan` → `port` → `verify` (500 apeluri reale, al 5-lea ținut deoparte)
→ `enable` → `bench`.

Nu e „scrie tot în Rust". E **„profilează, portează doar ce e peste 2% self time
și se poate muta, dovedește pe apeluri reale, abordează abia apoi"**.

Ce am făcut noi: am scris 11 kerneluri, 0 call site-uri reale, 0 porturi
verificate. Ordinea corectă, din profilul nostru:

1. `packet_zlib` — 1.93× măsurat, acum cablat pe `Deflater.deflate` — **primul
   call site real din proiect**
2. `worldgen_noise` — 6.26% din tick, dar netestat față de vanilla; cere paritate
   bit-cu-bit înainte de orice
3. Restul: **nu**. `Math.min` e o instrucțiune, `ClassReader` e JIT-ul Forge,
   `AbstractBlockState` e un obiect Java pe care modurile îl cheamă.

---

## Concluzia, fără împachetare

**Un hibrid JNI peste HotSpot are un plafon, și plafonul e mic.** Nu pentru că
Rust e lent, ci pentru că metodele fierbinți sunt inlined, obiectele sunt Java, iar
un call site JNI per element costă mai mult decât elementul.

Pumpkin nu e rapid pentru că e Rust. E rapid pentru că **posedă tick-ul** și îl
poate împărți pe fire. Noi nu posedăm tick-ul — Arclight + Forge + 10 moduri îl
posedă — și de asta fiecare kernel al nostru rămâne în afara lui.

Ce e realist pentru „dublu":

- **50–200% mai mulți jucători** prin pack-ul corect: Lithium + C2ME + Krypton +
  ServerCore + Starlight, plus pregenerare. Ăsta e câștigul care se vede azi.
- **Rust pe deasupra**, doar unde are un call site real: compresie (`packet_zlib`,
  cablat) și worldgen **dacă** trece paritatea.
- **Rescrierea tick-ului** e singura cale spre cifrele Pumpkin, și aia nu e hibrid
  — e server nou. Ownerul a spus „fără să rescrii tot de la 0", deci nu e pe masă.

Am pierdut timpul pentru că am construit piese înainte să întreb unde se leagă.
Research-ul de azi e prima dată când răspunsul vine din ce au măsurat alții, nu
din ce mi s-a părut mie că ar trebui să funcționeze.
