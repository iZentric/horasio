package ro.oxihybrid.jni;

/**
 * The names the kernel actually exports.
 *
 * <p><b>Why this class exists here and why its name is load-bearing.</b> A JNI
 * symbol is {@code Java_} + the DECLARING class's binary name + {@code _} + the
 * method. The kernel exports
 * {@code Java_ro_oxihybrid_jni_NativeBindings_hashedPairs}, so only a class
 * whose binary name is exactly {@code ro.oxihybrid.jni.NativeBindings} can call
 * it. Two attempts failed on this and neither was a library problem:
 *
 * <ul>
 *   <li>declaring it on {@code KernelBench} asked for
 *       {@code Java_ro_oxihybrid_bench_KernelBench_hashedPairs};</li>
 *   <li>declaring it on a nested class {@code KernelBench.Bindings} asked for
 *       {@code Java_ro_oxihybrid_bench_KernelBench$Bindings_hashedPairs} --
 *       the {@code $} is part of the binary name, and no library has it.</li>
 * </ul>
 *
 * <p>Both times the .so was built, both symbols were listed by {@code nm}, and
 * the JVM threw {@code UnsatisfiedLinkError} because it was asking for a name
 * nothing answers to. This file is the smallest class that has the right name.
 * It is deliberately NOT the mod's own copy: a benchmark that imports the
 * shipped class cannot tell you whether the shipped class works.
 */
public final class NativeBindings {

    private NativeBindings() {
    }

    /**
     * Load the library once, by absolute path.
     *
     * <p>A class with native methods needs the library mapped into the process
     * before any call. {@code -Djava.library.path} only says where to look; it
     * does not look. The first three runs of this bench failed with
     * {@code UnsatisfiedLinkError} for that reason, with every symbol present
     * and every name correct.
     *
     * <p>Returns a message suitable for a receipt rather than throwing, so a
     * missing library is a named failure and not a stack trace.
     */
    public static String load() {
        String path = System.getProperty("oxi.lib");
        if (path == null) {
            return "oxi.lib not set; the kernel cannot be loaded";
        }
        java.io.File f = new java.io.File(path);
        if (!f.isFile()) {
            return "no library at " + path;
        }
        try {
            System.load(f.getAbsolutePath());
            return "loaded " + f.getName() + " (" + f.length() + " bytes)";
        } catch (Throwable t) {
            return "System.load failed: " + t.getClass().getSimpleName()
                    + (t.getMessage() == null ? "" : ": " + t.getMessage());
        }
    }

    /** Hashed kernel. Returns the pair count, or a negative error code. */
    public static native int hashedPairs(double[] boxes, int boxesLen,
                                         double cellX, double cellY, double cellZ,
                                         int[] out, int outLen);
}
