package ro.oxihybrid.core;

import net.minecraftforge.fml.common.Mod;
import ro.oxihybrid.core.backend.BackendSelector;

import java.util.logging.Logger;

/**
 * The mod's entry point, deliberately the smallest class in the project.
 *
 * <p><b>Why it is this small.</b> Forge needs a class carrying {@code @Mod} or it
 * reports "constructed 0 mods" and refuses to start -- which is exactly what
 * happened when this file was excluded from the jar to avoid needing a Minecraft
 * toolchain. The fix is not a bigger entry point; it is an entry point that
 * imports one Forge annotation and nothing else, so it can be compiled against
 * any jar that contains FML.
 *
 * <p><b>All the decisions live elsewhere.</b> {@link BackendSelector} and
 * {@link NativeProbe} are plain Java with no Minecraft or Forge imports, which
 * is why they can be built with a bare JDK and tested without a server. They
 * answer one question: can the native side be used, and if not, why.
 *
 * <p><b>Client untouched.</b> Nothing here registers packets, handlers or
 * rendering. A vanilla Forge client connects to this server exactly as it would
 * to any other.
 */
@Mod(OxiHybridCore.MODID)
public final class OxiHybridCore {

    public static final String MODID = "oxihybridcore";

    /** java.util.logging, not log4j: one less thing the build has to find. */
    private static final Logger LOG = Logger.getLogger("OxiHybrid/Core");

    public OxiHybridCore() {
        // No event registration, no extension points: this class exists so Forge
        // can find the mod at all. The selector is built once from the real
        // system state, its decision is forced immediately (so the answer cannot
        // depend on who asks first), and the verdict is logged at INFO so a
        // server operator sees it in the console without enabling anything.
        //
        // The probe is absent on purpose here: finding the .so is NativeProbe's
        // job, and wiring it in is the next step. Until then the log says
        // "Java" and that is the truth, not a placeholder.
        final BackendSelector selector =
                BackendSelector.forCurrentProcess(BackendSelector.Probe.absent("probe not wired yet"));
        selector.decide();
        LOG.info("OxiHybrid backend: " + selector.describe());
    }
}
