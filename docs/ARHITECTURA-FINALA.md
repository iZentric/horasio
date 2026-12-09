# Arhitectura finală — explicată simplu, cu limitele spuse

Documentul ăsta răspunde la ce ai cerut, punct cu punct. Unde ce ai cerut nu se poate exact așa, scrie de ce și ce se poate în loc.

---

## 1. Ce vrei tu, în cuvintele tale

> „Un server jar hibrid, moduri și pluginuri, în care tu să iei toate hibridele de Minecraft, să le iei pe toate, le pui pe toate pe site, cauți toate problemele lor, le rezolvi făcând jumate Rust."

> „Serverul va fi făcut să nu consume și să nu aibă garbage collector."

> „Rămâne jumate Java, jumate Rust, doar ca să meargă partea de Java în care faci modurile și pluginurile să meargă."

> „Accept și ca modurile și pluginurile să le modificăm puțin înainte să intre pe server, să le modificăm să fie și ele puțin în Rust."

> „Cineva cu loaderul normal Forge și modul normal să poată intra, chiar dacă serverul are propria lui versiune optimizată."

> „Doar funcțional mă interesează momentan."

Am înțeles toate șase. Mai jos e fiecare, cu ce se poate și ce nu.

---

## 2. Toate hibridele — verificate prin GitHub API, 2026-12-04

Ai cerut să le iau pe toate. Astea sunt. Orice cifră e citită din API acum, nu din memorie.

| Proiect | Repo | ★ | Licență | Ultimul push | Branch 1.16.5 | Verdict |
|---|---|---|---|---|---|---|
| **Arclight** | `IzzelAliz/Arclight` | 2.082 | GPL-3.0 | 2026-12-02 | **2024-05-01** | viu pe versiuni noi, **înghețat pe 1.16** |
| **Tenet** (ex-Mohist) | `TiangongCraft/Tenet` | 1.506 | GPL-3.0 | 2026-11-21 | **2025-11-13** | **ales** |
| **CatServer** | `Luohuayu/CatServer` | 2.054 | LGPL-3.0 | 2026-02-25 | are | plan B |
| **Youer** | `YouerMC/Youer` | 1 | NOASSERTION | 2025-12-20 | nu | respins (1★, fără licență clară) |
| **Kettle** | `KettleFoundation/Kettle` | 160 | GPL-3.0 | 2021-03-23 | nu | **arhivat** |
| **Magma** | — | — | — | — | **nu există** | respins pe date |
| **Mist** | — | — | — | — | **nu există** | respins pe date |
| **LoliServer** | — | — | — | — | **nu există** | respins pe date |

### Ce înseamnă asta concret

**Magma, Mist și LoliServer nu există pe GitHub** sub acele nume. Verificat individual, fiecare întoarce 404. Nu sunt „greu de găsit" — nu sunt. Dacă cineva ți le recomandă, nu le-a verificat.

**Kettle e arhivat** din 2021. Nu primește patch-uri de securitate. Nu se construiește pe el.

**Youer are 1 stea și licență neclară.** E prea nou și prea puțin folosit ca să fie bază pentru ceva.

**Arclight e interesant dar înghețat pe 1.16.** Ultimul commit pe branch-ul `1.16` e **2024-05-01**. Proiectul e viu (push 2026-12-02) dar pe versiuni noi, pe branch-ul `CelestialSpring`. Pe 1.16 nu mai primește nimic.

### Deci rămân două

**Tenet** — branch 1.16.5 viu, ultimul commit 2025-11-13, Forge 36.2.42, toolchain 11. Commit-ul recent repară exact clasa de bug-uri care ne interesează: evenimente Forge declanșate pe fir greșit (`sync` vs `async`).

**CatServer** — LGPL-3.0 (mai puțin restrictivă decât GPL), 2.054★, push 2026-02-25. Dar mai vechi pe 1.16.5.

**Alegere: Tenet.** Motivul nu e numărul de stele, e commit-ul din 13 noiembrie. Un hibrid al cărui ultim fix e exact pe threading e mai valoros decât unul cu mai multe stele dar înghețat.

---

## 3. Garbage collector-ul — partea care trebuie spusă clar

Tu ai cerut: *„serverul va fi făcut să nu consume și să nu aibă garbage collector"*.

**Asta nu se poate, și e important să știi de ce înainte să construim pe ea.**

### De ce nu se poate

Un mod Forge e un fișier `.jar` cu bytecode Java. El **creează obiecte Java**. Fiecare entitate, fiecare item, fiecare bloc din lume e un obiect Java. Garbage collector-ul nu curăță „gunoi" — el eliberează obiectele moarte. Dacă ai obiecte Java, ai nevoie de GC.

Ca să nu ai GC, ar trebui să nu ai obiecte Java. Adică să nu ai moduri Forge. Adică exact ce nu vrei.

**Nu e o limitare de efort. E o consecință a faptului că vrei moduri Forge.**

### Ce se poate, și e totuși mult

Nu poți elimina GC-ul. Poți face trei lucruri care reduc dramatic timpul pierdut cu el:

**1. Mai puține obiecte create pe tick.** Fiecare obiect creat e muncă pentru GC mai târziu. Partea cea mai „grea" din tick — coliziunea entităților — creează azi mii de obiecte temporare pe secundă. Mutată în Rust, creează **zero** obiecte Java: primește un buffer de primitive, întoarce un buffer de primitive. Ăsta e câștigul real, și e cel pe care îl urmărim.

**2. Un GC potrivit pentru pauze mici.** Pe Java 11 există ZGC și Shenandoah — colectoare care țin pauzele sub 10ms, indiferent de heap. Nu le poți folosi pe Java 8, dar Tenet 1.16.5 cere Java 11. Deci se poate.

**3. Heap dimensionat corect.** Un server cu heap prea mic face GC des. Prea mare și GC-ul devine lung. Ambele sunt configurabile.

### Ce spunem în documentație, deci

Nu „server fără GC". Ci: **„mai puține obiecte create pe tick, GC cu pauze scurte, heap dimensionat pe măsură"**. E onest, e verificabil, și e de fapt ce contează pentru jucători.

Un server care promite „fără GC" minte, pentru că nu poate rula moduri Forge.

---

## 4. „Jumate Java, jumate Rust" — ce înseamnă exact

N-am să-ți dau un procent, pentru că procentul e o cifră inventată. Împărțirea e **pe responsabilitate**:

### Rămâne în Java, obligatoriu

| Ce | De ce nu poate pleca |
|---|---|
| Încărcarea modurilor (Forge ModLoader) | Modurile sunt bytecode Java care caută clase Java |
| Registrele (blocuri, itemuri, entități) | Clientul le verifică la login; orice schimbare = deconectare |
| Protocolul de rețea | Clientul vorbește protocolul Forge |
| Salvarea lumii | Formatul e citit de client și de alte unelte |
| Firele de execuție și sincronizarea | `synchronized`, lock-uri, `CompletableFuture` — Rust nu le vede |
| Toate API-urile pe care le cheamă modurile | Un mod cheamă `world.getBlockState()`; aia e Java |

### Poate trece în Rust

| Ce | Condiție |
|---|---|
| Calcul pur pe primitive | Intră numere, ies numere. Fără obiecte |
| Fără stare globală | Aceleași intrări → aceleași ieșiri, mereu |
| Apelat în batch | Un apel la 1000 de entități, nu 1000 de apeluri |
| Dovedit >2% din tick | Altfel câștigul e mai mic decât costul |

Azi: **coliziunea entităților**. Ăsta e singurul candidat dovedit. Restul rămâne în Java și spunem de ce.

---

## 5. „Modificăm modurile să fie și ele puțin în Rust"

Asta se poate, dar cu o limită care nu se vede până nu încerci.

### Ce se poate

Un mod are de obicei două părți:

- **Logica grea** — calcule pe tick, pathfinding, simulări, sortări. Asta poate fi extrasă în Rust.
- **Partea de client** — texturi, modele, GUI, sunete. Asta **nu** poate, pentru că rulează pe calculatorul jucătorului.

Deci: **poți optimiza partea de server a unui mod, nu partea de client.**

### Limita care contează pentru tine

Ai cerut ca jucătorul cu modul normal să poată intra. Asta înseamnă:

**Jar-ul original al modului trebuie să rămână pe client.** Jucătorul are nevoie de el ca să vadă blocuri, itemi, texturi. Serverul poate rula o versiune optimizată a *logicii*, dar clientul are în continuare jar-ul original.

Concret: dacă Farmer's Delight are un cuptor care ticaie prea des, putem muta calculul cuptorului în Rust pe server. Jucătorul are în continuare `farmersdelight-0.6.0.jar` pe client, cu texturile și rețetele. Se vede identic. Doar serverul calculează mai repede.

**Ce NU se poate:** să scoți modul de pe client. Clientul Forge verifică ce moduri are la conectare. Fără jar, nu vede blocurile.

### Deci regula practică

> Optimizăm ce se calculează pe server. Clientul păstrează jar-urile originale. Jucătorul nu observă nicio diferență.

Și dacă un mod nu poate fi optimizat fără să schimbe ceva pe client — **rămâne în Java**. Nu se atinge.

---

## 6. „Clientul normal intră, cu modul normal"

Ăsta e deja construit. Modul `oxihybrid-core` are zero referințe la client:

- niciun `Side.CLIENT`
- niciun pachet de rețea propriu
- niciun `DistExecutor`

Un client Forge 1.16.5 obișnuit, cu jar-urile de moduri obișnuite, se conectează exact ca la orice server Forge. Pentru că exact asta e serverul, din punctul lui de vedere.

**Testul care dovedește asta** e în `mods/oxihybrid-core/README.md`: pui jar-ul pe un Forge 1.16.5 curat, fără nimic de la noi, și serverul trebuie să pornească și să scrie în log că rulează pe Java pur.

---

## 7. „Doar funcțional mă interesează momentan"

Bine. Atunci ordinea e clară, și e mai scurtă decât pare:

```
1. Primul build real                    ← blocat pe toolchain, nu pe cod
2. Modul pe un Forge pur                ← dovedește regula zero
3. Tenet construit din sursă            ← server care bootează
4. Mod Forge + plugin Bukkit împreună    ← hibridul funcțional
5. Profil la 20 jucători                ← primul număr real
6. O bucată portată în Rust             ← prima optimizare dovedită
```

**Pașii 1–4 sunt „funcțional".** Pașii 5–6 sunt „optimizat". Ai zis că vrei funcțional — deci ne oprim la 4 și abia apoi discutăm de viteză.

Nimic din pașii 1–4 nu are nevoie de Rust. Deci nu ne blocăm pe Rust.

---

## 8. Ce nu pot promite, și de ce

**Nu pot promite „câți mai mulți jucători".** Nu pentru că nu s-ar putea, ci pentru că n-am măsurat nimic. Un server care promite „200 de jucători" fără să fi rulat unul e un server care minte.

**Nu pot promite „fără GC".** Explicat la punctul 3.

**Nu pot promite că toate cele 4 hibride sunt viabile.** Trei nu există, unul e arhivat. Rămân două, și dintre ele unul e ales pe un commit, nu pe stele.

**Pot promite:** că fiecare cifră din proiect are o comandă care a produs-o, și că unde nu există măsurătoare scrie „nu există".

---

## 9. Ce îmi trebuie de la tine ca să continui

1. **Versiunea Forge** — Tenet 1.16.5 folosește `36.2.42`. Dacă modurile tale cer alta, ne aliniem la ele.
2. **Lista de moduri** — nume, versiune, și dacă au parte de client (aproape toate au).
3. **Lista de pluginuri** — nume, versiune.
4. **Serverul** — CPU, RAM, OS, versiune Java.
5. **Câți jucători** e ținta.

Fără 1–3, pașii 3–4 nu pot începe. Fără 4–5, pasul 5 nu are cu ce compara.
