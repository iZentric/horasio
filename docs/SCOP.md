# Scopul proiectului, hotărât de owner

**Data:** 2026-12-09

Owner-ul a decis: **tot ce poate fi mutat în Rust va fi mutat în Rust.** Nu întrebăm
la fiecare pas dacă merită. Mutăm, măsurăm, și dacă nu bate Java-ul, se oprește
automat. Dar se încearcă.

---

## Ce înseamnă asta, concret

| strat | Java rămâne? | Rust preia |
|---|---|---|
| protocolul de rețea | da (Forge/Arclight) | staging pachete, codec, framing |
| tick-ul entităților | da (vanilla) | cramming, coliziuni, culling, AI spatial queries |
| fizica | da (vanilla) | collision shapes, AABB sweeps |
| generarea lumii | da | noise, decorațiuni, biomi (din Horizon) |
| lumină | da | propagare lumină (din Horizon/mcrs) |
| chunk storage | da (anvil) | citire/scriere NBT (din ferrumc) |
| redstone | da | cascades, gate updates (din Ferrite) |
| pathfinding | da | A* batch (de evaluat) |
| plugin API | **da, rămâne Java** | puntea către Rust |
| moduri Forge | **da, rămân Java** | SDK pentru moduri native, din Horizon |
| GC | **da, rămâne JVM** | mai puține alocări = mai puțin GC |

**Java rămâne scheletul.** Rust preia carnea.

## Ce NU se mută, și de ce

- **GC** — rulează pe obiecte Java, în JVM. Nu se mută. Se reduce.
- **modurile și pluginurile existente** — trebuie să rămână Java, altfel clientul
  și serverul nu se mai înțeleg.
- **Minecraft-ul în sine** — 300.000 de linii, fără licență. Nu se atinge.

## Regula de oprire

Din fast-anything, pe care owner-ul l-a cerut explicit:

> Nimic nu se activează până când toate cazurile de verificare nu se potrivesc,
> iar un port care e mai lent per apel rămâne oprit.

Deci: **se încearcă tot, se păstrează doar ce câștigă.** Nu se păstrează nimic
pentru că "am muncit la el".
