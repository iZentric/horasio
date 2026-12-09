package ro.oxihybrid.core;

import ro.oxihybrid.core.backend.Backend;

/**
 * Ce s-a decis la pornire, înghețat.
 *
 * <p>Imutabil intenționat. Dacă cineva ar putea schimba backend-ul la mijlocul
 * unui tick, am avea două bucăți de cod care calculează în paralel cu backend-uri
 * diferite și nimeni nu ar ști care e adevărul. O decizie, luată o dată, citită
 * de toți.
 */
public final class BackendState {

    private final Backend backend;
    private final String description;

    BackendState(Backend backend, String description) {
        this.backend = backend;
        this.description = description;
    }

    public Backend backend() {
        return backend;
    }

    /**
     * Textul pentru log și pentru comanda {@code /oxihybrid status}.
     */
    public String describe() {
        return description;
    }

    /**
     * Se calculează pe partea nativă?
     *
     * <p>Apelat pe calea fierbinte, deci fără alocări și fără string-uri.
     */
    public boolean usesNative() {
        return backend.usesNative();
    }

    @Override
    public String toString() {
        return "BackendState{" + backend + ": " + description + "}";
    }
}
