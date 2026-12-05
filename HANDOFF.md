# HANDOFF.md — ce face agentul, în ordine, cu date verificate

**Citește fișierul ăsta primul.** Restul documentelor din `docs/` explică *de ce*; fișierul ăsta spune *ce*, în ce ordine, și ce e deja făcut.

Ultima verificare a datelor: **2026-12-04**, prin GitHub API. Orice cifră de aici a fost citită din API, nu din memorie. Ce nu a fost verificat scrie explicit „neverificat".

---

## 0. Regula care nu se negociază

```
Un jucător cu client Forge 1.16.5 normal și jar-urile de moduri normale
TREBUIE să poată intra. Mereu. Fără excepție, fără „doar în versiunea beta".

Rust poate schimba DOAR calculul de pe server.
Nu registrele. Nu ID-urile. Nu protocolul. Nu formatul de salvare.
Nu semnătura modurilor. Nu ce verifică clientul la login.

Dacă un mod ar avea nevoie de o schimbare pe client ca să meargă:
acel mod rămâne în Java. Nu se negociază pentru viteză.
```

Ăsta e testul care ține tot proiectul onest. Orice decizie care încalcă regula e respinsă, indiferent cât de multă performanță promite.

---

## 1. Unde suntem acum

### Ce există și trece

| Componentă | Stare | Dovada |
|---|---|---|
| Kernel coliziune în Rust | cod scris | `native/kernels/spatial_hash/` |
| Paritate kernel vs Java | **18/18 trec** | `native/oracle/parity_reference.py` |
| Holdout (cazuri nevăzute) | **819 perechi, trec** | `bench/holdout_parity.py` |
| Registru de identitate | **14/14 trec** | `bench/verify_identity_expectations.py` |
| Mod `oxihybrid-core` | cod scris, structură verificată | `mods/oxihybrid-core/` |
| Contract de compatibilitate | scris | `docs/COMPAT-CONTRACT.md` |
| Evaluare tooling extern | scris | `docs/TOOLING-EXTERN.md` |
| Kernel cuptor (Farmer's Delight) | cod + vectori de aur | `native/kernels/stove_cook/` |
| Kernel AFK (EssentialsX) | cod + vectori de aur | `native/kernels/afk_idle/` |
| Patch mod + patch plugin | **aplică pe upstream real + parsează** | `patches/`, `bench/verify_ports.py` |
| Site public | live | https://oxihybrid-status.vercel.app |

`bash scripts/verify-all.sh` → **exit 0**, 16 verificări executabile.
`python3 bench/verify_ports.py` → **47 verificări, exit 0** (singur).
`python3 bench/verify_native_bench.py` → **25 verificări, exit 0** (singur).
`python3 bench/verify_java_wasm.py` → **12 verificări, exit 0** (singur).
`python3 bench/verify_kernels_c.py` → **103 verificări, exit 0** (singur).
`python3 mods/oxihybrid-core/tooling/check_mod.py --self-test` → **5 cazuri**.

### Ce NU există — și nu se pretinde că există

| Lipsă | De ce | Ce o deblochează |
|---|---|---|
| Build Rust | nu există toolchain Rust în mediul de dezvoltare | `cargo build --release` pe o mașină cu Rust |
| Build Java | nu există JDK | `cd mods/oxihybrid-core && ./build.sh` |
| Server bootat | nu există JDK + jar de server | pasul 3 de mai jos |
| **Orice cifră de performanță de server** (MSPT, TPS) | nu există server bootat | profil real, după pasul 4 |
| Benchmark `fast-anything` | cere Java 22+, noi avem 11 | nu se rezolvă; se adoptă doar metoda |

**Nu există niciun număr de TPS sau MSPT nicăieri în proiect.** Nu pentru că e ascuns, ci pentru că nu a fost măsurat: nu s-a bootat niciodată un server.

### Runda 12c: două găuri reale în verificator, găsite prin mutații

`batch_mixed_6` stătea în `bench/golden/afk_vectors.json` de la început și
**nimic nu o rula**. `count_none` nu era testat deloc. Ambele acoperite acum.

Dar găurile mai grave erau în verificatorul însuși:

1. **Mutațiile afk erau „prinse" din greșeală.** `json.loads(out).get("failures", 1)`
   — valoarea implicită 1 însemna că orice mutație pe un fișier fără cheia
   `failures` (adică `afksim.c`) era raportată ca prinsă **fără să fie prinsă**.
   Corectat la `get("failures", 0)`, plus o plimbare generică prin tot JSON-ul
   după orice `"false"`.

2. **Testul pentru `count_none` era decor.** Mutația care șterge clamp-ul
   `n.min(out.len())` **supraviețuia**, pentru că testul folosea bufferul plin,
   unde `n == out_len` și clamp-ul e de neatins. Adăugat sub-cazul `clamped`
   (`n = 6`, felie de 3), care chiar atinge clamp-ul.

Asta e a treia oară în două runde când un test trece fără să poată pica.
Regula care a ieșit din ele: **o mutație care supraviețuiește nu înseamnă că
testul e rău — înseamnă că nu știai ce testează.**

`bench/verify_kernels_c.py` → **115 verificări**, 6 mutații, toate ucise.

### Runda 13h: Catalog — regula owner-ului, scrisă ca contract

Owner-ul a formulat regula care lipsea din tot proiectul, în cuvintele lui:
**„îmi dai un mod sau un plugin și îl faci special pentru serverul nostru, dar
fără să refaci mecanicile — doar părțile care pot sta în Rust."**

Scrisă în `docs/CATALOG.md`, în trei propoziții:

1. modul/pluginul rămâne **al lui** — versiunea oficială pentru 1.16.5, instalată;
2. doar funcția **pură** (intră numere, ies numere) se mută în Rust;
3. restul rămâne în Java, cu un `if` în față. Fără librărie → rulează ca înainte.

Punctul 3 e cel care garantează „fără să strici modul": nu există cod al nostru
în calea normală, doar o ramură opțională.

**Pe site:** butonul din hero se numește acum **Catalog** și duce la `#catalog`.
Secțiunea începe cu **cutii mici, una per versiune** (ca `kernelos.org/changelogs`),
fiecare cu număr, titlu, hash și link la versiunea întreagă. Apoi lista completă
cu etichete și filtre.

**Verificarea a crescut la 40:** fiecare cutie trebuie să aibă o versiune
corespondentă, cutiile trebuie să fie în aceeași ordine ca versiunile, și nici o
cutie nu poate duce în gol.

**Rămâne blocat pe owner:** lista de moduri și pluginuri (nume + versiune + dacă
au parte de client). Fără ea, catalogul are patru intrări, nu un server.

### Runda 13g: changelog pe site, verificat față de git

Owner-ul a cerut structura de la `kernelos.org/changelogs`: să se vadă pe scurt
ce s-a schimbat, cu ce s-a adăugat și ce s-a reparat, „ca la proști".

**Secțiune nouă pe site**, `#changelog`, cu 8 versiuni (v0.1 → v0.7). Fiecare
are hash de commit, dată și linii etichetate: `adăugat`, `măsurat`, `reparat`,
`verificat`, `citat`, `hotărât`. Filtre pe etichete, ~15 linii de JS, fără
framework.

**Partea care nu e la ei:** fiecare hash e verificat.
`bench/verify_changelog.py` → **32 de verificări**:

- hash-ul există în git;
- data de pe pagină = data commit-ului;
- niciun hash de două ori;
- ultima versiune de pe pagină **este** `HEAD` (o pagină mai veche decât codul
  minte prin omisiune);
- fiecare versiune are cel puțin un punct;
- numărul de blocuri `<div class="rel">` din HTML = numărul parsate.

Plus `--self-test`, care strică pagina în 4 feluri și trebuie să prindă toate 4.

**Două mutații rescrise, scrise greșit de mine:**

1. `"#changelog" in html` — falsă cât timp secțiunea exista (atributul e
   `id="changelog"`). Prima rulare a raportat eșec pentru ceva corect.
2. `<li>` → `<p>` cu `count=4` global — a atins `<li>`-uri din altă secțiune.
   Mutația greșită, nu testul slab. Rescrisă să citească doar blocul versiunii.

A patra oară în proiect când o mutație supraviețuitoare era mutația greșită.

**Docs:** `docs/CHANGELOG-SI-MARKETING.md` — ce face bun pagina KernelOS (șase
puncte, inclusiv „Do I Need to Update?", care e cea care vinde) și ce am
verificat noi în plus.

### Runda 13f: pachetele — varint-ul, scris direct în sink

Runda 21 a mutat *unde* stau octeții. Runda asta mută *cum* se scriu: fără
`FriendlyByteBuf` intermediar, fără copiere, fără alocare.

| 10 000 pachete | alocări | octeți alocați | scrise |
|---|---|---|---|
| azi | **10 000** | 30 000 | 10 000 |
| după | **0** | 0 | 10 000 |

`encoded_bytes_equal: true` — altfel un codec care economisește alocări
nerul scriind nimic ar trece.

**Capcana reală:** un VarInt negativ cu shift semnat (`v >>= 7`) intră în ciclu
infinit. Java scapă prin `>>>`; aici prin `uint32_t u = (uint32_t)v`. `-1` e
**cinci** octeți (`ff ff ff ff 0f`), nu unul.

**Fișiere:** `bench/packetsim.c` (14 cazuri golden + ledger),
`compat/kernels/packet_codec.c` (ce se vinde),
`bench/packet_parity.c` (linkează fișierul vandabil),
`native/kernels/net_stage/src/codec.rs` (portul Rust, 7 teste).

**Cifre:** `bench/verify_kernels_c.py` → **213 verificări**, **20 mutații**,
toate ucise.

**O mutație rescrisă:** `(u & 0x7F)` → `(u & 0xFF)` supraviețuiește și e
corect — bitul 7 e oricum forțat de `| 0x80`. Mutația care chiar testează „7
biți" e condiția ciclului, `u >= 0x80` → `u >= 0x100`. A treia oară în proiect
când o mutație supraviețuitoare era mutația greșită, nu testul slab.

**Ce încă nu s-a rulat:** `cargo test`. BLOCKED, ca în fiecare rundă.

### Runda 13e: codul Rust chiar folosit — și licențele care decid ce se poate lua

Owner-ul: **„doar folosește codul sursă la toate"**. Până acum doar citisem.
Acum există cod care se poate vinde.

**Ce s-a scris:**

- `compat/kernels/net_stage.c` — sink-ul singur: șase funcții, zero `malloc`
  după init, fără `stdio`, curat cu `-Wall -Wextra`. Harness-ul
  (`bench/netstagesim.c`) nu e ceva ce încorporezi într-un server.
- `bench/netstage_parity.c` — linkează fișierul vandabil și reverifică octeții
  pinuiți. Sunt două copii ale contractului de framing; copiile diverg în
  tăcere, deci a doua are propriul test.
- `native/kernels/net_stage/Cargo.toml` — `native/Cargo.toml` declara deja
  membrul, dar manifestul lipsea. Un membru fără manifest e un workspace rupt.
- `docs/COD-RUST-FOLOSIT.md` — tabelul licențelor și ce se ia din fiecare.

**Licența decide, nu popularitatea:**

| licență | proiecte | ce se ia |
|---|---|---|
| MIT / Apache-2.0 | fastnbt 287★, MCHPRS 2 351★, ferrumc 2 483★, PicoLimbo 578★, azalea 838★, valence 3 291★, hyperion 1 096★ | cod, cu atribuire |
| GPL-3.0 / AGPL-3.0 | Pumpkin 13 194★, lazymc 889★, Infrarust 246★, lodestone 1 316★ | doar idei, binar separat |

Cel mai mare proiect Rust de Minecraft e cel mai scump de atins. `bench/hybrids.py
--reuse` re-verifică licențele din API la fiecare rulare și marchează orice
schimbare.

**Cifre:** `bench/verify_kernels_c.py` → **175 verificări**, **14 mutații**,
toate ucise. Patru dintre ele țintesc direct fișierul vandabil.

**Ce încă nu s-a rulat:** nicio linie de Rust. `cargo` lipsește. „Compilează"
rămâne o promisiune.

### Runda 13d: toate serverele Rust verificate — și contradicția din cerințe

Owner-ul cere „tot în Rust" **și** „modurile mele merg". Am verificat toate
proiectele ca să răspund, nu ca să speculez.

**Dovada că nu se poate**, din surse, nu din părere:

- `Pumpkin-MC/Pumpkin#129`, răspuns de la autorul (`Snowiiii`, 13 194★):
  **„There are no plans to support any Java API in Rust (e.g. Fabric/Forge)."**
- `Steel-Foundation/SteelMC` README: **„Paper, Bukkit, Fabric, Forge, and
  NeoForge extensions are not compatible."** / „Plugins are not available yet."

Motivul tehnic: un mod Forge e bytecode Java încărcat într-o JVM. Rust nu
execută bytecode Java. Orice punte ar fi o JVM ascunsă înăuntru.

**Prin urmare:** „tot în Rust" și „modurile merg" nu pot fi simultan adevărate.
E o contradicție, nu o alegere de efort.

**Ce am furat totuși** (tabel în `docs/TOATE-PROIECTELE-RUST.md`): ferrumc
(multithreading + FFI), valence (kernel-uri modulare), Folia (regiuni
independente — singura cale reală spre 2×, dar Java și fără moduri), MCHPRS
(redstone paralel), lazymc (server doarme când e gol).

`bench/hybrids.py` verifică acum și cele șase servere Rust, cu întreținere și
licență. `scripts/verify-all.sh` rulează scriptul ca verificare de rețea.

### Runda 13c: rețeaua — 72% din problemă, mutată în Rust

Ledger-ul de tick a arătat unde se duce memoria. La 300 de jucători, **rețeaua
e 72,3%**. Deci acolo s-a dus efortul, nu într-un kernel de 2%.

**`native/kernels/net_stage/`** — un `PacketSink` per conexiune, alocat o dată
la conectare, rescris la fiecare tick. Măsurat (`bench/netstagesim.c`):

| Jucători | alocări azi | alocări după |
|---|---|---|
| 20 | 72 000 | **2** |
| 100 | 360 000 | **2** |
| 300 | 1 080 000 | **2** |

Cadrul pachetului fixat byte cu byte: `lungime(4 LE) | payload | sumă(1)`.

**Trei greșeli ale mele, găsite rulând:**
1. Am asertat că rata de octeți rămâne constantă cu jucătorii. Fals — mai mulți
   jucători = mai multe pachete. Constant rămâne numărul de ALOCĂRI.
2. Vectorii de aur foloseau un tablou pe stivă **neinițializat**, deci mutația
   care șterge suma de control trecea din noroc.
3. Căutătorul de mutații nu se uita în `cases` — trei mutații reale raportate
   ca prinse fără să fie.

`bench/verify_kernels_c.py` → **164 verificări**, 10 mutații, toate ucise.
`docs/RETEA-SI-JUCATORI.md`.

### Runda 13b: „gunoiul să se ducă în Rust" — construit și măsurat

Owner-ul: *„fă să nu mai aibă GC — sau în loc să se ducă în GC, să se ducă în
Rust"*. A doua parte e exact realizabilă și e ce am făcut. Prima nu se poate
promite cu jumătate de server în Java, și documentul spune de ce.

**Insight-ul:** kernel-ul `decide_all` nu a alocat niciodată — primitive intră,
primitive ies. Gunoiul era în apelantul Java, care construia șase tablouri noi
pe tick. Ăsta e tot gunoiul funcției.

**Construit:** `native/kernels/afk_idle/src/arena.rs` — buffere alocate o dată la
pornire, refolosite la infinit. Nu „GC dezactivat", ci GC fără ce colecta.

**Măsurat** (`bench/alloc_ledger.c`, două forme, același răspuns):

| | forma veche | forma nouă | câștig |
|---|---|---|---|
| alocări / 50 s joc | 6 000 | **6** | **1 000×** |
| octeți / s (20 juc.) | 6 400 | **6,4** | 1 000× |
| octeți / s (200 juc.) | 64 000 | **64** | 1 000× |

**Bug real găsit rulând, nu citind:** prima versiune a lui `Arena::tick` lua
steagurile per jucător ca scalari (`not_afk: u8`) și umplea bufferul cu o singură
valoare. Vectorul de aur are `not_afk = [1,1,1,1,1,0]` — nu e uniform. Decidea
AFK pentru un jucător deja AFK. Prins de transliterarea C a arenei, acum blocat
de o mutație.

**Testul care dovedește zero alocări:** `tests/no_alloc.rs`, alocator numărător,
10 000 de tick-uri, zero alocări — plus contrariul (forma Java trebuie să aloce),
ca să nu fie decor. **Nu a rulat:** cere cargo.

`bench/verify_kernels_c.py` → **132 verificări**, 7 mutații. `docs/GC-SI-RUST.md`.

### Runda 13: „ce facem, exact" — și o corecție necesară

Owner-ul a re-explicat scopul: **toate** modurile și pluginurile, de la oricine,
nu doar ale noastre; jumătate Java / jumătate Rust doar cât să funcționeze;
clientul cu Forge normal trebuie să intre; și „fără garbage collector".

Corecția care conta: **cu jumătate de server în Java, GC-ul rulează**. Nu poți
promite „zero GC" și „modurile tale merg" în aceeași propoziție. Ce *poți*
elimina e cauza: obiectele aruncate pe tick. O bucată de Rust care numără 20 de
jucători nu alocă nimic. Asta e „mai puțin GC", nu „fără GC" — și e măsurabil.

Verificat în API-ul GitHub, nu din memorie (`bench/hybrids.py`):

| Proiect | ★ | ultim push | 1.16.5 |
|---|---|---|---|
| MohistMC/Mohist | 1506 | 2026-11-21 | **DA** (Forge 36.2.42, Java 11) |
| IzzelAliz/Arclight | 2082 | 2026-12-02 | **NU — branch-ul nu există** |
| CrucibleMC/Crucible | 246 | 2026-11-01 | NU (1.7.10) |
| MagmaFoundation/Magma | 78 | 2026-04-29 | NU (mort) |
| PaperMC/Paper | 12848 | 2026-12-03 | NU (plugin-only) |
| MinecraftForge/MinecraftForge | 7880 | 2026-11-18 | doar `1.16.x` |

Deci „folosește Arclight" pentru 1.16.5 e o recomandare pentru o versiune care
nu se mai întreține. Mohist rămâne singurul hibrid matur pe 1.16.5.

`scripts/verify-all.sh` rulează acum `bench/hybrids.py` ca verificare de rețea:
dacă Arclight capătă vreodată 1.16.5, apare WARN. Fără rețea → SKIPPED, nu FAIL.

**Ce NU s-a făcut, și e important:** nu am bootat Mohist, nu am rulat un mod real
prin `check_mod.py` pe un jar descărcat, și nu există încă niciun kernel Rust
pentru un mod anume. Astea cer un JDK și un jar de server, niciunul prezent aici.
Site-ul spune asta explicit, în secțiunea `#ce-face`.

### Runda 12c: fast-anything, instalat și folosit

Owner-ul a dat linkul `EL4CTEO/fast-anything`. Nu l-am citit și citat — l-am
instalat și rulat. Detalii în **`docs/FAST-ANYTHING.md`**.

| Pas | Rezultat |
|---|---|
| `scan` | **merge** — a găsit funcția fierbinte (95,9%), verdict „✓ port it" |
| `port` | **merge** — 400 de apeluri reale înregistrate, crate Rust cu `TASK.md` |
| `verify` | **BLOCKED de `cargo`** — asertat ca blocat, nu ascuns |

`python3 bench/verify_fast_anything.py` → **21 verificări**.

### Runda 12c: „șansa să crape e mai mică în Rust decât în C", testat

Owner-ul a spus-o. E corect, și acum e o aserțiune, nu o propoziție.

`bench/fuzz_kernels.c` hrănește cele trei kernel-uri cu NaN, ±inf,
`i32::MIN/MAX`, buffere prea mici, lungimi invalide: **24 de cazuri, toate
refuză cu cod documentat**, sub ASan+UBSan cu `-fno-sanitize-recover=all`.

`bench/fuzz_contrast.c` scrie aceeași logică **fără gărzi**:

```
guarded   slot-index : refused, rc=-1
unguarded              AddressSanitizer: stack-buffer-overflow
```

`bench/verify_safety.py` → **24 verificări**, inclusiv: șterge o gardă reală din
kernel și cere ca sanitizerul să pice. Prima versiune a testului trecea fără să
pice, pentru că niciun caz nu umplea bufferul — exact ce voiam să prind.

**Limita, spusă clar:** un sanitizer vede doar inputurile pe care un test le
execută. Rust impune regula pentru *orice* input. Diferența e de natură, nu de
grad.

### Ce s-a schimbat în runda 12, partea a doua: kernel-urile au rulat

Nu ca Rust. Ca **transliterare în C**, pentru că `gcc` există și `rustc` nu.
Fiecare kernel e scris de două ori în același fișier — o dată ca transliterare
a `lib.rs`, o dată ca transliterare a Java-ului pe care îl înlocuiește — și
ambele sunt hrănite cu vectorii de aur transcriși de mână din sursa Java.

| Fișier | Ce acoperă | Rezultat |
|---|---|---|
| `bench/stovesim.c` | `stove_cook`: 9 vectori lit + 4 cool | **13/13** |
| `bench/afksim.c` | `afk_idle`: 14 vectori | **14/14** |
| `bench/spatialsim.c` | `spatial_hash`: 17 cazuri | **17/17** |

`bench/verify_kernels_c.py` → **103 verificări**, inclusiv:

- **mutații**: strică fiecare kernel intenționat (`>=`→`>`, overflow guard
  scos, `last > 0` scos, bucla interioară inversată) și cere ca suita să pice;
- **oracol independent**: numără perechile din `parity_reference.py` și le
  compară cu C-ul, pentru că ambele jumătăți ale fișierului C împart același
  predicat AABB — o comparație C-vs-C ar trece cu predicatul stricat;
- **oglindă**: `compat/kernels/*.c` trebuie identic octet cu octet.

**Ce NU înseamnă:** că Rust-ul compilează. Un typo pe care C îl tolerează și
Rust nu e invizibil aici. `cargo build`/`cargo test` rămân BLOCKED, dar acum
sunt singurul lucru lipsă, nu unul din două.

### Primul număr Java-vs-ceva din proiect

`bench/bench_java_vs_c.py` → rulează același cod în Java (prin javac-in-Wasm)
și în C `-O2`, pe aceeași mașină, cu același input, și acceptă cronometrarea
doar dacă numărul de perechi coincide.

| | median, 5 rulări |
|---|---|
| C `-O2` | **6,69 ms** |
| Java (TeaVM/Wasm) | **13,45 ms** |
| raport | **2,01×** |

Perechi: **241 în ambele**, la fiecare rulare.

**Ce NU spune:** nu e Java vs Rust (nu există `rustc`), nu e HotSpot vs nativ
(runtime-ul e TeaVM/Wasm, un JIT real ar putea închide diferența), nu e MSPT
(e o buclă izolată). Fișierul are `"runtime": "teavm-wasm"` scris în el.

### Adăugarea unui mod: fluxul care există acum

`python3 mods/oxihybrid-core/tooling/check_mod.py mod.jar` citește
`META-INF/mods.toml`, semnătura și configul de mixin-uri, fără Java și fără
Forge. Întoarce `CANDIDATE` sau `BLOCKED` cu motivul. Are self-test cu 5
jar-uri sintetice. Documentul care explică tot fluxul, cu ce se rupe și unde:
**`docs/CUM-ADAUGI-UN-MOD.md`**.

### Ce s-a schimbat în runda 12: există ns

Două descoperiri de toolchain au mutat plafonul:

1. **`gcc 12.2.0` există** în mediu (x86_64, 2 vCPU). C e compilabil și rulabil.
2. **`javac` există ca WebAssembly** — `@live-codes/java-wasm` 0.1.0 (Apache-2.0), javac construit din sursele OpenJDK 25, prin TeaVM. Rulează în Node cu un `Worker` construit pe `vm` (`tools/java-wasm/run-java-test.cjs`).

Deci acum există, măsurat, în `bench/results/native-hash-20261204.json`:

| Entități | brute force | spatial hash | raport |
|---|---|---|---|
| 64 | 3,1 µs | 9,5 µs | **0,33×** |
| 256 | 44,5 µs | 68,1 µs | **0,65×** |
| 1024 | 638 µs | 419 µs | 1,52× |
| 4096 | 9.110 µs | 1.701 µs | **5,36×** |

Trei lucruri pe care le reține cititorul, în ordinea importanței:

- **Sub ~500 de entități, spatial hash-ul e mai LENT decât bucla naivă.** Construcția grilei costă mai mult decât economisește. Cifra din runda 3 („85,9% teste evitate") era un număr de *teste*, nu de *timp*. Un test evitat nu e un test gratuit.
- Cifrele sunt **C vs C**, același `gcc -O2`. Nu sunt Java vs Rust, nu sunt MSPT. Kernel-ul Rust face același calcul, dar nu a fost rulat (nu există `rustc`).
- Prima rulare a bench-ului a raportat `identical: false` la fiecare mărime. Nu era un bug de algoritm — era **ordine**: hash-ul găsea vecinii în ordinea celulelor. Un apelant care aplică perechile în ordine ar fi rulat alt program. Reparat cu o sortare per-`i`; acum `memcmp` trece la toate mărimile.

Java: `NativeConfig` + `NativeConfigTest` (283 linii) compilează cu javac real în ~206 ms și rulează **17 aserțiuni, 0 eșecuri**. Verificatorul strică intenționat un default și cere ca testul să pice, ca să se vadă că mușcă. Ce rămâne blocat: sursele patchate Farmer's Delight și EssentialsX, care cer API-ul complet Forge/Bukkit.

---

## 2. Baza: decizie luată pe date, nu pe reputație

Toate verificate prin GitHub API pe 2026-12-04.

| Proiect | Repo real | ★ | Licență | Ultimul push | Verdict |
|---|---|---|---|---|---|
| **Tenet** (ex-Mohist) | `TiangongCraft/Tenet` | 1.506 | GPL-3.0 | 2026-11-21 | **ales** |
| CatServer | `Luohuayu/CatServer` | 2.054 | LGPL-3.0 | 2026-02-25 | plan B |
| Arclight | `IzzelAliz/Arclight` | 2.082 | GPL-3.0 | 2026-12-02 | respins: branch 1.16 îngheţat din 2024-05-01 |
| Youer | `YouerMC/Youer` | 1 | NOASSERTION | 2025-12-20 | respins: 1★, licenţă neclară |
| Kettle | `KettleFoundation/Kettle` | 160 | GPL-3.0 | 2021-03-23 | respins: arhivat |
| Magma | — | — | — | — | **nu există** (404) |
| Mist | — | — | — | — | **nu există** (404) |
| LoliServer | — | — | — | — | **nu există** (404) |

### De ce Tenet, concret

Branch `1.16.5` există și e viu:

- ultimul commit pe branch: **2025-11-13**, `754b578e`, „Forge should fire only 'sync' events rather than 'async' ones"
- `forge_version = "36.2.42"` în `build.gradle`
- `java.toolchain.languageVersion = JavaLanguageVersion.of(11)`
- licență **GPL-3.0**

Ultimul commit rezolvă exact clasa de bug-uri care ne interesează: evenimente Forge declanșate pe fir greșit. Ăsta e genul de defect care produce deadlock-uri în hibrizi, iar faptul că e reparat recent pe branch-ul nostru e un argument real, nu unul de marketing.

### De ce Magma, Mist și LoliServer sunt respinse

**Magma** și **LoliServer** nu există pe GitHub sub acele nume: verificate individual pe 2026-12-04, fiecare întoarce 404.

**Mist** există — `MinecraftMist/Mist`, 12★, GPL-3.0, branch `1.16.5` — dar e **arhivat din 2021-09-04** și se descrie singur „rogue fork of Mohist". Corectare față de runda 9, unde am căutat `MistMC/Mist` și am raportat că nu există: numele era greșit, nu proiectul. Nu e o bază, dar nu e nici 404.

### Forkurile: 278, zero contribuții

`TiangongCraft/Tenet` are 278 de forkuri. Cele cu stele: `MinecraftMist/Mist` (12, arhivat), `MohistPlusMC/MohistPlus` (2, „DO NOT ASK FOR SUPPORT"), `terrainwax/Mohist-1` (2, copie), `DragonFixes/MohistPerformanceFork` (1, push 2026-11-18, dar `compare` a întors `{ahead:0, behind:0}` — oglind, nu îmbunătățire), plus ~20 de copii cu 0 stele.

**Consecința pentru plan:** nu construim pe un fork. Contribuțiile urcă în Tenet ca patch-uri. Detalii: `docs/FORKURI-SI-REDDIT.md`.

### De ce Arclight e respins, deşi e cel mai mare

2.082★ şi push 2026-12-02 — proiectul e viu. Dar **pe branch-ul `1.16` ultimul commit e 2024-05-01**. Dezvoltarea s-a mutat pe branch-ul `CelestialSpring` (versiuni noi). Pe 1.16 nu mai primeşte nimic de peste un an şi jumătate, deci nu primeşte nici fix-uri de securitate.

### Ce trebuie făcut ÎNAINTE de a construi Tenet

1. **Audit de licență.** GPL-3.0 e virală. Dacă distribui un jar construit din Tenet, trebuie să distribui și sursa, sub GPL-3.0. Asta e permis — dar trebuie decis conștient, nu descoperit după.
2. **Build din sursă**, nu descărcare de jar de la terți. Un jar de la o terță parte dintr-un proiect GPL nu are proveniență verificabilă.
3. **Audit de securitate** pe patch-urile proprii ale Tenet, înainte de a-l pune pe un server cu jucători reali.

### Ce am găsit deja în Tenet (verificat în cod, 2026-12-04)

| Problemă | Unde | Stare |
|---|---|---|
| `Material` crește la runtime pentru fiecare item/bloc de mod, prin `Unsafe` | `com/mohistmc/forge/ForgeInjectBukkit.java` + `org/bukkit/Material.java` (`addMaterial`, 8727 linii) | **prezent** în 1.16.5 |
| `Player` Bukkit recreat la fiecare moarte | `PlayerList.java.patch` respawn + `CraftPlayer.setHandle` linia 1211 | **prezent** |
| Dialog care îți cere să ștergi jar-urile oficiale de pluginuri | `PluginChecker` | **scos** — zero rezultate în arbore |

Primele două sunt exact motivele pentru care EssentialsX a publicat „PSA: Do not use Mohist". A treia nu se mai aplică. **Nu e suficient să ștergi dialogul** — mecanismul rămâne.

---

## 3. Ordinea de lucru

Fiecare pas are un criteriu de trecere verificabil. Nu se trece la următorul până nu trece cel curent.

### Pasul 1 — Primul build real (blocat pe toolchain, nu pe cod)

```bash
# Rust
cd native && cargo build --release && cargo test

# Java
cd mods/oxihybrid-core && ./build.sh
```

**Criteriu de trecere:** ambele comenzi ies cu 0, iar `build.sh` confirmă că jar-ul nu conține clase ale serverului hibrid.

**Așteptare realistă:** primul `gradle build` **va eșua**. Cel mai probabil pe o semnătură de metodă Forge — `FMLServerStartingEvent`, `ExtensionPoint.DISPLAYTEST`, sau `FMLNetworkConstants.IGNORESERVERONLY`. Codul a fost scris fără compilator. Nu e un eșec al planului, e primul pas normal.

### Pasul 2 — Modul pe un Forge pur

Pune `oxihybrid-core` într-un Forge 1.16.5 **curat, fără Tenet, fără nimic de la noi**.

**Criteriu de trecere:** în log apare
```
[OxiHybrid] Backend: nativ indisponibil (...); serverul ruleaza pe Java pur
```
și serverul ajunge la `Done` și acceptă un client normal.

**Dacă mesajul lipsește:** modul nu s-a încărcat → problemă de `mods.toml`.
**Dacă serverul nu pornește:** modul nu e pur → se reface, nu se patch-uiește.

### Pasul 3 — Tenet construit din sursă

```bash
git clone -b 1.16.5 https://github.com/TiangongCraft/Tenet
cd Tenet && ./gradlew build
```

**Criteriu de trecere:** pornește, acceptă un client Forge 1.16.5 normal, și încarcă un mod Forge de test + un plugin Bukkit de test în același proces.

### Pasul 4 — Baseline, măsurat

**Înainte de orice optimizare.** Profil la 20 jucători simulați (boți), lume fixă, aceleași moduri.

**Criteriu de trecere:** un fișier cu profil real, care arată unde se duce timpul de tick. Fără el, orice decizie de portare e o presupunere.

**Regula de portare:** intră în Rust doar ce trece de **2% din timpul de tick**. Sub asta, câștigul maxim e mai mic decât costul întreținerii a două limbaje.

### Pasul 5 — Portare, cu dovezi

Pentru fiecare bucată:

1. Profil arată >2% din tick.
2. Codul e **pur**: aceleași intrări → aceleași ieșiri, fără stare globală, fără obiecte Java.
3. Port în Rust.
4. Paritate: `bench/holdout_parity.py` + cazurile specifice bucății.
5. Holdout: cazuri generate pe care autorul portului **nu le-a văzut**.
6. Comutator: `OXIHYBRID_DISABLE=1` → Java pur, fără cod mort.
7. Dacă e mai lent per apel decât Java, **rămâne oprit**. Fără excepții.

**Criteriu de trecere:** toate 7, plus un număr măsurat înainte și după, pe aceeași mașină, cu aceeași sarcină.

### Pasul 6 — Loader propriu (opțional, ultimul)

**Nu începe aici.** Un server stabil fără loader propriu e mai valoros decât un loader propriu fără server stabil.

Dacă se ajunge aici: modelul e `.hmod` din Horizon — compilat împotriva unui commit exact, refuzat la încărcare dacă nu se potrivește. Nu încercare-și-eroare la runtime.

---

## 4. Reguli de lucru, fără excepție

### Cifre
- Zero cifre inventate. Zero estimări prezentate ca măsurători.
- Fiecare număr are o comandă care l-a produs, în același commit.
- Unde nu există măsurătoare, se scrie „nu există măsurătoare".

### Cod
- Zero cod Mojang în repo. Serverul se construiește local dintr-un script care descarcă jar-ul oficial.
- Zero cod străin copiat. Din proiectele externe se ia **metoda**, nu codul.
- Fiecare bucată din Rust are variantă Java echivalentă și comutator.
- Nicio bucată nu se activează până nu trec toate cazurile de paritate ȘI holdout-ul.

### Teste
- Un test care trece fără să poată eșua e mai rău decât lipsa lui. Se verifică introducând deliberat un defect și confirmând că testul îl prinde.
- Oracolul de paritate trebuie să fie **independent**, nu doar lent. Dacă împarte cod cu ce verifică, verifică nimic.
- Cazurile de holdout se generează, nu se aleg. Altfel cine le scrie le poate „potrivi".

### Distribuire
- GPL-3.0 de la Tenet se respectă sau nu se folosește Tenet.
- Orice publicare (repo public, release, anunț) cere acord explicit înainte.

---

## 5. Ce am învățat deja, și nu se repetă

Acestea au fost plătite deja. Nu le plăti din nou.

| Greșeală | Costul | Regula |
|---|---|---|
| Holdout care genera 0 perechi în 2 din 8 cazuri | un test care trecea fără să testeze | verifică numărul de cazuri efective, nu doar „PASS" |
| Oracol care folosea aceeași funcție ca modelul | nu prindea niciunul din 3 bug-uri introduse | oracol independent, formulat altfel |
| `mods.toml` scris ca JSON | nu s-ar fi încărcat niciodată | TOML, nu JSON |
| Verificator care citea comentariile ca pe cod | raportează „folosim Side.CLIENT" când comentariul explica de ce NU | scoate comentariile înainte de a căuta tokeni |
| `CatServer/CatServer` (5★, gol) confundat cu repo-ul real | decizie pe date false | verifică repo-ul prin API înainte de a-l numi |
| Linear cu team_id ghicit | `Entity not found` | ia ID-urile din listări, nu din memorie |

---

## 6. Ce trebuie să dea proprietarul

Ca să nu se blocheze pe presupuneri:

1. **Versiunea Forge exactă** — Tenet 1.16.5 folosește `36.2.42`; dacă modurile cer alta, se aliniază la ele.
2. **Lista de moduri** — nume + versiune + dacă au parte de client.
3. **Lista de pluginuri** — nume + versiune.
4. **Specificații server** — CPU, RAM, OS, versiunea Java.
5. **Câți jucători simultan** e ținta.

Fără 1–3, pașii 3–5 nu pot începe. Fără 4–5, rezultatele din pasul 4 nu se pot compara cu nimic.

---

## 7. Cum arată succesul

Nu „merge mai repede". Ci:

- Un client Forge 1.16.5 **nemodificat** intră pe server și joacă.
- Un mod Forge de test și un plugin Bukkit de test rulează în același proces.
- `OXIHYBRID_DISABLE=1` → serverul merge, mai încet, fără nicio eroare.
- Există un tabel cu profil înainte/după, pe aceeași mașină, cu aceeași sarcină.
- Fiecare rând din tabel are comanda care l-a produs.
- Modurile noastre se încarcă pe un Forge pur, fără serverul nostru.

Dacă unul dintre punctele astea lipsește, proiectul nu e gata — indiferent ce arată site-ul.
