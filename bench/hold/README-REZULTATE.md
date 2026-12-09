# Câți jucători duce fiecare, măsurat

Toate cifrele de aici sunt din fișiere `mf-*.txt` din acest director.
Fiecare rulare a avut aceeași mașină (4 nuclee), aceiași boți (mineflayer +
handshake Forge), aceeași lume, același timp de ținere (120 s per treaptă).

## 1. Server gol, fără moduri — măsurătoarea de dinainte, **nu contează**

Era o cutie goală. 100 de boți într-o lume fără moduri. Nu spune nimic
despre serverul care rulează la tine. Păstrată doar ca să se vadă diferența.

| Server | Jucători ținuți |
|---|---|
| Forge simplu | 60 din 100 |
| Arclight | 100 |
| CatServer | 100 |

## 2. Server cu modurile tale — **asta contează**

9 moduri de server, descărcate din manifestul tău (`CUANTIC-1.7.7.json`),
cu SHA-1 verificat. Printre ele **FerriteCore** și **ModernFix**.

| Server | Jucători ținuți | CPU | RAM | Boot |
|---|---|---|---|---|
| **CatServer + moduri** | **60 ținuți** ✅ / **65 din 150** ❌ | 1,1–1,8 nuclee | 3,5–4,2 GB | 68–92 s |
| **Arclight + moduri** | **nu pornește** ❌ | — | — | — |

### De ce Arclight nu pornește

```
Critical injection failure
Fail to launch Arclight
```

Arclight folosește Mixin ca să modifice clasele Minecraft. Modurile tale
îl lovesc în exact locul pe care îl modifică. **Nu e o setare greșită.** E
incompatibilitate între Arclight și aceste moduri, la 1.16.5.

### Ce înseamnă pentru alegere

**CatServer e singura bază hibridă care pornește cu modurile tale.**

Arclight câștigă pe server gol (100 vs 100, egal, dar boot mai rapid). Pe
serverul tău real, Arclight **nu există**.

## 3. Cu Rust — **nemăsurat**

Kernelurile Rust se compilează (verificat: pasul „build the Rust kernels"
trece). Modul `oxihybrid-core` le împachetează.

Dar: **nicio rulare de mai sus nu a avut Rust pe server.** Coloana „cu Rust"
e goală pentru că nu am cum s-o umplu încă. Rândul următor o umple.

## Ce urmează, exact

1. CatServer + moduri + **oxihybrid-core.jar** → cu Rust
2. Aceleași 60, aceleași 120 s, aceeași mașină
3. Diferența dintre rândul 2 și „CatServer + moduri" = **cât adaugă Rust**

Acea diferență e singurul număr care lipsește ca să răspund la întrebarea
ta. Nu o inventez.
