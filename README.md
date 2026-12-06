# OxiHybrid — server hibrid Minecraft 1.16.5 (Forge + Bukkit), cu nuclee Rust

> **Începe aici: [`HANDOFF.md`](HANDOFF.md)** — ce face agentul, în ordine, cu date verificate prin API.
> Restul documentelor din `docs/` explică *de ce*; acela spune *ce* și *în ce ordine*.
>
> **Cum se scrie în repo: [`AGENTS.md`](AGENTS.md)** — regulile de comunicare (preluate din caveman, Apache-2.0) și cele cinci reguli de proiect care bat stilul.
>
> **„Cât ar lua?": [`docs/CAT-TIMP-AR-LUA.md`](docs/CAT-TIMP-AR-LUA.md)** — estimări cu baza fiecărei cifre: 2–4 săptămâni până la primul MSPT, 4–8 luni pentru jumătate din tick.
>
> **„De ce nu tot serverul în Rust?": [`docs/TOT-RUST-PUR.md`](docs/TOT-RUST-PUR.md)** — ce poate pleca din Java, ce nu poate niciodată, și de ce „Rust pur cu moduri Forge" nu există.
>
> **Unde merge proiectul și ce s-a optimizat până acum, cu cifre: [`docs/UNDE-MERGE-PROIECTUL.md`](docs/UNDE-MERGE-PROIECTUL.md)** — fiecare număr cu comanda care l-a produs, și un tabel separat cu ce e încă nemăsurat.


**Ce e:** un server Minecraft 1.16.5 al nostru care rulează **simultan moduri Forge și pluginuri Bukkit**. Java rămâne gazda. Doar părțile lente, dovedite prin profilare, trec în Rust prin JNI, fiecare cu comutator și fallback în Java.

**Regula care nu se încalcă:** un jucător cu client Forge 1.16.5 normal și moduri normale intră fără să instaleze nimic. Rust nu schimbă protocolul, registrele, ID-urile de bloc/item, handshake-ul. Doar calculul de pe server.

---

## Verdict pe versiune: **1.16.5** (ales, nu presupus)

Trei motive, toate verificabile:

1. **PC-urile slabe rămân în joc.** 1.17+ cere OpenGL 3.2. Sub asta, jucătorul nu mai poate intra deloc. E singurul argument care nu are contraargument.
2. **Modul tău de test există pe ea.** `Farmer's Delight` are branch `1.16.5` activ, MIT, `forge_version=36.1.0`, `mappings parchment 2021.10.17-1.16.5`.
3. **Pluginul de test există și e cel mai folosit.** `EssentialsX 2.22.0`, activ.

Ce **nu** e pe 1.16.5 și de ce nu contează: modurile Horizon (`.hnmod`) sunt Rust compile-time, alt engine. Nu intră aici, indiferent de versiune.

---

## Baza: Tenet (fostul Mohist) sau CatServer

| | Tenet | CatServer |
|---|---|---|
| Repo | `TiangongCraft/Tenet` (redirect de la `MohistMC/Mohist`) | `Luohuayu/CatServer` |
| Licență | GPL-3.0 | LGPL-3.0 |
| Branch 1.16.5 | ✅ ultimul commit nov. 2025 | ✅ `default_branch` |
| Forge | 36.2.42 | 36.x |
| Note | are fix pentru Mixin de mod (`Fix radon mod mixin`) | patch-uri de tick loop din Paper |

**Alegem după test, nu după reputație.** Vezi `docs/MATRIX.md`.

---

## Structura repo-ului

```
docs/
  OxiHybrid-MASTER-PROMPT.md   ← promptul complet pentru agent
  CE-AM-GASIT.md               ← ce există deja în conturile tale (Horizon etc.)
  MATRIX.md                    ← bake-off bază, cu rezultate
  HOTPATHS.md                  ← ce e lent, măsurat
  COMPAT.md                    ← fiecare mod/plugin: merge / nu merge / cu patch
  DECISIONS.md                 ← fiecare decizie cu dată și dovadă
test-mods/
  farmers-delight/MANIFEST.md  ← modul de test: sursă, licență, build, țăinte
  essentialsx/MANIFEST.md      ← pluginul de test
nativ/                         ← viitorul crate Rust (JNI)
fence/                         ← harness-ul de paritate Java↔Rust
bench/results/                 ← CSV-uri brute, pe dată
scripts/                       ← build, fetch, apply-patches
```

---

## Starea reală, fără înfrumusețare

| Ce | Stare |
|---|---|
| Documentul de prompt | ✅ gata (16 secțiuni) |
| Versiune aleasă, cu dovezi | ✅ 1.16.5 |
| Mod + plugin de test identificate | ✅ Farmer's Delight + EssentialsX |
| Schelet repo | ✅ acum |
| **Baza construită din sursă** | ❌ nu încă — necesită JDK 11 + Gradle |
| **Server care bootează** | ❌ nu încă |
| **Kernel Rust** | ❌ nu încă — trebuie profil întâi |

**De ce nu mai mult de la mine, din sandbox:** nu am Java, Rust, Docker sau Gradle. Am verificat, nu presupun. Compilarea, rularea și testarea se fac pe mașina ta sau în GitHub Actions. Eu scriu cod, documentație, scripturi și deschid PR-uri.

---

## Primul pas concret (pe mașina ta)

```bash
git clone --branch 1.16.5 https://github.com/vectorwing/FarmersDelight
cd FarmersDelight && ./gradlew build
```
Dacă iese `farmersdelight-1.16.5-0.6.0.jar`, avem modul de test. Dacă nu, avem primul bug real de rezolvat — și e mai util decât orice promisiune.

---

## Ce urmează, în ordine

1. Construiește Tenet 1.16.5 și CatServer 1.16.5 din sursă. Bootează fiecare.
2. Pune Farmer's Delight + EssentialsX. Verifică că încarcă.
3. Harness de boți (mineflayer) + profilare cu spark. Măsoară, nu ghici.
4. Abia apoi: primul kernel Rust, cu oracol de paritate.

Nimic nu trece la Rust înainte să existe un profil care arată că merită.

---

## Stare live

Pagina publică de status: **https://oxihybrid-status.vercel.app**

Arată lanțul de 7 pași cu starea reală, kernel-urile candidate cu paritatea lor
(acum 0/0) și ce nu promite proiectul. Nu conține nume de moduri inventate și
niciun TPS pe care nu l-am măsurat.

Unde stau datele, pe scurt — detalii în `docs/CONNECTORS.md`:

| Ce | Unde |
|---|---|
| muncă, criterii de acceptare | Linear, echipa `EvoKode`, proiect `OxiHybrid` |
| numere per soak, paritate per kernel | Supabase `evo-relay` (`oxihybrid_runs`, `oxihybrid_kernels`) |
| matricea de compatibilitate | Google Sheets |
| documentația narativă | Notion |
| anunțuri pentru jucători | WordPress `zentric4.wordpress.com` |

---

## Stare curentă: schelet dovedit, build nedovedit

Ce funcționează **acum**, verificabil cu `./scripts/verify-all.sh`:

- contractul de paritate al kernel-ului de coliziune — 18 cazuri, brute-force == hashed, ordine identică
- așteptările din testele Java — verificate independent contra modelului
- măsurătoarea care a schimbat designul — celule per-axă vs cub, în `bench/results/`

Ce **nu** s-a putut verifica, pentru că mediul de lucru nu are JDK, Gradle sau Rust:

- `cargo build`, `cargo test` — codul Rust e scris, necompilat
- `gradle test` — testele Java sunt scrise, nerulate
- boot de server, profil spark, soak, MSPT/TPS — niciun număr

Raportul complet, cu tot ce a eșuat: `docs/REPORT.md`. Decizia de bază cu dovezi din API: `docs/DECISION.md`.

> Proiect neafiliat și neaprobat de Mojang sau Microsoft. Nu se distribuie jar de server; `scripts/build` descarcă jar-ul oficial la build.
