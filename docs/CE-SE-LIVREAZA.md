# Ce se livrează, în 5 rânduri

```
server.jar          = CatServer 1.16.5, NORMAL. Nerecompilat, nepatchat.
mods/              = modurile tale normale + un patch de 82 linii pe sursa lui
plugins/           = pluginurile tale normale + un patch de 284 linii pe sursa lui
liboxihybrid.so    = Rust. Singurul lucru scris de noi de la zero.
```

## Ce face Rust-ul

O singură funcție, sau câteva, din modul/pluginul tău rulează în Rust. Restul —
tot restul — e codul lui original, neatins.

Cum arată în Java, tot ce adaugă patch-ul:

```java
if (OxiStoveBridge.available()) {
    return OxiStoveBridge.tick(...);   // Rust
}
// exact codul original de aici în jos, neschimbat
```

Fără librărie → `available()` e fals → rulează codul original. Bit cu bit.

## Ce NU facem

| Nu | De ce |
|---|---|
| nu recompilăm serverul | rămâne jar-ul normal CatServer |
| nu scriem moduri noi | al tău rămâne al tău, doar cu un `if` în față |
| nu cerem client modificat | registrele, ID-urile, protocolul: neatinse |
| nu folosim alt limbaj în produs | Java pentru jar, Rust pentru `.so`. Atât |
| nu punem C în produs | C-ul e doar instrumentul de test (nu există `cargo` aici) |

Asta e tot. **Jar normal, moduri normale, pluginuri normale, Rust înăuntru.**
