package ro.oxihybrid.core.essentials;

import ro.oxihybrid.core.NativeLibrary;

/**
 * The ServiceLoader provider the EssentialsX patch looks for, and nothing more.
 *
 * <p><b>Why this class must exist at all.</b> The EssentialsX side is a drop-in
 * dependency: {@code com.earth2me.essentials.oxi.OxiAfkBridge} asks the service
 * path for an {@code OxiAfkKernel} and, on a server without this mod, finds none
 * and runs upstream's Java for every player. That fallback is correct, and it is
 * also completely silent — which is how a plugin patch can ship for weeks while
 * the native side never executes once. This class is the other end of that wire.
 *
 * <p><b>Why it does not implement the interface statically.</b> This jar has to
 * load on a plain Forge server that has never heard of EssentialsX, and on a
 * Paper server that has never heard of Forge. Referencing
 * {@code com.earth2me.essentials.oxi.OxiAfkBridge.OxiAfkKernel} in an
 * {@code implements} clause would make the class fail to link the moment it is
 * loaded anywhere EssentialsX is absent. The provider is therefore built at
 * runtime as a {@link java.lang.reflect.Proxy} that implements whatever
 * interface the bridge publishes, and is only constructed when that interface is
 * present.
 *
 * <p><b>What it does not do.</b> It does not decide anything. Every call is
 * forwarded to the Rust kernel through {@link NativeLibrary#afkDecideAll}. If
 * the kernel is absent, the method throws and the bridge disables the native
 * path, exactly as it would with no provider: falling back is the bridge's
 * contract, not this class's.
 */
public final class EssentialsAfkProvider {

    /** The interface name, as a string: it must not be a compile-time dependency. */
    private static final String KERNEL_INTERFACE =
            "com.earth2me.essentials.oxi.OxiAfkBridge$OxiAfkKernel";

    /** ABI the Rust kernels speak. Kept in one place, checked by the CI verifier. */
    public static final int ABI = 1;

    private EssentialsAfkProvider() {
    }

    /**
     * Builds the provider, or returns {@code null} when EssentialsX is not here.
     *
     * <p>Returns an {@link Object} on purpose: naming the interface in this
     * signature would undo the whole point of the reflection above.
     */
    public static Object create() {
        Class<?> iface;
        try {
            iface = Class.forName(KERNEL_INTERFACE, false,
                    EssentialsAfkProvider.class.getClassLoader());
        } catch (Throwable absent) {
            return null; // no EssentialsX on this server: nothing to provide
        }
        try {
            return java.lang.reflect.Proxy.newProxyInstance(
                    iface.getClassLoader(),
                    new Class<?>[]{iface},
                    new Handler());
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * Forwards every interface call to the kernel.
     *
     * <p>Deliberately dumb: no caching, no batching of its own, no cleverness.
     * The caller already batched (one call per timer tick, not per player) and
     * any state kept here would be a second place where the batch could go
     * wrong.
     */
    private static final class Handler implements java.lang.reflect.InvocationHandler {

        @Override
        public Object invoke(Object proxy, java.lang.reflect.Method method, Object[] args)
                throws Throwable {
            String name = method.getName();
            if ("abiVersion".equals(name)) {
                return Integer.valueOf(ABI);
            }
            if ("decideAll".equals(name)) {
                return Integer.valueOf(decideAll(args));
            }
            if ("toString".equals(name)) {
                return "OxiHybrid afk kernel (JNI)";
            }
            if ("hashCode".equals(name)) {
                return Integer.valueOf(System.identityHashCode(proxy));
            }
            if ("equals".equals(name)) {
                return Boolean.valueOf(proxy == args[0]);
            }
            // An unknown method on a known interface means the plugin and this
            // mod disagree about the interface. Throw, so the bridge disables
            // the native path instead of returning a made-up value.
            throw new UnsupportedOperationException(
                    "OxiHybrid does not implement " + name + "; plugin and mod disagree");
        }

        private static int decideAll(Object[] a) {
            if (a == null || a.length != 9) {
                throw new IllegalArgumentException("decideAll expects 9 arguments, got "
                        + (a == null ? "null" : String.valueOf(a.length)));
            }
            return NativeLibrary.afkDecideAll(
                    (long[]) a[0], (byte[]) a[1], (byte[]) a[2], (byte[]) a[3],
                    ((Long) a[4]).longValue(), ((Long) a[5]).longValue(),
                    ((Long) a[6]).longValue(), (byte[]) a[7], ((Integer) a[8]).intValue());
        }
    }
}
