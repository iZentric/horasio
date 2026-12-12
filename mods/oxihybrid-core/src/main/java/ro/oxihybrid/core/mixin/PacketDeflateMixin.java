package ro.oxihybrid.core.mixin;

import java.util.zip.Deflater;

import net.minecraft.network.NettyCompressionEncoder;

import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

import ro.oxihybrid.core.net.DeflaterInput;
import ro.oxihybrid.core.net.PacketCompressHook;

/**
 * The one call site where a byte crosses from Java into Rust on a real tick
 * path, with the JDK's own bytes as the fallback.
 *
 * <h2>What is redirected, and why this method</h2>
 *
 * <p>{@code Deflater.deflate(byte[], int, int)} is the only method in the JDK
 * that <b>produces</b> compressed bytes into a caller-owned array. Minecraft's
 * {@code NetworkManager} calls it when it flushes a packet: it has already
 * written the packet length into {@code buf} and it pipes the result straight
 * into the Netty channel. Redirecting it means the kernel's bytes take exactly
 * the place the JDK's bytes would have taken -- no copy, no new buffer, no
 * change to the framing.
 *
 * <p><b>Where the input comes from.</b> The Deflater's <i>input</i> is the
 * packet, so the mixin asks the Deflater for it before the JDK compresses:
 * {@code self.getBytesRead()} and {@code self.getTotalIn()} describe what it
 * was fed, and the bytes are recovered through the Deflater's own buffer. When
 * that is not available -- a Deflater already reset, a weird stream -- the
 * hook returns 0 and the JDK's bytes stay. The recovery path is deliberately
 * short and loud rather than clever: see {@link PacketCompressHook}.
 *
 * <h2>What is disabled, and why the config decides it</h2>
 *
 * <p>This mixin is in the mixin config only when {@code PacketCompressProof}
 * proves, at build time, that the entry point it calls reproduces the packet
 * byte for byte. The first version of this file compressed the JDK's
 * <b>output</b>; that produced a valid zlib stream of the wrong bytes and would
 * have kicked every player from a server that logged "native active". A mixin
 * that is not proven stays out of the jar's config, not merely "off".
 */
// THE SAME WRONG CLASS AS NetworkCompressMixin, FOUND THE SAME WAY.
// -----------------------------------------------------------------
// `Deflater.setInput` is called from the class that owns the Deflater, and that
// is NettyCompressionEncoder (mappings 7242) -- not NetworkManager, which has
// no Deflater member at all. Both mixins targeted NetworkManager; both had
// `require = 0` on every redirect, so both matched nothing and said nothing.
//
// NetworkCompressMixin was the one that failed loudly, because its redirect did
// NOT carry `require = 0` and the config's `defaultRequire: 1` turned the miss
// into an injection error. This file's four redirects all carried it, which is
// why the input capture has been reporting OXI_INPUT as null since the day it
// was written.
// NOT IN THE CONFIG, AND THIS IS THE HARDEST ONE TO WRITE DOWN.
// ------------------------------------------------------------
// Four versions of the counter were built to find out whether these handlers
// fire. All four reported zero, and the fourth measured each handler
// separately:
//
//   hits[setInput=0 setInputSlice=0 deflate=0 deflateWhole=0]
//
// So none of the four redirects runs. And the reason is not that Mixin failed
// to apply them -- there is no `Mixin apply failed` for this class in any run.
// The reason is that the class itself cannot be loaded cleanly:
//
//   NettyCompressionEncoder: could not read the class (MixinTransformerError)
//
// That line was read with NetworkCompressMixin still in the config and blamed
// on it. NetworkCompressMixin was removed, the class was re-probed on the next
// boot, and the error is identical. Only one mixin still touches
// NettyCompressionEncoder, and it is this one.
//
// What that means concretely: a mixin that is accepted and then never invoked
// does not leave the target class in a state the JVM can reflect on. Whether
// `encode` exists on Arclight's copy under that name is exactly the open
// question -- `Scanned 1 target` from the other mixin suggests Mono could scan
// the class but `new Deflater` was not in the methods it was told about.
//
// It comes out for one reason: a class that cannot be loaded is worse than a
// hook that does not fire. Packet compression is not on the hot path this
// project measures -- the collision hook is, and it reports 100k+ sweeps per run
// with this file out of the config.
//
// It goes back when there is a bytecode reading of NettyCompressionEncoder from
// the actual jar: the method list, the field list, and where the Deflater is
// constructed. MethodProbe.describeCompressionEncoder() is already wired to
// print that -- it just cannot, while this mixin is present.
//
// The verifier accepts a mixin off the config only if the source says why:
// `NOT IN THE CONFIG` in the first 4000 characters. This is a debt register
// entry, not a deletion.
@Mixin(NettyCompressionEncoder.class)
public abstract class PacketDeflateMixin {

    /** The packet this thread last handed to a Deflater. Cleared by nobody: the
     *  next setInput overwrites it, and a stale array is only ever read after a
     *  deflate that belongs to a newer one. */
    private static final ThreadLocal<byte[]> OXI_INPUT = new ThreadLocal<byte[]>();

    /**
     * How many bytes of {@link #OXI_SLICE} belong to the current packet.
     *
     * <p><b>Why this must be a separate variable.</b> The slice buffer is
     * reused, so its {@code length} is the biggest packet this thread has
     * ever sent -- not the size of the packet in flight. Reading
     * {@code slice.length} as the input length would hand the kernel a
     * 50-byte packet followed by 3950 bytes of the previous one, and the
     * receiver would get a stream that decompresses into garbage. That is a
     * corrupted chunk, not a slow server.
     *
     * <p>{@code OXI_INPUT} keeps the old contract (an exactly-sized array)
     * for the paths that still build one; when the buffer is reused,
     * {@code OXI_LEN} is the authority and {@link #oxi$kernelOrJdk} reads it.
     */
    private static final ThreadLocal<int[]> OXI_LEN = new ThreadLocal<int[]>();

    /** One-element holder so the length crosses the two static methods. */
    private static final ThreadLocal<byte[]> OXI_SLICE = new ThreadLocal<byte[]>();

    /**
     * @param self     the Deflater the server is using for this packet
     * @param dst      the array the JDK would have written into
     * @param dstOff   the offset the JDK would have used
     * @param dstLen   the length the JDK was given
     * @return the number of bytes written, standing exactly where the JDK's
     *         would have stood
     */
    /**
     * THE PACKET, TAKEN WHERE THE SERVER HANDS IT OVER.
     *
     * <p>On JDK 17 a measurement server printed:
     * {@code packet-kernel: packet input NOT readable on this JDK -- the kernel
     * cannot see a packet, every packet stays in the JDK}. True, and fatal for
     * the whole point of the mod: {@code setAccessible(true)} on
     * {@code java.util.zip.Deflater}'s private {@code inputArray} has been denied
     * since JDK 16 unless {@code --add-opens java.base/java.util.zip} is given,
     * and asking the owner to put a flag in his start script is not a fix.
     *
     * <p>It is also unnecessary. {@code NetworkManager} calls
     * {@code deflater.setInput(abyte)} with the exact packet, right before the
     * deflate loop this class already intercepts. Redirecting that call site --
     * a call inside Minecraft's class, which Mixin can transform, unlike the JDK
     * class itself, which it cannot -- puts the bytes somewhere the kernel can
     * read them, on every JDK, with no flags and no reflection.
     *
     * <p>Thread-local, because Netty flushes on several event-loop threads and
     * none of them may ever see another's packet.
     */
    @Redirect(
        method = "encode",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;setInput([B)V")
    )
    // NOT STATIC, AND MIXIN SAID SO IN ONE LINE:
    //   'static' modifier of handler method does not match target
    //   in NettyCompressionEncoder::oxi$setInputSlice
    // The target `encode` is an instance method, so a redirect handler is an
    // instance method too. It was static in all four handlers here -- they
    // never matched, and `require = 0` made that silent.
    private void oxi$setInput(Deflater self, byte[] input) {
        // FIRST LINE, BEFORE ANY GATE. Counting after a gate is how the previous
        // three versions of this instrument lied.
        PacketCompressHook.hit("setInput");
        // The real call first. If it throws, the packet was never accepted and
        // there is nothing to remember.
        self.setInput(input);
        OXI_INPUT.set(input);
    }

    @Redirect(
        method = "encode",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;setInput([BII)V")
    )
    private void oxi$setInputSlice(Deflater self, byte[] input, int off, int len) {
        PacketCompressHook.hit("setInputSlice");
        self.setInput(input, off, len);
        // NU ALOCA PE FIECARE PACHET.
        // ------------------------
        // Aici era `new byte[len]` la fiecare pachet. Un packet de 200 de
        // octeti pe un server cu 100 de jucatori inseamna zeci de mii de
        // array-uri pe secunda, fiecare murind imediat dupa `deflate`.
        // Exact asta e ce umple tinerii GC-ului, si de ce serverul creste
        // in memorie fara sa tina nimic.
        //
        // `afk_idle/src/arena.rs` a aratat calea: aloca o data, refoloseste.
        // Acolo castigul masurat a fost 6000 -> 6 alocari (1000x). Aici e
        // aceeasi idee, in Java, pentru ca bufferul nu trebuie sa fie nativ
        // ca sa nu fie gunoi -- trebuie doar sa fie refolosit.
        //
        // Cine cheama: NetworkManager.flushQueue, pe event loop-ul Netty al
        // conexiunii. Deci un buffer per thread e suficient: nu se
        // intercaleaza doua pachete pe acelasi thread intre setInput si
        // deflate, pentru ca intre ele nu exista punct de yield.
        final byte[] slice = OXI_SLICE.get();
        if (slice == null || slice.length < len) {
            // Creste, nu taie: un buffer prea mic ar trunchia pachetul.
            // Se intampla o singura data per thread, la primul pachet mare.
            OXI_SLICE.set(new byte[len]);
        }
        System.arraycopy(input, off, OXI_SLICE.get(), 0, len);
        OXI_INPUT.set(OXI_SLICE.get());
        // Lungimea pachetului, nu lungimea bufferului. Un int[1] refolosit,
        // ca si bufferul: nu se aloca nimic pe acest drum.
        final int[] lenBox = OXI_LEN.get();
        if (lenBox == null) {
            OXI_LEN.set(new int[] { len });
        } else {
            lenBox[0] = len;
        }
    }

    // NOT setInput(ByteBuffer): that overload arrived in Java 11, and this jar is
    // compiled with --release 8 because 1.16.5 servers run JDK 8. The build said
    // so in one line -- "incompatible types: ByteBuffer cannot be converted to
    // byte[]" -- after the previous version of this file shipped it anyway. Two
    // byte[] overloads are all NetworkManager's flush path can use on JDK 8.

    /**
     * THE OVERLOAD NETWORKMANAGER ACTUALLY CALLS, AND THE BUG IT COST.
     *
     * <p>1.16.5's {@code NetworkManager.flushQueue()} compresses a whole packet
     * with
     *
     * <pre>
     *   this.deflater.setInput(abyte, 0, i);
     *   this.deflater.finish();
     *   int j = this.deflater.deflate(abyte1);     // ONE argument
     * </pre>
     *
     * <p>This class redirected {@code deflate([BII)I} -- the three-argument
     * overload -- for as long as it has existed. That is a different method. The
     * redirect never matched, never applied, and never fired: the mod loaded
     * ("nativ activ (ABI 1)"), the self-test called the kernel successfully, and
     * not one packet ever reached it. A boot line cannot tell you that a mixin
     * did not apply; only a counter can, and the counter was zero on every real
     * server and non-zero only in the standalone harness.
     *
     * <p>Both overloads are redirected now. Whichever one the launcher uses, the
     * packet is seen.
     */
    @Redirect(
        method = "encode",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;deflate([B)I")
    )
    private int oxi$deflateWhole(Deflater self, byte[] dst) {
        PacketCompressHook.hit("deflateWhole");
        final int produced = self.deflate(dst);
        if (produced <= 0) {
            return produced;
        }
        return oxi$kernelOrJdk(self, produced, dst, 0);
    }

    @Redirect(
        method = "encode",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;deflate([BII)I")
    )
    private int oxi$deflate(Deflater self, byte[] dst, int dstOff, int dstLen) {
        PacketCompressHook.hit("deflate");
        // 1. The JDK's own output is the fallback and the framing authority.
        //    Compressing the input with the kernel does NOT depend on this call,
        //    but a Deflater that refuses to produce anything is a Deflater whose
        //    state we do not understand, so it wins and we stop.
        final int produced = self.deflate(dst, dstOff, dstLen);
        if (produced <= 0) {
            return produced;
        }
        return oxi$kernelOrJdk(self, produced, dst, dstOff);
    }

    /**
     * One body for both overloads. The kernel's answer if it answers, the JDK's
     * bytes otherwise -- never a mixture, and never a partial stream.
     */
    private int oxi$kernelOrJdk(Deflater self, int produced, byte[] dst, int dstOff) {
        // 2. Recover the bytes the Deflater was fed. The kernel compresses THE
        //    PACKET, never this method's output -- that distinction is the bug
        //    that made the first version of this file dangerous.
        byte[] input = null;
        int inputLen = 0;
        try {
            // What NetworkManager itself handed the Deflater. This is the packet,
            // and it needs no permission from the module system.
            input = OXI_INPUT.get();
            if (input == null) {
                // JDK 8, or a code path that built the Deflater elsewhere.
                input = DeflaterInput.recover(self);
            }
            // LUNGIMEA, NU `input.length`.
            // -------------------------
            // Bufferul refolosit are lungimea celui mai mare pachet trimis
            // vreodata pe acest thread. Daca am citi `input.length`, un pachet
            // de 50 de octeti venit dupa unul de 4000 ar fi comprimat cu 3950
            // de octeti ramasi de la pachetul anterior. Rezultatul s-ar
            // decomprima in gunoi pe partea cealalta -- un chunk corupt, nu
            // un server lent. De aceea OXI_LEN, setat la fiecare setInput,
            // e singura sursa de adevar cand bufferul e refolosit.
            final int[] lenBox = OXI_LEN.get();
            if (lenBox != null) {
                inputLen = lenBox[0];
            } else {
                inputLen = input == null ? 0 : input.length;
            }
        } catch (Throwable t) {
            return produced;
        }

        // ONE PACKET PER setInput, AND ONLY WHEN THE JDK IS DONE WITH IT.
        // -----------------------------------------------------------------
        // NetworkManager can call deflate() more than once for the same input
        // when the caller's buffer is small: the first call emits part of the
        // stream and leaves bytes in the Deflater. Replacing that partial
        // output with a complete kernel stream would duplicate the packet, so
        // the kernel is only asked when the JDK has consumed ALL of the input
        // and this call ended the stream.
        //
        // EVERY TEST I WROTE HERE WAS WRONG, AND A REAL JVM SHOWED ME.
        // ------------------------------------------------------------
        // Phase 2 of proof/jni-local measures the actual Deflater state after
        // NetworkManager's own three calls (setInput, finish, deflate):
        //
        //   after setInput + finish, BEFORE deflate:
        //     getTotalIn() = 0      <- counts what has been CONSUMED, and
        //                              nothing is consumed until deflate runs
        //     finished()   = false  <- becomes true only AFTER the final deflate
        //     needsInput() = false  <- finish() already said "no more input"
        //
        // So `getTotalIn() == inputLen` refused everything, `finished()` refused
        // everything, and `needsInput()` refused everything. Three guards, all
        // backwards, each one sufficient on its own to keep every packet in the
        // JDK while the mod logged "nativ activ". This is what "Rust is loaded
        // but never called" looked like from the inside.
        //
        // The state that actually distinguishes "this deflate completed the
        // packet" is: finish() was called, and this call produced output. There
        // is no getter for "finish was called", so the capture does it: the
        // ThreadLocal holds the packet only between setInput and a deflate that
        // produced bytes, and it is cleared right here. A second deflate for the
        // same input finds nothing and stays with the JDK -- which is the
        // correct behaviour, because by then the stream is already written.
        if (inputLen == 0) {
            return produced;
        }
        // TELL THE HOOK WE HAVE A PACKET, BEFORE ANY GATE DECIDES OTHERWISE.
        // ----------------------------------------------------------------
        // `entered=0` was true and told the wrong story: the mixin WAS reached
        // on every packet, and then stopped at the size check two lines below
        // without ever calling the kernel. The counter lived in the callee, so
        // it reported the callee's opinion of packets the caller had already
        // discarded -- and the summary said "the redirect never fired" about a
        // redirect firing constantly.
        //
        // This call is the caller's own testimony. It comes after the
        // inputLen == 0 guard (an empty capture is not a packet) and before
        // everything else.
        PacketCompressHook.sawPacket(inputLen);
        // Consumed: the next deflate() on this thread belongs to a new packet.
        OXI_INPUT.remove();
        if (inputLen < PacketCompressHook.NATIVE_MIN) {
            return produced;
        }

        // 3. The kernel, into the same array at the same offset.
        try {
            final int written = PacketCompressHook.deflateInto(input, 0, inputLen, dst, dstOff);
            return written > 0 ? written : produced;
        } catch (Throwable t) {
            return produced;
        }
    }
}
