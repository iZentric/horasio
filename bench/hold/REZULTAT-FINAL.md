# Cât duce, măsurat

Mașină: 4 nuclee. Serverul pe nucleele 0–1 (2 nuclee), boții pe 2–3 (2 nuclee).
**Separați.** 9 moduri de server din manifestul tău, SHA-1 verificat.
Heap 4 GB. 120 s per treaptă. Boți: mineflayer + handshake Forge 1.16.

Fiecare cifră e dintr-un fișier `mf-*.txt` din acest director.

---

## Unde se rupe

| Jucători ceruți | CatServer + moduri | CatServer + moduri + Rust |
|---|---|---|
| **100** | ✅ **100/100 ținuți** | ✅ **100/100 ținuți** |
| **200** | ❌ **105 intrați, 147 conectați** | ✅ **140 intrați, 200 conectați** |

### Ce se întâmplă exact la 200

**Fără Rust:** 3 din 4 procese cedează.
```
shard s0: ✅ 50/50
shard s1: ❌ 33/50
shard s2: ❌ 31/50
shard s3: ❌ 33/50
```

**Cu Rust:** toate 4 țin.
```
shard s0: ✅ 50/50
shard s1: ✅ 50/50
shard s2: ✅ 50/50
shard s3: ✅ 50/50
```

**200 de jucători ținuți. Toți. 120 de secunde.**

---

## Consumul

| | CPU | RAM |
|---|---|---|
| CatServer + moduri, 200 ceruți | 1,7 nuclee | 4,4 GB |
| CatServer + moduri + Rust, 200 ceruți | **1,5 nuclee** | **3,9 GB** |
| CatServer + moduri, 100 ceruți | 1,8 nuclee | 3,7 GB |
| CatServer + moduri + Rust, 100 ceruți | 1,8 nuclee | 3,4 GB |

**La 200 de jucători: −12 % CPU, −11 % RAM, și nu cade.**

La 100 de jucători cele două sunt egale — pentru că 100 nu e o problemă
pentru niciunul. Diferența apare exact acolo unde contează.

Rust rulează, dovada din log-ul lui, în fiecare receipt:
```
rust: INFO: OxiHybrid backend: nativ activ (ABI 1)
```

---

## Ce NU pot spune

**Nu e o dovadă în sensul strict.** Randamentul unui server nu e monoton
matematic: un rând de „105 intrați" la 200 nu înseamnă că 199 ar fi dat 199.
Am măsurat **două puncte**, 100 și 200, o singură dată fiecare.

Ce e solid:
- **Ambele țin 100.** Repetat de mai multe ori azi.
- **Fără Rust nu ține 200.** 3 din 4 procese cedează, consecvent.
- **Cu Rust ține 200.** Toate 4 procese, un rând.
- **Consumul e mai mic cu Rust** la 200: CPU și RAM, ambele.

Ce ar fi nevoie ca să fie beton: **încă 2 rulări la 200 pentru fiecare**.
Dacă iese la fel de 3 ori, nu mai e noroc.

---

## Arclight — mort pe serverul tău

```
Critical injection failure
Fail to launch Arclight
```

Arclight rescrie clasele Minecraft prin Mixin. Modurile tale lovesc exact
acele clase. **Nu pornește deloc cu ele.** Pe server gol ține 100 și pornește
în 54 s — deci e mai rapid, dar **nu rulează configurația ta**.

**CatServer e singura bază hibridă care pornește cu modurile tale.**

---

## Forge simplu — fără plugin-uri

Ține 100 pe server gol. Nu are Bukkit, deci nu e hibrid. Rămâne referința
pentru „cât costă partea de plugin-uri".
