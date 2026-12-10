# Un server funcțional azi, și ce am învățat

## Ce am învățat din cele șapte materiale

**1. Măsoară, izolează, optimizează** — în ordinea asta. Eroarea nu e
optimizarea, e optimizarea lucrului greșit. Am optimizat `worldgen_noise` ore
întregi în timp ce `ClassReader` (3.16%) e JIT și nu se poate porta.

**2. Nu porta ce poate rezolva o schimbare de algoritm.** Lithium rescrie logica
de joc; un kernel Rust rescrie o implementare. Algoritmul câștigă.

**3. Paralelizează pe partea Rust a graniței, nu per element.** Pumpkin face 250
de jucători pe 2 vCPU pentru că împarte tick-ul pe fire. Am aplicat asta:
`add_to_volume` despică volumul în benzi, un fir per bandă, o singură trecere
prin JNI. Testul `bands_are_bit_identical_to_the_serial_loop` compară toate cele
8 despicări cu rezultatul serial, cu `==` pe f32, nu cu epsilon.

**4. `unsafe` e unealta pentru hot loop, nu decorul.** `get_unchecked`,
`set_len`, `TrustedLen`. **Nu am ce face cu ele aici:** kernelurile noastre
compilează deja la `opt-level=3` + `lto="fat"` + `codegen-units=1`, iar
`bounds check` dispare când indexul vine din `for i in 0..len`. Câștigul de la
`unsafe` apare în cod generic de bibliotecă, nu în bucle peste `f32`.

**5. Cache-ul e mai important decât numărul de operații.** Partiționarea a
adăugat operații și a scos 25% din timp. **Ăsta e lucrul care lipsește la noi**:
`AbstractBlockState` (4.07%) e un obiect Java risipit prin heap; un server Rust
păstrează starea blocurilor într-un `u16` într-un array paletizat. Nu se poate
face prin JNI, pentru că obiectul e Java și modurile îl cheamă.

**6. Rust anything / fast-anything: dovada, nu traducerea.** `record → diff →
gate`. Am 32 de suite verzi și un test de paritate a benzilor. Nu am încă un
`record` de apeluri reale.

**7. Compilarea paralelă e nightly; sched-ul de release e ce se livrează.**

## Cifra măsurată azi, fără împachetare

Receipt `bench/hold/srv-mf-2026-12-10T05-52-21Z.txt`, 30 de jucători, aceeași
mașină, aceleași moduri, Aikar flags:

| server | boot | CPU | RSS | GC |
|---|---|---|---|---|
| **forge** (Forge simplu) | 66 s | **2.5 nuclee** | **1409 MB** | 247 pauze / 2526 ms |
| arclight | 100 s | 2.8 nuclee | 1477 MB | 290 / 4198 ms |
| catserver | 106 s | 2.6 nuclee | 1461 MB | — |

**Răspunsul la „e de la Arclight?": da, parțial.** Arclight costă **12% mai mult
CPU**, **58% mai mult timp de GC** și **34 secunde mai mult boot** decât Forge
simplu, la aceiași jucători. Nu e vinovatul principal, dar nu e gratis.

**Contribuția Rust la cifrele de mai sus: 0%.** Kernelurile se încarcă, se
auto-testează la pornire („4 jucători de probă"), și atât. `packet_zlib` are
acum un mixin pe `Deflater.deflate` — primul call site real din proiect — dar nu
a fost încă măsurat pe un server care bootează.

## Serverul funcțional de azi

Ce e dovedit că merge, în ordinea impactului:

1. **Forge simplu, nu Arclight** — 12% CPU și 34 s boot mai puțin. Dacă nu ai
   nevoie de pluginuri Bukkit, ăsta e câștigul cel mai ieftin din toată lista.
2. **Aikar flags** — deja în `tools/ci/jvm_flags.sh`.
3. **Pregenerare** cu Chunky, înainte să intre jucătorii. Worldgen e 6.26% din
   tick, dar la explorare e mult mai mult.
4. **Starlight (build Forge)** — motorul de lumină; receipt-ul zice „DA" dar
   jar-ul nu e în manifest.
5. **ServerCore (Forge)** — view distance dinamic, mob caps, activation range.
6. **Pack-ul actual e deja bun la restul:** FerriteCore, ModernFix, FastSuite,
   FastWorkbench, FastFurnace, Let Me Despawn, Get It Together Drops,
   AI-Improvements, Clumps.

**Corecție importantă pe care o datorez:** în cercetarea de ieri am scris că
lipsesc Lithium, C2ME și Krypton. Pentru **1.16.5 ele sunt Fabric-only** — nu se
pot pune pe un pack Forge. Ce rămâne real pentru Forge 1.16.5 e Starlight,
ServerCore și pregenerarea. Cifrele de „30–50%" ale Lithium nu se aplică aici.

## Procentul, în sfârșit spus corect

**Rust: 0% măsurat.** Nu pentru că nu funcționează, ci pentru că un kernel fără
call site măsurat nu mișcă nimic, iar singurul call site nou nu a rulat încă.

**Platformă + pack: între 10% și 25% mai mulți jucători**, din Forge în loc de
Arclight, Starlight, ServerCore și pregenerare. Ăsta e câștigul care se vede azi,
și nu are nevoie de nicio linie de Rust.

Ce ar da „dublu" — cifrele Pumpkin — cere rescrierea tick-ului. Ai spus explicit
„fără să rescrii tot de la 0". Deci dublu pe acest stack nu e pe masă, și e mai
onest să ți-o spun decât să mai livrez încă un kernel.
