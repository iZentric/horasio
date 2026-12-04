# Decizii — fiecare cu dată, motiv, dovadă

---

## D-001 · Versiunea: 1.16.5
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:** 1.17+ cere OpenGL 3.2. PC-urile slabe nu mai pot intra deloc. E singurul argument fără contraargument în domeniul ăsta.

**Dovezi:**
- Farmer's Delight are branch `1.16.5` (MIT, `forge_version=36.1.0`) — verificat GitHub API.
- EssentialsX `2.22.0` rulează pe versiuni vechi Spigot/Paper — verificat GitHub API.

**Ce ar schimba decizia:** dacă majoritatea jucătorilor tăi au hardware care suportă 1.21, versiunea se reevaluează. Dar atunci dispare motivul principal.

---

## D-002 · Arhitectură: Java ca gazdă, Rust doar nuclee
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:** serverele pure Rust (Pumpkin, FerrumC) nu rulează moduri Forge și pluginuri Bukkit. Un loader care rulează moduri Forge nemodificate *este* Forge. Deci: hibrid Java + nuclee native.

**Dovadă:** Ferrite (`VoiceLessQ/Ferrite`) face exact asta pe Fabric — README confirmă arhitectura. Codul lui nu rulează pe 1.16.5, dar arhitectura se refolosește.

---

## D-003 · Modul de test: Farmer's Delight
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:**
- l-ai propus tu;
- există pe 1.16.5;
- MIT, deci putem face patch-uri legal;
- are `tile` (block entities care ticează) → produce hotspot real;
- are `mixin` propriu → testează conflictele cu hibridul;
- are `integration` (JEI, CraftTweaker) → testează că hibridul nu rupe integrările.

**Alternativa respinsă:** un mod mare de conținut (ex. Create). Prea mult pentru primul test — 30+ minute doar de boot, și un crash are prea multe cauze posibile.

---

## D-004 · Pluginul de test: EssentialsX
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:** l-ai zis „essentials sau altceva”. EssentialsX e cel mai răspândit plugin Bukkit, atinge comenzi, permisiuni, teleportare, economie, chat, semne. Dacă merge el, merg majoritatea. Dacă nu, avem cel mai clar mesaj de eroare, devreme.

**Alternativa respinsă:** LuckPerms. Mai simplu, dar testează mai puțin din stratul Bukkit.

---

## D-005 · Baza: Tenet sau CatServer, ales prin test
**Data:** 4 dec. 2026 · **Stare:** deschisă

**Motiv:** ambele au branch 1.16.5 real. Nu alegem pe reputație — construim ambele, bootăm ambele cu modul + pluginul, măsurăm.

**Criteriu:** vezi `docs/MATRIX.md`. Câștigă cine trece primele 5 rânduri și are cel mai bun MSPT p99.

**Arclight respins ca bază:** branch `1.16` înghețat din 2024-05-01, ultima lansare 2023-10-22. Rămâne doar ca al treilea punct de comparație.

---

## D-006 · Rust: nimic până nu există profil
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:** fără profil, un kernel Rust e o presupunere costisitoare. Traversarea JNI costă. Sub 2% din tick nu merită.

**Ordine obligatorie:** profil → clasificare → kernel → shadow mode → paritate → activare → măsurare. Dacă nu câștigă ≥10% pe bucket-ul lui, rămâne oprit și se notează de ce.

---

## D-007 · Unelte: doar fast-anything e în lanțul operațional
**Data:** 4 dec. 2026 · **Stare:** acceptată · **Dovadă:** `docs/TOOLING-TESTED.md`

**Testat efectiv în sandbox:**

| Unealtă | Rezultat |
|---|---|
| `@el4cteo/fast-anything@1.5.1` | ✅ instalat, scan funcțional, „✓ port it” pe cod real |
| `rea-agents@7.0.0` | ✅ pornește; provideri utili doar cu Ghidra/IDA |
| `craft-anything` | ❌ desktop-only, AppImage nu se descarcă, fără CLI de server |
| Rust/cargo | ❌ `sh.rustup.rs` și `static.rust-lang.org` blocate |
| Java/JDK, Docker | ❌ absente |

**Corectură de nume:** pachetul npm corect e **`@el4cteo/fast-anything`** (scoped). `fast-anything` simplu dă 404, deși README-ul proiectului sugerează altfel.

**Ce ar schimba decizia:** dacă apare un mediu cu Rust, pașii 3-7 din lanț devin posibili și se re-testează tot.

---

## D-008 · craft-anything iese din lanț
**Data:** 4 dec. 2026 · **Stare:** acceptată

**Motiv:** e aplicație desktop grafică (AppImage/deb/rpm), nightly, fără CLI de server. Nu profilează și nu portează cod. README-ul propriu o limitează la software pe care ai voie să-l examinezi și o descrie ca motor de reconstrucție, nu de performanță.

**Rămâne:** opțional, doar dacă apare nevoia unui dashboard vizual. Nu blochează nimic.

## D-009 — Conectoarele sunt infrastructura proiectului, nu decor
**Data:** 2026-12-04
**Decizie:** Fiecare din cele 12 aplicații conectate are un rol concret, nu unul demonstrativ.
**Repartizare:**
- **Linear** (`EvoKode`, proiect `OxiHybrid`) — sursa de adevăr pentru muncă: EVO-5 bake-off, EVO-6 paritate clienți, EVO-7 matrice compatibilitate, EVO-8 profilare, EVO-9 shadow mode.
- **Google Sheets** (`1F-iwbbUC7Rp5qRC8ZD6J0c3COPC0tJHJnLdhDdIZELc`) — 5 tab-uri: Compatibilitate, Bake-off baza, Hot paths, Kernel-uri, Decizii. Se completează la fiecare rulare.
- **Supabase** (`evo-relay`, `ruqczjnrcbnusynvkims`) — `oxihybrid_runs` (o linie per soak) și `oxihybrid_kernels` (starea fiecărui kernel + contorul de paritate). Aici ajung numerele, nu în text.
- **Notion** — documentația narativă, pentru citit de om.
- **Google Docs** — caietul de măsurători, cu regulile de raportare RSS/heap.
- **Google Slides** — prezentarea de arhitectură, 6 slide-uri.
- **Google Drive / Dropbox** — arhivă de artefacte (log-uri spark, jare de test).
- **Google Calendar** — sesiunile de test programate, cu blocantul notat în descriere.
- **WordPress** (`zentric4.wordpress.com`) — anunțuri publice pentru jucători, în română.
- **Vercel** — găzduire pentru pagina de status publică (proiectul `evo-relay` există deja).
- **Figma** — **blocat**: conexiunea nu are scope pentru echipe (`Invalid scope`). Nu blochează proiectul.
**Motiv:** Un proiect cu 7 pași și măsurători repetate are nevoie de un loc unde numerele se acumulează singure. Textul în markdown nu se poate interoga.
