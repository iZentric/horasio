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

        // A DIRECTORY OF .so FILES, FOR BENCHMARKS AND FOR A SERVER THAT UNPACKS
        // ITS OWN NATIVES.
        //
        // Everything below this block loads from the jar's resources, which is
        // what a packaged mod does. The bench does not have a jar: it has
        // native/target/release/*.so on disk, and it was failing with
        // "resource natives/liboxihybrid_afk_idle.so not bundled" -- a true
        // sentence about a jar that did not exist.
        //
        // -Doxihybrid.natives=<dir> names a directory to load from instead. That
        // is what the bench passes. It is also what an operator gets if they
        // want to swap one kernel without rebuilding the jar.
        String dir = System.getProperty("oxihybrid.natives");
        if (dir != null && !dir.isEmpty()) {
            java.io.File d = new java.io.File(dir);
            if (d.isDirectory()) {
                // Declared here. This branch returns before the packed-jar loop
                // below ever declares its own copy, and the two errors that
                // stopped every hold run since 628aedb were this variable being
                // used three times before it existed.
                String lastReasonFromDir = "nothing tried";
                for (String candidate : LIBRARY_CANDIDATES) {
                    String file = candidate.substring(candidate.lastIndexOf('/') + 1);
                    java.io.File lib = new java.io.File(d, file);
                    if (!lib.isFile()) {
                        continue;
                    }
                    try {
                        System.load(lib.getAbsolutePath());
                        // The same question the jar path asks below, and for the
                        // same reason: load success is not work success. A
                        // truncated .so, or one built against different struct
                        // layouts, loads fine and returns garbage.
                        long probe = NativeBindings.worstCasePairs(4);
                        if (probe == 6L) {
                            available = true;
                            reason = "loaded from " + lib.getAbsolutePath();
                            return;
                        }
                        lastReasonFromDir = "loaded " + file + " but its self-test returned "
                                + probe + ", expected 6";
                    } catch (Throwable t) {
                        lastReasonFromDir = "could not load " + file + ": " + t;
                    }
                }
                reason = "no kernel loaded from " + dir + " (" + lastReasonFromDir + ")";
                return;
            }
            reason = "oxihybrid.natives=" + dir + " is not a directory";
            return;
        }

        // Try each packed kernel. Every one exports the ABI witness, so the
        // self-test below is a real check on whichever loads first.
        String lastReason = "no native library bundled";
        String lastReasonFromDir = "nothing tried";
        for (String resource : LIBRARY_CANDIDATES) {
            try (InputStream in = NativeLoader.class.getResourceAsStream("/" + resource)) {
                if (in == null) {
                    lastReason = "resource " + resource + " not bundled";
                    continue;
                }
                // Named tmpDir, not dir: `dir` is the String property above, and
                // a Path with the same name is legal Java but reads as a bug --
                // javac said so the moment this file was compiled for real.
                Path tmpDir = Files.createTempDirectory("oxihybrid-native");
                Path lib = tmpDir.resolve(resource.substring(resource.lastIndexOf('/') + 1));
                Files.copy(in, lib, StandardCopyOption.REPLACE_EXISTING);
                lib.toFile().deleteOnExit();
                tmpDir.toFile().deleteOnExit();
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
