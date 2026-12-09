# TOT SERVERUL ÎN RUST? — răspunsul scurt, plus limita exactă

Scris 2026-12-05. Întrebarea: *"n-ar fi greu să punem tot serverul pe Rust? și
pluginuri și modurile? dar putem muta o parte mare din ele în Rust fără să
stricăm cum funcționează, doar optimizate la maxim? vreau tot Rust pur."*

Răspunsul, în ordinea în care contează:

```
tot Rust pur  →  nu. nu din lipsă de efort, ci fiindcă atunci n-ai moduri Forge
o parte mare  →  da, dar "mare" se decide prin profil, nu prin entuziasm
la maxim      →  da, și e singura cale care nu strică nimic
```

---

## 1. De ce „tot Rust pur" nu poate însemna „cu moduri Forge"

Un mod Forge e un `.jar` cu **bytecode Java**. El nu descrie ceva ce serverul
poate citi și interpreta: el **cheamă clase** din Minecraft. `world.getBlockState()`,
`player.getPosition()`, `ItemStack`, `TileEntity`, `BlockEvent`, `ForgeEventBus`.
Un server scris în Rust nu are acele clase, fiindcă nu are `net.minecraft.*`.

Deci nu e vorba că Rust ar fi prea greu. E că **nu există obiectul pe care modul
îl cheamă**. Un mod nu poate fi "rulat" de un server care nu e Minecraft-scris-în-Java,
la fel cum nu poți instala un plugin de Photoshop într-un GIMP.

Dovada nu e o părere a mea, e starea reală a proiectelor care au încercat:

- **Pumpkin** e un server Minecraft scris de la zero în Rust. Nu conține nicio
  linie de cod Mojang. Pluginurile lui sunt `.wasm`, cu API propriu, marcat de ei
  înșiși "very early stage". **Nu rulează pluginuri Bukkit** nativ, **nu rulează
  moduri Forge/NeoForge/Fabric** — pentru că nu are clasele în care să se agațe.
- **PatchBukkit** e un proiect separat care încorporează un JVM în Pumpkin ca să
  ruleze *unele* pluginuri Bukkit peste JNI. Documentația lor spune explicit că
  pluginurile care depind de clase NMS interne sau de manipulare de bytecode
  "may not function properly".
- **Minestom**, **FerrumC** — la fel: servere noi, fără moștenirea Bukkit/Forge.

Adică: comunitatea a încercat exact lucrul ăsta, cu mult mai mult timp decât
avem noi, și rezultatul e la fel — **server pur Rust = server fără ecosistemul
Java**. Nu e o limitare tehnică de care ne lovim noi primii.

> Rezumat dur: „tot Rust pur" și „modurile tale Forge rulează" nu pot fi
> adevărate în aceeași propoziție. Una dintre ele trebuie să cadă.

---

## 2. Ce rămâne obligatoriu în Java, și de ce nu e negociabil

Nu e o listă de preferințe, e o listă de lucruri pe care **clientul le
verifică**. Dacă le schimbi, jucătorul e deconectat la login — nu "merge mai
încet", ci nu intră.

| Ce | De ce nu poate pleca din Java |
|---|---|
| Încărcarea modurilor (Forge ModLoader) | modurile sunt bytecode Java care caută clase Java |
| Registrele (blocuri, itemi, entități, tile entities) | clientul le compară la login; orice diferență = deconectare |
| ID-urile numerice de bloc/item | aceleași ID-uri trebuie să existe pe client |
| Protocolul de rețea Forge | clientul vorbește protocolul Forge, nu al nostru |
| Handshake-ul de moduri | clientul trimite lista de moduri și versiuni; serverul o verifică |
| Formatul de salvare a lumii | e citit de client și de alte unelte |
| API-urile pe care le cheamă modurile | `world.getBlockState()` e Java, prin definiție |
| Firele de execuție și sincronizarea | `synchronized`, lock-uri, `CompletableFuture` — Rust nu le vede |
| Orice atinge obiecte Java vii de pe alt thread | un `Object` Java nu poate fi "posedat" de Rust fără JNI |

Asta nu e "jumătate din server e Java fiindcă așa am vrut". E: **partea care
vorbește cu clientul e Java, fiindcă clientul e Java.**

---

## 3. Ce POATE pleca în Rust — și de ce „o parte mare" e o promisiune pe care
nu o fac încă

Poate pleca orice e **calcul pur pe primitive**:

- intră numere, ies numere
- fără obiecte Java vii
- fără stare globală (aceleași intrări → aceleași ieșiri, mereu)
- chemat **în batch** (un apel la 1000 de entități, nu 1000 de apeluri)
- dovedit prin profil că e >2% din tick

Ultima condiție e cea care decide cât de "mare" e partea. Și aici trebuie spus
un lucru neplăcut despre moduri:

**Majoritatea codului dintr-un mod nu e calcul.** E declarativ: rețete, texturi,
modele, limbaje, rețete de crafting, configurări, GUI, evenimente care se
declanșează rar. Un mod de 50 000 de linii poate avea 300 de linii care rulează
de mii de ori pe secundă. Restul rulează o dată la încărcare sau când deschide
jucătorul un GUI — și alea nu merită atinse, fiindcă Rust n-are ce optimiza
într-un cod care rulează de 20 de ori pe oră.

Deci răspunsul onest la "putem muta o parte mare?":

> **Da, dar „mare" înseamnă „partea mare din timpul de tick", nu „partea mare
> din linii de cod".** Iar cât anume e din timp de tick **nu se știe până nu
> profilăm.** Orice procent pe care ți l-aș da acum ar fi inventat.

---

## 4. Ce s-a mutat până acum, concret, în cod

Nu promisiuni: două metode, cu patch-uri reale pe sursa upstream.

### Farmer's Delight — cuptorul (`StoveTileEntity.tick`)

Patch: `patches/farmers-delight/0001-stove-tick-native.patch`, **82 de linii**.
Ce iese din JVM: numărătoarea de gătit pe cele 6 sloturi și testul
`counter >= total` — aritmetică pură pe `int[]`. Ce rămâne în Java: căutarea
rețetei, spawn-ul de item, scrierea în inventar — tot ce atinge lumea.

```java
if (!OxiStoveBridge.coolStep(cookingTimes, cookingTimesTotal, INVENTORY_SLOT_COUNT)) {
    for (int i = 0; i < inventory.getSlots(); ++i) {   // exact codul original
        ...
    }
}
```

### EssentialsX — AFK (`User#checkActivity`)

Patch: `patches/essentialsx/0001-user-checkActivity-split.patch` +
`0002-timer-batch.patch`, **284 de linii** împreună. Ce iese din JVM: **decizia**
("îl dau AFK / îl dau afară / nimic"). Ce rămâne în Java: **acțiunea** —
`setAfk` (declanșează un event), `kickPlayer` (vorbește cu rețeaua),
`dispatchCommand` (rulează comenzi de admin). Și se face **în batch**: un apel
JNI per tick pentru toată lista, nu unul per jucător — altfel costul JNI ar
mânca exact câștigul.

### De ce doar două

Fiindcă regula proiectului e: *un kernel se scrie după profil, nu după
presupunere.* Iar profilul cere un server încărcat, care încă nu există în CI.
Cele două de mai sus sunt excepția asumată: sunt singurele pentru care am putut
dovedi paritatea cu Java fără un server (oracol + vectori de aur + holdout).

---

## 5. „Optimizate la maxim fără să stricăm nimic" — asta e chiar metoda

Aici ai dreptate sută la sută, și e exact ce face proiectul. Mecanismul e
simplu și e ce garantează că nu stricăm:

```java
if (OxiStoveBridge.available()) {
    return OxiStoveBridge.tick(...);   // Rust
}
// exact codul original de aici în jos, neschimbat
```

- Fără librărie → `available()` e fals → **rulează codul original, bit cu bit**.
- Kernel care dă alt rezultat → testul de paritate pică → **nu se livrează**.
- Kernel care panică → prins la graniță (`catch_unwind`), se dezactivează pentru
  tot procesul și codul Java preia.

Adică o eroare în Rust nu strică serverul: îl face **la fel de rapid ca
înainte**. Ăsta e "fără să stricăm" în formă de cod, nu de promisiune.

---

## 6. Dacă totuși vrei Rust pur, ce ar însemna realist

Ca să fie clar, nu ca să te conving de contrariu:

| Variantă | Moduri Forge | Pluginuri Bukkit | Efort |
|---|---|---|---|
| **Ce facem acum**: hibrid 1.16.5 + kerneluri Rust | **da, normale** | **da, normale** | continuu, incremental |
| Server nou în Rust (gen Pumpkin) | **nu** | nu nativ (PatchBukkit, parțial) | ani, și rescrii tot ecosistemul |
| Server nou în Rust + rescrii modurile în Rust | nu (modurile ar fi ale tale) | la fel | ani, și serverul tău nu mai e serverul lor |

A treia variantă e singura "Rust pur" adevărată. Înseamnă: rescrii Minecraft,
rescrii Forge, rescrii fiecare mod și plugin, și **nimeni cu client normal nu
mai poate intra** — pentru că n-ai ce să le trimiți. Nu e o optimizare. E un
alt produs.

---

## 7. Ordinea care dă maximum de viteză fără să rupă nimic

1. **Profil pe server încărcat** (20+ boți, `spark`). ← pasul nefăcut, și e
   blocajul real
2. **Tabelul din `docs/HOTPATHS.md` completat din profil** — fiecare metodă
   peste 2% din tick
3. **Al doilea și al treilea kernel**, alese de tabel, nu de entuziasm
4. **Costul JNI măsurat** (apeluri/tick × cost/apel) — un kernel bun chemat de
   20 000 de ori pe tick poate ieși mai scump decât Java
5. **MSPT înainte/după, aceeași mașină, același număr de boți** — singurul
   număr care poate susține sau contrazice „1–2× mai mulți jucători"

Pașii 1–3 sunt ce transformă „o parte" în „partea mare". Fără pasul 1, orice
alegere de kernel e o presupunere — și proiectul ăsta a refuzat de la început să
raporteze presupuneri ca măsurători.
