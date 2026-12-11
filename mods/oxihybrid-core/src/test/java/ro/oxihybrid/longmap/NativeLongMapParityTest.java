package ro.oxihybrid.longmap;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.util.HashMap;
import java.util.Map;
import java.util.Random;
import org.junit.jupiter.api.Test;

/**
 * Parity: the Rust map and a plain {@link HashMap} must answer the same thing for
 * every key.
 *
 * <p>This is the test that has to pass before the kernel is allowed near a tick.
 * A native map that is 5% faster and wrong once an hour is not an optimisation,
 * it is a corruption bug with a good benchmark.
 *
 * <p>The tests are skipped, not failed, when the native library is absent: the
 * jar is a valid mod without it (that is the project's contract), so a build
 * machine without Rust must still be able to run the Java suite.
 */
final class NativeLongMapParityTest {

    private static void requireNative() {
        assumeTrue(NativeLongMap.isNative(),
                "partea nativa lipseste: jar fara Rust sau .so neincarcat. "
                        + "Testele de paritate ruleaza doar cand kernelul e prezent.");
    }

    @Test
    void absentNativeReturnsNullNotAJavaStandIn() {
        // The contract that keeps every measurement honest: no silent fallback.
        // If the library is not there, create() says so by returning null rather
        // than handing back a HashMap wearing a native costume.
        if (!NativeLongMap.isNative()) {
            assertNull(NativeLongMap.create(16), "fara librarie, create() trebuie sa dea null");
        }
    }

    @Test
    void putThenGetAnswersEveryKey() {
        requireNative();
        try (NativeLongMap map = NativeLongMap.create(64)) {
            assertNotNull(map);
            for (long k = 0; k < 500; k++) {
                map.put(k, k * 3 + 1);
            }
            for (long k = 0; k < 500; k++) {
                assertEquals(k * 3 + 1, map.get(k), "chevie " + k);
            }
        }
    }

    @Test
    void missIsAbsentAndNeverZero() {
        requireNative();
        try (NativeLongMap map = NativeLongMap.create(16)) {
            assertNotNull(map);
            map.put(7, 0);                 // zero is a legitimate value
            assertEquals(0, map.get(7), "zero trebuie sa se intoarca ca zero");
            assertEquals(NativeLongMap.ABSENT, map.get(8), "lipsa trebuie sa fie ABSENT, nu 0");
        }
    }

    @Test
    void replaceReturnsThePreviousValue() {
        requireNative();
        try (NativeLongMap map = NativeLongMap.create(8)) {
            assertNotNull(map);
            assertEquals(NativeLongMap.ABSENT, map.put(1, 10), "prima inserare nu are valoare veche");
            assertEquals(10, map.put(1, 20), "a doua inserare intoarce valoarea veche");
            assertEquals(20, map.get(1));
            assertEquals(1, map.size());
        }
    }

    @Test
    void randomWorkloadMatchesHashMapExactly() {
        requireNative();
        // Deterministic seed: a failure has to be reproducible, otherwise the
        // report is "it broke once" and the bug lives another week.
        Random rnd = new Random(20261211L);
        Map<Long, Long> reference = new HashMap<>();
        try (NativeLongMap map = NativeLongMap.create(1024)) {
            assertNotNull(map);
            for (int i = 0; i < 20_000; i++) {
                // Keys drawn from a small range on purpose: collisions and
                // replacement are where a hand-written map breaks, not in the
                // happy path of 20k distinct keys.
                long k = rnd.nextInt(4_000);
                if (rnd.nextInt(100) < 70) {
                    long v = rnd.nextInt(1_000_000) + 1L;   // never the sentinel
                    Long prev = reference.put(k, v);
                    assertEquals(prev == null ? NativeLongMap.ABSENT : prev, map.put(k, v),
                            "put(" + k + ") la pasul " + i);
                } else {
                    Long expected = reference.get(k);
                    assertEquals(expected == null ? NativeLongMap.ABSENT : expected, map.get(k),
                            "get(" + k + ") la pasul " + i);
                }
            }
            assertEquals(reference.size(), map.size(), "dimensiunea finala");
        }
    }

    @Test
    void getManyMatchesScalarGets() {
        requireNative();
        try (NativeLongMap map = NativeLongMap.create(256)) {
            assertNotNull(map);
            for (long k = 0; k < 200; k++) {
                map.put(k, k + 1000);
            }
            long[] keys = new long[250];
            long[] out = new long[250];
            for (int i = 0; i < keys.length; i++) {
                keys[i] = i;                       // 200 hits, 50 misses
            }
            int written = map.getMany(keys, out, keys.length);
            assertEquals(keys.length, written, "getMany trebuie sa scrie toate cheile");
            for (int i = 0; i < keys.length; i++) {
                long expected = map.get(keys[i]);
                assertEquals(expected, out[i], "getMany[" + i + "] difera de get()");
            }
        }
    }

    @Test
    void closeIsIdempotentAndSilencesEveryMethod() {
        requireNative();
        NativeLongMap map = NativeLongMap.create(8);
        assertNotNull(map);
        map.put(1, 1);
        map.close();
        map.close();                              // a doua oara nu are voie sa crape
        assertEquals(NativeLongMap.ABSENT, map.get(1), "dupa close, get da ABSENT");
        assertEquals(0, map.size(), "dupa close, size e 0");
    }

    @Test
    void sentinelKeyIsRejectedLoudly() {
        requireNative();
        try (NativeLongMap map = NativeLongMap.create(8)) {
            assertNotNull(map);
            try {
                map.put(NativeLongMap.ABSENT, 1);
                assertTrue(false, "un key sentinela trebuie sa arunce");
            } catch (IllegalArgumentException expected) {
                // asta e contractul: nu se raspunde greșit in tacere
            }
        }
    }
}
