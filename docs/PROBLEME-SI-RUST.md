# Problemele hibrizilor 1.16.5 — și care se rezolvă în Rust

Adunate din tracker-ele lor, azi 2026-12-08. Numărul din față e issue-ul real,
ca să poată fi verificat. Ultima coloană e singura care contează pentru noi.

## Regula de triaj

O problemă intră în Rust **numai** dacă îndeplinește toate trei:

1. **Are date.** Se poate măsura înainte și după, altfel nu știm dacă a ajutat.
2. **Nu ține de Mojang.** Tick-ul de lume, fizica, AI-ul de mobi sunt în Java-ul
   lor. Muta ceva de acolo în Rust înseamnă rescris Minecraft.
3. **Are o limită în Java.** Dacă problema e un `synchronized` sau o mapare de
   obiecte, Rust o rezolvă. Dacă e o excepție de logică, Rust nu are ce face.

Ce nu trece de regula 1 și 2 rămâne în Java, și o spunem pe față.

---

## Arclight — 344 issue-uri pe 1.16.5

| # | Problemă | Ce e de fapt | În Rust? |
|---|---|---|---|
| **#1341** | Server crashes very often | memorie + `ConcurrentModificationException` pe liste partajate între Forge și Bukkit | **DA** — liste fără lock, structuri imutabile |
| **#1133** | Exception in Server Tick Loop | tick aruncă, de obicei din alocare excesivă | **DA** | 
| **#990** | MineColonies: entity activation range | hibridul nu are sistem de „entity activation range" (Paper îl are) — fiecare mob e tick-uit | **DA** — decizia „tick sau nu" e pură, se mută ușor |
| **#1279** | Jucători cad prin apă și se sufocă | coliziune calculată diferit între Forge și Bukkit | **DA** — AABB + collision e matematică pură |
| **#1833 / #1358** | Pluginurile nu merg | mapare de API, nu e viteză | nu |
| **#1325** | Plugin cu NMS nu merge | acces la clase interne | nu |
| **#937** | Lumea se comportă greșit (gamerules, zi/noapte, climă) | logică, nu viteză | nu |
| **#1567** | Arclight+Pixelmon nu se conectează prin proxy | handshake de protocol | **DA** — compunerea pachetelor e binară, se mută bine |
| **#318** | „no starting last core" | thread-uri conduse greșit | **DA** — thread pool |

## CatServer — 350 issue-uri pe 1.16.5

| # | Problemă | Ce e de fapt | În Rust? |
|---|---|---|---|
| **#230** | ~50 jucători → 10 TPS | tick unic, totul pe un fir | parțial — nu putem paraleliza tick-ul, dar putem scoate network-ul din el |
| **#783** | „Mismatch in destroy block" | desincronizare Forge ↔ Bukkit pe evenimente | nu — e logică |
| **#458** | Framed Blocks crash | compatibilitate mod | nu |
| **#903** | WorldGuard deny-spawn nu merge | mapare de API | nu |
| **#430** | PlotSquared fake players | entități care nu sunt jucători | nu |

## Tenet / Mohist — 1082 issue-uri pe 1.16.5

| # | Problemă | Ce e de fapt | În Rust? |
|---|---|---|---|
| **#2297** | „Unknown Server Lag Spike" | nimeni nu știe de unde vine | **întâi măsurat**, apoi decis |
| **#2255** | Serverul se blochează după backup FTB | I/O blocant în firul de tick | **DA** — I/O asincron |
| **#1748** | Crash la generarea lumii | alocare mare în worldgen | **DA** — alocare pe bucăți |
| **#2841** | FAWE dă erori | integrare de plugin | nu |
| **#2355** | ProtocolLib nu se instalează | versiune | nu |

---

## Ce iese din analiză: șase kerneluri, în ordine

Toate trec de cele trei reguli. Toate se pot scrie în Rust și măsura izolat.

| # | Kernel | Rezolvă | De ce Rust | Efort |
|---|---|---|---|---|
| 1 | **Coliziune / AABB** | Arclight #1279, mișcare | matematică pură, fără stare, perfect testabil | mic |
| 2 | **Pachete de rețea** | Arclight #1567, CatServer #230 | binar, zero alocare, se poate face `no_std` | mediu |
| 3 | **Entity activation range** | Arclight #990 | decizie pură: „tick sau nu" pe distanță | mic |
| 4 | **Liste fără lock** | Arclight #1341 | `crossbeam` dă ce Java nu are fără copiere | mediu |
| 5 | **I/O asincron** | Tenet #2255 | `tokio` nu blochează firul de tick | mediu |
| 6 | **Worldgen pe bucăți** | Tenet #1748 | alocare controlată, fără GC | mare |

Ordinea nu e după cât de spectaculos sună, e după **cât de repede pot arăta o
cifră**. Coliziunea e prima pentru că are cel mai mic cost de dovadă: dacă
kernelul meu calculează alt rezultat decât Java-ul pe 10 000 de cazuri, e
greșit, și se vede în două minute.

## Ce NU intră în Rust, și trebuie spus

- **Tick-ul de lume.** E al Mojang, e Java, și orice rescriere e un proiect de ani.
- **AI-ul de mobi.** La fel.
- **Compatibilitatea de API** între Forge și Bukkit. Nu e o problemă de viteză,
  e o problemă de design al hibridului. Rust nu o rezolvă; doar o ascunde.
- **Registrarea dublă de materiale.** E logică de încărcare.

Din 32 de probleme citite, **6 sunt în Rust**. Restul sunt în Java, în design,
sau în versiune. Asta e răspunsul cinstit la „rezolvăm totul cu Rust": nu se
poate, și cine spune că se poate vinde ceva.
