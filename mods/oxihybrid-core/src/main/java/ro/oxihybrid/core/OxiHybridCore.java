package ro.oxihybrid.core;

import net.minecraftforge.fml.ExtensionPoint;
import net.minecraftforge.fml.ModLoadingContext;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.network.FMLNetworkConstants;
import org.apache.commons.lang3.tuple.Pair;

import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.event.lifecycle.FMLCommonSetupEvent;
import net.minecraftforge.fml.event.server.FMLServerStartingEvent;

import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

/**
 * Primul mod al proiectului.
 *
 * <p>Nu adaugă conținut. Treaba lui e una singură și se face la pornire: să
 * decidă dacă partea nativă poate fi folosită, și să spună în log ce a decis,
 * o dată, clar.
 *
 * <p><b>De ce e ăsta modul care trebuie să meargă pe Forge pur:</b> el e
 * poarta. Dacă poarta are nevoie de serverul nostru ca să se deschidă, atunci
 * fiecare mod scris de noi care o folosește devine captiv. Așa că aici nu e
 * nicio referință la OxiHybrid, la CatServer, sau la vreun patch al nostru —
 * doar Forge.
 *
 * <p><b>Clientul nu e atins.</b> {@code Side.CLIENT} nu apare nicăieri în
 * modul ăsta. Nu trimite pachete, nu înregistrează handler-uri de rețea, nu
 * schimbă nimic vizual. Un client nemodificat se conectează exact ca la un
 * server Forge obișnuit — pentru că exact asta e serverul, din punctul lui de
 * vedere.
 */
@Mod(OxiHybridCore.MODID)
public final class OxiHybridCore {

    public static final String MODID = "oxihybridcore";

    private static final Logger LOG = LogManager.getLogger("OxiHybrid/Core");

    /**
     * Decizia, calculată o dată la setup și citită de restul modului.
     *
     * <p>{@code volatile} pentru că setup-ul rulează pe un fir de încărcare, iar
     * citirile vin de pe firul de server. Fără el, un fir ar putea vedea o
     * referință nenulă la un obiect incomplet construit.
     */
    private static volatile BackendState state;

    public OxiHybridCore() {
        // Modul nu are nevoie de nimic la construcție. Toată munca e în setup,
        // când Forge a terminat de încărcat celelalte moduri și se știe dacă
        // serverul nostru e de față.
        ModLoadingContext.get().registerExtensionPoint(
                ExtensionPoint.DISPLAYTEST,
                () -> Pair.of(
                        // Nu acceptăm conexiuni de la clienți fără mod: modul e
                        // strict server-side, deci versiunea nu contează pentru
                        // client. Ăsta e motivul tehnic pentru care un client
                        // nemodificat poate intra.
                        () -> FMLNetworkConstants.IGNORESERVERONLY,
                        (remote, isLocal) -> true));
    }

    /**
     * Starea pentru restul codului. Niciodată null după setup.
     */
    public static BackendState state() {
        BackendState s = state;
        if (s == null) {
            throw new IllegalStateException(
                    "OxiHybrid Core nu a fost initializat inca; "
                            + "nu citi starea inainte de FMLCommonSetupEvent");
        }
        return s;
    }

    /**
     * Setup-ul comun. Aici se ia decizia.
     */
    @SubscribeEvent
    public void onCommonSetup(FMLCommonSetupEvent event) {
        // Forge rulează setup-ul pe un fir de lucru în paralel cu alte moduri.
        // Decizia atinge discul (caută fișierul nativ), deci o punem în coada
        // sincronă: altfel am face I/O concurent cu alte moduri care își
        // încarcă propriile resurse, iar un antivirus lent ar transforma asta
        // într-un deadlock de încărcare greu de diagnosticat.
        event.enqueueWork(() -> {
            BackendSelector selector = BackendSelector.forCurrentProcess(
                    NativeProbe.probe());
            Backend backend = selector.decide();
            state = new BackendState(backend, selector.describe());

            // Un singur mesaj. Nu spamăm la fiecare tick — dacă starea nu se
            // schimbă, nu se repetă.
            LOG.info("[OxiHybrid] Backend: {}", state.describe());
            if (backend == ro.oxihybrid.core.backend.Backend.NATIVE_BROKEN) {
                // Aici chiar e o problemă de instalare și trebuie să se vadă în
                // log la nivel de eroare, nu îngropată între mesaje de info.
                LOG.error("[OxiHybrid] {}", state.describe());
            }
        });
    }

    /**
     * La pornirea serverului, confirmăm încă o dată — dar fără să recalculăm.
     *
     * <p>Rostul e să avem un mesaj în log-ul de server, nu doar în cel de
     * încărcare, pentru cine se uită la `logs/latest.log` după un incident.
     */
    @SubscribeEvent
    public void onServerStarting(FMLServerStartingEvent event) {
        BackendState s = state;
        if (s != null) {
            LOG.info("[OxiHybrid] Server pornit. {}", s.describe());
        }
    }
}
