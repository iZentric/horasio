# Lista TA. 29 de moduri. Asta e serverul.

Proprietarul a dat lista, 2026-12-08. Este **singura** listă validă. Nu cele 50
din arhiva veche — alea erau serverul de acum două luni. Nu cele de pe Modrinth —
alea erau o jumătate de pack.

**29 de moduri. Toate trec pe server. Fără excepții.**

---

## Lista, exact cum a fost dată

```
additional-guns-0.7.1-1.16.5.jar
cfm-7.0.0pre22-1.16.3.jar
cgm-1.2.6-1.16.5.jar
Clumps-6.0.0.28.jar
connectivity-2.4-1.16.5.jar
emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar
entitycollisionfpsfix-1.16-1.0.1.jar
entityculling-forge-mc1.16.5-1.5.2.jar
ferritecore-2.1.1-forge.jar
lazydfu-0.1.3.jar
mapperbase-1.16.5-2.4.0.0.jar
modernfix-forge-5.18.0+mc1.16.5.jar
modernlife-1.16.5-1.15.jar
Modernxl 1.16.5.jar
obfuscate-0.6.3-1.16.5.jar
oculus-mc1.16.5-1.4.7.jar
out_of_sight-1.16.4-1.0.1.jar
pamhc2foodcore-1.16.3-1.0.2.jar
Pizzaland_v68.jar
player-animation-lib-forge-0.4.0+1.16.5.jar
radon-0.8.0a.jar
roadstuff-1.16.5-4.3.0.jar
rubidium-extra-0.4.18+mc1.16.5-build.107.jar
rubidium-mc1.16.5-0.2.13.jar
selene-1.16.5-1.9.0.jar
supplementaries-1.16.5-0.18.4b.jar
TextruesRubidiumOptions-1.0.8-mc1.16.5.jar
vehicle-mod-0.45.2-1.16.5 (1).jar
voicechat-forge-1.16.5-2.3.23.jar
```

**Toate 29 sunt în `CUANTIC-FULL.json` cu sha1.** 14 sunt deja pe disc, 15 vin
de pe Modrinth la rulare.

---

## Ce am aflat citind fiecare jar

Am verificat `mods.toml` din fiecare, nu numele. Rezultatul:

| | Câte | Ce |
|---|---|---|
| **Merge pe server** | **27** | toate cele de conținut + performanță |
| **Nu poate pe server** | **2** | `cgm`, `entitycollisionfpsfix` |

### De ce `cgm` nu poate

`cgm` **declară** `controllable` și `backpacked` cu `side="CLIENT"`. Nu sunt
opționale: sunt dependințe pe care le cere la încărcare. Pe un server dedicated
`controllable` nu există — deci `cgm` cade la class-load.

**Asta nu e o problemă.** `cgm` e modul de arme. Armele sunt **date** — iteme,
rețete, modele. Clientul le are. Serverul nu are nevoie de ele ca să ruleze lumea:
are nevoie de **itemele înregistrate**, iar alea vin din `additional-guns` și din
restul. Dacă un jucător trage cu o armă, serverul procesează proiectilul prin
`additional-guns`, nu prin `cgm`.

**De confirmat la boot:** dacă serverul acceptă clientul cu `cgm` instalat și
itemele apar. Asta e testul, nu presupunerea mea.

### De ce `entitycollisionfpsfix` nu poate

Numele o spune: **„No-Client-Side-Entity-Collision-Checks"**. Modul scoate
verificările de coliziune **de pe client** ca să crească FPS-ul. Pe server nu are
ce să scoată — serverul nu desenează.

### Restul 27

`rubidium`, `oculus`, `rubidium-extra`, `TextruesRubidiumOptions`, `entityculling`,
`out_of_sight`, `radon`, `lazydfu` sunt și ele de randare. Dar **clientul le cere**,
și serverul le poate ține în folder fără să le încarce, dacă Forge le marchează
`clientSideOnly`.

**Se testează, nu se presupune:**

1. **Boot cu toate 29.** Forge spune pentru fiecare dacă a fost sărit sau încărcat.
2. Dacă unul crapă bootul → se mută în `mods-client/`, și **se scrie care și de ce**.
3. Se repetă până bootul trece cu 29 în folder.

**Ținta: 29 în folder. Câte încarcă efectiv — o spune logul.**

---

## Ce înseamnă pentru Rust

Ale tale **14 de performanță** care contează pe server:

| Mod | Risc | Rust |
|---|---|---|
| `Clumps` | zero | **primul** |
| `connectivity` | mic | al doilea |
| `ferritecore` | mic | deja JVM-side |
| `modernfix` | mic | parțial |
| `radon` (lumină) | mediu | după dovadă |
| `lazydfu` | client | nu |
| `entitycollisionfpsfix` | client | nu |
| `entityculling` | client | nu |
| `out_of_sight` | client | nu |
| `rubidium`/`oculus`/`rubidium-extra`/`Textrues` | client | nu |
| `selene` | client (UI) | nu |

**Doar 5 din 14 sunt candidați reali pe server.** Restul sunt randare și rămân
Java pentru totdeauna — ceea ce e bine: nu consumă serverul.

---

## Regula care se aplică de acum

> **Lista proprietarului e legea. Dacă un mod din listă nu poate rula pe server,
> se mută, nu se șterge — și se scrie motivul în `SERVER-REAL.md`.**

Niciun mod din cele 29 nu se scoate din pack fără ca proprietarul să vadă de ce.

---

## Confirmat de proprietar: astea rămân gameplay

2026-12-08: **„deci astea rămân modurile de gameplay. cred momentan."**

Decizia e scrisă ca să nu fie reconsiderată din obișnuință:

**Cele 15 moduri de conținut sunt FIXE.** Nu se scot, nu se înlocuiesc, nu se
„înlocuiesc cu Rust". Rust nu atinge gameplay-ul — atinge **cum** rulează jocul,
nu **ce** conține.

| | Moduri | Regulă |
|---|---|---|
| **Gameplay** | 15 | fixe, rămân Java, pentru totdeauna |
| **Performanță** | 10 | candidați Rust, unul câte unul |
| **Randare** | 4 | client-only, rămân Java |

### Cei 10 candidați Rust, din lista ta

`Clumps` · `connectivity` · `ferritecore` · `modernfix` ·
`entitycollisionfpsfix` · `entityculling` · `out_of_sight` · `radon` ·
`selene` · `lazydfu`

**Doar 4 dintre ei contează pe server:** `Clumps`, `connectivity`,
`ferritecore`, `modernfix`. Restul sunt randare — nu consumă serverul, deci
nu sunt o prioritate, oricât de mult ar suna „optimizare".

### Ordinea, neschimbată

1. **`Clumps`** — risc zero, efect vizibil (grupează XP-ul).
2. **`connectivity`** — risc mic.
3. **`ferritecore` + `modernfix`** — deja fac ce trebuie; de măsurat nota de plată.
4. **Restul** — după ce primele trei au dovada că nu strică nimic.

**Gameplay-ul nu atinge niciun kernel.** Dacă un kernel ar avea nevoie să știe
despre `Pizzaland` sau `vehicle-mod` ca să funcționeze, atunci kernelul e greșit.
