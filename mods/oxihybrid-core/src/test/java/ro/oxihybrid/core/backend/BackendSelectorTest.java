package ro.oxihybrid.core.backend;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Testele care apără contractul de compatibilitate.
 *
 * <p>Fiecare test corespunde unei situații reale în care cineva instalează
 * modul pe un server și trebuie să meargă. Dacă vreunul cade, promisiunea
 * „modurile noastre merg pe Forge pur" devine falsă.
 */
class BackendSelectorTest {

    @Test
    @DisplayName("pe un Forge pur, fara parte nativa, serverul merge pe Java")
    void forgePurFaraNativ() {
        // Cazul care contează cel mai mult: cineva pune modul nostru pe serverul
        // lui Forge, fără OxiHybrid, fără Rust, fără nimic de la noi.
        BackendSelector sel = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.absent("jar fara parte nativa"));

        assertEquals(Backend.JAVA_FALLBACK, sel.decide());
        assertFalse(sel.decide().usesNative());
        assertTrue(sel.describe().contains("Java pur"),
                "log-ul trebuie sa spuna ca serverul merge, nu doar ca lipseste ceva");
    }

    @Test
    @DisplayName("nativ prezent si sanatos -> se foloseste")
    void nativSanatos() {
        BackendSelector sel = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.loaded(BackendSelector.EXPECTED_ABI));

        assertEquals(Backend.NATIVE, sel.decide());
        assertTrue(sel.decide().usesNative());
    }

    @Test
    @DisplayName("ABI diferit -> refuzat la incarcare, nu la primul tick")
    void abiDiferitRefuzat() {
        // Jar nou, .so vechi. Alternativa ar fi sa citim memorie cu alt layout.
        BackendSelector sel = BackendSelector.withExplicitDisable(
                false, new BackendSelector.Probe(true, true, 99, "ABI 99"));

        assertEquals(Backend.NATIVE_BROKEN, sel.decide());
        assertFalse(sel.decide().usesNative());
    }

    @Test
    @DisplayName("biblioteca prezenta dar nu se incarca -> eroare, nu tacere")
    void bibliotecaIlicitabila() {
        BackendSelector sel = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.failed("System.load a esuat: libfoo.so: cannot open"));

        assertEquals(Backend.NATIVE_BROKEN, sel.decide());
        // Trebuie să se poată distinge în log între „nu există" (normal) și
        // „există dar e stricată" (problemă de instalare).
        assertTrue(sel.describe().startsWith("EROARE:"),
                "o biblioteca stricata trebuie sa arate ca eroare, nu ca absenta");
        assertTrue(sel.describe().contains("Java pur"),
                "dar serverul tot trebuie sa mearga");
    }

    @Test
    @DisplayName("comutatorul manual opreste nativul chiar daca e sanatos")
    void comutatorulManual() {
        // Butonul de incident. Un .so sănătos, dar cineva a setat OXIHYBRID_DISABLE.
        BackendSelector sel = BackendSelector.withExplicitDisable(
                true, BackendSelector.Probe.loaded(BackendSelector.EXPECTED_ABI));

        assertEquals(Backend.JAVA_FALLBACK, sel.decide());
        assertFalse(sel.decide().usesNative());
        assertTrue(sel.describe().contains("oprit manual"),
                "log-ul trebuie sa spuna ca a fost o alegere, nu un defect");
        assertFalse(sel.mayRetryLoad(), "oprit manual nu se reincearca");
    }

    @Test
    @DisplayName("decizia se ia o singura data, apoi e stabila")
    void decizieStabila() {
        BackendSelector sel = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.loaded(BackendSelector.EXPECTED_ABI));

        Backend first = sel.decide();
        for (int i = 0; i < 100; i++) {
            assertEquals(first, sel.decide(),
                    "doua bucati de cod nu au voie sa vada backend-uri diferite");
        }
    }

    @Test
    @DisplayName("reincercarea e permisa doar cand biblioteca lipseste, nu cand e stricata")
    void reincercare() {
        BackendSelector lipsa = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.absent("nimic"));
        // Poate cineva instalează biblioteca între timp.
        assertTrue(lipsa.mayRetryLoad());

        BackendSelector stricata = BackendSelector.withExplicitDisable(
                false, BackendSelector.Probe.failed("simbol lipsa"));
        // Dacă a refuzat o dată, refuză mereu. Reîncercarea la fiecare tick ar
        // transforma un defect de instalare într-un blocaj.
        assertFalse(stricata.mayRetryLoad());
    }
}
