# Cât duce, măsurat

Mașină: 4 nuclee. Serverul pe 0–1, boții pe 2–3. **Separați.**
9 moduri din manifestul tău, SHA-1 verificat. Heap 4 GB. 120 s per treaptă.

---

## Rezultatul, pe scurt

**100 de jucători: ambele țin.** Repetat, consecvent.

**200 de jucători: niciunul nu ține în mod fiabil.** Am rulat de două ori:

| Rulare | Fără Rust | Cu Rust |
|---|---|---|
| 06:57 | 147 conectați din 200 ❌ | **200 din 200** ✅ |
| 07:08 | 198 din 200 | 190 din 200 |

**Prima rulare a arătat o victorie clară. A doua a arătat egalitate.**

Ambele au fost măsurate corect. Diferența dintre ele e mai mare decât
diferența dintre Rust și non-Rust.

---

## Deci ce e adevărat

**Zidul e la ~200, și e la fel cu și fără Rust.**

**Nu pot spune că Rust ține mai mulți jucători.** Prima rulare a sugerat-o,
a doua a infirmat-o. Dacă ți-aș fi raportat doar prima, ți-aș fi vândut
un noroc drept rezultat.

Este exact ce ai spus să nu fac: „nu accept statistici similare". Cifrele
mele sunt similare. **N-am dovada că Rust aduce mai mulți jucători.**

---

## Ce rămâne solid din toată ziua

**1. Arclight nu pornește cu modurile tale.**
```
Critical injection failure
Fail to launch Arclight
```
Arclight rescrie clasele Minecraft prin Mixin. Modurile tale lovesc exact
acele clase. Nu e o setare. **Nu există ca opțiune pe configurația ta.**

**2. CatServer pornește și ține jucători.** Singura bază hibridă care
funcționează cu cele 9 moduri.

**3. Rust rulează.** Dovada în fiecare receipt:
```
rust: INFO: OxiHybrid backend: nativ activ (ABI 1)
```

**4. Un server gol nu spune nimic.** Toate cifrele de dinainte de azi erau
100 de boți într-o lume fără moduri.

---

## Ce lipsește ca să răspund la întrebarea ta

Rust trebuie să atingă ceva ce **chiar consumă tick**. Acum modul se încarcă
și rulează un self-test — nu înlocuiește nicio buclă de joc.

Kernelurile scrise (`clumps_xp`, `tick_loop`, `tick_budget`) **nu sunt
apelate de nicio clasă Java.** Au simbolurile C, nu au consumatorul.

Deci ordinea corectă e:
1. **Profil real** pe server plin (`observable` / `spark`) — ce arde tick-ul
2. Kernelul Rust pentru **exact acel loc**
3. Măsurat cu aceleași 200 de boți, 3 rulări

Fără pasul 1, orice kernel scriu e o presupunere.
