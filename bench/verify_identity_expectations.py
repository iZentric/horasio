#!/usr/bin/env python3
"""
Verifică independent așteptările din IdentityRegistryTest.java.

Motivul: în acest mediu nu există JDK, deci JUnit nu poate rula. Dar un test care
nu a rulat niciodată poate conține o așteptare greșită, iar atunci când va rula pe
o mașină cu JDK va pica dintr-un motiv fals — sau, mai rău, va trece dintr-un motiv
greșit. Metoda a prins deja două erori reale în acest proiect.

Ce face: reimplementează contractul registrului în Python, rulează aceleași scenarii
ca testele Java, și compară rezultatul. Dacă modelul Python și așteptările Java
disagree, modelul are prioritate — codul Java se corectează, nu testul.

Exit 0 = toate așteptările din testul Java sunt corecte.
Exit 1 = cel puțin o așteptare e greșită (și se spune care).
"""

from __future__ import annotations

import sys
from typing import Any, Optional


class IdentityConflict(Exception):
    """Echivalentul lui IdentityRegistry.IdentityConflictException."""


class Entry:
    __slots__ = ("id", "forge_name", "bukkit_name", "from_mod", "factory")

    def __init__(self, id, forge_name, bukkit_name, from_mod, factory=None):
        if id is None or forge_name is None or bukkit_name is None:
            raise TypeError("id, forge_name and bukkit_name are required")
        self.id = id
        self.forge_name = forge_name
        self.bukkit_name = bukkit_name
        self.from_mod = from_mod
        self.factory = factory

    def create(self) -> Optional[Any]:
        return None if self.factory is None else self.factory()

    def __repr__(self):
        return f"Entry({self.id}, forge={self.forge_name}, bukkit={self.bukkit_name}, mod={self.from_mod})"


class Registry:
    """Model 1:1 al lui IdentityRegistry. Trei hărți, o singură identitate canonică."""

    def __init__(self):
        self._by_id: dict[str, Entry] = {}
        self._by_forge: dict[str, Entry] = {}
        self._by_bukkit: dict[str, Entry] = {}

    def register(self, id, forge_name, bukkit_name, from_mod, factory=None) -> Entry:
        candidate = Entry(id, forge_name, bukkit_name, from_mod, factory)

        existing = self._by_id.get(id)
        if existing is not None:
            if (existing.forge_name == forge_name
                    and existing.bukkit_name == bukkit_name
                    and existing.from_mod == from_mod):
                return existing
            raise IdentityConflict(f"id {id!r} already registered as {existing!r}")

        owner = self._by_forge.get(forge_name)
        if owner is not None:
            raise IdentityConflict(f"forge name {forge_name!r} owned by {owner.id!r}")

        owner = self._by_bukkit.get(bukkit_name)
        if owner is not None:
            raise IdentityConflict(f"bukkit name {bukkit_name!r} owned by {owner.id!r}")

        self._by_id[id] = candidate
        self._by_forge[forge_name] = candidate
        self._by_bukkit[bukkit_name] = candidate
        return candidate

    def by_id(self, id) -> Optional[Entry]:
        return self._by_id.get(id)

    def by_forge_name(self, name) -> Optional[Entry]:
        return self._by_forge.get(name)

    def by_bukkit_name(self, name) -> Optional[Entry]:
        return self._by_bukkit.get(name)

    def agree(self, forge_name, bukkit_name) -> bool:
        f = self._by_forge.get(forge_name)
        b = self._by_bukkit.get(bukkit_name)
        return f is not None and b is not None and f.id == b.id

    def all(self) -> list[Entry]:
        return list(self._by_id.values())

    def size(self) -> int:
        return len(self._by_id)

    def modded_count(self) -> int:
        return sum(1 for e in self._by_id.values() if e.from_mod)

    def clear(self):
        self._by_id.clear()
        self._by_forge.clear()
        self._by_bukkit.clear()


# --------------------------------------------------------------------------
# Scenariile, în ordinea din IdentityRegistryTest.java
# Fiecare funcție întoarce (nume_test, ok, detaliu)
# --------------------------------------------------------------------------

def case_registered_found_both_sides():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    a, b, c = r.by_id("minecraft:zombie"), r.by_forge_name("minecraft:zombie"), r.by_bukkit_name("ZOMBIE")
    ok = a is not None and a is b and a is c
    return ("registeredTypeIsFoundFromBothSides", ok, "same object through all three indexes")


def case_divergent_names_agree():
    r = Registry()
    r.register("farmersdelight:rotten_tomato", "farmersdelight:rotten_tomato",
               "FARMERSDELIGHT_ROTTEN_TOMATO", True)
    ok = r.agree("farmersdelight:rotten_tomato", "FARMERSDELIGHT_ROTTEN_TOMATO")
    ok = ok and r.by_bukkit_name("FARMERSDELIGHT_ROTTEN_TOMATO").id == "farmersdelight:rotten_tomato"
    return ("divergentNamesAgreeOnIdentity", ok, "Forge name maps to the mod id")


def case_different_types_disagree():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    r.register("minecraft:skeleton", "minecraft:skeleton", "SKELETON", False)
    ok = not r.agree("minecraft:zombie", "SKELETON") and not r.agree("minecraft:skeleton", "ZOMBIE")
    return ("differentTypesDoNotAgree", ok, "crossed names must not agree")


def case_unknown_is_empty():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    ok = (r.by_bukkit_name("CREEPER") is None
          and not r.agree("minecraft:zombie", "CREEPER")
          and not r.agree("minecraft:creeper", "ZOMBIE"))
    return ("unknownNameIsEmptyNotFatal", ok, "missing types return None, not an exception")


def case_reregister_identical():
    r = Registry()
    a = r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    b = r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    ok = a is b and r.size() == 1
    return ("reRegisteringIdenticalEntryIsIdempotent", ok, "second identical call returns same entry")


def case_reregister_conflict():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    raised = False
    try:
        r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE_ENTITY", False)
    except IdentityConflict:
        raised = True
    ok = (raised
          and r.by_id("minecraft:zombie").bukkit_name == "ZOMBIE"
          and r.by_bukkit_name("ZOMBIE_ENTITY") is None)
    return ("reRegisteringWithDifferentBukkitNameConflicts", ok, "state unchanged after conflict")


def case_two_mods_same_forge():
    r = Registry()
    r.register("moda:thing", "shared:thing", "MODA_THING", True)
    raised = False
    try:
        r.register("modb:thing", "shared:thing", "MODB_THING", True)
    except IdentityConflict:
        raised = True
    ok = raised and r.size() == 1
    return ("twoModsClaimingSameForgeNameConflict", ok, "shared forge name rejected")


def case_two_mods_same_bukkit():
    r = Registry()
    r.register("moda:thing", "moda:thing", "THING", True)
    raised = False
    try:
        r.register("modb:thing", "modb:thing", "THING", True)
    except IdentityConflict:
        raised = True
    ok = raised and r.size() == 1
    return ("twoModsClaimingSameBukkitNameConflict", ok, "shared bukkit name rejected")


def case_no_partial_state():
    r = Registry()
    r.register("a:x", "a:x", "AX", True)
    try:
        r.register("a:x", "b:y", "BY", True)
    except IdentityConflict:
        pass
    ok = (r.by_forge_name("b:y") is None
          and r.by_bukkit_name("BY") is None
          and r.size() == 1
          and len(r.all()) == 1)
    return ("conflictLeavesNoPartialState", ok, "no half-written indexes")


def case_modded_counted():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    r.register("minecraft:skeleton", "minecraft:skeleton", "SKELETON", False)
    r.register("farmersdelight:rotten_tomato", "farmersdelight:rotten_tomato",
               "FARMERSDELIGHT_ROTTEN_TOMATO", True)
    # one entry comes from a mod (farmersdelight), two are vanilla
    ok = r.size() == 3 and r.modded_count() == 1
    return ("moddedTypesAreCounted", ok, f"size={r.size()} modded={r.modded_count()}")


def case_factory_optional():
    r = Registry()
    r.register("withmod:spawnable", "withmod:spawnable", "SPAWNABLE", True, lambda: "instance")
    r.register("withmod:notspawnable", "withmod:notspawnable", "NOTSPAWNABLE", True)
    ok = (r.by_id("withmod:spawnable").create() == "instance"
          and r.by_id("withmod:notspawnable").create() is None)
    return ("factoryIsOptional", ok, "missing factory returns None")


def case_order_preserved():
    r = Registry()
    r.register("c:third", "c:third", "THIRD", True)
    r.register("a:first", "a:first", "FIRST", True)
    r.register("b:second", "b:second", "SECOND", True)
    ids = [e.id for e in r.all()]
    ok = ids == ["c:third", "a:first", "b:second"]
    return ("registrationOrderIsPreserved", ok, str(ids))


def case_mod_cannot_steal_vanilla():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    raised = False
    try:
        r.register("evilmod:zombie", "minecraft:zombie", "EVIL_ZOMBIE", True)
    except IdentityConflict:
        raised = True
    return ("modCannotStealVanillaName", raised, "vanilla forge name is protected")


def case_clear_resets_all():
    r = Registry()
    r.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", False)
    r.clear()
    ok = (r.size() == 0
          and r.by_id("minecraft:zombie") is None
          and r.by_forge_name("minecraft:zombie") is None
          and r.by_bukkit_name("ZOMBIE") is None)
    return ("clearResetsAllIndexes", ok, "all three indexes empty")


CASES = [
    case_registered_found_both_sides,
    case_divergent_names_agree,
    case_different_types_disagree,
    case_unknown_is_empty,
    case_reregister_identical,
    case_reregister_conflict,
    case_two_mods_same_forge,
    case_two_mods_same_bukkit,
    case_no_partial_state,
    case_modded_counted,
    case_factory_optional,
    case_order_preserved,
    case_mod_cannot_steal_vanilla,
    case_clear_resets_all,
]


def main() -> int:
    failures = 0
    for case in CASES:
        name, ok, detail = case()
        status = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"{status}  {name:46s} {detail}")

    print()
    total = len(CASES)
    if failures == 0:
        print(f"IDENTITY-EXPECTATIONS OK — {total}/{total} passed")
        return 0
    print(f"IDENTITY-EXPECTATIONS FAILED — {failures}/{total} failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
