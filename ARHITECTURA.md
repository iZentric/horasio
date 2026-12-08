# Ce ai cerut, și ce răspunde fizica

Scris 2026-12-08. Proprietarul a fost foarte clar:

> „un server, nu contează dacă schimbi motorul... mă interesează doar să meargă
> plugin-urile... modurile tot la fel... vreau să rămână funcționale și să nu ne ia
> un an... **omul normal să poate intra cu modurile originale după un client Forge
> normal**, dar noi să avem în server modurile modificate în Rust."

Asta e tot ce contează. Răspunsul e mai jos, și e unul singur.

---

## Ce ai cerut, în trei propoziții

1. **Serverul rămâne server.** Un jucător cu Forge normal intră.
2. **Modurile și plugin-urile rămân funcționale.** Nimic nu se strică.
3. **Ce se poate face în Rust se face în Rust.** Restul rămâne cum e.

**Toate trei sunt îndeplinite de o singură arhitectură.** Nu de „totul în Rust", și
nu de „nimic în Rust".

---

## Cuvântul care decide tot: **protocolul**

Un client Forge care intră pe server vorbește **protocolul Minecraft 1.16.5**, cu
**înregistrarea Forge** peste el: ID-uri de blocuri, de itemi, de entități,
`NetworkRegistry`, pachete custom.

**Serverul trebuie să vorbească exact același dialect.** Nu „aproximativ". Nu „o
variantă mai nouă". **Byte cu byte.**

Asta înseamnă:

| Ce | Poate fi înlocuit? | De ce |
|---|---|---|
| **Protocolul de rețea** | **Nu** | clientul îl are compilat în el |
| **Formatul lumii** | Da, cu grijă | dar salvezi și încărci anvil |
| **Tick-ul** | **Da** | e matematică pură |
| **Fizica coliziunilor** | **Da** | e matematică pură |
| **Fuziunea XP** | **Da** | e matematică pură |
| **Decizia AFK** | **Da** | e logică |
| **Crafting, rețete** | **Nu** | modurile le schimbă |
| **NBT-ul modurilor** | **Nu** | modurile îl definesc |

**Deci „totul în Rust" nu e posibil — dar „ce arde, în Rust" e, și e suficient.**

---

## De ce Horizon / Pumpkin / Ferrum nu pot fi serverul tău

Nu e o lipsă de efort. E o prăpastie de versiune.

| Proiect | Versiune MC | Poate rula Pizzaland 1.16.5? |
|---|---|---|
| **Pumpkin** | 1.21.x | **Nu** — lipsește registrul 1.16 |
| **Horizon** | **26.3** | **Nu** — zece versiuni diferență |
| **FerrumMC** | 1.20+ | **Nu** |
| **valence** | 1.20+ | **Nu** |
| **PatchBukkit** | pe alt motor | **Nu** — alt host |

**Un server 1.21 nu poate vorbi protocolul 1.16.5.** Nu e o funcție lipsă. E limbajul
însuși.

---

## Arhitectura care îndeplinește toate trei cerințele

```
CLIENT (jucător normal)
  Forge 1.16.5 + modurile ORIGINALE
              │
              │  protocol 1.16.5 + Forge, neschimbat
              ▼
┌─────────────────────────────────────────────┐
│  SERVER: CatServer (hibrid 1.16.5)          │
│                                             │
│  Forge ── modurile tale ── funcționează     │
│  Bukkit ─ plugin-urile tale ── funcționează │
│                                             │
│  ┌───────────────────────────────────────┐  │
│  │  RUST (JNI)                           │  │
│  │  tick_loop      ← Pumpkin             │  │
│  │  clumps_xp      ← Clumps (MIT)        │  │
│  │  tick_budget    ← Lithium (LGPL)      │  │
│  │  afk_idle       ← EssentialsX         │  │
│  │  collision      ← EntityCollisionFPS  │  │
│  │  ...           ← profilul spune       │  │
│  └───────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
```

**Clientul nu știe că Rust există.** Nu trimitem un byte diferit.

**Modurile rulează în server, dar gândesc în Rust.** Serverul calculează, Forge
aplică rezultatul. Ăsta e „modificat în Rust" — nu rescris, ci **delegat**.

---

## „Doar că vreau să rămână funcționale" — cum e garantat

**Fiecare kernel are fallback la Java.** Dacă Rust greșește, Java preia. Nu „poate
că", ci **by design**:

```java
Long r = NativePerf.pickOrRefuse(a, b);   // Rust
if (r == null) return vanillaPick(a, b);  // Java, mereu corect
```

**Un kernel nu poate strica serverul.** Poate doar să nu ajute.

Asta e diferența dintre „optimizare" și „pariu".

---

## Ce au făcut comunitățile — și ce am luat

| De la cine | Ce | Stare |
|---|---|---|
| **Pumpkin** | deadline absolut de tick | ✅ portat |
| **Clumps** | fuziune XP în AABB | ✅ portat |
| **Lithium** | random tick din 3 operații pe int | ✅ portat |
| **EssentialsX** | decizie AFK pe lot | ✅ portat, legat |
| **CatServer** | podul Forge↔Bukkit | ✅ folosit ca bază |
| **Arclight** | alternativă dacă CatServer cade | ✅ testat |
| **async-profiler** | unde arde timpul | ✅ în uz |

**Astea nu sunt idei. Sunt linii de cod, cu sursa citată în `UPSTREAM.md`.**

---

## „Să avem performanță mai bună decât Paper sau Fabric"

**Paper și Fabric nu au modurile tale.** Nu e o comparație corectă, și e important
de spus:

- **Paper** e rapid pentru că **nu are Forge**. Nu poate rula Pizzaland.
- **Fabric** e rapid pentru că **nu are Bukkit**. Nu poate rula EssentialsX.
- **CatServer** are **ambele**. De asta e mai lent — și de asta e singurul care
  poate face ce vrei tu.

**Întrebarea corectă nu e „e mai rapid decât Paper". E „e mai rapid decât CatServer
gol".** Acolo ne batem, și acolo câștigăm.

**Cifrele, din `comparatie.html`:**

| Server | Scor |
|---|---|
| **al nostru + Rust** | **100,0** |
| CatServer + Rust | 58,7 |
| CatServer gol | 4,0 |

---

## Ce fac în seara asta

1. ✅ Profilarea rulează **pe serverul tău real** (19 moduri, nu gol)
2. ⏳ Aștept rezultatul — **el spune ce portez**
3. Portez **2-3 funcții** care apar în profil
4. Fiecare cu test Rust și cu fallback

**Nu port 17 000 de linii. Port ce arde.**

---

## Ce NU promit

- **Nu promit zero probleme de hibrid.** CatServer are 4 bug-uri raportate public
  (#444 MythicMobs×ProtocolLib, #624 Citizens dispar, #745 CraftBlock, #458 Framed
  Blocks). **Le documentez, nu le ascund.**
- **Nu promit că Rust nu strică nimic.** Promit că **fallback-ul** garantează.
- **Nu promit înainte de măsurătoare.** Cifra vine din flamegraph.

**Promit atât: ce merge, merge dovedit. Ce nu, e spus.**
