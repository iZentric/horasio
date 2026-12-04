# Un mod și un plugin, mutate în Rust. Concret.

Asta e livrabilul pe care l-ai cerut în runda 10: „ia de pe internet un mod și
un plugin, vezi ce versiuni au, fă-le Rust-ified, testează-le pe forkul nostru”.

Ce s-a putut face aici și ce nu, spus de la început:

| Ce ai cerut | Ce s-a făcut | Ce lipsește |
|---|---|---|
| ia un mod și un plugin de pe internet | Farmer's Delight 0.6.0 (branch `1.16.5`), EssentialsX 2.22.0 (branch `2.x`) | — |
| vezi ce versiuni au | da, prin GitHub API + taguri de release | — |
| fă-le Rust-ified | două kernel-uri Rust noi + trei patch-uri Java reale | kernel-urile **nu sunt compilate** aici: nu există Rust |
| testează-le pe forkul nostru | patch-urile **aplică** pe sursa upstream reală și rezultatul **parsează** ca Java; vectorii de aur trec | nu există server pornit nicăieri; un fork nu ajută la asta |

Apropo de „testează-le pe forkul nostru”: **nu există un fork al nostru**. Am
verificat 278 de forkuri ale lui Tenet (`docs/FORKURI-SI-REDDIT.md`) și niciunul
nu aduce nimic. Un fork propriu ar fi o copie care moare când moare repo-ul, iar
testarea nu se face pe un fork, se face pe **sursa pe care o compilezi**. Aici
asta lipsește: un JDK.

---

## 1. Modul: Farmer's Delight

**De ce acesta.** L-ai propus tu în runda 6. Are `tile` care ticăie (cuptor,
cratiță), are mixin-uri proprii, are licență MIT — deci putem livra un patch ca
diff, legal, fără să redistribuim jar-ul.

**Versiunea:** `vectorwing/FarmersDelight`, branch `1.16.5`, `mod_version 0.6.0`,
Forge `36.1.0`, 492 de stele, ultimul push 2026-09-17.

### Ce am mutat

Doar bucla de numărare din `StoveTileEntity`:

```java
++cookingTimes[i];
if (cookingTimes[i] >= cookingTimesTotal[i]) { /* rețetă, output */ }

// și, când cuptorul e stins:
cookingTimes[i] = MathHelper.clamp(cookingTimes[i] - 2, 0, cookingTimesTotal[i]);
```

Aritmetică pe `int`, șase sloturi, de două ori pe tick. Nimic care atinge lumea.

### Ce a rămas în Java, și de ce

Tot restul. Rețeta (`getMatchingRecipe`) citește `RecipeManager` — lume. Output-ul
(`ItemUtils.spawnItemEntity`) creează o entitate — lume. Particulele, doar pe
client. `inventory.setStackInSlot` — inventar. Astea nu trec granița, niciodată.

### Cele trei lucruri pe care le-am păstrat *intenționat* necurățate

1. **`cookingTimes` nu se resetează la terminare.** Java golește slotul și lasă
   contorul acolo unde e. Un port care l-ar reseta ar fi „mai curat” și ar
   schimba comportamentul la a doua gătire din același slot.
2. **`MathHelper.clamp` cu `max` negativ** întoarce negativ, nu zero. Reproducem.
3. **Overflow**: Java se învârte la `i32::MAX`. Noi refuzăm cu `ERR_OVERFLOW` și
   JVM-ul rulează Java. Asta e **singura** divergență și e scrisă în
   `bench/golden/stove_vectors.json` la cheia `divergence`, nu ascunsă.

### Fișiere

```
native/kernels/stove_cook/src/lib.rs         logica, cu Java-ul citat în cap
native/kernels/stove_cook/src/jni.rs         suprafața FFI
native/kernels/stove_cook/tests/golden.rs    7 cazuri lit + 4 cool + divergența
bench/golden/gen_stove_vectors.py            transcrierea Java, sursa vectorilor
bench/golden/stove_vectors.json              vectorii, verificați că nu-s editați
patches/farmers-delight/0001-stove-tick-native.patch
patches/farmers-delight/files/.../OxiStoveBridge.java
```

### Cum arată patch-ul în cod

```java
boolean oxiNative = OxiStoveBridge.cookStep(cookingTimes, cookingTimesTotal,
                                            oxiOccupied, oxiReady, INVENTORY_SLOT_COUNT);
...
if (oxiNative) {
    oxiFinished = oxiReady[i] == 1;
} else {
    ++cookingTimes[i];
    oxiFinished = cookingTimes[i] >= cookingTimesTotal[i];
}
```

`oxiNative` e `false` pe orice server care nu rulează OxiHybrid. Atunci se
execută exact liniile de sus. Nu „echivalent” — identice.

---

## 2. Pluginul: EssentialsX

**De ce acesta.** L-ai ales în runda 5 („essentials sau altceva, ce consumă cât
de cât”). E cel mai folosit plugin Bukkit, și e exact cel pe care Mohist l-a
rupt cel mai vizibil — deci e și testul cel mai sever.

**Versiunea:** `EssentialsX/Essentials`, branch `2.x`, ultimul release `2.22.0`
(2026-05-31), GPL-3.0, 2.317 stele, ultimul push 2026-11-03.

### Ce am mutat

`User#checkActivity()` — decizia „îl dau AFK / îl dau afară / nimic”. Nu acțiunea:
acțiunea înseamnă `setAfk` (declanșează un event), `kickPlayer` (vorbeste cu
rețeaua), `dispatchCommand` (rulează comenzi de admin). Toate trei rămân în Java,
pe main thread.

**Important:** decizia se ia **în batch**. `EssentialsTimer` parcurge toți
jucătorii la fiecare tick. Un apel JNI per jucător ar costa mai mult decât
aritmetica pe care o înlocuiește. Deci: un apel per tick, pentru toată lista.

### Ce a ieșit la iveală scriind portul

Un caz pe care prima versiune l-a greșit, și pe care testul l-a prins:

Când `lastActivity == 0` — valoarea pe care **EssentialsX o scrie singur** după
ce dă pe cineva afară — garda de grație (`now - lastActivity <= 10000`) **nu**
blochează, pentru că diferența e `now`, adică ~1.8e12. Ramura de kick e
blocată de `lastActivity > 0`. Dar ramura de AFK **nu** e: `0 + 300*1000 < now`
e adevărat. Deci jucătorul e marcat AFK pe tickul următor.

Prima versiune a portului presupunea că ramura de kick „înghite” și ramura de
AFK. `last_activity_zero -> DECIDE_SET_AFK` a picat, și acum e fixat în
`bench/golden/afk_vectors.json`. Ăsta e genul de lucru pentru care merită scris
un test înainte de a crede un port.

### Fișiere

```
native/kernels/afk_idle/src/lib.rs            logica + cele două locuri unde NU e transcriere
native/kernels/afk_idle/src/jni.rs            FFI, un apel per batch
native/kernels/afk_idle/tests/golden.rs       14 cazuri single + un batch de 6 + 3 teste de contract
bench/golden/gen_afk_vectors.py               transcrierea Java
bench/golden/afk_vectors.json                 vectorii
patches/essentialsx/0001-user-checkActivity-split.patch
patches/essentialsx/0002-timer-batch.patch
patches/essentialsx/files/.../OxiAfkBridge.java
```

---

## 3. Cum arată „opțional” în cod, nu în promisiune

Ambele bridge-uri sunt **standalone**: nu importă nimic din OxiHybrid. Se leagă
printr-un `ServiceLoader`. Pe un server fără OxiHybrid, `ServiceLoader` întoarce
zero provideri la prima chemare, starea devine `DISABLED` și rămâne așa pentru
tot procesul.

Trei moduri de eșec, toate acoperite:

| Eșec | Ce se întâmplă |
|---|---|
| jar-ul OxiHybrid lipsește | zero provideri → `active()` = false, pentru totdeauna |
| `.so`-ul nu se încarcă | `UnsatisfiedLinkError` — prins ca `Throwable`, nu ca `Exception` |
| ABI diferit | `abiVersion()` != 1 → dezactivat, o linie în log |

Și un lucru care lipsește intenționat: **nu există retry**. Un tile entity care
ar reîncerca un apel nativ rupt la fiecare tick ar transforma un `.so` stricat
într-o sursă permanentă de excepții la 20 Hz.

---

## 4. Ce e verificat și ce nu

`python3 bench/verify_ports.py` → **47 de verificări, exit 0.** Ce face:

1. Copiază sursa upstream într-un director temporar, rulează `patch(1)` pe ea.
   Nu un parser scris de mine — `patch`, pentru că `patch` e ce va rula la tine.
2. Parsează rezultatul cu `java-parser` (gramatica Java pe care o folosește
   Prettier). Un patch care aplică dar lasă o acoladă deschisă pică aici.
3. Verifică că vectorii de aur **se potrivesc cu generatorul lor** — adică nimeni
   nu i-a editat ca să treacă testul.
4. Verifică că bridge-urile nu importă nimic din afara `java.*` și a pachetului
   gazdă, nu fac reflecție, prind `Throwable`.
5. Verifică că fiecare apel nativ are lângă el instrucțiunea Java originală.
   Fără asta, „fallback-ul” ar fi o minciună.
6. Verifică că `jni.rs` e declarat `pub mod jni;`. **Asta a prins un bug real:**
   la `spatial_hash`, fișierul exista de o rundă întreagă dar nu era declarat,
   deci `.so`-ul nu exporta nimic. Un fișier care nu e compilat nu e cod.

**Nu e verificat**, și rămâne BLOCKED în `scripts/verify-all.sh`:

- `cargo build` și `cargo test` pe cele trei kernel-uri — nu există Rust aici.
- `gradle test` pe Farmer's Delight și EssentialsX patchate — nu există JDK.
- Server pornit, jucător intrat, MSPT măsurat — nu există nici server, nici client.

Deci: **nu există nicio cifră de performanță în tot documentul ăsta.** Nu pentru
că n-am vrut să măsor, ci pentru că a măsura cere lucrurile din lista de mai sus.

---

## 5. Ce urmează, în ordine

1. `cargo test` pe cele trei kernel-uri. Dacă `golden.rs` trece, porturile sunt
   corecte pe toate cazurile scrise.
2. `cargo build --release` → `.so` → pus în `plugins/OxiHybrid/native/`.
3. `./gradlew build` pe Farmer's Delight patchat. Trebuie să iasă un jar care
   **pornește pe Forge pur**, fără OxiHybrid, și unde `OxiStoveBridge.active()`
   e `false`.
4. La fel pe EssentialsX patchat, pe Paper 1.16.5 pur.
5. Abia apoi: Tenet + amândouă + 20 de boți + spark.
6. Abia apoi: o cifră. Și dacă cifra nu justifică, scoatem kernel-ul.

Pașii 3 și 4 sunt cei care dovedesc criteriul de acceptanță pe care l-ai pus de
la început: **modul nostru încarcă pe Forge pur, fără OxiHybrid.**
