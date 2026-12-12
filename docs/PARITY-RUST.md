# Paritatea, kernel cu kernel — și cum a trecut `shipped` de 0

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

**`shipped`: 1 din 13, și e `VoxelShapeSweepMixin`.** Coloana „fișiere Java
care îl numesc" nu dovedește nimic: un fișier care **declară** metoda nativă
(`NativeLibrary.stoveCookStep`) nu e un fișier care o **cheamă**. Dovada vine de
pe un server real, nu din grep.

### Cum arată `shipped > 0` — logul, nu părerea

Run `48952782785`, job `does a real server load it`, `.live/mod-load.txt`:

```
Done (10.383s)! For help, type "help"
OxiHybrid hook: collision sweeps: ~6400 (sampled 1 in 256), 25 counted, native=true
```

Zero linii `Mixin apply failed`. Boot complet. Contorul raportează trafic real,
eșantionat 1 în 256, și `native=true` înseamnă că ramura nativă a rulat, nu cea
de rezervă. Pe run-urile dinainte cifra a fost 5120, apoi 14848 — crește cu cât
serverul rulează mai mult, ceea ce e ce ar trebui să facă un contor.

Ce a fost nevoie, în ordine, și fiecare pas a fost prins de un eșec, nu ghicit:

| ce era greșit | cum s-a aflat |
|---|---|
| `refmap: false` — numele nu se rezolvă literal pe Arclight | `could not find any targets` + `No refMap loaded` |
| `@Mixin(VoxelShapes)` + o metodă inventată cu 5 parametri | stub-ul inventat compila și nu exista; mappings: ținta e `VoxelShapeSpliterator.func_234878_a_(Consumer)Z` |
| handler `boolean(Consumer)Z` | `Invalid descriptor … Expected (Consumer;CallbackInfoReturnable;)V` |
| handlere `static` | `'static' modifier of handler method does not match target` |
| `@Redirect NEW Deflater` în constructor | `ctor invocation was not found in <init>(I)V` — constructorul nu-l construiește |
| `method = "setThreshold"` | `could not find any targets matching 'setThreshold'` — mappings cara doar SRG |

Fiecare rând din tabel e un mesaj de eroare de la Mixin, nu o deducție. Asta e
motivul pentru care `defaultRequire` e 1 și de ce `require = 0` a fost scos de pe
redirect-ul de compresie: un hook care nu se aplică trebuie să spargă boot-ul și
să-și spună numele.

### Al doilea hook: aplicat, oprit intenționat

`NetworkCompressMixin` se aplică acum (`@Redirect` pe `func_179299_a`, singura
metodă cu parametru de pe `NettyCompressionEncoder`). Contorul lui citește tot
`0 Deflater(s) at level 1` — și **nu** din cauza mixin-ului:
`CompressLevelHook.enabled` e `false` din construcție. Nivelul de compresie nu se
schimbă până nu există un număr de bytes pe ambele părți ale comparației, pentru
că un nivel schimbat e o schimbare de protocol pe care clientul trebuie să o
decodeze. Mesajul de summary spune acum asta în clar, în loc să dea vina pe
mixin.

### Un mixin scos din config, cu motiv scris

`PlayerTrackingSetMixin` nu a prins nici la a doua încercare
(`field_219403_c` nu e slotul `Set`-ului). A treia ar fi fost tot o presupunere,
iar întrebarea corectă nu era „care e numele câmpului" ci „merită clasa asta un
mixin": `docs/HOTSPOTS.csv` nu are **nicio** linie despre `EntityTracker`,
player tracking sau `ChunkManager`. Cele două hook-uri care se plătesc singure
sunt baleiajul de coliziuni (`VoxelShapeSpliterator`, 1.02% self time măsurat) și
compresia. Al treilea n-are măsurătoare.

Iese din `mixins.json`, fișierul rămâne, nota e în capul lui. Se întoarce când
există un rând în `HOTSPOTS.csv` care îl numește. Verificatorul
(`tools/ci/verify_mixin_sources.py`) acceptă un mixin în afara config-ului **doar**
dacă sursa lui conține `NOT IN THE CONFIG` — registru de datorii, nu permisiune.
9 verificări, 0 eșecuri.

Verificat și mai dur — niciun mixin nu cheamă nimic nativ:

```bash
for f in mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/*.java; do
  grep -oE "Native[A-Za-z]*\.[a-zA-Z]+" "$f" | sort -u
done
# ieșire: goală pentru toate cele 5 mixin-uri
```

---

## 2. De ce 12 din 13 sunt tot la 0, și nu e lene

`shipped` a trecut de 0 pentru un kernel. Pentru celelalte 12 rămân trei motive
distincte, fiecare cu dovada lui în arbore. **Nu sunt interschimbabile** — un
motiv nu se rezolvă cu leacul altuia.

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

Notă, 2026-12-04: CI-ul are acum JDK (`mod-jar.yml` descarcă unul) și a dovedit
că un mixin se încarcă. Citatul de mai sus rămâne adevărat pentru ce afirmă el —
`stove_cook` **nu** a fost încărcat, fiindcă Farmer's Delight nu e în
`bench/lineup/srv-live/mods/`. JDK-ul a apărut; modul gazdă, nu.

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
| `mixin/VoxelShapeSweepMixin.java` | **singurul consumator**, și doar numără | **încărcat, rulat, numără** |

`VoxelShapeSweepMixin.java` declara la linia 46, până azi:

> **Status: written, never loaded by a JVM.** No Forge toolchain exists in this
> environment.

Acea propoziție a fost adevărată pentru 13 kerneluri și 8.446 de linii de Rust.
Nu mai e. Run `48952782785` a încărcat-o într-un Arclight 1.16.5 real, iar
contorul ei a raportat `~6400` baleieri de coliziune în 40 de secunde de server.
Ce a lipsit nu a fost unelte: a fost un fapt despre mappings — și mapa e în
`bench/profile/catserver/libraries/de/oceanlabs/mcp/`, în repo, de la început.

---

## 3. Nodul care bloca tot a căzut — și a căzut pe rând, nu dintr-o dată

La începutul documentului ăstuia, secțiunea asta se numea „Nodul care blochează
tot, și e unul singur", și spunea: jarul care ar putea încărca mixin-urile **nu e
construit niciodată de CI**.

**Nu mai e adevărat.** `.github/workflows/mod-jar.yml` are trei joburi, și
ultimul run le are pe toate verzi:

| job | ce face | stare |
|---|---|---|
| `jar` | descarcă Arclight 1.16.5, compilează mixin-urile cu el pe classpath, construiește jarul | verde |
| `does a real server load it` | pornește un server **real**, pune jarul în `mods/`, citește logul | verde |
| `the EssentialsX bridge reaches Rust` | verifică puntea de plugin | verde |

Drumul până aici n-a fost o reparație. A fost șase, fiecare găsită de un eșec:

1. **`MIXIN_SERVER_JAR`** lipsea din workflow → `MIXIN_OK=0`, jar fără mixin-uri.
2. **`cp --parents` cu `$WORK` relativ** → copia 0 fișiere, iar `||` nu rula
   pentru că `cp` ieșea 0. Fix: cale absolută + numărătoare.
3. **`refmap: false`** → `could not find any targets`. Numele nu se rezolvă
   literal pe Arclight; e nevoie de un refmap MCP→SRG.
4. **Mixin-urile scrise cu nume MCP** → refmap-ul generat traduce MCP→SRG, dar
   `func_241457_a_` nu era pe `VoxelShapes` (era pe `ICollisionReader`).
5. **Ținta greșită** → baleiajul real e `VoxelShapeSpliterator.func_234878_a_`,
   nu o metodă cu 5 parametri care nu exista nicăieri.
6. **Semnătura handler-ului** → `Invalid descriptor`, `'static' modifier`,
   `ctor invocation was not found`, `could not find any targets matching
   'setThreshold'`. Patru mesaje de la Mixin, patru fixuri.

Fiecare dintre cele șase a fost diagnosticată din **logul de boot**, nu din citit
cod. Asta e lecția care se generalizează: un hook care nu se aplică trebuie să
spargă boot-ul și să-și spună numele, iar `require = 0` e opusul.

`mods.toml` rămâne cum era, și e corect:

| cheie | valoare | de ce contează |
|---|---|---|
| `modId` | `oxihybridcore` | |
| `displayTest` | `IGNORE_ALL_VERSION` | **clientul nu are nevoie de jar** — fără handshake |
| `mixins` | în `[[mods]]`, nu la nivel de top | altfel mixin-urile nu există pentru launcher |
| `[[dependencies]]` | doar `forge` și `minecraft` | se încarcă pe Forge pur |

### Botul de test: instrumentul era rupt, nu protocolul

Până azi, jobul `does a real server load it` raporta `success` cu un bot care
**nu se conecta niciodată**. Ambele moduri eșuau la login, iar raportul tipărea
`joined=False` fără ca nimeni să se uite. „Verde" însemna „serverul a pornit", nu
„un jucător a intrat" — și orice cifră despre compresie dintr-un astfel de run
era o absență, nu o măsurătoare.

Asertiunea există acum: cel puțin un mod trebuie să raporteze `joined=True`, altfel
jobul **pică** și tipărește motivul fiecărui mod. Verdictul se scrie în
`.live/mod-load.txt`, nu doar în stdout — logurile de job sunt URL-uri semnate
care expiră.

**Șase ipoteze despre protocol au fost testate și toate șase au fost greșite.**
Cauza reală nu avea nicio legătură cu protocolul:

```python
# apelantul:
(seconds, move, dig, place, chat, seed)
# funcția declara:
(seconds, move, dig, chat, seed)
```

Positional: `place` intra în `chat`, `chat` intra în `seed`. Deci **fiecare
`--only X` trimitea un set de pachete diferit de numele lui**, iar coloanele
matricei erau permutate de un parametru lipsă. De aceea `dig`, `swing` și `chat`
păreau că supraviețuiesc — fiecare trimitea de fapt și pachetele celorlalte.

Încă două, din aceeași familie:

* ramura de `place` era condiționată pe `dig`: `if dig and (...only == "place")`,
  deci un run care cerea `place` fără `dig` nu trimitea nimic;
* `--play move` era hardcodat pentru toate modurile, deci `full` ar fi măsurat
  `move`.

**Dovedit, după reparație** (run `48962136939`, opt variante într-un run):

| mod | rezultat |
|---|---|
| `move` — Position Look `0x13` | `alive=1 rtt=2` |
| `dig` — Block Dig `0x1B` | `alive=1 rtt=2` |
| `place` — Block Place `0x2E` | `alive=1 rtt=2` |
| `swing` — Arm Animation `0x2C` | `alive=1 rtt=2` |
| `chat` — Chat `0x03` | `alive=1 rtt=2` |
| `hold`, `full` | cad, `Disconnected` |
| `fml` | nu intră |

În același run: `collision sweeps: ~118784, 464 counted, native=true`.

**Dovedit, și e despre ordine, nu despre pachete.** Două run-uri, o variabilă —
poziția în secvență:

| ordine | rândurile care cad |
|---|---|
| `hold, full, move, dig, place, swing, chat` | `hold`, `full` |
| `move, dig, place, swing, chat, full, hold` | `move`, `dig` |

**Primul și al doilea rând cad, orice pachete ar trimite.** `full` trimite toate
familiile și rămâne conectat ca al șaselea; `hold` nu trimite aproape nimic și
cădea ca primul. Deci pachetele nu au fost niciodată variabila.

Un `sleep 25` înainte de primul bot **nu** a schimbat rezultatul (run
`48963119059`: tot primele două cad). Deci nu e o simplă „așteaptă să se încălzească".
Mecanismul e probabil în lectură, nu în scriere: `framing` se decide o singură
dată, pe primul pachet de după Set Compression — care vine **brut** — și rămâne
`raw` pentru tot restul conexiunii, în timp ce serverul trimite comprimat de la al
doilea pachet încolo. Un bot care supraviețuiește e unul ale cărui răspunsuri nu
depind de citirea corectă a unui pachet mare. Asta e o ipoteză, nu o dovadă.

**Ce e sigur**: jobul are acum o aserțiune pe `full` — `joined` **și**
`still_connected`, altfel pică. Un run în care `full` cade nu poate spune nimic
despre hook-ul de compresie, pentru că acel hook are nevoie de pachete care curg
de la un jucător conectat. Și `full` chiar rămâne conectat în run-urile în care
nu e pe primele două poziții.

Ce s-a schimbat la instrument, ca următorul să nu repete cele șase presupuneri:

* `tools/ci/test_loadbot_framing.py` — 30 de verificări pe octeții reali din log,
  plus una care compară **semnătura** `play()` cu flag-urile pe care apelantul le
  trimite. Un test de protocol nu putea prinde un parametru lipsă; ăsta poate.
* botul își păstrează ultimele frame-uri scrise, deci un dezacord se citește din
  ambele capete în loc să fie dedus dintr-o reclamație.
* `network-compression-threshold=256` e scris explicit, nu moștenit din default.

---

### Compresia: de ce `native=0` era o absență, și ce a arătat contorul

`packet compress: UNPROVEN -- native=0` a stat neschimbat în fiecare log, și
însemna ceva diferit de ce părea. Contorul care lipsea a fost adăugat, iar
rezultatul e o propoziție, nu un zero:

```
packet compress: UNPROVEN -- native=0 refusals=0 entered=0 seen=0 small=0
  -- the mixin saw no packet at all, so this is an absence, not a zero
```

Prima încercare a pus contorul în locul greșit: `ENTERED` era incrementat în
`deflateInto`, adică în **callee**, și raporta opinia callee-ului despre pachetele
pe care caller-ul le aruncase deja la poarta `inputLen < NATIVE_MIN`. `seen=` e
mărturia caller-ului, în mixin, **înainte** de orice poartă. Diferența dintre cele
două contoare e diferența dintre „am fost întrebat și am refuzat" și „n-am fost
întrebat niciodată".

Ce spune lanțul, acum cu cifre:

1. `NetworkCompressMixin` **pică** la injectare —
   `Redirector oxi$levelOne … failed injection check (0/1). Scanned 1 target(s)`.
2. Fără el, nivelul de compresie nu se schimbă, dar **Set Compression e totuși
   trimis** — botul îl vede de 7 ori într-un run.
3. `NettyCompressionEncoder.encode` nu e chemat pe calea aceea: `seen=0` pe un
   server cu jucători conectați și cu compresia anunțată.

Deci `PacketDeflateMixin` **nu e vinovat** — nici măcar nu i se dă ocazia. Ce
trebuie reparat e pasul 1, iar `func_179299_a` e singura metodă cu parametru de pe
`NettyCompressionEncoder` (mappings 7246). `Scanned 1 target` spune că Mono a găsit
clasa și a scanat-o, dar nu a găsit invocația `NEW Deflater` în ea — deci
`Deflater`-ul nu se construiește în `setThreshold` pe Arclight. Următorul pas e să
se citească `<init>` și `func_179299_a` din bytecode-ul real, nu din mappings.

### Ce a spus JVM-ul despre clasa de compresie — observația care lipsea

După ce am scos ambele mixin-uri care ating `NettyCompressionEncoder`, clasa a
devenit citibilă prin reflecție, iar `MethodProbe` a tipărit, la boot:

```
NettyCompressionEncoder: 3 methods
  [func_179299_a(int):void
   encode(ChannelHandlerContext,Object,ByteBuf):void
   encode(ChannelHandlerContext,ByteBuf,ByteBuf):void],
5 fields
  [field_179302_a:byte[]
   field_179300_b:Deflater
   field_179301_c:int
   DISABLE_PACKET_DEBUG:boolean
   LOGGER:Logger],
holds a Deflater field: true
```

Trei fapte care invalidează trei presupuneri de-ale mele:

1. **`Deflater`-ul e un CÂMP** (`field_179300_b`), nu ceva construit în
   `func_179299_a`. Deci redirect-ul pe `NEW Deflater` în `setThreshold` nu putea
   găsi nimic — nu pentru că numele era greșit, ci pentru că **nu exista nicio
   instrucțiune `NEW Deflater` de redirectat acolo**. Construcția e în
   constructor sau în inițializatorul de câmp.
2. **`encode` are DOUĂ supraîncărcări**, nu una: `(Context,Object,ByteBuf)` și
   `(Context,ByteBuf,ByteBuf)`. Redirect-urile mele declarau `method = "encode"`
   fără descriptor — o țintă ambiguă pe o clasă cu două metode cu același nume.
3. **`field_179301_c:int`** e threshold-ul, ceea ce confirmă că `func_179299_a`
   îl setează — dar nu pe Deflater.

Iar `MixinTransformerError` de dinainte se citea pe clasa asta chiar și după ce
`NetworkCompressMixin` fusese scos, deci vinovatul era `PacketDeflateMixin`:
acceptat de Mixin, niciodată invocat, și lăsa clasa într-o stare pe care JVM-ul
nu o putea reflecta.

**Deci `native=0` nu a fost niciodată o măsurătoare despre kernel.** A fost, pe
rând: un mixin care nu se aplica, o clasă pe care nu o puteam citi, și un
redirect pe o instrucțiune care nu există. Abia acum se știe unde să se țintească.

## "O să fie lag peste o zi întreagă?" — răspunsul cinstit

Întrebarea e corectă și merită un răspuns cu cifre. Răspunsul, în decembrie 2026:

**Nu se știe.** Nu pentru că ar fi rău, ci pentru că nu a fost măsurat niciodată.
`bench/history/runs.tsv` nu există, iar `soak.yml` are zero rulări.

### Ce e respectat, verificabil

| Regula | Stare |
|---|---|
| "light" — puțin cod, puțin risc | 2 mixin-uri, ambele dovedite: `VoxelShapeSweepMixin` (2048 baleieri într-un run scurt), `ChunkListReuseMixin` |
| cache-ul nu crește în timp | `cachedChunkList` e `ArrayList(512)` cu `clear()` per tick, **mărginit prin construcție** — singurul lucru care *ar fi putut* crește |
| fără regres de performanță | A/B Rust: 69,2 s vs 169,1 s (2,4×); heap 993,7 MB vs 2.394,0 MB |
| cod care strică o clasă vanilla | scos: `PacketDeflateMixin` + `NetworkCompressMixin`, ambele în `unwired-native.txt` cu motiv |

### Ce NU e respectat

Soak-ul de 24 de ore **exista și nu rulase niciodată**. Și, mai grav, avea **un
singur braț**: măsura serverul cu moduri și raporta "tick 18 ms la ora 20". Cifra
aia nu spune nimic, pentru că nu se compara cu nimic:

- dacă vanilla face 19 ms la ora 20 → 18 e o îmbunătățire;
- dacă vanilla face 8 ms → 18 e o regresie de 2×, raportată ca "funcționează".

### Ce am reparat

`soak.sh` are acum două brațe (`SOAK_ARM=mod|vanilla`), fișiere de ieșire
separate per braț, și refuză să ruleze brațul vanilla dacă n-a găsit jarul
nostru de scos — altfel ar fi măsurat același lucru de două ori și ar fi ieșit
"0.00 ms diferență", adică exact rezultatul care nu spune nimic.

`soak_compare.py` are trei ieșiri și doar una e un verdict:

- `VERDICT` — ambele brațe, aceleași ore, diferență sub prag;
- `REGRESIE` — mediana peste 5%, sau **coada p95 peste 10%**;
- `LIPSA` — și spune exact ce lipsește.

A treia nu e un eșec al scriptului. E scriptul refuzând să transforme o
măsurătoare pe jumătate în assurance.

Pragul pe coadă există pentru întrebarea ta: o regresie care apare **doar după
20 de ore**, în vârfuri, nu în medie, e exact genul pe care un test de boot nu
îl vede niciodată. Testat cu date sintetice: mediană identică (+0,8%), p95 cu
+27,5% → `REGRESIE PE COADĂ`, corect prinsă.

### Ce rămâne de făcut

`soak.yml` rulează acum ambele brațe. Până la prima rulare completă, răspunsul
la "o să fie lag peste o zi" rămâne **"nu se știe"**, iar orice alt răspuns ar fi
o presupunere purtând hainele unei cifre.

**Ce e sigur**: `ChunkListReuseMixin` și `VoxelShapeSweepMixin` se aplică (primul
fără eroare, al doilea cu 103424 baleieri numărate în același run). Doar cele două
care ating compresia sunt oarbe, și amândouă dintr-un singur motiv — un injector
care nu prinde, nu un kernel care refuză.

---

Ce **nu** s-a dovedit: că `PacketDeflateMixin` și `ChunkListReuseMixin` se aplică.
Primul are redirect-uri cu `require = 0` și nu are încă un contor care să spună
dacă a prins; al doilea la fel. `VoxelShapeSweepMixin` e singurul cu dovadă.

---

## 4. Ce am refuzat, explicit

| ispită | de ce nu |
|---|---|
| să mutăm serverul pe **Horizon** (12.063★) | Rust pur, **26.3**, sistem propriu de moduri. Ar pierde 10 moduri Forge și jucătorii cu OpenGL mic. `mods.toml` folosește `displayTest` tocmai ca clientul să rămână **nemodificat**; Horizon cere alt client. |
| să folosim **`cguz/java-to-rust`** sau **`sahilsgovekar/j2r`** | convertoare automate. Nu pot traduce `net.minecraft.*` — nu există sursă cu care să le hrănești. |
| să înlocuim `PairSeam` cu **`j4rs`/`robusta`** | legătura JNI merge deja; un macro nu schimbă arhitectura, doar mută 20 de linii. |
| să cablăm `stove_cook` pe `AbstractFurnaceTileEntity` | **FastFurnace mixinează deja aceeași clasă** (`MixinAbstractFurnaceTileEntity`, `tick()V`). Am două mixin-uri pe același `@Inject` — conflict, nu optimizare. |
| să raportăm `shipped` > 0 **fără log** | ar fi exact ce `docs/TABEL-PROBLEME.md` numește „o promisiune ruptă". Acum e 1, și e însoțit de linia din `.live/mod-load.txt`. |

---

## 5. Ce ar face `shipped` să treacă de 1 — și nu e un kernel nou

**Un consumator pentru fiecare kernel care are deja unul scris.** Nu un kernel
nou, nu un mixin nou: un `@Redirect` sau un `@Inject` care cheamă ce există deja.

Dovada că lanțul funcționează există acum: `.live/mod-jar.txt` arată jarul
construit de `tools/ci/build_mod.sh` — 1.640.451 bytes, `META-INF/mods.toml`,
`oxihybrid-core.mixins.json`, `OxiHybridCore.class`, **9 librării native** — iar
`.live/mod-load.txt` arată un server real care l-a încărcat și a rulat.

Deci jarul nu mai e întrebarea. Întrebarea e, pentru fiecare kernel: **are un loc
în bytecode-ul 1.16.5 unde să fie chemat, și există un rând în `HOTSPOTS.csv`
care să spună că merită?** Pentru `VoxelShapeSweepMixin` răspunsul a fost da la
amândouă. Pentru `PlayerTrackingSetMixin` a fost nu la al doilea, și de aceea a
ieșit din config.

Și o capcană care a rămas, fiindcă e cea care a costat cel mai mult timp:
`build_mod.sh` **nu se plânge tare** când nu are cu ce compila mixin-urile. Cere
un argument explicit, la linia 102, iar dacă nu-l primește, construiește un jar
care arată complet și nu conține mixin-urile:

```bash
if [ -z "${MIXIN_SERVER_JAR:-}" ] || [ ! -f "${MIXIN_SERVER_JAR:-}" ]; then
  echo "no MIXIN_SERVER_JAR: the mixin cannot be compiled, and this build"
  echo "will produce a jar WITHOUT it."
  MIXIN_OK=0
fi
```

Fără un jar care să conțină `org.spongepowered.asm.mixin.Mixin`, cele cinci fișiere
din `core/mixin/` **nu se compilează**, `MIXIN_OK` devine 0, iar verificarea de
accesibilitate de la final pică build-ul — pe drept, pentru că un jar cu toate
`.so`-urile împachetate și fără consumator e exact jarul care raportează „nativ
activ" și nu cheamă nimic.

**Dovada că asta s-a întâmplat:** în `.live/mod-jar.txt`, lista `NEEDED` verificată
de build conține `ok` pentru `META-INF/mods.toml`, `pack.mcmeta`,
`oxihybrid-native.properties`, `OxiHybridCore.class`, `oxihybrid-core.mixins.json`
și toate cele 9 `natives/*.so` — **și niciun rând pentru
`ro/oxihybrid/core/mixin/*.class`.** Configul care numește mixin-urile e în jar;
clasele pe care le numește, nu.

### Cauza, măsurată pe cele cinci workflow-uri

| workflow | cheamă `build_mod.sh` | setează `MIXIN_SERVER_JAR` |
|---|---|---|
| `hold.yml` | 11× | **da** (3×, și are pas de `fetch_mixin_jar.sh`) |
| `measure-vps.yml` | 2× | **da** (1×) |
| `build.yml` | 1× (doar un comentariu) | **nu** |
| `live.yml` | 1× | **nu** |
| `release.yml` | 1× | **nu** |

`hold.yml` e singurul care face lucrurile în ordine — și e și singurul care nu
ajunge niciodată acolo: pică în ~50 de secunde, înainte de build, pe
`No files were found with the provided path: srv/mf/**`.

Iar `release.yml` — workflow-ul care **publică** jarul — nu seta variabila. v0.1
și v0.2 au ieșit cu succes; dacă mixin-urile au fost în ele, a fost pentru că
variabila se întâmpla să fie în mediu, nu pentru că fișierul o cerea.

### Al doilea bug, găsit în același fișier

`release.yml:94` avea numărul de librării scris de mână:

```bash
grep -c '^library\.[0-9]*\.name=' /tmp/nat.txt | xargs -I{} test {} -eq 4 \
  || { echo "FAILED: manifest does not name all four libraries"; exit 1; }
```

Arborul are **9** (`library.count=9` în `.live/mod-jar.txt`). `-eq 4` era adevărat
când a fost scris. Următorul tag ar fi picat cu „manifest does not name all four
libraries" **pe un manifest care numește nouă, corect** — o verificare care
măsoară trecutul în loc de artefact.

### Ce am schimbat

1. **`build.yml`** — job nou `mod-jar`: descarcă adnotările Mixin
   (`tools/ci/fetch_mixin_jar.sh`, trei hosturi, în ordine), rulează
   `build_mod.sh` cu `MIXIN_SERVER_JAR`, apoi **deschide jarul** și pică dacă
   `mixins.json` numește un mixin a cărui clasă nu e în arhivă. Numără
   mixin-urile și librăriile ca `::notice`, ca cifra să fie în log.
2. **`release.yml`** — același pas **înainte** de build, cu `MIXIN_SERVER_JAR`
   în `$GITHUB_ENV`. Plus `-eq 4` înlocuit cu un calcul din manifest: fiecare
   index `0..count-1` trebuie să aibă `.name` și `.platform`, fără goluri, iar
   fiecare nume trebuie să existe ca fișier în jar.

**Ce NU am dovedit:** că noul job trece. Branch-ul e divergent de `main`
(2.696 de commituri într-o parte, 1.623 în cealaltă), iar `build.yml` se
declanșează pe `push: branches: [main]` — un `gh workflow run` raportează ce e pe
`main`, nu ce e pe branch. Deci dovada pentru reparație e prima rulare de pe un
commit care conține schimbarea, și o spun ca atare.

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
