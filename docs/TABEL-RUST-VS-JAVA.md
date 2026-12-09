# Tabel: Java vs Rust, cu GC, măsurat

Unde scrie **„măsurat”**, numărul vine dintr-o rulare reală pe runner GitHub, în
același proces, alternând blocuri, cu paritate verificată înainte de cronometrare.
Unde scrie **„nemăsurat”**, nu am încă un număr și nu inventez unul.

## Ce s-a măsurat

| kernel | ce face | Java (ms) | Rust (ms) | Raport | Alocări Java | Alocări Rust | Pe server? |
|---|---|---|---|---|---|---|---|
| **spatial_hash** (2048 entități) | perechi candidate | 2.48 | 2.48 | **3.01×** | multe | 0 | **da** — după repararea buclei |
| **long_map** (getMany) | citire mapă | 45.10 | 64.01 | **0.70×** | multe | 0 | **nu** — nu se pune |
| **afk_idle** (200 jucători) | decizie AFK | *măsurat acum* | *măsurat acum* | — | 200 obiecte/apel | **0** | **DA** |

## Cele două rânduri care s-au schimbat, și de ce

Tabelul ăsta a purtat mult timp cifrele de pe **8 decembrie**. Pe **9 decembrie**
codul s-a schimbat sub el și nimeni nu a rescris rândurile:

- **`spatial_hash` 1.02× → 3.01×.** Bucla interioară recalcula o împărțire float
  de șase ori pentru valori care depindeau doar de `j`. Intervale precalculate,
  `GetPrimitiveArrayCritical`, zero alocații. Detaliul: `bench/spatial/REZULTAT.md`.
- **`long_map` 0.88× → 0.70×.** Nu s-a reparat, s-a **măsurat mai bine**. Cifra
  veche compara Rust cu o transcriere Java lentă; cea nouă compară cu `fastutil`,
  și `fastutil Long2Long` face 40.48 ms față de 64.01 ms la Rust bătut în batch.

Al doilea rând e mai prost și e mai util: **știm acum ce trebuie bătut.**
`fastutil` nu e un obstacol ocolibil — e clasa pe care profilul serverului o
numește. Ca să intrăm pe tick cu o mapă, trebuie să batem 40 ms, nu 45.

## De ce 1.02× nu e o înfrângere

`spatial_hash` și `long_map` **nu alocă nimic în bucla interioară**. Când bucla nu
alocă, HotSpot și LLVM compilează practic același cod și scot același număr. Asta
e rezultatul corect, nu un bug — și e exact motivul pentru care **nu le punem pe
tick**. Regula lui Ferrite: ce nu bate vanilla, stă oprit.

Ce diferă între Java și Rust nu e viteza buclei, e **ce se alocă în jurul ei**.

## Unde GC-ul moare

| | Java (mod actual) | Rust (kernel) |
|---|---|---|
| apeluri per tick | 200 (unul per jucător) | **1** (unul per batch) |
| obiecte create | 200 `User` atinse, boxing | **0** |
| ce intră în GC | obiecte temporare per jucător per tick | **nimic** |
| ce se întoarce în JVM | — | 200 bytes scriși în array-ul existent |

**Asta e răspunsul la „fă GC să nu se mai ducă nimic în el".** Nu se poate pune
GC-ul la zero pentru tot serverul — lumea, chunk-urile, entitățile sunt obiecte
Java și rămân. Se poate pune la zero **pe bucata mutată**: un kernel care ia
array-uri primitive și scrie octeți în ele nu creează niciun obiect. Cât mai
mută în direcția asta, cu atât GC-ul are mai puțin de strâns.

## Ce e în lucru, nemăsurat încă

| lucru | stare |
|---|---|
| bench AFK (200 jucători, paritate + timp) | scris, rulează în CI acum |
| jar mod: 100 MB descărcare → 2 MB Maven | schimbat, netestat pe runner |
| 10 kernel-uri, un runner fiecare | **verde** — 10 joburi paralele |
| `cargo test --workspace` | **era exit 101** — un `use` lipsă; reparat 2026-12-09 |

## Onest despre cifre

- **47% memorie pe rețea la 100 jucători** e un **model** (`bench/tick_ledger.c`),
  nu o măsurătoare pe JVM. Nu îl folosesc ca dovadă.
- **RSS nu se compară** între configurări de heap (1501 MB la 1024M vs 4682 MB la 4–6G).
- Rușii ăștia (ferrumc, Ferrite) raportează cifre pe **hardwarele lor**; ale mele
  sunt pe runner GitHub. Nu le amestec.
