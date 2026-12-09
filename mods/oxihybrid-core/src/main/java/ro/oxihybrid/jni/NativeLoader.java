package ro.oxihybrid.jni;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Locale;
import java.util.Optional;

/**
 * Loads the native library, or reports honestly that it could not.
 *
 * <p>The rule this class exists to enforce: a missing, corrupt or incompatible
 * native library must never prevent the server from booting. Every failure
 * path here ends in {@link #isAvailable()} returning {@code false} with a
 * reason, and the Java implementation taking over.
 *
 * <p>The library is extracted from the jar to a temporary directory rather
 * than loaded in place, because a jar on a classpath cannot be {@code dlopen}ed
 * and the JVM's own extraction only works for {@code java.library.path}
 * entries. The temp file is deleted on JVM exit.
 */
public final class NativeLoader {

    /** Set this to disable every native kernel at once, mirroring fast-anything's kill switch. */
    public static final String DISABLE_ENV = "OXIHYBRID_DISABLE";

    /*
     * What this looks for, and why it changed.
     *
     * It used to look for ONE library called `oxihybrid_native-<os>-<arch>.so`
     * beside the jar. tools/ci/build_mod.sh has never produced that file: it
     * packs every crate as `natives/liboxihybrid_<kernel>.so`, nine of them.
     * So this loader answered "resource not bundled" on a jar with all nine
     * inside, and the class that uses it -- the whole parity/ package -- could
     * never run on a real server. Found by moving those files into the jar and
     * asking what the loader would have said.
     *
     * The first library that loads wins; they all export the ABI witness.
     */
    private static final String[] LIBRARY_CANDIDATES = {
        "natives/liboxihybrid_spatial_hash.so",
        "natives/liboxihybrid_net_stage.so",
        "natives/liboxihybrid_afk_idle.so",
    };

    private static volatile boolean attempted;
    private static volatile boolean available;
    private static volatile String reason = "not attempted yet";

    private NativeLoader() {
    }

    /** True only if the library was loaded and its self-test passed. */
    public static boolean isAvailable() {
        ensureAttempted();
        return available;
    }

    /** Human-readable reason for the current state, for the startup log line. */
    public static String reason() {
        ensureAttempted();
        return reason;
    }

    private static synchronized void ensureAttempted() {
        if (attempted) {
            return;
        }
        attempted = true;

        String env = System.getenv(DISABLE_ENV);
        if (env != null && !env.isEmpty() && !"0".equals(env) && !"false".equalsIgnoreCase(env)) {
            reason = DISABLE_ENV + "=" + env + " set; native kernels disabled by request";
            return;
        }

        // The build produces linux-x86_64 and nothing else. Ask once, here,
        // so a Windows or macOS server gets a sentence instead of three
        // "resource not bundled" lines in a loop.
        Optional<String> probeName = resourceName(
                System.getProperty("os.name", "").toLowerCase(Locale.ROOT),
                System.getProperty("os.arch", "").toLowerCase(Locale.ROOT));
        if (!probeName.isPresent()) {
            reason = "no native build for " + System.getProperty("os.name") + "/"
                    + System.getProperty("os.arch") + " (only linux-x86_64 is built);"
                    + " running pure Java";
            return;
        }

        // Try each packed kernel. Every one exports the ABI witness, so the
        // self-test below is a real check on whichever loads first.
        String lastReason = "no native library bundled";
        for (String resource : LIBRARY_CANDIDATES) {
            try (InputStream in = NativeLoader.class.getResourceAsStream("/" + resource)) {
                if (in == null) {
                    lastReason = "resource " + resource + " not bundled";
                    continue;
                }
                Path dir = Files.createTempDirectory("oxihybrid-native");
                Path lib = dir.resolve(resource.substring(resource.lastIndexOf('/') + 1));
                Files.copy(in, lib, StandardCopyOption.REPLACE_EXISTING);
                lib.toFile().deleteOnExit();
                dir.toFile().deleteOnExit();
                System.load(lib.toAbsolutePath().toString());

                // Loading is not the same as working. Ask one question whose
                // answer is known, so a truncated or wrong-version binary is
                // caught here instead of at the first entity tick.
                long probe = NativeBindings.worstCasePairs(4);
                if (probe != 6L) {
                    lastReason = "library loaded but self-test failed: worstCasePairs(4)="
                            + probe + ", expected 6";
                    continue;
                }
                available = true;
                reason = "loaded " + resource;
                return;
            } catch (IOException e) {
                lastReason = "could not extract native library: "
                        + e.getClass().getSimpleName() + ": " + e.getMessage();
            } catch (UnsatisfiedLinkError e) {
                lastReason = "library rejected by the JVM: " + e.getMessage();
            } catch (Throwable t) {
                // Deliberately broad: a broken native library can throw
                // anything, and none of it may take the server down.
                lastReason = "unexpected failure loading native library: " + t;
            }
        }
        reason = lastReason;
    }

    /**
     * Which of the packed libraries applies to this machine, if any.
     *
     * <p>This used to map "os.name"/"os.arch" to a single aggregate file name
     * across Windows, Linux and macOS. None of those three files was ever
     * built: tools/ci/build_mod.sh produces linux-x86_64 only, and it produces
     * one library per crate. A name table for artifacts that do not exist is
     * not portability, it is a longer way of saying "not bundled".
     *
     * <p>So: the only honest answer is yes on linux-x86_64, where the build
     * produces them, and no elsewhere, with a reason that names the machine.
     */
    static Optional<String> resourceName(String os, String arch) {
        boolean linux = os.contains("linux");
        boolean x64 = arch.contains("amd64") || arch.contains("x86_64");
        if (linux && x64) {
            return Optional.of(LIBRARY_CANDIDATES[0]);
        }
        return Optional.empty();
    }
}
