# Arhitectura: client normal Forge, server cu modul nostru

Decizia owner-ului, 2026-12-10: „faci modurile și pluginurile tale. dar pe client
intri cu modul normal forge".

Asta nu e o preferință. E singura arhitectură care ține ambele capete în același
timp, și e exact ce face proiectul de la început — dar acum e scrisă.

## Ce e pe fiecare parte

| | Client | Server |
|---|---|---|
| Forge | 1.16.5, normal | 1.16.5, normal (Arclight) |
| Moduri CUANTIC | **aceleași 29, nemodificate** | aceleași 29 |
| Modul nostru | **NU se instalează** | `oxihybrid-core.jar` |
| Pluginuri | nu există pe client | EssentialsX, Farmer's Delight |
| Rust | **nu rulează** | `.so` încărcat de mod |

## De ce funcționează

Un mod Forge rulează în două locuri diferite, iar jocul nu le compară. Clientul
are nevoie de texturi, modele, sunete, rețete — lucruri pe care le citește din
`assets/`. Serverul are nevoie de logică — `TileEntity`, tick, lume.

Modurile CUANTIC nu au niciun mod care să ceară „clientul trebuie să aibă modul
X". Dacă ar avea, s-ar declara în `mods.toml` cu `side = "CLIENT"` și serverul
ar refuza jucătorul fără el. Pack-ul nu are așa ceva.

Deci: **un client cu cele 29 de moduri, fără modul nostru, se conectează la un
server cu cele 29 + modul nostru.** Modul nostru:

- nu adaugă blocuri, itemi, mobi (deci clientul nu duce nimic lipsă)
- nu schimbă pachetele de rețea (`PacketCompressHook` comprimă EXACT la fel —
  1.93× măsurat, bytes identici verificați cu `java.util.zip.Inflater`)
- nu atinge registrele sincronizate cu clientul

## Ce ar strica contractul, și de ce nu facem asta

| Dacă am face | Ce s-ar întâmpla |
|---|---|
| am adăuga un bloc nou | clientul primește ID necunoscut → deconectare |
| am schimba compresia | clientul nu poate decomprima → deconectare |
| am schimba ordinea pachetelor | clientul se desincronizează |
| mod cu `side="CLIENT"` în pack | serverul refuză jucătorul |

De asta `PacketCompressHook` are un test care descompune cu `Inflater` din JDK,
nu cu codul nostru. Un client 1.16.5 folosește `Inflater`. Dacă bytes-ii noștri
nu se descompun cu el, contractul e rupt, indiferent ce zice benchmark-ul.

## Ce trebuie VERIFICAT, nu presupus

Arhitectura e corectă pe hârtie. Ce nu e dovedit:

1. **Un client Forge real cu 29 de moduri intră pe serverul nostru.** Boții
   mineflayer NU sunt un client Forge — nu încarcă moduri, nu validează
   registrele. Un bot care intră nu dovedește că un client Forge intră.
2. **Modurile CUANTIC nu au `side="CLIENT"`.** Trebuie citite cele 29 de
   `mods.toml`, nu presupus.
3. **Niciun mod nu are nevoie de pachete custom.** Cele care au (Create, dacă
   e în pack) trebuie identificate.

Până la aceste trei verificări, „merge cu client normal" e o proiecție corectă,
nu o dovadă. Documentul spune care e care.

## Ce am verificat, 2026-12-10

**Manifestul celor 29** e în `bench/lineup/modpack/CUANTIC-FULL.json` (14 locale,
15 Modrinth). Împărțirea pe `side`:

**14 sunt client-only** — renderizare, shadere, culling, animații, emote:
`rubidium`, `oculus`, `rubidium-extra`, `entityculling`, `entitycollisionfpsfix`,
`player-animation-lib`, `emotecraft`, `TextruesRubidiumOptions`, `out_of_sight`,
`radon`, `obfuscate`, `connectivity`, `modernxl`, `modernlife`.

**16 au logică de server:** `Clumps`, `Pizzaland`, `additional-guns`, `cfm`,
`cgm`, `lazydfu`, `pamhc2foodcore`, `vehicle-mod`, `mapperbase`,
`supplementaries`, `modernfix`, `ferritecore`, `roadstuff`, `selene`, `voicechat`.

**Asta e vestea bună pentru arhitectură:** un mod client-only instalat pe server
nu face nimic — Forge îl încarcă dar nu are `TileEntity`, nu are tick, nu
înregistrează nimic. Nu strică. Și invers: cele 16 de server nu cer clientului
să aibă modul nostru, pentru că modul nostru nu adaugă conținut.

**Ce rămâne de dovedit:** un client Forge REAL. Boții mineflayer intră, dar nu
înseamnă că un client Forge intră — botul nu încarcă moduri, nu validează
registrele, nu trimite `ModList`. Diferența se vede doar cu un client adevărat.

**O singură excepție care trebuie tratată:** `voicechat` (Simple Voice Chat) are
un port UDP separat și un protocol propriu. Dacă e în pack, serverul trebuie să
aibă portul lui deschis, altfel voice nu merge — dar jocul merge.
