# REGULA

Scrisă de owner pe 2026-12-08. Nu se schimbă fără el.

---

## 1. Trecem serverul în Rust cât putem de mult

Cât se poate, nu tot. Fiecare bucată care se mută fără să strice ceva se mută.
Fiecare bucată care ar strica ceva rămâne în Java și se scrie de ce.

**Nu așteptăm ani ca să fie perfect.** Un server care merge azi și e cu 30% mai
rapid bate un server perfect care nu există.

## 2. Luăm optimizările de la celelalte proiecte, exact 1 la 1

Nu reinventăm ce au făcut Pumpkin, Paper, Horizon, PatchBukkit, FerrumC.
Citim codul lor, înțelegem de ce au făcut o alegere, și o facem la fel.

**„1 la 1" înseamnă:** aceeași idee, aceeași structură, același rezultat.
Nu copiem cod fără să înțelegem — dacă nu înțelegem, nu îl luăm.

**Licențe:** Pumpkin e GPL-3.0, PatchBukkit la fel. Dacă luăm cod de acolo,
partea noastră devine GPL-3.0. Se notează, nu se ascunde.

## 3. Modificăm și modurile

Un mod care calculează greu se mută în Rust **pe server**.
Clientul intră cu **modul original Forge, neatinse**.

Asta înseamnă că pachetele trimise către client trebuie să fie **identice** cu
ce ar fi trimis modul Java. Se verifică: aceleași date prin ambele căi, byte cu
byte.

**Dacă diferă, e stricat.** Nu „aproape bine".

## 4. Pluginurile, la fel

Pluginurile Bukkit se mută în Rust cât se poate, fără să se strice
comportamentul. Ce nu se poate muta rămâne Java și merge prin PatchBukkit.

## 5. Ce nu se mută, se scrie de ce

Fiecare bucată rămasă în Java are un motiv scris lângă ea. Nu „e greu". Motivul
real: ține de Mojang, e logică de protocol, ar rupe compatibilitatea.

---

## Consecințe practice

| Lucru | Regula |
|---|---|
| Un mod se mută în Rust | **da**, dacă clientul vede identic |
| Un plugin se mută în Rust | **da**, dacă merge neschimbat |
| Un kernel Rust e prea riscant | rămâne Java, cu motivul scris |
| Vine o optimizare de la alt proiect | se ia, se notează sursa |
| Cifra nouă | are fișierul sursă lângă ea |

## Ce nu facem

- Nu rescriem Minecraft de la zero. Nu e „optimizare", e proiect de ani.
- Nu punem pe site cifre nesigure.
- Nu declarăm mort un proiect netestat.
- Nu promitem „cel mai bun din lume" — arătăm cifra și lăsăm cifra să vorbească.
