# CÂT AR LUA — estimări, cu baza fiecărei cifre

Scris 2026-12-05. Întrebarea: *"orice ar fi, cât timp ți-ar lua să faci asta, și
cât timp ți-ar lua să muți jumătate în Rust? deduce tu. Și când zic, zic cu tot
cu moduri și pluginuri."*

Răspunsul scurt, apoi pe ce se sprijină fiecare cifră.

---

## Rezumatul, într-un tabel

| Ce | Timp | Ce înseamnă „gata" |
|---|---|---|
| **A. Ce facem acum**, până la primul MSPT real | **2–4 săptămâni** | profil cu boți, 2–3 kerneluri, MSPT înainte/după |
| **B. „Jumătate din moduri și pluginuri în Rust"** | **4–8 luni** (1 om), 2–3 luni (2–3 oameni) | jumătate din **timpul de tick**, nu din linii |
| **C. Server pur Rust cu moduri Forge** | **nu se termină** | vezi `docs/TOT-RUST-PUR.md`: nu există |
| **D. Server pur Rust cu moduri rescrise** | **5–10 ani-om** | alt produs, fără client normal |

Un avertisment înainte de cifre: **sunt deduse, nu măsurate.** Baza fiecăreia
e mai jos, ca să poți contrazice cifra contrazicând baza.

---

## Baza de calcul: ce a costat deja, măsurat

Nu ghicesc ritmul — îl iau din ce s-a livrat deja.

| Ce s-a făcut | Volum | Timp real |
|---|---|---|
| 4 kerneluri Rust (coliziune, cuptor, AFK, framing) | 2 750 linii Rust | ~2 zile de lucru |
| Bridge-uri Java + patch-uri pe sursa upstream | ~370 linii patch | incluse |
| Verificatori (paritate, golden, holdout, CI, catalog) | ~90 commit-uri | incluse |
| **Total la zi** | **~4 500 linii** | **~2 zile de agent** |

Deci un kernel complet — cod + JNI + vectori de aur + paritate + patch Java +
linie de CI — a costat **~500 de linii și ~4–6 ore**.

Asta e cifra care contează: **costul per kernel e mic. Costul per mod/plugin nu.**

---

## A. Ce facem acum — 2–4 săptămâni

| Pas | Timp | De ce atât |
|---|---|---|
| Profil cu 20+ boți (`spark`, 5 min de rulare) | 2–5 zile | prima oară: boți, lume generată, rulare stabilă în CI |
| Al 2-lea și al 3-lea kernel, alese de profil | 1–2 săptămâni | ~4–6 ore/kernel × 2, plus alegerea (cere profilul) |
| Cost JNI măsurat + MSPT înainte/după | 3–5 zile | două rulări identice, aceeași mașină |

**Rezultatul:** primul număr real de MSPT, și al doilea/treilea kernel dovedit.
Ăsta e pasul care lipsește și e cel mai ieftin din toată lista.

---

## B. „Jumătate din moduri și pluginuri în Rust" — de ce 4–8 luni

Aici trebuie spus ceva ce nimeni nu spune la început: **jumătate din ce?**

### B1. Jumătate din LINII de cod în Rust — nu se poate

Un mod e în mare parte declarativ: rețete, texturi, modele, limbaje,
configurări, GUI, evenimente rare. Rust n-are ce optimiza într-un cod care
rulează de 20 de ori pe oră. Iar partea care atinge obiecte Java (`ItemStack`,
`World`, `TileEntity`) **nu poate** ieși din JVM fără să rescrii Minecraft.

Procentul de linii care pot pleca realist dintr-un mod: **5–15%**. Nu 50%.

### B2. Jumătate din TIMPUL DE TICK — se poate, și e ținta corectă

Dar costul nu e per mod. E per **hotspot**, iar fiecare hotspot cere:

| Etapă | Per hotspot | De ce |
|---|---|---|
| Profil care să-l găsească | deja făcut, o dată | tabelul din `HOTPATHS.md` |
| Citirea codului upstream | 2–6 h | trebuie să înțelegi exact ce face, nu ce pare |
| Kernel Rust + teste | 4–8 h | dovedit: ~4–6 h/kernel |
| Vectori de aur din Java | 2–4 h | transcriere fidelă, cu cazurile ciudate |
| Paritate + holdout | 2–4 h | unde se ascund diferențele |
| Patch pe sursa upstream + fallback | 2–6 h | depinde cât de invaziv e |
| Linie de CI + boot real | 1–3 h | fiecare mod/plugin are nevoie de build-ul lui |
| **Per hotspot** | **~2–4 zile** | cu tot cu dovezile, nu doar codul |

**Deci: 1 hotspot ≈ 2–4 zile.** Dacă „jumătate din tick" înseamnă 8–15
hotspoturi (o presupunere rezonabilă, **de confirmat prin profil**), rezultă
**4–8 luni de om**. Cu 2–3 oameni care nu se calcă pe picioare: **2–3 luni**.

### B3. Per mod și per plugin, costul de integrare nu dispare

Fiecare mod are propriul build (ForgeGradle, mappings, JDK), propria sursă de
patch-uri, propriul jar de test. Asta nu se împarte între moduri. Realist:
**3–5 zile per mod/plugin doar pentru a-l pune în CI și a dovedi că patch-ul
aplică pe upstream real.** Pentru 10 moduri + 10 pluginuri: **1–2 luni** doar
infrastructura, fără nicio optimizare.

### B4. Ce NU intră în cifră, și ar lungi-o

- Moduri cu mixin-uri proprii (majoritatea modurilor mari): fiecare mixin e o
  lamă în codul lor; patch-ul trebuie să supraviețuiască unui update upstream
- Moduri cu parte de client semnificativă: partea aia **nu se atinge**, deci
  „jumătate" scade
- Pluginuri care depind de NMS intern: aici e exact zona în care și PatchBukkit
  spune „may not function properly". Costul e nedefinit până nu încerci
- Fiecare update upstream rupe patch-urile: cost **recurent**, nu o dată

---

## C. Server pur Rust cu moduri Forge — nu se termină

Nu e o estimare de timp, e o imposibilitate structurală. Un mod Forge cheamă
clasele `net.minecraft.*`; un server Rust nu le are. Poate fi *făcut* să le aibă
doar scriind un Minecraft în Rust, care e exact ce fac Pumpkin & co. — iar ei
**nu rulează moduri Forge deloc**, după 28 de luni de dezvoltare și 365 de
contribuitori.

---

## D. Dacă vrei „tot Rust" cu adevărat — 5–10 ani-om, și alt produs

Ca ordin de mărime, din datele publice ale proiectelor existente:

| Ce trebuie rescris | Referință |
|---|---|
| Serverul Minecraft în sine | Pumpkin: din 2024-07, **516 issue-uri deschise**, încă beta, încă fără supraviețuire completă |
| Forge (loader + API-uri) | MinecraftForge: din 2012, 7 880★, sute de mii de linii |
| Fiecare mod folosit | 5–15% din liniile lui pot pleca; restul se rescrie de la zero |
| Fiecare plugin folosit | idem, plus API-ul Bukkit |
| Clientul | **aici se termină discuția**: clientul e Java și nu-l controlezi |

Și rezultatul n-ar fi „același server, mai rapid". Ar fi un server pe care
**jucătorul cu client normal nu poate intra**. Adică fix opusul regulii care ține
proiectul ăsta onest.

---

## Ce aș face eu, în ordinea asta

1. **Săptămâna 1–2:** profil cu boți. Ăsta e blocajul, nu codul.
2. **Săptămâna 2–4:** 2–3 kerneluri alese de profil + MSPT înainte/după.
   La final ai **primul număr real** și poți decide cu date, nu cu estimări.
3. **Luna 2–3:** dacă MSPT scade vizibil, extinzi la 5–8 hotspoturi. Dacă nu
   scade, ai aflat ieftin că trebuie altă abordare.
4. **Abia după:** discuția despre „jumătate din moduri", cu profilul în mână.

Ordinea asta e importantă fiindcă inversează riscul: în 4 săptămâni afli dacă
direcția merge, înainte să investești 6 luni în ea.

---

## Onest despre cifrele astea

- Baza e reală: 2 750 linii Rust livrate în ~2 zile, ~4–6 h per kernel.
- Extrapolarea la 8–15 hotspoturi e o **presupunere**, marcată ca atunci.
- Cifrele de la C și D nu sunt estimări de efort ale mele, sunt starea publică
  a proiectelor care au încercat (Pumpkin, MinecraftForge, PatchBukkit).
- Niciuna dintre ele nu e o promisiune. Sunt deduse din ce s-a măsurat deja,
  și sunt scrise ca să poți spune „nu, baza ta e greșită" — nu ca să le crezi.
