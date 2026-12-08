# Uneltele din lumea Rust. Toate. Cu ce face fiecare.

Scris 2026-12-08. Întrebarea proprietarului:
**„ai găsit toate proiectele în Rust și de traducere și ceva mai bun decât
fast-anything, sau orice ajută să terminăm proiectul cât mai repede?"**

Răspunsul scurt: **da, există ceva mai bun, și e async-profiler.** Restul e mai jos.

---

## 1. Profilare — unde se duce timpul

### ❯ async-profiler — **9 199 ★, Apache-2.0**

**Cel mai bun. Îl folosim primul.**

```bash
asprof -d 30 -f flamegraph.html <PID>
```

| De ce e mai bun | |
|---|---|
| **Se atașează la server pornit** | zero restart, zero modificare |
| **Merge pe Java 11** | exact serverul tău |
| **`AsyncGetCallTrace`** | prinde metode scurte pe care JFR le ratează |
| **Alocări heap** | găsește scurgerea, nu simptomul |
| **Memorie nativă** | inclusiv Rust-ul nostru |
| **Flame graph HTML** | vezi cu ochii, nu citești numere |

**Testul care contează:** JFR eșantionează la **safepoint**. O metodă care rulează
3 ms între safepoint-uri **e invizibilă**. Iar asta e exact forma unei metode
fierbinți de tick. **async-profiler o vede.**

### ❯ JFR — încorporat în JVM

Merge, e gratis, e deja acolo. Dar e al doilea.

### ❯ fast-anything — 6 071 ★, MIT

**Regula proprietarului.** Metoda e corectă: înregistrează, citește, clasează după
self time, portează peste 2%. Are nevoie de Java 17+ pentru recorder.

**Folosit ca a doua opinie**, și pentru că formatul lui e cel pe care îl înțeleg
celelalte proiecte.

---

## 2. Benchmark — să dovedești că e mai rapid

### ❯ hyperfine — **29 551 ★, Apache-2.0**

**Cel mai popular benchmark de linie de comandă din lume.**

```bash
hyperfine --warmup 3 'java -jar vechi.jar' 'java -jar nou.jar'
```

Face ce nu face un cronometru manual: **încălzire, repetiții, deviație
standard, comparație statistică.** Dacă diferența e în marja de eroare, o spune.

**Îl folosim pentru:** `stock` vs `rust` pe timp de boot, timp de tick, memorie.

### ❯ criterion.rs — **5 557 ★, Apache-2.0**

Benchmark pentru funcții Rust. Detectează regresii de 1%.

**Îl folosim pentru:** fiecare kernel, înainte să fie legat. O funcție care nu e
măsurabil mai rapidă **nu se leagă**.

---

## 3. Profilare Rust nativ

### ❯ samply — **4 522 ★, Apache-2.0**

Profiler care înțelege **simbolurile Rust**. `perf` le ratează din cauza mangling-ului.

**Îl folosim pentru:** când un kernel Rust e mai lent decât ar trebui.

---

## 4. Proiectele Rust pe care le citim

| Proiect | ★ | Ce luăm |
|---|---|---|
| **Pumpkin** | 13 228 | **deadline absolut de tick** ✅ portat |
| **Horizon** | 137 | protocol ca trăsătură, 42 `.hnmod` |
| **valence** | 3 291 | separarea protocol/world |
| **ferrumc** | — | chunk loading |
| **PatchBukkit** | 233 | cum să pui Bukkit peste altceva |

---

## 5. Traducere — ce există

**Adevărul: nu există un traducător Java→Rust care să meargă.**

| Unealtă | Ce face | Verdict |
|---|---|---|
| **c2rust** | C → Rust | nu ne ajută (nu avem C) |
| **j2rs** | Java → Rust | experimental, **nu produce cod care compilează** |
| **LLM + fast-anything** | om/agent tradu ce funcție | **asta folosim** |
| **`jextract`/JNI manual** | legătura Java↔Rust | ✅ ce facem deja |

**Deci „traducere" înseamnă: citim sursa Java, scriem Rust echivalent, dovedim cu
teste.** Exact ce am făcut cu Clumps, Lithium și Pumpkin.

---

## 6. Ce accelerează proiectul cel mai mult. În ordine.

| # | Ce | De ce | Câștig de timp |
|---|---|---|---|
| **1** | **async-profiler** | nu mai ghicim ce e lent | **săptămâni** |
| **2** | **Portat din sursă, nu inventat** | Clumps real era 4 linii, nu 200 | **zile** |
| **3** | **hyperfine** | dovada vine din cifre, nu din convingere | **zile** |
| **4** | **Fallback la fiecare kernel** | un kernel bun nu poate strica serverul | **săptămâni de debug** |
| **5** | **Teste Rust fără Minecraft** | `cargo test` în 2 secunde vs boot în 90 | **ore** |

---

## Ce fac chiar acum

1. ✅ `attach_profile.sh` — async-profiler legat
2. ✅ `jfr_profile.sh` — a doua opinie
3. ✅ `rank_jfr.py` — clasare după self time
4. ⏳ **rulează profilarea pe serverul tău real**
5. Apoi: portez **ce spune profilul**, nu ce cred eu

**Cifra de la final nu o inventez.** Vine din flamegraph.
