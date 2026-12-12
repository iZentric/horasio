package ro.oxihybrid.core.net;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/**
 * Asks the server, at runtime, which method actually compresses a packet.
 *
 * <p><b>Why guessing failed.</b> The mixin targets
 * {@code NetworkManager.func_244584_a_} because that is what a 1.16.5 mapping
 * file says. CatServer is not vanilla 1.16.5: it is a launcher that downloads its
 * own Forge and its own patched classes, and the mapping name it ships with is
 * whatever that build produced. A mixin that names the wrong method does not
 * fail loudly by default -- {@code defaultRequire: 0} made it fail silently, and
 * that is how a mod can log "nativ activ" for a week while every packet goes to
 * the JDK.
 *
 * <p><b>So ask instead.</b> This walks the real
 * {@code net.minecraft.network.NetworkManager} class as the running JVM sees it
 * and prints every method whose name mentions deflate or whose signature
 * mentions {@code Deflater}. One boot answers what a mapping file could only
 * guess at, and the answer is printed where a receipt can read it.
 *
 * <p>Reflection only: no behaviour change, and if it throws the boot continues.
 */
public final class MethodProbe {

    private MethodProbe() {
    }

    /** Every candidate compressor on NetworkManager, as one line for the log. */
    public static String describe() {
        try {
            Class<?> nm = Class.forName("net.minecraft.network.NetworkManager");
            List<String> hits = new ArrayList<>();
            for (Method m : nm.getDeclaredMethods()) {
                String name = m.getName().toLowerCase();
                String sig = m.toString();
                if (name.contains("deflat") || sig.contains("Deflater")
                        || name.contains("compress") || name.contains("flush")) {
                    hits.add(m.getName() + "(" + params(m) + ")");
                }
            }
            if (hits.isEmpty()) {
                return "NetworkManager: nicio metoda cu deflate/compress/flush (clasa "
                        + nm.getName() + ", " + nm.getDeclaredMethods().length + " metode)";
            }
            return "NetworkManager: " + String.join(" ", hits);
        } catch (Throwable t) {
            return "NetworkManager: nu am putut citi clasa (" + t.getClass().getSimpleName() + ")";
        }
    }

    /**
     * Every method and field the RUNNING JVM has on NettyCompressionEncoder.
     *
     * <p><b>Why this exists.</b> {@code NetworkCompressMixin} redirects
     * {@code NEW Deflater} inside {@code func_179299_a(I)V}, and Mixin answered:
     *
     * <pre>Redirector oxi$levelOne ... failed injection check, (0/1) succeeded.
     * Scanned 1 target(s).</pre>
     *
     * <p>"Scanned 1 target" means the class was found, the method was scanned,
     * and no {@code new Deflater} was in it. Every mapping file in this
     * repository agrees with that reading, and every mapping file is also
     * incapable of saying WHERE the Deflater is built instead -- an MCP table
     * maps names, not bytecode.
     *
     * <p>So this asks the JVM. It lists the declared methods with their
     * signatures and the declared fields with their types, which is enough to
     * see whether this class owns a Deflater at all, and if so which member
     * mentions it. One boot turns three guesses into one observation.
     */
    public static String describeCompressionEncoder() {
        try {
            Class<?> enc = Class.forName("net.minecraft.network.NettyCompressionEncoder");
            List<String> methods = new ArrayList<>();
            for (Method m : enc.getDeclaredMethods()) {
                methods.add(m.getName() + "(" + params(m) + "):" + m.getReturnType().getSimpleName());
            }
            List<String> fields = new ArrayList<>();
            for (java.lang.reflect.Field f : enc.getDeclaredFields()) {
                fields.add(f.getName() + ":" + f.getType().getSimpleName());
            }
            boolean holdsDeflater = false;
            for (String f : fields) {
                if (f.contains("Deflater")) {
                    holdsDeflater = true;
                }
            }
            return "NettyCompressionEncoder: " + methods.size() + " methods ["
                    + String.join(" ", methods) + "], " + fields.size() + " fields ["
                    + String.join(" ", fields) + "], holds a Deflater field: "
                    + holdsDeflater;
        } catch (Throwable t) {
            return "NettyCompressionEncoder: could not read the class ("
                    + t.getClass().getSimpleName() + ")";
        }
    }

    /** Where the Deflater field lives, because that is the object to intercept. */
    public static String deflaterFields() {
        try {
            Class<?> nm = Class.forName("net.minecraft.network.NetworkManager");
            List<String> hits = new ArrayList<>();
            for (java.lang.reflect.Field f : nm.getDeclaredFields()) {
                if (f.getType().getName().contains("Deflater")) {
                    hits.add(f.getName() + ":" + f.getType().getSimpleName());
                }
            }
            return hits.isEmpty()
                    ? "NetworkManager: niciun camp Deflater"
                    : "NetworkManager fields: " + String.join(" ", hits);
        } catch (Throwable t) {
            return "NetworkManager fields: necitibil (" + t.getClass().getSimpleName() + ")";
        }
    }

    private static String params(Method m) {
        Class<?>[] ps = m.getParameterTypes();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < ps.length; i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(ps[i].getSimpleName());
        }
        return sb.toString();
    }
}
