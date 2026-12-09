# Compatibilitate: fiecare mod și plugin

**Contractul:** orice mod și orice plugin pe care mi-l dai ajunge la `merge`. `broken` e doar o stare intermediară, o versiune, cu fix programat.

Generat manual acum; se generează prin script când există server.

---

## Tabel

| Nume | Tip | Versiune | Licență | Încarcă | Joacă în soak | Status | Treaptă | Ce am schimbat | Dovadă |
|---|---|---|---|---|---|---|---|---|---|
| Farmer's Delight | mod | 1.16.5-0.6.0 | MIT | ❓ | ❓ | **port verificat pe sursă** | 1 din 3 metode | `StoveTileEntity` cook+cool loop → Rust | `bench/verify_kernels_c.py`, `docs/MOD-FARMERS-DELIGHT.md` |
| EssentialsX | plugin | 2.22.0 | GPL-3.0 | ❓ | ❓ | în test | — | — | — |

Legendă status: `merge` · `merge-cu-shim` · `merge-cu-patch` · `in test` · `broken`

---

## Scara de reparare (pentru fiecare item care pică)

1. **Investighează** — cine e vinovat, hibridul sau modul?
2. **Configurare** — fără cod.
3. **Shim scris de noi** — alias, stub, punte de evenimente. *Preferat:* e al nostru, legal, întreținut, nu atinge jar-ul lor.
4. **Patch pe item** — doar dacă licența permite, ca diff la build.
5. **Patch pe hibrid** — repară bug-ul real în Tenet/CatServer.
6. **Reimplementare** — comportamentul lipsă, la noi, în Java.

Se notează treapta folosită. Un item la treapta 6 e tot `merge` — se spune **cum**, nu cât de greu a fost.

---

## Lista de ținte (primele care se fac, nu cele care se evită)

Acestea sunt combinațiile care crapă pe hibrizi. Sunt testate **primele**, pentru că sunt cele care vor da probleme:

- [ ] WorldEdit / WorldGuard pe blocuri modded
- [ ] Pluginuri de protecție care interceptează plasarea blocurilor modded
- [ ] Pluginuri care intră prin reflexie în NMS
- [ ] Moduri cu comenzi proprii, în conflict cu comenzile de plugin
- [ ] LuckPerms + noduri de permisiune Forge
- [ ] Anti-cheat pe client Forge (presupuneri despre handshake)
- [ ] Moduri care adaugă canale de rețea proprii (FML)
- [ ] Pluginuri care presupun internele Spigot exact
- [ ] Moduri cu mixin pe metodele pe care le ating și patch-urile noastre
