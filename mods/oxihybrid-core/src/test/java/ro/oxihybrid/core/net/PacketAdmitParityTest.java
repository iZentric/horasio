package ro.oxihybrid.core.net;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Random;
import org.junit.jupiter.api.Test;

/**
 * The native and JDK admission decisions must agree on every input.
 *
 * <h2>Why this test matters more than the other parity test</h2>
 *
 * {@code NativeLongMapParityTest} proves a faster map is still correct. This one
 * proves a <b>security check</b> does not depend on which path answered. A
 * disagreement here is not a performance bug, it is a hole: one path admits the
 * book-ban frame and the other does not, and which one you get depends on
 * whether a {@code .so} happened to load.
 *
 * <p>So the comparison is exhaustive-ish rather than example-based: random
 * inputs across the whole range, with seeds fixed so a failure reproduces.
 *
 * <p>Deliberately <b>not</b> skipped when the native library is absent. The JDK
 * path is always compared against itself in that case, which is vacuous but
 * harmless, and the explicit {@code javaPathMatchesRustSpecification} test below
 * still holds the JDK path to the kernel's documented behaviour.
 */
final class PacketAdmitParityTest {

    /** Calls the JDK path directly, bypassing whatever {@link PacketAdmit#admit} chose. */
    private static int jdk(final int wire, final int declared, final int in,
                           final int comp, final int ratio) {
        if (wire < 0 || declared < 0 || in < 0 || comp < 0 || ratio < 0) {
            return PacketAdmit.ERR_ARGS;
        }
        return PacketAdmit.admitJava(wire, declared, in, comp, ratio);
    }

    @Test
    void javaPathMatchesRustSpecification() {
        // The examples the Rust tests use, restated so the JDK path is held to
        // the same answers even on a machine with no native library.
        assertEquals(PacketAdmit.OK, jdk(48_000, 60_000, 512 * 1024, 512 * 1024, 100),
                "o carte normala trebuie admisa");
        assertEquals(PacketAdmit.ERR_TOO_LARGE, jdk(1_900_000, 1_900_000, 512 * 1024, 512 * 1024, 100),
                "book ban trebuie refuzat pe marime");
        assertEquals(PacketAdmit.ERR_RATIO, jdk(1_024, 512 * 1_024, 512 * 1024, 512 * 1024, 100),
                "bomba zip trebuie refuzata pe raport");
        assertEquals(PacketAdmit.ERR_RATIO, jdk(0, 40_000, 512 * 1024, 512 * 1024, 100),
                "un cadru gol care declara continut e o bomba");
        assertEquals(PacketAdmit.OK, jdk(0, 0, 512 * 1024, 512 * 1024, 100),
                "un cadru gol care nu declara nimic e valid");
        assertEquals(PacketAdmit.ERR_PROTOCOL, jdk(PacketAdmit.PROTOCOL_MAX + 1, 0,
                512 * 1024, 512 * 1024, 100), "peste plafonul protocolului");
    }

    @Test
    void zeroLimitsFallBackToDefaultsInBothPaths() {
        assertEquals(PacketAdmit.OK, jdk(48_000, 60_000, 0, 0, 0),
                "limite zero nu au voie sa deconecteze pe toata lumea");
        if (PacketAdmit.isNative()) {
            assertEquals(PacketAdmit.OK,
                    PacketAdmit.admit(48_000, 60_000, 0, 0, 0),
                    "calea nativa trebuie sa dea acelasi raspuns");
        }
    }

    @Test
    void randomInputsAgreeOnBothPaths() {
        final Random rnd = new Random(20261211L);
        int checked = 0;
        int refused = 0;
        for (int i = 0; i < 20_000; i++) {
            final int wire = pick(rnd);
            final int declared = pick(rnd);
            final int in = rnd.nextInt(3) == 0 ? 0 : 1 + rnd.nextInt(PacketAdmit.PROTOCOL_MAX);
            final int comp = rnd.nextInt(3) == 0 ? 0 : 1 + rnd.nextInt(PacketAdmit.PROTOCOL_MAX);
            final int ratio = rnd.nextInt(4) == 0 ? 0 : 1 + rnd.nextInt(1000);

            final int java = jdk(wire, declared, in, comp, ratio);
            if (java != PacketAdmit.OK) {
                refused++;
            }
            if (PacketAdmit.isNative()) {
                final int nativeRc = PacketAdmit.admit(wire, declared, in, comp, ratio);
                assertEquals(java, nativeRc,
                        "dezacord la wire=" + wire + " declared=" + declared
                                + " in=" + in + " comp=" + comp + " ratio=" + ratio
                                + " pasul " + i);
            }
            checked++;
        }
        assertEquals(20_000, checked, "toate intrarile trebuie verificate");
        // A run where nothing was ever refused would mean the generator never
        // reached the interesting region, and a green result would prove nothing.
        assertTrue(refused > 1_000,
                "prea putine refuzuri in eșantion (" + refused + "): generatorul nu acopera cazurile");
    }

    @Test
    void negativeLengthsAreRefusedNotCast() {
        assertEquals(PacketAdmit.ERR_ARGS, PacketAdmit.admit(-1, 100));
        assertEquals(PacketAdmit.ERR_ARGS, PacketAdmit.admit(100, -1));
        // The consequences of getting this wrong: -1 as an unsigned width is
        // just under 4 GiB, which every ceiling admits.
    }

    /** Lengths biased toward the edges, where the arithmetic is. */
    private static int pick(final Random rnd) {
        switch (rnd.nextInt(6)) {
            case 0: return 0;
            case 1: return 1;
            case 2: return rnd.nextInt(2_048);
            case 3: return 512 * 1024 + rnd.nextInt(1_024);
            case 4: return PacketAdmit.PROTOCOL_MAX - rnd.nextInt(2);
            default: return rnd.nextInt(PacketAdmit.PROTOCOL_MAX);
        }
    }
}
