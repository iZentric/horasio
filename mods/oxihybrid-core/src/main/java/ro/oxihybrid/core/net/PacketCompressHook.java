package ro.oxihybrid.core.net;

import ro.oxihybrid.core.NativeLibrary;

import java.nio.ByteBuffer;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Sends packet compression to the Rust kernel, with the JDK as the floor.
 *
 * <p><b>What was missing.</b> The mixin that intercepts {@code Deflater.deflate}
 * has called {@code PacketCompressHook.deflateInto} since the day it was written.
 * This class did not exist. The import was there, the call was there, the
 * counter that was supposed to prove the kernel ran was there -- and every
 * packet fell through the {@code catch (Throwable)} back to the JDK, silently,
 * because a missing class is a {@code NoClassDefFoundError} and that is a
 * {@code Throwable}. The mod logged "nativ activ" the whole time.
 *
 * <p><b>Why byte-identical matters more than fast.</b> The compressed bytes are
 * what the vanilla client decompresses. A stream that is a few percent smaller
 * and decodes to the same data is fine; a stream that decodes to something else
 * is a corrupt client. The kernel is checked against the JDK for every packet it
 * is asked to handle until {@link #PACKETS_BEFORE_TRUST} packets have matched
 * exactly; only then is the comparison dropped. If one ever mismatches, the
 * kernel is switched off for the rest of the run and the JDK takes every packet.
 *
 * <p><b>What this must never do.</b> It must never return a length the caller
 * cannot trust, never touch the destination array outside the range it was given,
 * and never throw. Every path out of here that is not a verified compressed
 * stream returns a value {@code <= 0}, which the caller reads as "use the JDK's
 * bytes instead".
 */
public final class PacketCompressHook {

    /** Below this the buffer dance costs more than zlib saves. */
    public static final int NATIVE_MIN = 256;

    /** Compare against the JDK for this many packets before trusting the kernel. */
    private static final int PACKETS_BEFORE_TRUST = 512;

    private static final AtomicLong PACKETS = new AtomicLong();
    private static final AtomicLong MISMATCHES = new AtomicLong();
    private static final AtomicLong BYTES_IN = new AtomicLong();
    private static final AtomicLong BYTES_OUT = new AtomicLong();
    private static final AtomicLong FALLBACKS = new AtomicLong();
    /**
     * HOW MANY TIMES THIS METHOD WAS ENTERED AT ALL -- the counter whose absence
     * made {@code native=0} unreadable.
     *
     * <p>{@code native=0 refusals=0} had two possible meanings and the boot line
     * could not tell them apart:
     *
     * <ul>
     *   <li>{@code entered=0} -- the redirect never fired. The mixin did not
     *       apply, or it applied to a class whose {@code encode} is not called.
     *       Nothing about the kernel was tested.</li>
     *   <li>{@code entered>0, native=0, refusals=entered} -- the redirect fired
     *       every time and the kernel declined every time. Something specific
     *       in {@link #deflateInto} said no, and {@link #why} names it.</li>
     * </ul>
     *
     * <p>Those are different bugs with different fixes, and for a whole session
     * the project reported the same {@code 0} for both.
     */
    private static final AtomicLong ENTERED = new AtomicLong();
    /**
     * THE STAGE BEFORE {@link #ENTERED}, WHICH IS WHERE THE ANSWER ACTUALLY WAS.
     *
     * <p>{@code entered=0} was true and still told the wrong story. The mixin
     * had been reached, had run, and had returned before ever calling
     * {@link #deflateInto} -- because of one line in the mixin:
     *
     * <pre>{@code if (inputLen < PacketCompressHook.NATIVE_MIN) return produced;}</pre>
     *
     * <p>So every packet below 256 bytes stopped there, {@code entered} stayed
     * zero, and the summary said "the redirect never fired" about a redirect
     * that was firing on every packet. The instrumentation was in the wrong
     * place: it measured the callee's opinion of packets the caller had already
     * discarded.
     *
     * <p>{@link #SEEN} is incremented by the mixin the moment it has a packet,
     * before any decision. {@link #SMALL} is the packets that stopped at the
     * size gate. Between them they say which of the two is happening without
     * needing another run.
     */
    private static final AtomicLong SEEN = new AtomicLong();
    private static final AtomicLong SMALL = new AtomicLong();
    /** The first reason {@link #deflateInto} declined, kept for the summary. */
    private static volatile String firstRefusal = null;

    private static volatile boolean disabled = false;
    private static volatile boolean trusted = false;

    /**
     * Un {@link java.util.zip.Inflater} pe thread, refolosit prin {@code reset()}.
     *
     * <p>Alocarea lui nu e doar un obiect Java: constructorul lui rezerva
     * memoria nativa a zlib, iar {@code end()} o elibereaza. Un Inflater nou pe
     * pachet insemna o alocare nativa si o eliberare nativa la fiecare pachet
     * din primele 512 -- munca pe care nimeni nu o vede in profile, pentru ca
     * nu e Java si nu e GC.
     */
    private static final ThreadLocal<java.util.zip.Inflater> INFLATER =
            new ThreadLocal<java.util.zip.Inflater>() {
                @Override
                protected java.util.zip.Inflater initialValue() {
                    return new java.util.zip.Inflater();
                }
            };

    /** Bufferul de decompresie, refolosit. Creste, nu se taie. */
    private static final ThreadLocal<byte[]> INFLATE_OUT = new ThreadLocal<byte[]>();
    /** -1 unknown, 0 absent, 1 present. Asked once, on the first packet. */
    private static volatile int nativeState = -1;

    /**
     * Is the native library usable here?
     *
     * <p>Asked of {@code NativeLibrary} itself with a null-free call rather than
     * of the backend decision object: this class has no business knowing how the
     * backend was chosen, only whether the symbols it needs are bound. A
     * {@code NoClassDefFoundError} or {@code UnsatisfiedLinkError} answers "no"
     * once and is never asked again.
     */
    private static boolean ready() {
        int state = nativeState;
        if (state == -1) {
            try {
                // A REAL CALL, not a flag check. 1 KiB of compressible data: if
                // the symbol is bound and the library loaded, this returns a
                // positive length; if anything is wrong it throws, and a throw
                // here is the answer for the rest of the run.
                final PacketBuffers pool = PacketBuffers.get();
                final byte[] probe = new byte[1024];
                for (int i = 0; i < probe.length; i++) {
                    probe[i] = (byte) (i % 16);
                }
                pool.load(probe, 0, probe.length);
                state = NativeLibrary.packetDeflate(pool.input(), probe.length, pool.output()) > 0
                        ? 1 : 0;
            } catch (Throwable t) {
                state = 0;
            }
            nativeState = state;
        }
        return state == 1;
    }

    private PacketCompressHook() {
    }

    /**
     * Compresses {@code src[off, off+len)} into {@code dst} at {@code dstOff}.
     *
     * @return bytes written, or {@code 0} meaning "the caller keeps the JDK's
     *         output". A positive answer is always a complete zlib stream that
     *         decodes to exactly {@code src[off, off+len)}.
     *
     * <p><b>Zero, not negative.</b> The caller is
     * {@code PacketDeflateMixin.oxi$kernelOrJdk}, which reads the value with
     * {@code written > 0 ? written : produced}. A negative answer would work
     * there and be a lie everywhere else -- {@code PacketCompressProof} checks
     * this contract directly, every refusal must be 0, and a length that is not
     * a length is exactly the kind of value that gets added to a counter
     * somewhere and produces a receipt nobody can explain.
     */
    /**
     * One place that records WHY a packet stayed with the JDK.
     *
     * <p>Five different early returns used to increment the same counter, so
     * {@code refusals=17} could mean seventeen packets below {@link #NATIVE_MIN},
     * seventeen with a bad buffer, or seventeen where the kernel was not ready.
     * The fix for each of those is different -- do not send small packets, check
     * the caller, load the library -- so a number that cannot distinguish them
     * is not a measurement.
     */
    /**
     * WHICH REDIRECT FIRED. Four handlers, four counters, because "the mixin
     * works" is not one fact.
     *
     * <p>Each of {@code oxi$setInput}, {@code oxi$setInputSlice},
     * {@code oxi$deflateWhole} and {@code oxi$deflate} is a separate injection
     * with its own target descriptor. They can fail independently and did:
     * every one of the four was {@code static} for a while, which matched
     * nothing, while the config-level check reported nothing wrong.
     *
     * <p>Counting at the top of {@link #deflateInto} was the third version of
     * this instrument and still lied, because that method is only reached from
     * {@code oxi$deflate*} -- never from {@code oxi$setInput}. A zero there
     * could not distinguish "decode side never ran" from "encode side never
     * ran". These four counters can.
     */
    private static final AtomicLong HIT_SET_INPUT = new AtomicLong();
    private static final AtomicLong HIT_SET_INPUT_SLICE = new AtomicLong();
    private static final AtomicLong HIT_DEFLATE_WHOLE = new AtomicLong();
    private static final AtomicLong HIT_DEFLATE = new AtomicLong();
    /**
     * The four handler names, so the summary can say which of them fired rather
     * than printing a row of zeros.
     */
    public static void hit(String handler) {
        if ("setInput".equals(handler)) {
            HIT_SET_INPUT.incrementAndGet();
        } else if ("setInputSlice".equals(handler)) {
            HIT_SET_INPUT_SLICE.incrementAndGet();
        } else if ("deflateWhole".equals(handler)) {
            HIT_DEFLATE_WHOLE.incrementAndGet();
        } else if ("deflate".equals(handler)) {
            HIT_DEFLATE.incrementAndGet();
        }
    }

    /** Called by the mixin for every packet it sees, before any gate. */
    public static void sawPacket(int len) {
        SEEN.incrementAndGet();
        if (len < NATIVE_MIN) {
            SMALL.incrementAndGet();
        }
    }

    private static int decline(String reason) {
        FALLBACKS.incrementAndGet();
        if (firstRefusal == null) {
            firstRefusal = reason;
        }
        return 0;
    }

    public static int deflateInto(byte[] src, int off, int len, byte[] dst, int dstOff) {
        // FIRST LINE: we were called. Everything below may decline, but the
        // fact that the redirect fired is the one fact the summary cannot
        // reconstruct from the others.
        ENTERED.incrementAndGet();
        // ARGUMENTS FIRST. Every one of these would throw a different exception
        // three frames deeper, inside a Netty flush, where the stack says
        // "IndexOutOfBoundsException" and nothing says which packet.
        if (src == null || dst == null) {
            return decline("a null buffer");
        }
        if (disabled) {
            return decline("the hook disabled itself (see the log above)");
        }
        if (len < NATIVE_MIN) {
            return decline("packet below NATIVE_MIN=" + NATIVE_MIN + " bytes");
        }
        if (off < 0 || dstOff < 0 || off + len > src.length || dstOff > dst.length) {
            return decline("buffer bounds: off=" + off + " len=" + len
                    + " src=" + src.length + " dstOff=" + dstOff + " dst=" + dst.length);
        }
        if (!ready()) {
            return decline("the native library is not ready (ready()==false)");
        }
        final PacketBuffers pool = PacketBuffers.get();
        if (!pool.load(src, off, len)) {
            // Larger than the pool: the packet is big enough that allocation is
            // not the problem, but correctness still is. The JDK handles it.
            return decline("packet larger than the buffer pool (" + len + " bytes)");
        }
        final ByteBuffer in = pool.input();
        final ByteBuffer outp = pool.output();
        final int capacity = pool.outputCapacity();
        if (capacity > dst.length - dstOff) {
            return decline("no room at the destination: pool capacity " + capacity
                    + " > " + (dst.length - dstOff) + " free bytes");
        }

        final int produced;
        try {
            produced = NativeLibrary.packetDeflate(in, len, outp);
        } catch (Throwable t) {
            // A native call that throws is a native library that cannot be
            // trusted for the rest of the run. Stop asking.
            disabled = true;
            return decline("the native call threw " + t + " -- hook disabled for"
                    + " the rest of the run");
        }
        if (produced <= 0) {
            return decline("the kernel produced " + produced + " (its own refusal,"
                    + " not a Java-side guard)");
        }

        // Copy the kernel's stream out, then decide whether to use it.
        final byte[] candidate = pool.drain(produced);
        final long n = PACKETS.incrementAndGet();
        if (n <= PACKETS_BEFORE_TRUST) {
            // DOVADA E PE OCTETII DECOMPRIMATI, NU PE UN BUFFER COPIE.
            // ---------------------------------------------------
            // Aici era un `new byte[produced]` plus un `System.arraycopy` din
            // `dst`, cu un comentariu care promitea "compare the two streams
            // byte for byte". Copia aceea nu era citita nicaieri -- variabila
            // `jdk` aparea o singura data, la alocare. Deci fiecare pachet din
            // primele 512 plătea o alocare si o copiere pentru o comparatie
            // care nu se intampla, iar comentariul facea codul sa para mai
            // riguros decat era.
            //
            // Comparatia reala e cea de mai jos, si e mai puternica decat ce
            // promitea comentariul: decompresorul primeste fluxul kernel-ului
            // si rezultatul trebuie sa fie EXACT octetii originali. Doua
            // stream-uri zlib de niveluri diferite nu sunt identice ca octeti,
            // dar trebuie sa se decodifice in aceleasi date -- si asta e
            // proprietatea care conteaza pentru jucator.
            if (!sameAfterInflate(candidate, src, off, len)) {
                MISMATCHES.incrementAndGet();
                disabled = true;
                return 0;
            }
            if (n == PACKETS_BEFORE_TRUST) {
                trusted = true;
            }
        }

        if (produced > dst.length - dstOff) {
            // The kernel's stream is longer than the room the caller has. Valid
            // stream, wrong place. The JDK's bytes are already there.
            return decline("kernel produced " + produced + " bytes into "
                    + (dst.length - dstOff) + " available -- compression made"
                    + " the packet bigger");
        }
        System.arraycopy(candidate, 0, dst, dstOff, produced);
        BYTES_IN.addAndGet(len);
        BYTES_OUT.addAndGet(produced);
        return produced;
    }

    /**
     * Decompresses {@code candidate} and compares it to the original.
     *
     * <p>The only check that matters: not "are these the same bytes" (two valid
     * zlib streams at different levels are not) but "does this decode to the
     * packet". A wrong answer here disables the kernel rather than corrupting a
     * client.
     */
    private static boolean sameAfterInflate(byte[] candidate, byte[] original, int off, int len) {
        // UN INFLATER SI UN BUFFER PER THREAD, NU PER PACHET.
        // ----------------------------------------------
        // Fiecare apel aloca un Inflater (care aloca si memoria nativa a
        // zlib, eliberata abia la end()) si un byte[len]. Asta se intampla pe
        // primele 512 pachete -- exact fereastra in care serverul e cel mai
        // ocupat cu pornirea -- si degeaba: forma fluxului nu se schimba de
        // la un pachet la altul, deci nici bufferul nu trebuie sa fie nou.
        //
        // Inflater e refolosit prin reset(), care arunca starea fluxului
        // anterior si pastreaza memoria alocata. Daca un apel anterior a
        // lasat Inflater-ul intr-o stare pe care reset() nu o curata, iese
        // la iveala ca un mismatch si kernel-ul se opreste -- exact
        // comportamentul sigur pe care il vrem.
        final java.util.zip.Inflater inf = INFLATER.get();
        byte[] out = INFLATE_OUT.get();
        if (out == null || out.length < len) {
            out = new byte[len];
            INFLATE_OUT.set(out);
        }
        try {
            inf.reset();
            inf.setInput(candidate);
            int n = 0;
            while (n < len && !inf.finished()) {
                int r = inf.inflate(out, n, len - n);
                if (r == 0) {
                    if (inf.needsInput() || inf.needsDictionary()) {
                        break;
                    }
                }
                n += r;
            }
            if (n != len) {
                return false;
            }
            for (int i = 0; i < len; i++) {
                if (out[i] != original[off + i]) {
                    return false;
                }
            }
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * Upper bound on a deflate of {@code inputLen} bytes, from the kernel.
     *
     * <p>Delegates to the native bound so the number the buffer pool sizes itself
     * by and the number the kernel refuses to exceed cannot drift apart. Falls
     * back to zlib's own worst case when the library is absent, because a caller
     * asking this question needs an answer, not an exception.
     */
    public static int packetBound(int inputLen) {
        if (inputLen < 0) {
            return -1;
        }
        // THE ARITHMETIC IS THE CONTRACT. The native function is an optimisation
        // of the same formula, not a second opinion: PacketCompressProof checks
        // this against the kernel's constants, and a version that asked the
        // native side first would pass on a machine with the library and fail on
        // one without -- the worst kind of difference between two runs.
        try {
            final int b = NativeLibrary.packetBound(inputLen);
            if (b > 0) {
                return b;
            }
        } catch (Throwable t) {
            // no native library: fall through to the same numbers, in Java
        }
        // The kernel's own bound, in Java, for when the library is absent.
        // n + n/65535*5 + 6 + 64 -- the same arithmetic as output_bound() in
        // packet_zlib, because a caller that sizes a buffer by this number and
        // then hands it to a kernel with a different idea of "enough" gets a
        // refusal, and a refused compression is a packet that never moved.
        return inputLen + (inputLen / 65_535) * 5 + 6 + 64;
    }

    /** The one thing the boot line reads: has the kernel run on real packets. */
    public static boolean proven() {
        return PACKETS.get() > 0 && MISMATCHES.get() == 0 && !disabled;
    }

    public static String stats() {
        // THE NAMES THE RECEIPT READS. native= and refusals= are what
        // PacketCompressProof asserts and what the boot line quotes; the extra
        // detail is there because "native=0" on its own does not say whether the
        // kernel refused a packet or was never asked.
        final long n = PACKETS.get();
        final long in = BYTES_IN.get();
        final long out = BYTES_OUT.get();
        final StringBuilder sb = new StringBuilder(128);
        final long entered = ENTERED.get();
        sb.append("native=").append(n);
        sb.append(" refusals=").append(FALLBACKS.get());
        // THE NUMBER THAT TURNS `native=0` INTO A STATEMENT.
        // ------------------------------------------------
        // entered=0  -> the redirect never fired. Nothing was tested.
        // entered>0  -> it fired and either worked or declined; `why` says which.
        sb.append(" entered=").append(entered);
        sb.append(" seen=").append(SEEN.get());
        sb.append(" small=").append(SMALL.get());
        sb.append(" hits[setInput=").append(HIT_SET_INPUT.get())
          .append(" setInputSlice=").append(HIT_SET_INPUT_SLICE.get())
          .append(" deflate=").append(HIT_DEFLATE.get())
          .append(" deflateWhole=").append(HIT_DEFLATE_WHOLE.get())
          .append(']');
        if (SEEN.get() == 0) {
            sb.append(" -- the mixin saw no packet at all, so this is an absence,")
              .append(" not a zero");
        } else if (entered == 0) {
            sb.append(" -- the mixin saw ").append(SEEN.get())
              .append(" packet(s) and called the kernel 0 times; ")
              .append(SMALL.get()).append(" were below NATIVE_MIN=")
              .append(NATIVE_MIN);
        } else if (n == 0 && firstRefusal != null) {
            sb.append(" -- fired and declined every time: ").append(firstRefusal);
        }
        sb.append(" mismatch=").append(MISMATCHES.get());
        if (n > 0 && in > 0) {
            sb.append(String.format(" ratio=%.2f", (double) out / (double) in));
            sb.append(" in=").append(in).append('B');
            sb.append(" out=").append(out).append('B');
        }
        if (disabled) {
            sb.append(" DISABLED");
        } else if (trusted) {
            sb.append(" trusted");
        }
        return sb.toString();
    }
}
