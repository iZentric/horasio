# OxiHybrid — un server de rol 1.16.5 care duce orașul, cu nuclee Rust

**Ce vrem:** un server unde intră 100+ jucători pe un oraș de rol — mașini, arme,
mobilă, Pizzaland, voicechat — **cu modurile și pluginurile noastre neatinse**, și
care **nu mai are lag** pentru că părțile lente ale motorului sunt scrise în Rust.

**Ce nu vrem:** un server nou. Un rewrite. Să cerem jucătorilor să instaleze ceva.
Să trecem pe altă versiune. Să punem moduri de performanță de la alții.

---

## De ce există

Am tăiat deja tot ce se taie. `spawn`, view distance, entități — la minim. Și tot
lagă. Asta nu e o problemă de setări, e o problemă de motor.

Deci nu mai reglăm. **Mutăm calculul.** Java rămâne gazda — Forge, Bukkit, modurile,
pluginurile, tot ce ține de joc. Rust preia bucățile pe care profilul le arată
fierbinți, prin JNI, fiecare cu comutator și cu fallback în Java.

Regula care nu se încalcă: **un jucător cu client Forge 1.16.5 normal intră fără să
instaleze nimic.** Rust nu atinge protocolul, registrele, ID-urile de bloc, handshake-ul.
Doar calculul de pe server.

## Verdict pe versiune: **1.16.5**. Nu ne mutăm niciodată.

| motiv | de ce |
|---|---|
| **PC-urile slabe rămân în joc** | 1.17+ cere OpenGL 3.2. Sub asta, jucătorul nu poate intra deloc. |
| **Modurile noastre sunt pe ea** | Farmer's Delight 1.16.5, MIT, branch activ. |
| **Pluginul de test e cel mai folosit** | EssentialsX 2.22.0, activ. |

---

## Ce e măsurat, nu promis

Regula proiectului: **ce nu bate vanilla stă oprit.** Ferrite a stabilit-o întâi.

| kernel | Java | Rust | verdict |
|---|---|---|---|
| `spatial_hash` (2048 entități) | 7.26 ms | 7.26 ms | **1.02× — nu se pune pe tick** |
| `long_map` (2M citiri) | 37.7 ms | 43.1 ms | **0.88× — nu se pune pe tick** |
| `afk_idle` (200 jucători) | — | — | legat la EssentialsX, în măsurare |
| `packet_zlib` | — | — | compresie fără nicio alocare, în măsurare |

Cele două care nu bat sunt scrise ca atare, nu ascunse. Ferrite a spus-o primul:
dacă nu bate vanilla, stă oprit și se notează de ce.

## Ce e gata

- **10 kernel-uri Rust** (al 11-lea e `host`, fără cod de test)
- **10 rulere paralele**, unul per kernel
- **`cargo test --workspace`**: era `exit 101` (un `use` lipsă), reparat pe 9 decembrie
- **patch EssentialsX** care mută decizia AFK în Rust, prin `ServiceLoader`
- **`verify_jni_names`**: fiecare metodă `native` Java are simbol exportat în Rust
- **`packet_zlib`**: compresie cu zlib-rs în buffere directe — **zero obiecte în GC**
- **24/24 workflow-uri** își supraveghează propriile inputuri

## Ce lipsește, spus direct

**Un kernel nu a rulat încă pe un server real.** Nu „a rulat puțin" — zero. Modul
se construiește, dar pașii care îl pun în `mods/` și îl bootează pica pe un build.
Verificatorul nostru o spune singur, pe nume:

```
verify_kernels_in_path.py:
  X no 'OxiHybrid backend:' line at all
```

Când linia aceea apare într-o recepție, proiectul a trecut de la „cod scris" la
„cod care rulează". **Ăsta e singurul lucru care mai contează acum.**

---

## Cum arată un succes

1. Serverul bootează cu cele 29 de moduri și ține 100 de jucători pe oraș.
2. `OxiHybrid backend: native` apare în log — și un kernel chiar e apelat.
3. MSPT scade față de același server fără modul, în aceeași celulă.
4. Jucătorul nu a instalat nimic. Modurile și pluginurile au mers.

Până la 1, restul e pregătire.

---

## Documentele, dacă vrei detaliu

- [`docs/REGULA.md`](docs/REGULA.md) — cele 7 reguli care bat orice altceva
- [`docs/SCOP.md`](docs/SCOP.md) — ce poate pleca din Java, ce nu poate niciodată
- [`docs/TABEL-RUST-VS-JAVA.md`](docs/TABEL-RUST-VS-JAVA.md) — măsurători, cu GC
- [`docs/CONTRIBUTORI.md`](docs/CONTRIBUTORI.md) — ce s-a reparat la istoricul git
- [`HANDOFF.md`](HANDOFF.md) — unde e treaba acum, în ordine
