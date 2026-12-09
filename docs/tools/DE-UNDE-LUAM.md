# De unde luam cod (2026-12-09)

Fiecare proiect verificat pe GitHub: licenta citita din API, ce contine citit din arbore.
Nu scriem nimic de la zero. Daca nu e in tabela, nu s-a gasit.

| proiect | licenta | ce are | ce luam | stare |
|---|---|---|---|---|
| **Horizon**<br>[pirut/horizon](https://github.com/pirut/horizon) | MIT | server complet in Rust: 32 crates, world (522 fisiere), protocol, mod-sdk, bots, 924 fisiere de paritate | mod-sdk + exemplul de mod Rust; harness-urile de paritate ca metoda; world/entity ca referinta | DE LUAT |
| **Ferrite**<br>[VoiceLessQ/Ferrite](https://github.com/VoiceLessQ/Ferrite) | MIT | mod Fabric Java+Rust: cramming -65% pe entitati, spatial index, collider skip, redstone 15x | cramming.rs, cramming_jni.rs, CrammingMixin.java, SPATIAL_HASH_REUSE_PLAN.md | DE LUAT - PRIORITATE 1 |
| **fimg api**<br>[ferrumc-rs/ferrumc](https://github.com/ferrumc-rs/ferrumc) | MIT | server Rust vanilla: NBT, anvil, codec retea, fizica, scheduler, 36 crates | adapters/nbt, adapters/anvil, net/crates/codec, physics | DE LUAT |
| **minecraft-server-rust-rewrite**<br>[riyadmondol2006/minecraft-server-rust-rewrite](https://github.com/riyadmondol2006/minecraft-server-rust-rewrite) | Apache-2.0 | chunk gen identic vanilla: 18.980/18.980 chunk-uri; lumina identica; redstone 387/387 | worldgen + lighting + redstone | DE LUAT |
| **simdnbt**<br>[azalea-rs/simdnbt](https://github.com/azalea-rs/simdnbt) | MIT | cel mai rapid NBT din Rust | citire/scriere NBT | DE LUAT |
| **fastnbt**<br>[owengage/fastnbt](https://github.com/owengage/fastnbt) | MIT | NBT alternativ, 287 stele | fallback NBT daca simdnbt nu acopera un caz | DE LUAT |
| **azalea**<br>[azalea-rs/azalea](https://github.com/azalea-rs/azalea) | MIT | client Minecraft in Rust, 842 stele | boti reali pentru teste de gameplay (nu boți care stau pe loc) | DE LUAT |
| **hashbrown**<br>[rust-lang/hashbrown](https://github.com/rust-lang/hashbrown) | Apache-2.0 | SwissTable, cel mai rapid hash map; 3029 stele; actualizat acum 2 zile | orice structura de date; NU mai scriem hash maps de mana | DE LUAT |
| **fast-anything**<br>[EL4CTEO/fast-anything](https://github.com/EL4CTEO/fast-anything) | MIT/Apache-2.0 | metoda: scan, port, verify, enable, bench - o functie pe rand, reversibil | METODA, nu cod | DE FOLOSIT |
| **Pumpkin**<br>[Pumpkin-MC/Pumpkin](https://github.com/Pumpkin-MC/Pumpkin) | GPL-3.0 | server Rust vanilla, 13.231 stele, chunk gen, noise | doar daca proiectul devine GPL; deocamdata referinta | CONDITIONAT |
| **Alternate Current**<br>[SpaceWalkerRS/alternate-current](https://github.com/SpaceWalkerRS/alternate-current) | MIT | redstone pana la 95% mai eficient, adaptat de Ferrite | logica de redstone daca Ferrite nu ajunge | REZERVA |

## Ce NU se poate lua

| proiect | de ce nu |
|---|---|
| Mojang / Minecraft | cod proprietar. Doar protocolul si numele SRG sunt publice |
| moduri platite sau fara licenta | fara licenta = fara drept de copiere |
| cod cu licenta incompatibila (AGPL pur) | ramane in afara proiectului |
