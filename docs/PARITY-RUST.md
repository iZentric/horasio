# Paritatea, kernel cu kernel — și de ce `shipped` e 0

Scris pe 2026-12-12, după ce am citit `AGENTS.md` din
[`LmVictor20/horizon-essentials`](https://github.com/LmVictor20/horizon-essentials) —
163 de comenzi EssentialsX portate nativ în Rust, 142 identice, fiecare rând din
`PARITY.md` e `done` sau `partial` **cu motivul și cu testul**.

Regula lor, pe care o împrumut aici:

> „The goal is `PARITY.md` at 100%: every command and feature done, or `partial`
> with the reason and a test."

Aplicată la noi, asta înseamnă: **fiecare kernel are un rând. Un rând fără dovadă
nu se scrie.**

---

## 1. Tabelul, măsurat acum, pe acest arbore

Comenzile care au produs cifrele (reproductibile):

```bash
# JNI: câte funcții exportate are kernelul
grep -c "Java_" native/kernels/<k>/src/jni.rs
# refereințe Java: câte fișiere din mod îl menționează
grep -rl "<k>" mods/oxihybrid-core/src/main/java/ | wc -l
# teste Rust
grep -c "#\[test\]" native/kernels/<k>/tests/*.rs
```

| kernel | funcții JNI | fișiere Java care îl numesc | teste Rust | stare |
|---|---|---|---|---|
| `long_map` | 16 | 3 | 10 | `written-not-wired` |
| `spatial_hash` | 5 | 8 | 17 | `written-not-wired` |
| `net_stage` | 9 | 3 | 15 | `written-not-wired` |
| `packet_zlib` | 3 | 2 | 16 | `written-not-wired` |
| `afk_idle` | 2 | 2 | 18 | `written-not-wired` |
| `packet_admit` | 3 | 1 | 11 | `written-not-wired` |
| `stove_cook` | 4 | **0** | 3 | `written-not-wired` |
| `entity_cull` | 2 | **0** | 9 | `written-not-wired` |
| `host` | 0 | 1 | 3 | infrastructură |
| `clumps_xp` | **0** | 0 | 11 | fără JNI |
| `tick_budget` | **0** | 0 | 10 | fără JNI |
| `tick_loop` | **0** | 0 | 11 | fără JNI |
| `worldgen_noise` | **0** | 0 | 8 | fără JNI |

**`shipped`: 0 din 13.** Coloana „fișiere Java care îl numesc" e cea care
păcălește: un fișier care **declară** metoda nativă (`NativeLibrary.stoveCookStep`)
nu e un fișier care o **cheamă**.

Verificat și mai dur — niciun mixin nu cheamă nimic nativ:

```bash
for f in mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/*.java; do
  grep -oE "Native[A-Za-z]*\.[a-zA-Z]+" "$f" | sort -u
done
# ieșire: goală pentru toate cele 5 mixin-uri
```

---

## 2. De ce e 0, și nu e lene

Sunt trei motive distincte, fiecare cu dovada lui în arbore. **Nu sunt interschimbabile.**

### (a) `stove_cook`, `entity_cull` — kernelul e corect, modul gazdă lipsește

`stove_cook` transliterează `tile/StoveTileEntity.java` din **Farmer's Delight
1.16.5**, nu cuptorul vanilla (`tests/golden.rs`, antetul, linia 5):

> „Every expected array below was produced by a hand transcription of
> `vectorwing/FarmersDelight` @ `1.16.5`, `tile/StoveTileEntity.java`"

`docs/MOD-FARMERS-DELIGHT.md` spune deja starea, fără machiaj:

> - ❌ **jar-ul nu a fost descărcat**
> - ❌ **modul nu a fost încărcat pe niciun server**
> - ❌ **niciun client nu a intrat cu el**
>
> Ultimele trei cer un JDK. Nu există aici.

Deci: **paritatea e dovedită (13/13 vectori de aur), integrarea nu.** Nu e o
promisiune — Farmer's Delight nu e în `bench/lineup/srv-live/mods/`, deci nici nu
se încarcă.

### (b) `entity_cull` — kernelul e client-side, serverul nu-l poate folosi

Documentat în `docs/TABEL-PROBLEME.md` (§6.3): `entityculling` e client-only.
Kernelul are 2 funcții JNI și 9 teste, dar **nu există consumator pe server**.
Ăsta e `measured-rejected`, nu `written-not-wired`.

### (c) `spatial_hash`, `long_map`, `net_stage`, `packet_zlib` — infrastructura există, consumatorul nu

Aici e partea interesantă, și e **singura care se poate repara fără un mod terț**.

Arborele are deja tot lanțul:

| fișier | rol | stare |
|---|---|---|
| `parity/PairSeam.java` | ieșirea către kernel, decide o dată la clasă | scris |
| `parity/ParityOracle.java` | rulează nativ + oracol Java în paralel pe 1/64 tick-uri, oprește kernelul la divergență | scris |
| `parity/CollisionKernel.java` | oracolul Java, perechea kernelului Rust | scris |
| `hook/CallEconomy.java` | decide dacă traversarea JNI merită (`floor(crossing/(java−native))+1`) | scris, 11/11 teste |
| `mixin/VoxelShapeSweepMixin.java` | **singurul consumator**, și doar numără | scris, niciodată încărcat |

`VoxelShapeSweepMixin.java` își declară singur starea, la linia 46:

> **Status: written, never loaded by a JVM.** No Forge toolchain exists in this
> environment. `bench/verify_mixin_sources.py` compiles it against stubs that
> mirror the real signatures, which proves it parses and that the types line up —
> not that it runs.

---

## 3. Nodul care blochează tot, și e unul singur

Jarul care ar putea încărca mixin-urile **nu e construit niciodată de CI**.

Pașii `build.yml` sunt, în ordine: simboluri `nm` → JUnit → **compile every Java
source that ships** → compile the tests → run the tests → boot Arclight → boot
CatServer. **Niciun pas `jar`.** Linia 24 din workflow o recunoaște:

> „the kernel in it — waited behind **kernels and mod-jar** from two commits"

Și `mods/oxihybrid-core/build.gradle` explică de ce: `OxiHybridCore.java` (singurul
`@Mod`) e **exclus din compilare** pentru că importă `net.minecraftforge.*`, iar
ForgeGradle nu a rulat niciodată aici. Ce rămâne se compilează cu `javac` gol.

**Dar `mods.toml` există** (`src/main/resources/META-INF/mods.toml`) și e complet:

| cheie | valoare | de ce contează |
|---|---|---|
| `modId` | `oxihybridcore` | |
| `displayTest` | `IGNORE_ALL_VERSION` | **clientul nu are nevoie de jar** — fără handshake |
| `mixins` | în `[[mods]]`, nu la nivel de top | **asta a fost bug-ul**: *„two of the three mixins never existed as far as the launcher was concerned"* |
| `[[dependencies]]` | doar `forge` și `minecraft` | se încarcă pe Forge pur |

Deci **jarul e proiectat corect. Nu e produs.**

---

## 4. Ce am refuzat, explicit

| ispită | de ce nu |
|---|---|
| să mutăm serverul pe **Horizon** (12.063★) | Rust pur, **26.3**, sistem propriu de moduri. Ar pierde 10 moduri Forge și jucătorii cu OpenGL mic. `mods.toml` folosește `displayTest` tocmai ca clientul să rămână **nemodificat**; Horizon cere alt client. |
| să folosim **`cguz/java-to-rust`** sau **`sahilsgovekar/j2r`** | convertoare automate. Nu pot traduce `net.minecraft.*` — nu există sursă cu care să le hrănești. |
| să înlocuim `PairSeam` cu **`j4rs`/`robusta`** | legătura JNI merge deja; un macro nu schimbă arhitectura, doar mută 20 de linii. |
| să cablăm `stove_cook` pe `AbstractFurnaceTileEntity` | **FastFurnace mixinează deja aceeași clasă** (`MixinAbstractFurnaceTileEntity`, `tick()V`). Am două mixin-uri pe același `@Inject` — conflict, nu optimizare. |
| să raportăm `shipped` > 0 | ar fi exact ce `docs/TABEL-PROBLEME.md` numește „o promisiune ruptă". |

---

## 5. Ce ar face `shipped` să fie 1 — și e o singură comandă

Nu un kernel nou. Nu un mixin nou. Un **pas de build** care să producă jarul pe
care `mods.toml` îl descrie deja:

```
gradle -p mods/oxihybrid-core jar   # sau: javac + jar cf, cu mods.toml și mixins.json în el
```

Apoi, pe server, **același boot pe care îl facem deja** în jobul Arclight, cu
jarul în `mods/`, și citit contorul din linia de shutdown pe care
`VoxelShapeSweepMixin` o tipărește.

**De ce nu l-am făcut aici:** `gradle` nu e instalat în sandbox și
`native/kernels` compilează cu `cargo`, care există; un jar fără clasa `@Mod`
încărcată nu dovedește nimic. Pasul cere fie un wrapper Gradle comis în arbore,
fie `javac` + `jar` explicit în `build.yml` — ambele fezabile pe runner, niciuna
fezabilă aici.

**Ce NU am:** cifra de la primul boot cu jarul încărcat. Până atunci,
`VoxelShapeSweepMixin` rămâne `partial` — scris, neîncărcat — și o spun în tabel.

---

## 6. Ce am învățat din `horizon-essentials`, concret

Nu cod. **Trei reguli de proces**, fiecare vizibilă în arborele lor:

1. **Comportamentul = al originalului, citit înainte de a scrie Rust.** La ei:
   „Read the Java before you write Rust". La noi: `stove_cook/tests/golden.rs`
   are antetul cu fișierul și linia din care a fost transliterat, iar vectorii sunt
   generați de `bench/golden/gen_stove_vectors.py` **dintr-o transcriere manuală**,
   nu din ieșirea kernelului. Asta e deja mai strict decât la ei.

2. **Teste întâi, pentru fiecare rând de paritate.** La ei: „Phase 1: failing
   tests for every row. Phase 2: make them pass." La noi: 132 de verificări în
   `bench/verify_kernels_c.py`, exit 0.

3. **Divergența deliberată se asertează, nu se ascunde.** La ei, fiecare `partial`
   are motivul. La noi, `overflow_is_refused_not_wrapped` e un test care
   **asertează că nu reproducem Java**:

   > „Java would have produced -2147483648 here. We leave it untouched."

   Ăsta e cel mai bun lucru din arbore și nu l-am scris eu azi. L-am găsit.

---

## 7. Verificările pe care le poți rula singur

```bash
# 1. niciun mixin nu cheamă nimic nativ
grep -l "Native" mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/*.java

# 2. kernelurile fără JNI
for k in native/kernels/*/; do echo -n "$(basename $k): "; grep -c "Java_" $k/src/jni.rs 2>/dev/null || echo 0; done

# 3. jarul nu există
find mods/oxihybrid-core/build -name "*.jar"

# 4. stove_cook nu are consumator (doar Javadoc-ul care-l pomenește)
grep -rn "stoveCookStep" mods/oxihybrid-core/src/main/java/ | grep -vE "native int|@link|@deprecated"
# ieșire: goală
```

Toate patru trebuie să dea rezultatul de mai sus. Dacă vreuna se schimbă, tabelul
din §1 e vechi și trebuie regenerat — nu editat de mână.

**Nota pe verificarea 4:** `grep -rn "stoveCookStep"` returnează trei linii, iar
toate trei sunt în `NativeLibrary.java`: declarația `native int` și două
`{@link}` în Javadoc-ul metodelor învechite. Un `{@link}` e o referință
pentru generatorul de documentație, nu un apel — de aceea filtrul le exclude.
Cine rulează comanda și vede trei linii fără să filtreze ar putea crede că
kernelul e chemat; nu e.
