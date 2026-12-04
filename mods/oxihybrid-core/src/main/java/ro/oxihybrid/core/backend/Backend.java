package ro.oxihybrid.core.backend;

/**
 * De unde vine calculul greu. Trei stări, nu două.
 *
 * <p>Distincția care contează: „nativ indisponibil" și „nativ stricat" sunt
 * lucruri diferite. Prima e normală (server instalat pe o placă fără
 * biblioteca potrivită, modul nostru pus pe un Forge pur de altcineva).
 * A doua e un bug la noi și trebuie să se vadă în log, nu să treacă drept
 * „nativ indisponibil" pentru totdeauna.
 *
 * <p>De ce e așa de detaliat pentru un enum: pentru că ăsta e locul în care un
 * mod devine „captiv". Dacă un mod nu poate spune onest de ce merge încet, e
 * mai tentant să presupună că e ceva în neregulă la celălalt și să ceară o
 * dependență. Nu facem asta.
 */
public enum Backend {

    /**
     * Se folosește biblioteca nativă. Kernel-ul din Rust face treaba.
     */
    NATIVE,

    /**
     * Nu există bibliotecă nativă pentru platforma asta, sau n-am găsit-o.
     * E starea normală pe un Forge pur și pe orice mașină fără artefactul
     * compilat. Nu e o eroare: e rezerva care funcționează.
     */
    JAVA_FALLBACK,

    /**
     * Biblioteca există dar nu s-a putut încărca, sau s-a încărcat și a refuzat
     * versiunea din jar. Ăsta e un defect pe care trebuie să-l vedem, deci se
     * raportează ca eroare în log, cu motivul, o singură dată.
     */
    NATIVE_BROKEN;

    /**
     * Se calculează pe partea nativă?
     */
    public boolean usesNative() {
        return this == NATIVE;
    }

    /**
     * Merită să încercăm din nou la următorul apel?
     *
     * <p>Nativ indisponibil: da — poate cineva instalează biblioteca între timp.
     * Nativ stricat: nu — dacă a refuzat versiunea o dată, o refuză mereu, iar
     * reîncercarea la fiecare tick ar transforma un defect într-un blocaj.
     */
    public boolean shouldRetry() {
        return this == JAVA_FALLBACK;
    }
}
