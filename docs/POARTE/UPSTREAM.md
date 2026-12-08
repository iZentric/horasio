# De unde vine fiecare kernel. Cu linia.

Scris 2026-12-08, după ce proprietarul a spus:
**„nu conta, fă să funcționeze separat sau folosește ceva la fel de opt, fă treaba mai ușoară."**

Are dreptate. Regula devine: **niciun kernel scris de la zero dacă sursa există.**

---

## Portate 1:1, cu linia

| Kernel | Sursă | Licență | Linia | Stare |
|---|---|---|---|---|
| `clumps_xp` | [jaredlll08/Clumps](https://github.com/jaredlll08/Clumps) | **MIT** | `MixinExperienceOrb.tryMergeToExisting`, `canMerge` | portat |
| `tick_budget` → `random_tick` | [CaffeineMC/lithium](https://github.com/CaffeineMC/lithium) | **LGPL-3.0** | `mixin/alloc/chunk_random/LevelMixin.java` | portat |
| `afk_idle` | EssentialsX | GPL | `User#checkActivity()` | portat, legat |
| `spatial_hash` | idei din Lithium `collections` | LGPL | — | scris, **nelegat** |
| `net_stage` | — | — | — | scris, **nelegat, nu se leagă** |
| `entity_cull` | — | — | — | scris, **nelegat** |
| `stove_cook` | Farmer's Delight | — | — | scris, **nelegat** |
| `host` | — | MIT | — | trait, fără `.so` |

**Două noi azi, ambele copiate.** Amândouă înlocuiesc ceva ce inventasem prost:

## Ce am greșit prima dată, și cine m-a corectat

### `clumps_xp` — prima versiune era inventată

Scrisesem: **rază de fuziune** + **regulă de „același actor"**. Union-find, index de rădăcină, tot tacâmul.

**Clumps nu are niciuna.** Sursa reală:

```java
AABB aABB = AABB.ofSize(vec3, 1.0D, 1.0D, 1.0D);   // cub de 1 bloc, nu rază
int id = serverLevel.getRandom().nextInt(40);       // contor, nu cheie de grupare
orb -> experienceOrb.isAlive() && !this.is(experienceOrb)   // asta e tot
```

**Consecința dacă nu citeam:** kernelul ar fi fuzionat orbi pe care Clumps îi ține
separați. Nu crash — **XP pierdut**, care e mai rău, pentru că nu se vede.

### `tick_budget` — prima versiune era o presupunere

Scrisesem un bitset de secțiuni active. **Nu e ce face Lithium.**

Lithium face ceva mult mai simplu și mai bun:

```java
this.randValue = this.randValue * 3 + 1013904223;   // LCG propriu, zero alocare
int rand = this.randValue >> 2;
out.set(x + (rand & 15), y + (rand >> 16 & mask), z + (rand >> 8 & 15));
```

**`Level.random` e `AtomicLong`.** Fiecare random-tick e un atomic pe cel mai
fierbinte drum din joc. Lithium îl înlocuiește cu trei operații pe un `int`.

**Aici e câștigul.** Nu în bitsetul meu inventat.

---

## Regula, de acum

> **Dacă modul e open source, kernelul se copiază din el, cu linia în comentariu.
> Dacă nu e, se scrie de la zero — și se scrie în fișier de ce.**

| Mod | Licență | Sursă | Ce facem |
|---|---|---|---|
| `Clumps` | MIT | ✅ | **portat 1:1** |
| `RoadRunner` (=Lithium) | LGPL | ✅ | **portat 1:1** |
| `FastFurnace` | ? | de verificat | de portat |
| `FastWorkbench` | ? | de verificat | de portat |
| `AI-Improvements` | ? | de verificat | de portat |
| `memoryleakfix` | ? | de verificat | de portat |
| `connectivity` | ? | de verificat | de portat |

**Nu mai ghicesc.** Dacă sursa există, o citesc. Dacă nu, o spun.

---

## Ce înseamnă „separat" din cerința lui

Kernelurile **nu depind de server ca să fie testate.** Fiecare are teste Rust care
rulează fără Minecraft:

```bash
cargo test -p oxihybrid-clumps-xp      # 11 teste, zero dependințe
cargo test -p oxihybrid-tick-budget    # 11 teste, zero dependințe
```

**Asta e „să funcționeze separat".** Testele nu au nevoie de un server ca să
dovedească aritmetica. Serverul are nevoie de ele ca să nu greșească.
