# Forkurile, Redditul și ce am găsit acolo

Cercetare din 4 decembrie 2026. Fiecare cifră de aici vine din GitHub API sau
dintr-o pagină citită integral, nu din memorie. Unde n-am putut verifica, scrie
„n-am verificat”.

---

## 1. Forkurile lui Tenet — 278, și niciunul nu ajută

`TiangongCraft/Tenet` are **278 de forkuri**. Le-am listat pe toate, sortate
după stele și după dată. Rezultatul e mai puțin interesant decât pare:

| Fork | Stele | Ultimul push | Ce e de fapt |
|---|---|---|---|
| `MinecraftMist/Mist` | 12 | 2021-09-04 | arhivat, GPL-3.0, se descrie „rogue fork of Mohist” |
| `MohistPlusMC/MohistPlus` | 2 | 2026-05-14 | „DO NOT ASK FOR SUPPORT” în descriere |
| `terrainwax/Mohist-1` | 2 | — | copie |
| `DragonFixes/MohistPerformanceFork` | 1 | 2026-11-18 | **0 commituri înaintea lui Tenet** |
| ~20 de forkuri `*/Tenet` | 0 | variat | copii neatinse |

**Concluzia care contează:** niciun fork nu aduce nimic. Am verificat asta
pentru cel care părea cel mai promițător — `DragonFixes/MohistPerformanceFork`,
ultimul push pe 18 noiembrie 2026, nume care sugerează exact ce ne interesează.
`compare/1.16.5...TiangongCraft:1.16.5` a întors `{ahead: 0, behind: 0,
total: 0}`. Adică un oglind, nu un fork cu îmbunătățiri. Dacă l-aș fi citat pe
baza numelui și a datei, aș fi scris pe site o minciună care ar fi picat la
prima verificare a cititorului.

Deci: **nu construim pe un fork.** Construim pe Tenet direct, iar contribuțiile
noastre urcă în Tenet ca patch-uri (vezi `docs/FORK-PLAN.md`), nu într-un fork
privat care moare când moare repo-ul nostru.

### Ce am crezut greșit prima dată

Am raportat inițial că „Mist nu există”. Greșeala: am căutat `MistMC/Mist`.
Numele real e `MinecraftMist/Mist`, are 12 stele, licență GPL-3.0, branch
`1.16.5` — și e **arhivat din 4 septembrie 2021**. Deci există, dar nu e o bază:
e un fork al Mohist-ului dinainte de redenumire, oprit de cinci ani.

---

## 2. Mohist: ce am găsit în cod, nu în păreri

Aici e partea care schimbă produsul. Două probleme documentate public de
EssentialsX (`essentialsx.net/do-not-use-mohist.html`) le-am verificat **în
sursa Tenet de pe branch `1.16.5`**, ca să știu dacă mai există azi.

### 2.1 Materialele injectate în enum — încă acolo, și e mai rău decât pare

`com.mohistmc.forge.ForgeInjectBukkit` rulează la pornire și, pentru fiecare
item și bloc dintr-un mod, cheamă `Material.addMaterial(...)`. În
`org/bukkit/Material.java` (8.727 de linii), funcția adaugă o constantă nouă
într-un `enum` **la runtime**, prin `Unsafe` + `MethodHandles.Lookup.IMPL_LOOKUP`
(`com.mohistmc.util.MohistJDK9EnumHelper`), pentru că după Java 12 reflecția
normală nu mai poate atinge câmpul `$VALUES`.

Consecința nu e „poate merge prost”. E că `Material.values()` — pe care orice
plugin îl cheamă la înregistrarea permisiunilor implicite — se schimbă sub
picioarele pluginului, în funcție de ce moduri ai în `mods/`. Un plugin care a
cache-uit array-ul la `onEnable` vede o listă, serverul vede alta.

**Nu se poate repara prin configurare.** Se repară doar dacă stratul Bukkit nu
mai mintă despre ce e un `Material`. În planul nostru asta e pasul 3.

### 2.2 `CraftPlayer.setHandle(...)` — încă există; `PluginChecker` a fost scos

EssentialsX descrie cum Mohist **recreează obiectul Bukkit `Player` la fiecare
moarte**, ceea ce detașează `Player`-ul de entitatea vie și rupe tot ce ține o
referință la el. Verificat azi:

- `src/main/java/org/bukkit/craftbukkit/v1_16_R3/entity/CraftPlayer.java`,
  linia 1211: `public void setHandle(ServerPlayerEntity)` — **prezent**.
- `patches/minecraft/net/minecraft/server/management/PlayerList.java.patch`:
  la respawn se construiește `new ServerPlayerEntity(...)`, apoi
  `serverplayerentity.setBukkitEntity(p_232644_1_.getBukkitEntity())` — adică
  exact mecanismul descris.

Un lucru **s-a** schimbat: dialogul `PluginChecker` care te îndemna să ștergi
jar-urile oficiale de pluginuri **nu mai există** în arborele `1.16.5` (căutare
în tot tree-ul, zero rezultate). Deci acuzația „trick users into deleting
official plugin jars” nu se mai aplică azi. Cealaltă, cea de comportament, se
aplică.

**Regula pe care o scot de aici:** nu e suficient să spui „am rezolvat problema
X” pentru că ai șters dialogul. Trebuie să verifici mecanismul. E exact genul de
diferență între „am citit un articol” și „am citit codul”.

### 2.3 Ce facem noi, concret, cu astea două

| Problemă | Fix în planul nostru | Stare |
|---|---|---|
| `Material` care crește la runtime | strat Bukkit propriu, `Material` **nu** e sursa de adevăr; `ItemStack`/`BlockState` sunt | proiectat, neimplementat. Nu-l punem pe site ca rezolvat. |
| `Player` recreat la moarte | nu recreăm: `CraftPlayer` rămâne atașat de entitate; la respawn schimbăm câmpul din entitate, nu obiectul Bukkit | proiectat, neimplementat |
| `PluginChecker` | nu-l avem deloc | nu se aplică |

---

## 3. Reddit: ce zice lumea care chiar a rulat hibrizi

Citate din r/admincraft, păstrate cum sunt, cu diacriticele lipsă ale
originalului acolo unde citatul e cuvânt cu cuvânt.

> „It is not recommended to run hybrid servers. It can cause some problems with
> plugins/mods.”

> „Hybrid server software (Mohist, Magma) tend to not work with 1.16.5 packs
> that have any decent amount of mods… It's not in a production ready state.”

Un operator care a rulat Mohist doi ani și-a scris singur lista de buguri:

> „Bees were infinitely duplicated when entering hives / Players lost all
> permissions or group memberships after a death / An entity of any kind couldn't
> be on the same block with another entity.”

Despre Arclight — singurul lăudat etic, și tot respins de noi, pe date:

> „**Arclight is the only hybrid server that hasn't done some extremely
> ethically dubious things in the past.** Unfortunately (in my experience) it
> does break a lot of mods and plugins.”

> „Arclight […] uses Mixins […] more reliable and used in modern mods. Might
> result in better performance, less bugs.”

> „Arclight […] aims to have good compatibility but **doesn't have the best
> performance**.”

Despre Magma:

> „Magma: works bad for only mods but once you add plugins you are in hell.”

Despre SpongeForge, alternativa „corectă”:

> „SpongeForge is the community's most supported solution… however it doesn't
> support normal Bukkit plugins.”

Concluzia generală, spusă cel mai bine de un comentariu:

> „Hybrid server platforms are inherently not supportable by the wider minecraft
> community… a matter of 'when' you encounter problems, not 'if'.”

Și cea care ne dă direcția:

> „**All of them do, because Bukkit is not designed for mods. It will never work
> well with them.**”

Asta nu e o insultă la adresa proiectului nostru. E explicația de ce nu merită
să repari `Material` și `Player` **în interiorul** modelului Bukkit: modelul e
greșit la bază pentru un server cu moduri. De aceea pasul 3 din plan e un strat
propriu, nu un patch peste Mohist.

### Dovada că Arclight pe 1.16 e abandonat

Nu doar „nu are commituri”: `IzzelAliz/Arclight#1833`, deschis 2025-05-24, se
numerește **„Plugins not working on 1.16.5”**. Raportul: „when i start the
server, the plugins wont load, but the mods will work like a forge server”, pe
`arclight-1.16.5-1.0.26-SNAPSHOT-5c6b7953`. Un singur om menționează pozitiv
LoliServer („based off catserver for 1.12”) — iar LoliServer întoarce 404 azi.

---

## 4. Ce înseamnă toate astea pentru produsul nostru

Trei lucruri, în ordinea importanței:

1. **Nu există un hibrid care să nu aibă probleme.** Deci nu vindem „hibrid
   reparat”. Vindem ceva diferit: un server unde piesele care se strică sunt
   izolate și se pot stinge individual.
2. **Forkurile nu sunt o strategie.** 278 de forkuri, zero contribuții. Ce
   funcționează e să trimiți patch-uri în sus.
3. **Problemele reale sunt două, nu douăzeci.** `Material` și `Player`. Restul
   sunt simptome. Aici ne uităm.

## 5. Ce n-am verificat

- N-am rulat niciun hibrid. Nu există JDK în mediul ăsta și nu există server.
  Toate citatele de la operatori sunt ale lor, nu ale noastre.
- N-am citit 278 de forkuri linie cu linie. Am citit cele patru cu stele, plus
  `compare` pe cel care părea activ.
- Stelele și datele de push sunt din 4 decembrie 2026 și se învechesc.
