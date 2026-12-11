package ro.oxihybrid.core.hook;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

/**
 * The AABB hook's decisions, tested without Minecraft.
 *
 * <h2>Why this file exists</h2>
 *
 * {@link EntityBoxHook} has been on the classpath for a week with a mixin that
 * calls it and an {@code /oxi} command that prints its summary, and nothing in
 * this repo ever asserted what it does. That is the state that produces the bug
 * this project already paid for once: five native methods that were unreachable
 * while the log said the native path was active. The integration looked wired;
 * nothing proved it was.
 *
 * <p>What can be proved here is smaller than "the mixin applies on a server" --
 * that needs a boot. What can be proved here is that the hook's arithmetic is
 * right, which is the part that would be wrong quietly:
 *
 * <ul>
 *   <li>a batch below the threshold must NOT be counted as kernel-worthy;
 *   <li>a batch at exactly the threshold must be;
 *   <li>the sampled sentinel must not be read as a box count;
 *   <li>counters must survive a throw inside the caller's {@code catch} block.
 * </ul>
 *
 * <p>The last one matters because of where {@code observeSweep} is called:
 * inside a try/catch that swallows everything. If the hook itself threw, the
 * counter would stop advancing and the {@code /oxi} line would read zero --
 * indistinguishable from a mixin that never applied.
 */
final class EntityBoxHookTest {

    @Test
    void aBatchBelowTheThresholdIsNotKernelWorthy() {
        EntityBoxHook.resetForTest();
        final long before = counter("needing");
        final long seenBefore = counter("seen");
        EntityBoxHook.observeSweep(EntityBoxHook.MIN_BATCH - 1);
        assertEquals(seenBefore + 1, counter("seen"), "orice observatie se numara");
        assertEquals(before, counter("needing"), "o sarcina sub prag nu merita kernelul");
    }

    @Test
    void aBatchAtTheThresholdIsKernelWorthy() {
        EntityBoxHook.resetForTest();
        final long before = counter("needing");
        EntityBoxHook.observeSweep(EntityBoxHook.MIN_BATCH);
        assertEquals(before + 1, counter("needing"),
                "pragul e inclusiv: exact MIN_BATCH merita kernelul");
    }

    @Test
    void theSampledSentinelIsNotABoxCount() {
        // The mixin passes SAMPLED_ONE (-1) because it counts one sweep in 256
        // and cannot know the batch size there. If that sentinel were compared
        // without care it would read as "very large negative", which is below
        // the threshold and therefore counted as not-worth-it -- the safe
        // direction. This test pins that it stays safe if the sentinel changes.
        assertTrue(EntityBoxHook.SAMPLED_ONE < EntityBoxHook.MIN_BATCH,
                "sentinelul trebuie sa fie sub prag, ca o mostra sa nu para o sarcina mare");
        EntityBoxHook.resetForTest();
        final long before = counter("needing");
        EntityBoxHook.observeSweep(EntityBoxHook.SAMPLED_ONE);
        assertEquals(before, counter("needing"),
                "o mostra nu are voie sa fie numarata ca sarcina care merita kernelul");
    }

    @Test
    void theCountersKeepAdvancing() {
        // A counter that stops is a counter that reads zero, and zero reads as
        // "the mixin never applied". This is the failure mode that looks like
        // success, so it gets its own assertion.
        EntityBoxHook.resetForTest();
        final long first = counter("seen");
        for (int i = 0; i < 1000; i++) {
            EntityBoxHook.observeSweep(i % 200);
        }
        assertEquals(first + 1000, counter("seen"), "1000 de observatii se numara exact");
    }

    @Test
    void theSummarySaysSomethingReadable() {
        final String s = EntityBoxHook.summary();
        assertTrue(s != null && !s.isEmpty(), "sumarul nu are voie sa fie gol");
        // It is printed on shutdown and by /oxi. If it parses as nothing, the
        // one line that proves the hook ran is unreadable at the moment it
        // matters.
        assertTrue(s.toLowerCase().contains("sweep") || s.contains("/"),
                "sumarul trebuie sa spuna ce a numarat: " + s);
    }

    /**
     * Reads one of the hook's counters by name.
     *
     * <p>Reflection for READING only: the counters are private and stay private
     * -- exposing getters that exist only for a test is the change that makes
     * production code worse to make test code easier. Resetting uses the
     * package-private {@code resetForTest} the hook already declares, which is
     * a seam the author of the hook chose.
     *
     * <p>{@code setAccessible} on a field of a class in the unnamed module (ours,
     * on the classpath) is permitted; this is not reaching into the JDK.
     */
    private static long counter(final String which) {
        final String field = which.equals("seen") ? "sweepsSeen" : "sweepsNeedingKernel";
        try {
            final java.lang.reflect.Field f = EntityBoxHook.class.getDeclaredField(field);
            f.setAccessible(true);
            return f.getLong(null);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError("campul " + field + " a disparut din EntityBoxHook; "
                    + "testul nu mai verifica nimic", e);
        }
    }
}
