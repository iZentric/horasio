package ro.oxihybrid.core;

import net.minecraftforge.fml.common.Mod;
import ro.oxihybrid.core.backend.BackendSelector;
import ro.oxihybrid.core.hook.CallEconomy;
import ro.oxihybrid.core.hook.EntityBoxHook;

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
 * <p><b>What the log line means.</b> {@code OxiHybrid backend: ...} is read by a
 * human, not by code. "native" means the Rust library loaded and answered with
 * the ABI this build expects; anything else means Java runs, and the message
 * says which of the failure modes happened -- no library in the jar, a library
 * that would not load, or a version mismatch. There is no third state and no
 * silent fallback: the decision is taken once and printed.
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
        // The probe looks for the native library beside the jar and then inside
        // it, and asks it for its ABI version. It never throws and never stops
        // the server: a mod whose optional half is missing must still boot.
        final BackendSelector selector =
                BackendSelector.forCurrentProcess(NativeProbe.probe());
        selector.decide();
        LOG.info("OxiHybrid backend: " + selector.describe());
        // Printed at BOOT, not only at shutdown: a server killed with SIGKILL
        // never runs a shutdown hook, and the run that finally put Rust on a
        // real server was exactly that -- the backend line was there, the
        // hook line was not, and the difference between "the kernel loaded"
        // and "the kernel compressed a packet" had to be reconstructed by
        // hand. This line says what WILL be attempted; the hook line says what
        // actually happened, and the pair is what a receipt can be trusted on.
        // WHAT IS WIRED, SAID AT BOOT AND NOT ONLY AT SHUTDOWN.
        //
        // A SIGKILLed server never runs a shutdown hook, and the run that first
        // put Rust on a real server was exactly that: the backend line was in
        // the log, the hook summary was not, and "the kernel loaded" had to be
        // told apart from "the kernel compressed a packet" by hand.
        LOG.info("OxiHybrid hook: " + describeWiring());

        // "Loaded" and "usable" are not the same claim, and confusing them cost
        // two rounds of measurements. One real kernel call, once, on four
        // synthetic players, checked against the answer the Java implementation
        // would give. Only this line means Rust actually ran.
        if (selector.decide().usesNative()) {
            final NativeSelfTest.Report report = NativeSelfTest.run();
            LOG.info("OxiHybrid kernel: " + report.detail);
            if (!report.ran) {
                // Louder on purpose. A server that fell back is not broken --
                // it is running Java, which is correct -- but the opposite must
                // never be written into a log quietly.
                LOG.warning("OxiHybrid kernel NU ruleaza; serverul foloseste Java pura."
                        + " Orice randare 'rust' fara linia de mai sus nu e o masuratoare Rust.");
            }
        } else {
            LOG.info("OxiHybrid kernel: nemasurat (partea nativa nu e activa)");
        }

        // GRANITA, MASURATA PE MASINA ASTA, LA PORNIRE.
        // ------------------------------------------
        // Fiecare kernel nativ are acelasi compromis: un drum Java->Rust costa
        // zeci de nanosecunde, iar munca pe care o face poate fi mai mica decat
        // atat. Masuratorile din repo arata ambele directii: `spatial_hash` e
        // de 3x mai LENT la 64 de entitati si de 5,36x mai rapid la 4096.
        // Pragul dintre ele difera de la masina la masina si de la kernel la
        // kernel, iar pana acum fiecare prag din cod era o constanta aleasa de
        // cineva (`MIN_BATCH = 64`, `NATIVE_MIN = 256`) cu un comentariu care
        // rationa despre nanosecunde -- rationament bun, numar ghicit.
        //
        // Linia asta inlocuieste ghicitul cu o masuratoare facuta chiar aici,
        // pe procesorul care ruleaza serverul, cu JIT-ul asta, acum. Pleaca de
        // la o metoda nativa care nu face nimic: timpul ei ESTE traversarea.
        //
        // Nu promite un castig. Spune unde incepe sa merite si, cand nu merita
        // deloc, spune exact asta -- ca nimeni sa nu poata citea in log un
        // "nativ activ" si sa creada ca s-a optimizat ceva.
        //
        // Se face dupa self-test si inainte de orice altceva, pentru ca e
        // singurul numar din tot raportul care nu poate fi dedus din altceva.
        try {
            final boolean nativeOn = selector.decide().usesNative();
            final CallEconomy.Profile economy = CallEconomy.measure(nativeOn);
            LOG.info("OxiHybrid granita: " + economy.summary());
        } catch (Throwable t) {
            // O masuratoare care arunca la pornire nu are voie sa impiedice
            // pornirea. Se spune in log si atat.
            LOG.warning("OxiHybrid granita: nemasurata: " + t);
        }

        // THE COUNTER THAT PROVES THE MIXIN APPLIED, READ ONCE AT SHUTDOWN.
        //
        // EntityBoxHook.summary() existed for a week with no caller, which is
        // the same defect as a native method with no caller: a number nobody
        // prints is a number nobody has. A shutdown hook needs no Forge event
        // and no new import -- Runtime.addShutdownHook is JDK -- and the line
        // it prints answers the one question the mixin cannot answer about
        // itself: did the injector actually apply on this server?
        //
        // If the mixin did not apply, the counters stay at zero and the line
        // says "0 sweeps", which is the honest reading of "we do not know".
        // A mixin that fails to apply looks exactly like one that works until
        // something counts.
        // THE LINE THAT SAYS WHICH SIDE OF THE BOUNDARY IS LIVE.
        //
        // The four counters below are the only ones a receipt can be built
        // from, and each answers a different question:
        //
        //   backends   the library mapped. Not a win, a precondition.
        //   compress   the kernel answered at least once, and how many bytes.
        //   level 1    the Deflater redirect applied (a JDK-only win).
        //   sweeps     the collision mixin applied. It counts; it does not
        //              replace anything, and the line says so rather than
        //              letting a count imply an optimisation.
        //
        // `PacketCompressHook.proven()` is the one that decides whether any
        // Rust claim in a report is true, so it is printed FIRST, and the word
        // UNPROVEN is printed when it is false. A run that ends before the
        // shutdown hook fires prints none of this, and absence is also a
        // truthful answer: the receipt then says the module wrote no verdict.
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            try {
                LOG.info("OxiHybrid hook: packet compress: "
                        + (ro.oxihybrid.core.net.PacketCompressHook.proven()
                            ? "PROVEN" : "UNPROVEN")
                        + " -- " + ro.oxihybrid.core.net.PacketCompressHook.stats());
            } catch (Throwable t) {
                LOG.warning("OxiHybrid hook: compress counters unavailable: " + t);
            }
            try {
                LOG.info("OxiHybrid hook: " + ro.oxihybrid.core.hook.CompressLevelHook.summary());
            } catch (Throwable t) {
                LOG.warning("OxiHybrid hook: compress level unavailable: " + t);
            }
            try {
                LOG.info("OxiHybrid hook: " + EntityBoxHook.summary());
            } catch (Throwable t) {
                LOG.warning("OxiHybrid hook: sweep counter unavailable: " + t);
            }
        }, "oxihybrid-hook-summary"));
    }

    /**
     * Which parts of this jar are actually on a path, in one line.
     *
     * <p>Written because every claim in this project's reports was assembled by
     * reading boot logs, and a boot log cannot say "this mixin is in the config
     * but not in the jar" or "this class is in the jar and nothing calls it".
     * The constants below are compiled into the same jar as the code they
     * describe, so a build that drops one cannot leave this line unchanged.
     */
    /**
     * Whether the mixin can see a packet's bytes on this JVM.
     *
     * <p>Reflection is used because the JDK keeps a Deflater's input in a
     * private field and offers no accessor. A JDK that forbids the read is not
     * a failure: the hook then refuses every packet and the JDK compresses, so
     * the server behaves exactly as it did before this mod was installed. The
     * line exists so that the difference is in the log rather than inferred.
     */
    /**
     * DID THE MIXIN CONFIG EVEN GET LOADED?
     *
     * <p>Six rounds of "the kernel is loaded but never called" had one cause and
     * it was never a bug in the kernel: the mixin was not being applied, and
     * nothing said so. {@code mixins.json} had {@code required: false}, so a
     * config that failed to load -- or a mixin that failed to match its target
     * because the method is SRG-named and this build has {@code refmap: false}
     * -- failed <b>silently</b>. The mod booted, logged "nativ activ", and ran
     * pure Java.
     *
     * <p>This asks Mixin whether our config is in the service's list, from the
     * one place that can: the running Mixin subsystem. It is reflective on
     * purpose -- naming a Mixin class from here would fail the first compile
     * pass, which is the same trap as the mixin itself.
     *
     * @return "loaded" when our config is registered with Mixin, "NOT LOADED"
     *         when it is not, or the exception that stopped the question
     */
    private static String mixinConfigState() {
        try {
            final Class<?> services = Class.forName("org.spongepowered.asm.service.MixinService");
            final Object service = services.getMethod("getService").invoke(null);
            if (service == null) {
                return "unknown (no Mixin service)";
            }
            // WHERE THIS WENT WRONG ONCE, AND WHAT THE SERVER SAID.
            // ------------------------------------------------
            // This asked `service.getClass().getMethod("getMixinConfigs")` and
            // the server answered, every boot:
            //
            //   mixin config: unknown (NoSuchMethodException:
            //     org.spongepowered.asm.service.modlauncher.MixinServiceModLauncher
            //     .getMixinConfigs())
            //
            // `getMethod` searches public methods of the class and its
            // superclasses. `MixinServiceModLauncher` extends
            // `MixinServiceModLauncherCommon`, which is not public, and declares
            // `getMixinConfigs` by implementing `IMixinService`. A reflective
            // lookup through a non-public superclass is rejected -- so the
            // method exists, is public on the interface, and is unreachable from
            // the concrete class.
            //
            // The fix is to ask the INTERFACE. That is the type Mixin's own code
            // calls through, and it is the type whose contract we are reading.
            final Class<?> iface =
                    Class.forName("org.spongepowered.asm.service.IMixinService");
            final java.lang.reflect.Method m = iface.getMethod("getMixinConfigs");
            final Object v = m.invoke(service);
            final String list = String.valueOf(v);
            return list.contains("oxihybrid-core.mixins.json")
                    ? "loaded"
                    : "NOT LOADED (Mixin has: " + list + ")";
        } catch (Throwable t) {
            // ClassNotFound here means Mixin is not on this classpath at all,
            // which is itself the answer: nothing can have been applied.
            return "unknown (" + t.getClass().getSimpleName()
                    + (t.getMessage() == null ? "" : ": " + t.getMessage()) + ")";
        }
    }

    private static String packetVisibility() {
        try {
            return ro.oxihybrid.core.net.DeflaterInput.describe();
        } catch (Throwable t) {
            return "unavailable (" + t.getClass().getSimpleName() + ")";
        }
    }

    private static String describeWiring() {
        // NOT a class literal: the mixin compiles in a second javac pass, against
        // Minecraft stubs, so naming the class here would fail the first pass.
        // The one line a receipt can be read from: whether a packet CAN cross
        // into Rust, decided by reflection on this JDK at boot, not by a
        // config flag that might describe a different machine.
        //
        // "readable" means the kernel will see packets; "NOT readable" means
        // every packet stays in the JDK and the server is exactly vanilla with
        // a journal. Both are correct outcomes; only one is a measurement.
        // THE SOURCE IS THE CALL SITE, NOT A REFLECTION PROBE.
        // ------------------------------------------------
        // This used to report only whether Deflater's private field could be
        // read, and on JDK 17 it cannot -- so the line said "packet input NOT
        // readable" on a server where the mixin was capturing every packet at
        // NetworkManager's own setInput call and the kernel could see all of
        // them. A diagnostic that describes the fallback is worse than none:
        // it invites a conclusion about the path that is actually running.
        return "mixin config: " + mixinConfigState()
                + " | collision counter=VoxelShapeSweepMixin"
                + " | deflater-level-1=on (a JDK-only win, no Rust)"
                + " | packet-source: NetworkManager.setInput (captured at the call site,"
                + " no module flags); reflection fallback: " + packetVisibility()
                // THE SERVER NAMES ITS OWN METHODS.
                // Every attempt to target NetworkManager's packet compressor has
                // been a guess at a mapping name, and CatServer is not vanilla:
                // it ships its own patched classes. These two fields cost one
                // reflection walk at boot and turn the next run from a guess into
                // a lookup -- which is the difference between five dispatches and
                // one.
                + " || " + ro.oxihybrid.core.net.MethodProbe.describe()
                + " || " + ro.oxihybrid.core.net.MethodProbe.deflaterFields()
                // AND THE CLASS THE COMPRESSION MIXIN ACTUALLY TARGETS.
                // Its own line, because the line above is already at the limit
                // of what a person reads in a log.
                + " || " + ro.oxihybrid.core.net.MethodProbe.describeCompressionEncoder();
    }
}
