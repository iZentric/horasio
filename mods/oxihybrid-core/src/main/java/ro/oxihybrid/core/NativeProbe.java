package ro.oxihybrid.core;

import ro.oxihybrid.core.backend.BackendSelector;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Properties;

/**
 * Caută biblioteca nativă și, dacă o găsește, întreabă ce versiune ABI are.
 *
 * <p>Toată partea care atinge discul e aici, ca să poată fi citită și verificată
 * de cineva care nu vrea să înțeleagă tot modulul. Rezultatul e un
 * {@link BackendSelector.Probe} — date, nu acțiune. Decizia o ia altcineva.
 *
 * <p><b>Ce NU facem aici:</b> nu descărcăm nimic, nu extragem în directorul
 * temporar, nu compilăm. Dacă biblioteca nu e lângă jar, nu e — și e în regulă.
 * Un mod care încearcă să-și procure singur binare de pe rețea la pornire e un
 * mod pe care nu l-ai vrea pe server.
 */
public final class NativeProbe {

    /**
     * Numele fișierului de metadate din jar. E scris de build când împachetează
     * biblioteca, deci dacă lipsește, înseamnă că jar-ul chiar nu are parte
     * nativă — nu că am căutat în locul greșit.
     */
    private static final String MANIFEST = "oxihybrid-native.properties";

    /**
     * ABI-ul pe care îl încărcăm. Duplicat intenționat față de
     * {@code BackendSelector.EXPECTED_ABI}: sonda trebuie să poată rula și
     * singură, într-un test, fără selector. {@code BackendSelector} verifică
     * oricum valoarea raportată de bibliotecă.
     */
    private static final int ABI_ON_DISK = 1;

    /**
     * O singură încărcare per proces. {@code System.load} a doua oară pentru
     * același fișier nu e o operație idempotentă în toate JVM-urile.
     */
    private static final java.util.concurrent.atomic.AtomicBoolean ALREADY_LOADED =
            new java.util.concurrent.atomic.AtomicBoolean(false);

    private NativeProbe() {
    }

    /**
     * Încearcă să determine starea părții native. Nu aruncă niciodată.
     */
    static BackendSelector.Probe probe() {
        try {
            Properties props = readManifest();
            if (props == null) {
                // Cazul cel mai frecvent, și cel normal: jar fără parte nativă.
                // Se întâmplă pe orice Forge pur și pe orice build făcut fără
                // Rust. Nu e o eroare.
                return BackendSelector.Probe.absent(
                        "jar fara parte nativa (build fara Rust)");
            }

            // EVERY library in the manifest is loaded, not just the first.
            // The build packs four .so files and the manifest used to name one;
            // the other three were inert, which is why a server could log
            // "backend: native" and never execute a line of their Rust. The
            // first one is the ABI witness (it is the one that exports
            // nativeAbiVersion); the rest are loaded and their absence is
            // recorded rather than ignored.
            String[] names = orderedByWitness(libraryNames(props));
            if (names.length == 0) {
                return BackendSelector.Probe.failed(
                        "manifest nativ fara 'library.name'; jar corupt sau build incomplet");
            }

            BackendSelector.Probe first = null;
            int loaded = 0;
            StringBuilder failed = new StringBuilder();
            for (String name : names) {
                File lib = locate(name);
                if (lib == null) {
                    failed.append(name).append(" lipseste; ");
                    continue;
                }
                if (first == null) {
                    first = load(lib);
                    if (!first.isLoaded()) {
                        return first; // the ABI witness refused: nothing else matters
                    }
                } else {
                    // Loaded for its symbols. No ABI check: only the witness
                    // exports nativeAbiVersion, by contract.
                    try {
                        System.load(lib.getAbsolutePath());
                    } catch (Throwable t) {
                        failed.append(name).append(": ").append(t.getMessage()).append("; ");
                        continue;
                    }
                }
                loaded++;
            }
            if (first == null) {
                return BackendSelector.Probe.failed("manifest declara biblioteci dar niciuna nu e in jar: " + failed);
            }
            // Every library the manifest names is now mapped into this process,
            // so the performance kernels may be called. Marked here rather than
            // at the call site because this is the one place that knows the load
            // actually finished: a kernel that asks `isLoaded()` mid-load would
            // otherwise see true and call into a half-mapped library.
            NativeLibrary.markLoaded();
            return BackendSelector.Probe.loaded(first.abiVersion(), loaded, names.length, failed.toString());
        } catch (Throwable t) {
            // Orice: SecurityException, OutOfMemoryError la citirea manifestului,
            // un Properties corupt. Modul nu are voie să împiedice pornirea
            // serverului din cauza părții opționale.
            return BackendSelector.Probe.failed(
                    "exceptie la sondarea partii native: " + t.getClass().getSimpleName()
                            + (t.getMessage() == null ? "" : ": " + t.getMessage()));
        }
    }


    /**
     * Numele bibliotecilor din manifest, în ordine: {@code library.0.name},
     * {@code library.1.name}, ... apoi, pentru jarele vechi, {@code library.name}.
     *
     * <p><b>De ce nu doar cheia veche.</b> Build-ul împacheta patru {@code .so}
     * și manifestul numea unul. Celelalte trei ajungeau în jar și nu erau
     * încărcate niciodată — Rust prezent și inert. Un manifest care descrie ce
     * e în jar trebuie citit integral, altfel e o listă decorativă.
     */
    private static String[] libraryNames(Properties props) {
        java.util.List<String> out = new java.util.ArrayList<String>();
        for (int i = 0; i < 64; i++) {
            String n = props.getProperty("library." + i + ".name");
            if (n == null || n.isEmpty()) {
                break;
            }
            out.add(n);
        }
        if (out.isEmpty()) {
            String legacy = props.getProperty("library.name");
            if (legacy != null && !legacy.isEmpty()) {
                out.add(legacy);
            }
        }
        return out.toArray(new String[0]);
    }

    /**
     * Pune martorul ABI primul.
     *
     * <p><b>De ce e nevoie.</b> Probe-ul încarcă întâi biblioteca martor și îi
     * cere versiunea ABI. Dacă manifestul numește întâi altă bibliotecă (una
     * fără simbolul de versiune), încărcarea reușește și imediat pare ruptă:
     * logul spune „biblioteca s-a incarcat dar nu expune nativeAbiVersion()",
     * serverul cade pe Java, iar Rust e prezent și nefolosit. Build-ul scrie
     * martorul primul, dar un jar vechi sau un manifest scris de mână nu are
     * obligația asta; deci îl căutăm pe disc, nu în ordinea din fișier.
     */
    private static String[] orderedByWitness(String[] names) {
        if (names.length <= 1) {
            return names;
        }
        for (int i = 0; i < names.length; i++) {
            if (names[i].contains("spatial_hash")) {
                String w = names[i];
                String[] out = new String[names.length];
                out[0] = w;
                int k = 1;
                for (int j = 0; j < names.length; j++) {
                    if (j != i) {
                        out[k++] = names[j];
                    }
                }
                return out;
            }
        }
        return names;
    }

    private static Properties readManifest() throws Exception {
        ClassLoader cl = NativeProbe.class.getClassLoader();
        if (cl == null) {
            return null;
        }
        try (InputStream in = cl.getResourceAsStream(MANIFEST)) {
            if (in == null) {
                return null;
            }
            Properties p = new Properties();
            p.load(in);
            return p;
        }
    }

    /**
     * Aduce biblioteca dintr-un fișier de lângă jar sau din interiorul jar-ului.
     *
     * <p><b>De ce nu doar „lângă jar”.</b> Prima versiune căuta exclusiv un
     * fișier de pe disc, iar build-ul împachetează biblioteca **în** jar, la
     * {@code natives/liboxihybrid_spatial_hash.so}. Adică sonda căuta un lucru
     * care nu exista nicăieri și răspundea „absent” pe un jar care chiar avea
     * partea nativă. Un mod care raportează absent ceva ce are e mai rău decât
     * unul care nu verifică deloc: operatorul citește log-ul și crede o minciună.
     *
     * <p>Deci ambele locuri, în ordinea asta: fișierul de lângă jar (util la
     * dezvoltare, unde vrei să recompilezi .so fără să refaci jar-ul), apoi
     * copia din jar, extrasă într-un director propriu.
     *
     * <p><b>De ce extragem, deși ar fi mai elegant să încărcăm din memorie.</b>
     * Un jar e un zip, iar zip-ul e comprimat. {@code System.load} are nevoie de
     * un fișier; calea prin memorie ar însemna scrierea unui fișier temporar
     * oricum, doar ascunsă. Directorul e per-utilizator, per-versiune, și e
     * curățat la oprirea JVM-ului.
     *
     * <p><b>Ce NU facem:</b> nu căutăm în {@code java.library.path}. Acolo ajung
     * lucruri puse de altcineva, iar o bibliotecă cu același nume pusă de alt mod
     * ar fi o sursă de bug-uri imposibil de urmărit.
     */
    private static File locate(String libName) {
        File beside = besideJar(libName);
        if (beside != null) {
            return beside;
        }
        return extractFromJar(libName);
    }

    /** Fișierul de pe disc, dacă build-ul l-a lăsat acolo (modul „dezvoltare”). */
    private static File besideJar(String libName) {
        try {
            File self = new File(NativeProbe.class.getProtectionDomain()
                    .getCodeSource().getLocation().toURI());
            File dir = self.isDirectory() ? self : self.getParentFile();
            if (dir == null) {
                return null;
            }
            File candidate = new File(dir, libName);
            return candidate.isFile() ? candidate : null;
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * Extrage biblioteca din jar, dacă jar-ul o conține.
     *
     * <p>Numele directorului conține versiunea ABI cerută, ca două versiuni de
     * mod să nu se calce pe picioare în același tmp. Scrierea e atomică: scriem
     * într-un fișier {@code .part} și îl redenumim, ca un process care moare la
     * mijlocul extragerii să nu lase în urmă un .so trunchiat pe care următoarea
     * pornire l-ar încărca și ar crăpa.
     */
    private static File extractFromJar(String libName) {
        ClassLoader cl = NativeProbe.class.getClassLoader();
        if (cl == null) {
            return null;
        }
        String resource = "natives/" + libName;
        InputStream in = cl.getResourceAsStream(resource);
        if (in == null) {
            return null;
        }
        try {
            File dir = new File(System.getProperty("java.io.tmpdir", "."),
                    "oxihybrid-native-" + ABI_ON_DISK);
            if (!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory()) {
                return null;
            }
            File target = new File(dir, libName);
            if (target.isFile() && target.length() > 0
                    && target.length() == sizeInJar(cl, resource)) {
                return target; // deja extrasă de o pornire anterioară, identică
            }
            File part = new File(dir, libName + ".part");
            try (OutputStream out = new FileOutputStream(part)) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                }
            } finally {
                in.close();
            }
            if (!part.renameTo(target)) {
                // Windows nu suprascrie la rename; ștergem și încercăm din nou.
                if (!target.delete() || !part.renameTo(target)) {
                    part.delete();
                    return null;
                }
            }
            target.deleteOnExit();
            return target.isFile() ? target : null;
        } catch (Throwable t) {
            // Inclusiv IOException, SecurityException pe tmp, OutOfMemoryError
            // la copiere pe un disc plin. Partea nativă e opțională prin
            // construcție: lipsa ei coboară pe Java, nu oprește serverul.
            return null;
        }
    }

    /**
     * Mărimea resursei din jar, ca să știm dacă copia de pe disc e veche.
     *
     * <p>Se întâmplă la upgrade: același nume de bibliotecă, conținut nou. Fără
     * verificare, un server care a rulat versiunea veche ar încărca la nesfârșit
     * .so-ul vechi din tmp și ar raporta ABI-ul vechi.
     *
     * <p>Întoarce {@code -1} când nu se poate afla, iar atunci copia de pe disc
     * se consideră bună: preferăm o pornire care merge cu o bibliotecă puțin
     * veche (ABI-ul e verificat separat, oricum) unei reextrageri la fiecare
     * pornire.
     */
    private static long sizeInJar(ClassLoader cl, String resource) {
        try {
            java.net.URL url = cl.getResource(resource);
            if (url == null) {
                return -1L;
            }
            java.net.URLConnection c = url.openConnection();
            long len = c.getContentLengthLong();
            return len;
        } catch (Throwable t) {
            return -1L;
        }
    }

    private static BackendSelector.Probe load(File lib) {
        // A doua bibliotecă încărcată în același proces e refuzată de JVM cu
        // "Native Library ... already loaded in another classloader". Pe un
        // server care rulează modul nostru o singură dată nu se întâmplă; pe
        // unul cu modul în două locuri (mods/ și plugin-ul care îl aduce), ba
        // da. Al doilea apel nu are nevoie de nimic: simbolurile sunt deja
        // legate în proces, deci îl tratăm ca "încărcat", nu ca "eșec".
        if (ALREADY_LOADED.get()) {
            return probeExisting(lib);
        }
        try {
            System.load(lib.getAbsolutePath());
        } catch (UnsatisfiedLinkError e) {
            // Simbol lipsă, arhitectură greșită, glibc prea vechi. Mesajul JVM-ului
            // e tehnic, dar e exact ce are nevoie cineva care depanează.
            return BackendSelector.Probe.failed("System.load a esuat: " + e.getMessage());
        } catch (SecurityException e) {
            return BackendSelector.Probe.failed("incarcarea a fost refuzata de SecurityManager");
        }

        ALREADY_LOADED.set(true);
        int abi;
        try {
            abi = nativeAbiVersion();
        } catch (UnsatisfiedLinkError e) {
            // S-a încărcat, dar nu are funcția de versiune: e o bibliotecă dintr-o
            // versiune mult mai veche, sau altă bibliotecă cu același nume.
            return BackendSelector.Probe.failed(
                    "biblioteca s-a incarcat dar nu expune nativeAbiVersion()");
        }

        if (abi != BackendSelector.EXPECTED_ABI) {
            return new BackendSelector.Probe(true, true, abi,
                    "ABI " + abi + " != " + BackendSelector.EXPECTED_ABI + " asteptat");
        }
        return BackendSelector.Probe.loaded(abi);
    }

    /**
     * Bibliotecă deja prezentă în proces: întrebăm doar ABI-ul.
     *
     * <p>Dacă {@code nativeAbiVersion} nu e legată, înseamnă că în proces e o
     * altă bibliotecă, nu a noastră — și atunci răspunsul corect e "eșec", nu
     * "încărcat".
     */
    private static BackendSelector.Probe probeExisting(File lib) {
        try {
            int abi = nativeAbiVersion();
            if (abi != BackendSelector.EXPECTED_ABI) {
                return new BackendSelector.Probe(true, true, abi,
                        "ABI " + abi + " != " + BackendSelector.EXPECTED_ABI + " asteptat");
            }
            return BackendSelector.Probe.loaded(abi);
        } catch (UnsatisfiedLinkError e) {
            return BackendSelector.Probe.failed(
                    "biblioteca e deja in proces dar nu expune nativeAbiVersion()");
        }
    }

    /**
     * Declarată nativ. Implementarea e în `native/kernels/spatial_hash/src/jni.rs`,
     * funcția {@code ohi_abi_version}.
     */
    private static native int nativeAbiVersion();

    /**
     * The cheapest possible crossing, for {@link ro.oxihybrid.core.hook.CallEconomy}.
     *
     * <p><b>Why this is public when {@code nativeAbiVersion} is private.</b> The
     * private one is the probe: it is called once, to decide whether the library
     * is the one we built. This one is the ruler: it is called twenty thousand
     * times in a row, and the question is not what it returns but how long the
     * loop takes. A body that does nothing is exactly what a ruler needs --
     * anything it computed would be measured as part of the crossing.
     *
     * <p>It returns the ABI version rather than a constant so that the JIT
     * cannot fold the call away on a future JVM that gets clever about native
     * methods with no observable effect. It is not {@code nativeAbiVersion}
     * itself for a duller reason: that one is allowed to throw when the library
     * is absent, and a measurement routine must not confuse "no library" with
     * "a very fast crossing".
     *
     * @return the library's ABI version, or NaN's integer cousin -1 when the
     *         library is not loaded
     */
    public static int abiVersionForEconomy() {
        if (!ro.oxihybrid.core.NativeLibrary.isLoaded()) {
            return -1;
        }
        try {
            return nativeAbiVersion();
        } catch (UnsatisfiedLinkError | RuntimeException e) {
            ro.oxihybrid.core.NativeLibrary.notePerfFallback(e);
            return -1;
        }
    }
}
