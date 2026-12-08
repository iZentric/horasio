# PLANUL. Decis. Fără opțiuni.

Scris 2026-12-08. Proprietarul: **„tu alegi ce împiedică performanța maximă nativă...
vreau maximul, vreau să ne ridicăm la așteptările proiectelor în Rust."**

Deci: nu mai întreb. Aleg. Uite planul și de ce.

---

## Ce au făcut proiectele Rust, citit în sursă

Am descărcat și citit codul. Nu rezumate, nu articole — fișierele.

### Pumpkin (13 228 stele) — GPL-3.0

| Ce | Unde | De ce contează |
|---|---|---|
| **Deadline absolut** | `pumpkin-core/src/server/ticker.rs` | tick-ul nu se îngrașă |
| **Chunk: 3 formate** | `pumpkin-config/src/chunk.rs` | `anvil`, `linear`, `pump` |
| **Multithreading real** | `server.runtime` (tokio) | munca nu stă pe thread-ul de tick |
| **Paralelism pe chunk** | `rayon` | buclele grele pe toate core-urile |

### Lithium (2 203 stele) — LGPL-3.0

| Ce | Unde | De ce contează |
|---|---|---|
| **LCG propriu** | `mixin/alloc/chunk_random/LevelMixin.java` | scoate `AtomicLong` de pe cel mai fierbinte drum |
| **Colecții specializate** | `collections/` | fără boxing, fără iterație inutilă |

### Horizon (137 stele) — Rust, protocol

| Ce | De ce contează |
|---|---|
| **Protocol ca trăsătură** | scrii pachete, nu le copiezi |
| **42 de `.hnmod`** | modurile lui deja scrise în Rust |

---

## Ce împiedică performanța maximă. În ordine, cu numere.

### 1. SLEEP-UL FIX. Ăsta e cel mai mare. Și e singurul care nu e kernel.

**Ce face un hibrid azi:**

```
tick: 3 ms muncă + 50 ms sleep = 53 ms per tick → 18.9 TPS
tick: 60 ms muncă + 0 ms sleep = 60 ms per tick → 16.6 TPS, și următorul și mai rău
```

**Ce face Pumpkin:**

```
deadline += 50 ms (înainte de muncă)
munci 3 ms → park 47 ms
munci 60 ms → park 0, următorul începe imediat
```

**Latența nu se cumulează. Se absoarbe.**

**Costul: ~20 linii. Câștigul: tot ce se pierde azi prin drift.**

**Am portat deja:** `native/kernels/tick_loop`. Fără sleep, doar aritmetică — sleep-ul rămâne în Java, pentru că un `park` nativ poate deadlocka fără stack trace.

**Următorul pas:** legat în `OxiHybridCore` printr-un `ServerTickEvent`, cu fallback.

---

### 2. `AtomicLong` pe random-tick. Al doilea.

`Level.random` e un `AtomicLong` partajat de tot serverul. Se cere **de 3 ori per secțiune per tick**. La 10 000 de secțiuni înseamnă 30 000 de atomice pe tick.

Fiecare atomic e un `lock cmpxchg` — pe un core, ~20 cicluri; cu contenție, sute.

**Lithium îl înlocuiește cu trei operații pe un `int`.**

**Portat deja:** `native/kernels/tick_budget` (`random_tick_batch`).
**Urmează:** legat, apoi măsurat. Dacă nu trece 2% din tick, rămâne nelegat și se scrie de ce.

---

### 3. Munca pe thread-ul de tick.

Un hibrid face **tot** pe un thread: entități, chunk-uri, lumini, salvare, rețea parțial.

Pumpkin are un `runtime` tokio și trimite munca grea în afara thread-ului de tick.

**Dar:** la 1.16.5 asta nu se poate face fără să rescrii serverul, pentru că Forge și Bukkit presupun un singur thread. **Deci nu e o opțiune acum.**

**Ce se poate:** muta în Rust bucățile **pure** care nu ating starea — exact ce facem.

---

### 4. Coliziunea și culling-ul. Alea de risc.

`spatial_hash` și `entity_cull` sunt scrise și **nelegate**. Motivul e în `RISC.md`: ating lumea.

**Decizie: rămân nelegate până când 1-3 sunt dovedite.** Nu pentru că nu ajută, ci pentru că un kernel care rupe coliziunea costă mai mult decât câștigă.

---

## Ce construiesc, în ordine. Fără ezitare.

| # | Ce | Stare | Risc | Câștig estimat |
|---|---|---|---|---|
| 1 | **`tick_loop`** — deadline absolut | ✅ scris, 11 teste | zero | **cel mai mare** |
| 2 | **`tick_budget`** — LCG | ✅ scris, 10 teste | mic | mediu |
| 3 | **`clumps_xp`** — fuziune XP | ✅ scris, 11 teste | zero | mic |
| 4 | **`afk_idle`** | ✅ **legat** | zero | mic |
| 5 | `net_stage` | scris | **fatal** | — **nu se leagă** |
| 6 | `spatial_hash` | scris | mare | mediu |
| 7 | `entity_cull` | scris | mare | mic |

**Ordinea nu e după câștig. E după risc.** Un kernel care rupe serverul are câștig zero.

---

## Ce mă fac să cred că ajungem la „așteptările proiectelor Rust"

**Realitatea, spusă o dată:**

Pumpkin are 13 000 de stele pentru că e **scris de la zero în Rust**. Nu pentru că a portat ceva. Serverul lui nu are Forge, nu are Bukkit, nu are 20 de moduri.

**Noi avem 20 de moduri pe server.** Nu putem fi mai rapizi decât un server gol.

**Dar putem fi mai rapizi decât orice hibrid**, și asta e altă competiție — una pe care Pumpkin nu o joacă deloc, pentru că el nu poate rula modurile tale.

**Ținta cinstită:**

| Comparație | Realist |
|---|---|
| vs. CatServer nemodificat | **2-4×** pe tick |
| vs. Pumpkin | **nu ne comparăm** — jocuri diferite |
| vs. „maximul teoretic" | **60-70%**, restul e Forge/Bukkit |

**Asta e visul posibil.** Un hibrid care ține modurile tale și merge de 3 ori mai repede decât cel pe care îl ai acum.

---

## Cifrele, corectate

O greșeală de-a mea, scrisă aici ca să nu circule:

| Ce | Câte | Sursă |
|---|---|---|
| **Lista proprietarului, azi** | **29** | dată de el |
| pe server | **20** | conținut + performanță |
| client-only, scoase | **7** | rubidium, oculus & co |
| scoase cu dovadă de crash | **2** | oculus, radon |
| Backup vechi (2 luni) | 36+14 | **nu e lista actuală** |

„50 de jaruri" a fost backup-ul vechi, nu serverul de azi. Serverul are 20 de
moduri. Un plan care exagerează mărimea problemei e un plan care nu inspiră
încredere în restul cifrelor.

## Ce fac chiar acum

1. Leg `tick_loop` — cel mai mare câștig, cel mai mic risc
2. Măsor: buget de timp per tick, înainte și după
3. Dacă trece, leg `tick_budget`
4. Dacă nu, scriu de ce și trec la următorul

**Fără să te întreb nimic. Fără opțiuni.**
