package ro.oxihybrid.native;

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

    private static final String LIBRARY_BASENAME = "oxihybrid_native";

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

        String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
        String arch = System.getProperty("os.arch", "").toLowerCase(Locale.ROOT);
        Optional<String> resource = resourceName(os, arch);
        if (resource.isEmpty()) {
            reason = "no native build for os=" + os + " arch=" + arch + "; running pure Java";
            return;
        }

        try (InputStream in = NativeLoader.class.getResourceAsStream("/" + resource.get())) {
            if (in == null) {
                reason = "resource " + resource.get() + " not bundled in this jar; running pure Java";
                return;
            }
            Path dir = Files.createTempDirectory("oxihybrid-native");
            Path lib = dir.resolve(resource.get());
            Files.copy(in, lib, StandardCopyOption.REPLACE_EXISTING);
            lib.toFile().deleteOnExit();
            dir.toFile().deleteOnExit();
            System.load(lib.toAbsolutePath().toString());

            // Loading is not the same as working. Ask the library one question
            // whose answer is known, so a truncated or wrong-version binary is
            // caught here instead of at the first entity tick.
            long probe = NativeBindings.worstCasePairs(4);
            if (probe != 6L) {
                reason = "library loaded but self-test failed: worstCasePairs(4)=" + probe + ", expected 6";
                available = false;
                return;
            }

            available = true;
            reason = "loaded " + resource.get();
        } catch (IOException e) {
            reason = "could not extract native library: " + e.getClass().getSimpleName() + ": " + e.getMessage();
        } catch (UnsatisfiedLinkError e) {
            reason = "library rejected by the JVM: " + e.getMessage();
        } catch (Throwable t) {
            // Deliberately broad: a broken native library can throw anything,
            // and none of it may take the server down.
            reason = "unexpected failure loading native library: " + t;
        }
    }

    /**
     * Map OS and architecture to a bundled resource name.
     *
     * <p>Only the platforms the build actually produces are listed. Adding a
     * name here without producing the artifact would turn a clean "not built
     * for you" into a confusing "resource missing" at runtime.
     */
    static Optional<String> resourceName(String os, String arch) {
        String a;
        if (arch.contains("amd64") || arch.contains("x86_64")) {
            a = "x86_64";
        } else if (arch.contains("aarch64") || arch.contains("arm64")) {
            a = "aarch64";
        } else {
            return Optional.empty();
        }

        if (os.contains("win")) {
            return Optional.of(LIBRARY_BASENAME + "-windows-" + a + ".dll");
        }
        if (os.contains("linux")) {
            return Optional.of(LIBRARY_BASENAME + "-linux-" + a + ".so");
        }
        if (os.contains("mac") || os.contains("darwin")) {
            return Optional.of(LIBRARY_BASENAME + "-macos-" + a + ".dylib");
        }
        return Optional.empty();
    }
}
