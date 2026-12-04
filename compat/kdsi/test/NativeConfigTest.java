/*
 * Tests for NativeConfig.
 *
 * These run with a JDK and nothing else: no clojure.jar, no server, no native
 * library. That is the point. The conversion layer is where a config typo turns
 * into either "Java fallback" or "silently different behaviour", and the second
 * outcome is the one that costs a week to debug on someone else's machine.
 *
 * Run:
 *   javac -d out NativeConfig.java NativeConfigTest.java
 *   java -cp out kdsi.internal.bench.NativeConfigTest
 *
 * Exit 0 = every case behaved. Any failed assertion prints the case name.
 */
package kdsi.internal.bench;

import java.util.HashMap;
import java.util.Map;

public final class NativeConfigTest {

    private static int passed = 0;
    private static int failed = 0;

    public static void main(String[] args) {
        defaultsWhenKeysAreMissing();
        readsNumbersAndStrings();
        rejectsWrongType();
        rejectsNullMap();
        rejectsZeroOrNegativeTps();
        clockIsReusedNotReallocated();
        abiIsVersioned();

        System.out.println();
        System.out.println(passed + " passed, " + failed + " failed");
        // No System.exit: the TeaVM class library used by the WebAssembly test
        // runner does not provide it, and neither does a JVM running with a
        // SecurityManager. Throwing is portable and a non-zero exit code is the
        // harness's job, not the test's.
        if (failed > 0) {
            throw new IllegalStateException(failed + " test(s) failed");
        }
    }

    /** An empty map must produce the documented defaults, not zeros. */
    private static void defaultsWhenKeysAreMissing() {
        NativeConfig.AfkSettings s = NativeConfig.afkSettings(new HashMap<String, Object>());
        check("defaults: not null", s != null);
        if (s == null) {
            return;
        }
        check("defaults: auto-afk is 300s", s.autoAfkSecs == 300L);
        check("defaults: auto-kick is 1800s", s.autoKickSecs == 1800L);
        check("defaults: tps is 20", s.ticksPerSecond == 20L);
        // A default of 0 would silently disable both features, which is exactly
        // the failure mode a "sensible default" is supposed to prevent.
        check("defaults: auto-afk is not 0", s.autoAfkSecs != 0L);
    }

    /** Both Integer and String values must be accepted; EDN and JSON differ. */
    private static void readsNumbersAndStrings() {
        Map<String, Object> m = new HashMap<>();
        m.put(":auto-afk-secs", Integer.valueOf(60));
        m.put(":auto-kick-secs", "900");
        m.put(":ticks-per-second", Long.valueOf(20));
        NativeConfig.AfkSettings s = NativeConfig.afkSettings(m);
        check("numbers: parsed", s != null);
        if (s == null) {
            return;
        }
        check("numbers: integer 60", s.autoAfkSecs == 60L);
        check("numbers: string \"900\"", s.autoKickSecs == 900L);
    }

    /** A boolean where a number belongs is a config error, not a zero. */
    private static void rejectsWrongType() {
        Map<String, Object> m = new HashMap<>();
        m.put(":auto-afk-secs", Boolean.TRUE);
        check("wrong type: rejected", NativeConfig.afkSettings(m) == null);

        Map<String, Object> m2 = new HashMap<>();
        m2.put(":auto-kick-secs", "not-a-number");
        check("wrong type: unparseable string rejected",
                NativeConfig.afkSettings(m2) == null);
    }

    private static void rejectsNullMap() {
        check("null map: rejected", NativeConfig.afkSettings(null) == null);
    }

    /** TPS of 0 would be a division by zero before the kernel is reached. */
    private static void rejectsZeroOrNegativeTps() {
        Map<String, Object> m = new HashMap<>();
        m.put(":ticks-per-second", 0);
        check("tps 0: rejected", NativeConfig.afkSettings(m) == null);
        m.put(":ticks-per-second", -20);
        check("tps negative: rejected", NativeConfig.afkSettings(m) == null);
    }

    /** The per-tick path must not allocate. Identity, not equality. */
    private static void clockIsReusedNotReallocated() {
        NativeConfig.AfkSettings s = NativeConfig.afkSettings(new HashMap<String, Object>());
        if (s == null) {
            check("reuse: settings built", false);
            return;
        }
        NativeConfig.AfkSettings a = s.setClock(1000L, 500L);
        NativeConfig.AfkSettings b = s.setClock(2000L, 1500L);
        check("reuse: same instance returned", a == b);
        check("reuse: now updated", b.nowMillis() == 2000L);
        check("reuse: lastActivity updated", b.lastActivityMillis() == 1500L);
    }

    /** The ABI constant is the contract; if it changes, the kernel must too. */
    private static void abiIsVersioned() {
        check("abi: is 1", NativeConfig.EXPECTED_ABI == 1);
    }

    private static void check(String name, boolean ok) {
        if (ok) {
            passed++;
            System.out.println("  ok   " + name);
        } else {
            failed++;
            System.out.println("  FAIL " + name);
        }
    }
}
