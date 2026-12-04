package ro.oxihybrid.bridge;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.function.Supplier;

/**
 * Grupa A: un singur registru de identitate pentru tipurile de entitate.
 *
 * <p>Problema pe care o rezolvă (CatServer #745, #802, #812): există două lumi care
 * descriu același obiect — API-ul Forge vede un tip, API-ul Bukkit vede altul, iar
 * când ele nu sunt de acord, învelitoarea minte. Un plugin întreabă ce e entitatea
 * din fața lui și primește un răspuns care nu corespunde realității.
 *
 * <p>Soluția nu e să ținem două hărți sincronizate — sincronizarea e exact locul
 * unde apar divergențele. Soluția e un singur înregistrator canonic. Fiecare tip
 * are exact o înregistrare, iar ambele lumi citesc din ea.
 *
 * <p>Clasa e deliberat fără dependențe de Forge sau Bukkit: poate fi compilată și
 * testată fără un server, fără un jar Mojang și fără toolchain de modding. Asta o
 * face verificabilă în CI, ceea ce o face de încredere.
 *
 * <p><strong>Ce nu face:</strong> nu încarcă moduri, nu remapează clase, nu atinge
 * registrul Forge. Doar ține evidența identității și refuză duplicatele. Orice
 * încercare de a înregistra același id de două ori e o eroare de programare, nu o
 * situație de recuperat la runtime.
 */
public final class IdentityRegistry {

    /** Un tip de entitate, așa cum îl vede serverul, indiferent de API. */
    public static final class Entry {
        private final String id;
        private final String forgeName;
        private final String bukkitName;
        private final boolean fromMod;
        private final Supplier<?> factory;

        Entry(String id, String forgeName, String bukkitName, boolean fromMod, Supplier<?> factory) {
            this.id = Objects.requireNonNull(id, "id");
            this.forgeName = Objects.requireNonNull(forgeName, "forgeName");
            this.bukkitName = Objects.requireNonNull(bukkitName, "bukkitName");
            this.fromMod = fromMod;
            this.factory = factory;
        }

        /** Identitatea canonică. Un singur string, folosit de ambele lumi. */
        public String id() { return id; }

        /** Numele sub care tipul e cunoscut în registrul Forge. */
        public String forgeName() { return forgeName; }

        /** Numele sub care tipul e cunoscut în API-ul Bukkit. */
        public String bukkitName() { return bukkitName; }

        /**
         * Adevărat dacă tipul vine dintr-un mod, nu din jocul de bază.
         *
         * <p>Contează pentru grupa A: entitățile din moduri sunt exact cele pe care
         * puntea le rata cel mai des (CatServer #802).
         */
        public boolean fromMod() { return fromMod; }

        /** Creează o instanță goală. Absentă pentru tipurile care nu se pot instanția direct. */
        public Optional<Object> create() {
            return factory == null ? Optional.empty() : Optional.ofNullable(factory.get());
        }

        @Override
        public String toString() {
            return "Entry{" + id + " forge=" + forgeName + " bukkit=" + bukkitName
                    + (fromMod ? " [mod]" : "") + "}";
        }
    }

    private final Map<String, Entry> byId = new LinkedHashMap<>();
    private final Map<String, Entry> byForgeName = new LinkedHashMap<>();
    private final Map<String, Entry> byBukkitName = new LinkedHashMap<>();

    /**
     * Înregistrează un tip. Idempotent pentru înregistrarea identică, eroare pentru conflict.
     *
     * <p>Idempotența nu e un moft: încărcarea unui mod poate cere înregistrarea de două
     * ori (o dată la scanare, o dată la inițializare). Un al doilea apel identic trebuie
     * să treacă. Un al doilea apel <em>diferit</em> trebuie să eșueze zgomotos, pentru că
     * înseamnă că două moduri revendică aceeași identitate.
     */
    public Entry register(String id, String forgeName, String bukkitName, boolean fromMod) {
        return register(id, forgeName, bukkitName, fromMod, null);
    }

    public synchronized Entry register(String id, String forgeName, String bukkitName,
                                       boolean fromMod, Supplier<?> factory) {
        Entry candidate = new Entry(id, forgeName, bukkitName, fromMod, factory);

        Entry existingById = byId.get(id);
        if (existingById != null) {
            if (existingById.forgeName.equals(forgeName)
                    && existingById.bukkitName.equals(bukkitName)
                    && existingById.fromMod == fromMod) {
                return existingById;
            }
            throw new IdentityConflictException(
                    "id '" + id + "' already registered as " + existingById
                            + ", cannot re-register as " + candidate);
        }

        Entry existingByForge = byForgeName.get(forgeName);
        if (existingByForge != null) {
            throw new IdentityConflictException(
                    "forge name '" + forgeName + "' already owned by id '" + existingByForge.id
                            + "', cannot give it to '" + id + "'");
        }

        Entry existingByBukkit = byBukkitName.get(bukkitName);
        if (existingByBukkit != null) {
            throw new IdentityConflictException(
                    "bukkit name '" + bukkitName + "' already owned by id '" + existingByBukkit.id
                            + "', cannot give it to '" + id + "'");
        }

        byId.put(id, candidate);
        byForgeName.put(forgeName, candidate);
        byBukkitName.put(bukkitName, candidate);
        return candidate;
    }

    /** Caută după identitatea canonică. */
    public Optional<Entry> byId(String id) {
        return Optional.ofNullable(byId.get(id));
    }

    /** Caută după numele Forge — calea pe care o folosește jumătatea de modding. */
    public Optional<Entry> byForgeName(String forgeName) {
        return Optional.ofNullable(byForgeName.get(forgeName));
    }

    /**
     * Caută după numele Bukkit — calea pe care o folosesc pluginurile.
     *
     * <p>Dacă un plugin cere un nume care nu există, întoarce empty, nu o excepție:
     * un plugin poate rula pe un server fără modul respectiv, și asta e normal.
     * Un plugin care cere un nume existent primește <em>aceeași</em> înregistrare
     * pe care o primește și Forge. Asta e tot rostul registrului.
     */
    public Optional<Entry> byBukkitName(String bukkitName) {
        return Optional.ofNullable(byBukkitName.get(bukkitName));
    }

    /**
     * Verifică dacă cele două lumi sunt de acord asupra aceluiași obiect.
     *
     * <p>Acesta e testul care lipsea în hibridele existente: nu se verifica niciodată
     * că numele Forge și numele Bukkit duc la aceeași identitate. Aici e o funcție
     * de trei linii, apelabilă oricând.
     */
    public boolean agree(String forgeName, String bukkitName) {
        Optional<Entry> f = byForgeName(forgeName);
        Optional<Entry> b = byBukkitName(bukkitName);
        return f.isPresent() && b.isPresent() && f.get().id.equals(b.get().id);
    }

    /** Toate înregistrările, în ordinea înregistrării. Utile pentru diagnoză. */
    public Set<Entry> all() {
        return Collections.unmodifiableSet(new java.util.LinkedHashSet<>(byId.values()));
    }

    /** Numărul de tipuri înregistrate. */
    public int size() {
        return byId.size();
    }

    /** Câte tipuri provin din moduri, nu din jocul de bază. */
    public long moddedCount() {
        return byId.values().stream().filter(Entry::fromMod).count();
    }

    /**
     * Golește registrul. Exists pentru teste și pentru cicluri de repornire a lumii.
     *
     * <p>Nu e o operație de producție: un registru golit în timpul rulării ar face
     * ca pluginurile să vadă brusc tipuri inexistente.
     */
    public synchronized void clear() {
        byId.clear();
        byForgeName.clear();
        byBukkitName.clear();
    }

    /** Conflict de identitate: două surse revendică același tip. */
    public static final class IdentityConflictException extends IllegalStateException {
        public IdentityConflictException(String message) {
            super(message);
        }
    }
}
