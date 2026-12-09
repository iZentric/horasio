# Uneltele altora

Regula zice: nu face singur ce a făcut altcineva. Fișierul ăsta e lista.

---

## 1. Calea pe care nu o luasem în calcul: GraalVM

**`hpi-swa/native-minecraft-server` — 388★, ETH Zürich.**

Compilează serverul Minecraft într-un **executabil nativ**. Fără JVM.

| | Java normal | Nativ |
|---|---|---|
| Mărime | server.jar + JDK | <120 MB (40 MB cu UPX) |
| Pornire | secunde | milisecunde |
| RAM | mare | redusă |

**Limite, spuse de ei:** doar 1.18.2, fără moduri, fără GUI. Ultimul commit 2022.

**De ce contează:** nu trebuie să rescriem serverul în Rust ca să scăpăm de JVM.
Putem compila ce avem. **Rămâne Java, dar fără JVM.**

**Dar:** fără moduri = nu ne ajută pe 1.16.5 cu 15 moduri. E o cale pentru
altcineva, nu pentru noi. Notat, nu adoptat.

Derivate: `thejudge156/MCNativeBuilder` (36★), `kb-1000/mc-image` (36★).

---

## 2. Ce luăm sigur

| Proiect | ⭐ | Ce luăm | Stare |
|---|---|---|---|
| **Pumpkin** | 13 227 | `PacketWrite` direct în sink, protocol | de citit |
| **PatchBukkit** | 233 | Bukkit plugins pe server Rust | în compilare |
| **Horizon** (port Android) | 137 | `horizon-protocol`, `horizon-port-pack` | în compilare |
| **Valence** | 3 290 | ECS | în compilare |
| **FerrumC** | 2 481 | chunk-uri, lume | în compilare |
| **ChunkEdge** | 35 | region files Rust | în compilare |
| **spark** | 1 352 | profiler — **îl adaug în modlist** | de adăugat |
| **performance-dataset** | 5 | 7 661 profile reale | de folosit |
| **MC-Remapper** | 136 | deobfuscator pentru traducător | de citit |
| **classfile-parser** | 52 | parsează `.class` în Rust | de citit |
| **azeroth-vm** | 86 | JVM în Rust | de citit |
| **wgpu-mc** | 604 | renderer Rust — **client, nu server** | respins |

---

## 3. Strategii furate

**De la Pumpkin:** pachetul se scrie direct în `Write`. Zero buffer intermediar.

**De la Paper:** `async chunk loading` — chunk-ul se încarcă în alt fir, nu în tick.

**De la spark:** măsori înainte să optimizezi. 7 661 profile spun unde se duce
timpul pe servere reale. **Nu ghici.**

**De la GraalVM:** dacă nu poți rescrie, compilează.

**De la Horizon:** modurile rulează în sandbox, nu în procesul serverului.

**De la FerrumMC:** Pumpkin + PatchBukkit + moduri e încercat. Nu pornim de la zero.

---

## 4. Ce rămâne de construit

Nimeni nu are:

1. Forge 1.16.5 pe server Rust
2. Traducător Forge → Rust (Horizon face Fabric)
3. Bukkit API complet pe Rust

**Astea trei sunt visul.** Restul e asamblare din ce e mai sus.

---

## 5. Regula de folosire

Înainte să scriu orice cod nou, întreb:

1. A făcut cineva asta? → caut pe GitHub
2. Pot lua 1:1? → dacă da, iau, cu licența notată
3. Dacă nu, de ce nu? → scriu motivul

**Timpul se pierde o dată. Codul se scrie o dată.**
