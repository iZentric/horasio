package ro.oxihybrid.core;

import ro.oxihybrid.core.backend.BackendSelector;

import java.io.File;
import java.io.InputStream;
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
final class NativeProbe {

    /**
     * Numele fișierului de metadate din jar. E scris de build când împachetează
     * biblioteca, deci dacă lipsește, înseamnă că jar-ul chiar nu are parte
     * nativă — nu că am căutat în locul greșit.
     */
    private static final String MANIFEST = "oxihybrid-native.properties";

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

            String libName = props.getProperty("library.name");
            if (libName == null || libName.isEmpty()) {
                return BackendSelector.Probe.failed(
                        "manifest nativ fara 'library.name'; jar corupt sau build incomplet");
            }

            File lib = locate(libName);
            if (lib == null) {
                // Manifest spune că ar exista, dar fișierul nu e. Build rupt.
                return BackendSelector.Probe.failed(
                        "manifest declara '" + libName + "' dar fisierul lipseste langa jar");
            }

            return load(lib);
        } catch (Throwable t) {
            // Orice: SecurityException, OutOfMemoryError la citirea manifestului,
            // un Properties corupt. Modul nu are voie să împiedice pornirea
            // serverului din cauza părții opționale.
            return BackendSelector.Probe.failed(
                    "exceptie la sondarea partii native: " + t.getClass().getSimpleName()
                            + (t.getMessage() == null ? "" : ": " + t.getMessage()));
        }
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
     * Caută fișierul lângă jar-ul modului.
     *
     * <p>Nu în `java.library.path`: acolo ajung lucruri puse de altcineva, iar
     * noi vrem să știm exact ce bibliotecă încărcăm. O bibliotecă cu același
     * nume pusă de alt mod ar fi o sursă de bug-uri imposibil de urmărit.
     */
    private static File locate(String libName) {
        try {
            File self = new File(NativeProbe.class.getProtectionDomain()
                    .getCodeSource().getLocation().toURI());
            File dir = self.isDirectory() ? self : self.getParentFile();
            if (dir == null) {
                return null;
            }
            // Căutăm direct în directorul modului; build-ul copiază acolo
            // artefactul potrivit pentru platformă.
            File candidate = new File(dir, libName);
            return candidate.isFile() ? candidate : null;
        } catch (Exception e) {
            return null;
        }
    }

    private static BackendSelector.Probe load(File lib) {
        try {
            System.load(lib.getAbsolutePath());
        } catch (UnsatisfiedLinkError e) {
            // Simbol lipsă, arhitectură greșită, glibc prea vechi. Mesajul JVM-ului
            // e tehnic, dar e exact ce are nevoie cineva care depanează.
            return BackendSelector.Probe.failed("System.load a esuat: " + e.getMessage());
        } catch (SecurityException e) {
            return BackendSelector.Probe.failed("incarcarea a fost refuzata de SecurityManager");
        }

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
     * Declarată nativ. Implementarea e în `native/kernels/spatial_hash/src/jni.rs`,
     * funcția {@code ohi_abi_version}.
     */
    private static native int nativeAbiVersion();
}
