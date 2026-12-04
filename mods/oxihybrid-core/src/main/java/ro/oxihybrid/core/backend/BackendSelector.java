package ro.oxihybrid.core.backend;

/**
 * Decide ce backend se folosește, pe baza a ce s-a găsit la pornire.
 *
 * <p><b>Toată logica asta e pură.</b> Nu atinge fișiere, nu încarcă biblioteci,
 * nu știe de Forge. Primește un {@link Probe} — un rezultat deja obținut — și
 * întoarce o decizie. Motivul e practic: fără JDK în mediul de dezvoltare, un
 * test care ar avea nevoie de o bibliotecă nativă reală n-ar rula niciodată.
 * Așa, regulile se verifică pe orice mașină, iar partea care chiar atinge
 * discul rămâne mică și se poate citi într-un minut.
 *
 * <p><b>Contractul de versiune.</b> Jar-ul Java și biblioteca nativă sunt
 * compilate separat și pot ajunge desincronizate: actualizezi modul, uiți să
 * copiezi `.so`-ul nou. În loc să citească memorie străină și să segfault-eze
 * la al treilea tick, biblioteca își declară versiunea ABI, iar dacă nu se
 * potrivește, e refuzată la încărcare. Un refuz la pornire e o eroare de
 * instalare; un segfault la tick e o noapte pierdută.
 */
public final class BackendSelector {

    /**
     * Versiunea ABI pe care o așteaptă jar-ul ăsta. Se incrementează ori de câte
     * ori semnătura funcțiilor native se schimbă în mod incompatibil.
     */
    public static final int EXPECTED_ABI = 1;

    /**
     * Numele variabilei de mediu care oprește partea nativă fără să recompilezi.
     *
     * <p>Împrumutat direct din fast-anything (`FAST_ANYTHING_DISABLE=1`). La un
     * incident, vrei un buton, nu un build. Se citește o singură dată, la
     * pornire, ca să nu poată cineva să-l schimbe la mijlocul unui tick.
     */
    public static final String DISABLE_ENV = "OXIHYBRID_DISABLE";

    /**
     * Proprietatea Java echivalentă, pentru cine nu poate seta variabile de mediu
     * (pornire din anumite panouri).
     */
    public static final String DISABLE_PROPERTY = "oxihybrid.disable";

    private final boolean disabled;
    private final Probe probe;
    private Backend decided;

    private BackendSelector(boolean disabled, Probe probe) {
        this.disabled = disabled;
        this.probe = probe;
    }

    /**
     * Creează selectorul din starea reală a sistemului.
     *
     * <p>Se apelează o singură dată, la inițializarea modului.
     */
    public static BackendSelector forCurrentProcess(Probe probe) {
        String env = System.getenv(DISABLE_ENV);
        String prop = System.getProperty(DISABLE_PROPERTY);
        boolean off = isTruthy(env) || isTruthy(prop);
        return new BackendSelector(off, probe);
    }

    /**
     * Varianta pentru teste: oprirea se dă explicit, nu se citește din mediu.
     */
    static BackendSelector withExplicitDisable(boolean disabled, Probe probe) {
        return new BackendSelector(disabled, probe);
    }

    /**
     * Ce backend se folosește. Prima apelare decide; apelurile următoare întorc
     * aceeași valoare, ca două bucăți de cod să nu vadă backend-uri diferite în
     * același tick.
     */
    public Backend decide() {
        if (decided == null) {
            decided = compute();
        }
        return decided;
    }

    private Backend compute() {
        if (disabled) {
            return Backend.JAVA_FALLBACK;
        }
        if (!probe.libraryPresent) {
            // Normal. Fie suntem pe un Forge pur, fie artefactul nativ nu a fost
            // compilat pentru platforma asta. Rezerva Java e făcută pentru asta.
            return Backend.JAVA_FALLBACK;
        }
        if (!probe.loadSucceeded) {
            // Bibliotecă prezentă care nu se încarcă: simbolic lipsă, arhitectură
            // greșită, glibc prea vechi. E defect de instalare, se raportează.
            return Backend.NATIVE_BROKEN;
        }
        if (probe.reportedAbi != EXPECTED_ABI) {
            // Jar nou + .so vechi, sau invers. Refuzăm la încărcare.
            return Backend.NATIVE_BROKEN;
        }
        return Backend.NATIVE;
    }

    /**
     * Motivul, într-o formă care se poate pune în log fără să pară o eroare când
     * nu e. Mesajul spune ce s-a întâmplat ȘI ce se întâmplă mai departe —
     * jumătate din panicile de pe servere vin din log-uri care anunță o problemă
     * fără să spună dacă serverul mai merge.
     */
    public String describe() {
        Backend b = decide();
        switch (b) {
            case NATIVE:
                return "nativ activ (ABI " + probe.reportedAbi + ")";
            case JAVA_FALLBACK:
                if (disabled) {
                    return "nativ oprit manual (" + DISABLE_ENV + "); serverul ruleaza pe Java pur";
                }
                return "nativ indisponibil (" + probe.detail + "); serverul ruleaza pe Java pur";
            case NATIVE_BROKEN:
            default:
                return "EROARE: nativ prezent dar inutilizabil (" + probe.detail
                        + "); serverul ruleaza pe Java pur, verificati instalarea";
        }
    }

    /**
     * Se mai încearcă încărcarea?
     *
     * <p>Un singur caz: biblioteca lipsește. Dacă e prezentă și stricată, nu.
     */
    public boolean mayRetryLoad() {
        if (disabled) {
            return false;
        }
        if (decided == null) {
            return probe.libraryPresent && !probe.loadSucceeded;
        }
        return decided.shouldRetry();
    }

    private static boolean isTruthy(String value) {
        if (value == null) {
            return false;
        }
        String v = value.trim();
        // "0" și "false" trebuie să însemne oprit, nu pornit — capcana clasică
        // a variabilelor de mediu, unde orice șir nevid e adevărat.
        return !(v.isEmpty()
                || v.equals("0")
                || v.equalsIgnoreCase("false")
                || v.equalsIgnoreCase("no")
                || v.equalsIgnoreCase("off"));
    }

    /**
     * Ce s-a găsit la pornire. Un rezultat, nu o acțiune.
     */
    public static final class Probe {

        /** Există un artefact nativ pentru platforma asta? */
        public final boolean libraryPresent;

        /** S-a încărcat fără excepție? */
        public final boolean loadSucceeded;

        /** Ce ABI raportează biblioteca. Irelevant dacă nu s-a încărcat. */
        public final int reportedAbi;

        /** Detaliu pentru log: calea căutată, sau excepția. */
        public final String detail;

        public Probe(boolean libraryPresent, boolean loadSucceeded, int reportedAbi, String detail) {
            this.libraryPresent = libraryPresent;
            this.loadSucceeded = loadSucceeded;
            this.reportedAbi = reportedAbi;
            this.detail = detail == null ? "" : detail;
        }

        /** Nu există nimic de încărcat. Starea normală pe un Forge pur. */
        public static Probe absent(String detail) {
            return new Probe(false, false, 0, detail);
        }

        /** Există și s-a încărcat, cu ABI-ul declarat. */
        public static Probe loaded(int abi) {
            return new Probe(true, true, abi, "incarcat");
        }

        /** Există dar a eșuat. */
        public static Probe failed(String detail) {
            return new Probe(true, false, 0, detail);
        }
    }
}
