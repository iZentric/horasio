package ro.oxihybrid.bridge;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Testele grupei A (identitate). Nu cer un server, nu cer Forge, nu cer Bukkit.
 *
 * <p>Fiecare așteptare numerică din acest fișier e verificată independent de
 * {@code bench/verify_java_expectations.py} contra unui model Python, pentru că
 * în acest mediu JUnit nu poate rula. Metoda a prins deja două greșeli reale în
 * proiect, deci nu e ceremonial.
 */
class IdentityRegistryTest {

    private IdentityRegistry registry;

    @BeforeEach
    void setUp() {
        registry = new IdentityRegistry();
    }

    @Test
    @DisplayName("un tip înregistrat e găsit prin ambele lumi")
    void registeredTypeIsFoundFromBothSides() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);

        Optional<IdentityRegistry.Entry> byId = registry.byId("minecraft:zombie");
        Optional<IdentityRegistry.Entry> byForge = registry.byForgeName("minecraft:zombie");
        Optional<IdentityRegistry.Entry> byBukkit = registry.byBukkitName("ZOMBIE");

        assertTrue(byId.isPresent());
        assertTrue(byForge.isPresent());
        assertTrue(byBukkit.isPresent());

        // the whole point: same object, not three copies
        assertSame(byId.get(), byForge.get());
        assertSame(byId.get(), byBukkit.get());
    }

    @Test
    @DisplayName("numele Forge și Bukkit diferite duc la aceeași identitate")
    void divergentNamesAgreeOnIdentity() {
        registry.register("farmersdelight:rotten_tomato",
                "farmersdelight:rotten_tomato",
                "FARMERSDELIGHT_ROTTEN_TOMATO",
                true);

        assertTrue(registry.agree("farmersdelight:rotten_tomato", "FARMERSDELIGHT_ROTTEN_TOMATO"));
        assertEquals("farmersdelight:rotten_tomato",
                registry.byBukkitName("FARMERSDELIGHT_ROTTEN_TOMATO").orElseThrow().id());
    }

    @Test
    @DisplayName("doi pași diferiți nu sunt de acord")
    void differentTypesDoNotAgree() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);
        registry.register("minecraft:skeleton", "minecraft:skeleton", "SKELETON", false);

        assertFalse(registry.agree("minecraft:zombie", "SKELETON"));
        assertFalse(registry.agree("minecraft:skeleton", "ZOMBIE"));
    }

    @Test
    @DisplayName("nume inexistent întoarce gol, nu excepție")
    void unknownNameIsEmptyNotFatal() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);

        // a plugin may run on a server that doesn't have a given mod
        assertTrue(registry.byBukkitName("CREEPER").isEmpty());
        assertFalse(registry.agree("minecraft:zombie", "CREEPER"));
        assertFalse(registry.agree("minecraft:creeper", "ZOMBIE"));
    }

    @Test
    @DisplayName("re-înregistrarea identică e permisă")
    void reRegisteringIdenticalEntryIsIdempotent() {
        IdentityRegistry.Entry first =
                registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);
        IdentityRegistry.Entry second =
                registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);

        assertSame(first, second);
        assertEquals(1, registry.size());
    }

    @Test
    @DisplayName("re-înregistrarea cu alt nume Bukkit e conflict")
    void reRegisteringWithDifferentBukkitNameConflicts() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);

        IdentityRegistry.IdentityConflictException ex = assertThrows(
                IdentityRegistry.IdentityConflictException.class,
                () -> registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE_ENTITY", false));

        assertTrue(ex.getMessage().contains("minecraft:zombie"));
        // failed registration must not corrupt state
        assertEquals("ZOMBIE", registry.byId("minecraft:zombie").orElseThrow().bukkitName());
        assertTrue(registry.byBukkitName("ZOMBIE_ENTITY").isEmpty());
    }

    @Test
    @DisplayName("două moduri care revendică același nume Forge e conflict")
    void twoModsClaimingSameForgeNameConflict() {
        registry.register("moda:thing", "shared:thing", "MODA_THING", true);

        assertThrows(IdentityRegistry.IdentityConflictException.class,
                () -> registry.register("modb:thing", "shared:thing", "MODB_THING", true));

        assertEquals(1, registry.size());
    }

    @Test
    @DisplayName("două moduri care revendică același nume Bukkit e conflict")
    void twoModsClaimingSameBukkitNameConflict() {
        registry.register("moda:thing", "moda:thing", "THING", true);

        assertThrows(IdentityRegistry.IdentityConflictException.class,
                () -> registry.register("modb:thing", "modb:thing", "THING", true));

        assertEquals(1, registry.size());
    }

    @Test
    @DisplayName("un conflict nu lasă registrul într-o stare parțială")
    void conflictLeavesNoPartialState() {
        registry.register("a:x", "a:x", "AX", true);

        assertThrows(IdentityRegistry.IdentityConflictException.class,
                () -> registry.register("a:x", "b:y", "BY", true));

        // the id was already taken, so neither b:y nor BY may have been added
        assertTrue(registry.byForgeName("b:y").isEmpty());
        assertTrue(registry.byBukkitName("BY").isEmpty());
        assertEquals(1, registry.size());
        assertEquals(1, registry.all().size());
    }

    @Test
    @DisplayName("tipurile din moduri se numără separat")
    void moddedTypesAreCounted() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);
        registry.register("minecraft:skeleton", "minecraft:skeleton", "SKELETON", false);
        registry.register("farmersdelight:rotten_tomato", "farmersdelight:rotten_tomato",
                "FARMERSDELIGHT_ROTTEN_TOMATO", true);

        assertEquals(3, registry.size());
        // exactly one of the three comes from a mod; two are vanilla
        assertEquals(1L, registry.moddedCount());
    }

    @Test
    @DisplayName("fabrica creează instanțe, absența ei nu e eroare")
    void factoryIsOptional() {
        registry.register("withmod:spawnable", "withmod:spawnable", "SPAWNABLE", true, () -> "instance");
        registry.register("withmod:notspawnable", "withmod:notspawnable", "NOTSPAWNABLE", true);

        assertEquals("instance", registry.byId("withmod:spawnable").orElseThrow().create().orElseThrow());
        assertTrue(registry.byId("withmod:notspawnable").orElseThrow().create().isEmpty());
    }

    @Test
    @DisplayName("ordinea de înregistrare e păstrată")
    void registrationOrderIsPreserved() {
        registry.register("c:third", "c:third", "THIRD", true);
        registry.register("a:first", "a:first", "FIRST", true);
        registry.register("b:second", "b:second", "SECOND", true);

        String[] ids = registry.all().stream()
                .map(IdentityRegistry.Entry::id)
                .toArray(String[]::new);

        assertEquals("c:third", ids[0]);
        assertEquals("a:first", ids[1]);
        assertEquals("b:second", ids[2]);
    }

    @Test
    @DisplayName("un mod care revendică numele de bază al jocului e prins")
    void modCannotStealVanillaName() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);

        // a mod declaring itself as the vanilla zombie is a bug, not a feature
        assertThrows(IdentityRegistry.IdentityConflictException.class,
                () -> registry.register("evilmod:zombie", "minecraft:zombie", "EVIL_ZOMBIE", true));
    }

    @Test
    @DisplayName("golirea registrului resetează toate cele trei hărți")
    void clearResetsAllIndexes() {
        registry.register("minecraft:zombie", "minecraft:zombie", "ZOMBIE", false);
        registry.clear();

        assertEquals(0, registry.size());
        assertTrue(registry.byId("minecraft:zombie").isEmpty());
        assertTrue(registry.byForgeName("minecraft:zombie").isEmpty());
        assertTrue(registry.byBukkitName("ZOMBIE").isEmpty());
        assertNull(registry.byId("minecraft:zombie").orElse(null));
    }
}
