package ro.oxihybrid.core.mixin;

import java.util.zip.Deflater;

import net.minecraft.network.NetworkManager;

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
@Mixin(NetworkManager.class)
public abstract class PacketDeflateMixin {

    /** The packet this thread last handed to a Deflater. Cleared by nobody: the
     *  next setInput overwrites it, and a stale array is only ever read after a
     *  deflate that belongs to a newer one. */
    private static final ThreadLocal<byte[]> OXI_INPUT = new ThreadLocal<byte[]>();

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
        method = "*",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;setInput([B)V")
    )
    private static void oxi$setInput(Deflater self, byte[] input) {
        // The real call first. If it throws, the packet was never accepted and
        // there is nothing to remember.
        self.setInput(input);
        OXI_INPUT.set(input);
    }

    @Redirect(
        method = "*",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;setInput([BII)V")
    )
    private static void oxi$setInputSlice(Deflater self, byte[] input, int off, int len) {
        self.setInput(input, off, len);
        // Copy the slice: the kernel compresses `len` bytes starting at `off`,
        // and holding the caller's array past the call is not ours to assume.
        final byte[] slice = new byte[len];
        System.arraycopy(input, off, slice, 0, len);
        OXI_INPUT.set(slice);
    }

    @Redirect(
        method = "*",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;setInput(Ljava/nio/ByteBuffer;)V")
    )
    private static void oxi$setInputBuffer(Deflater self, java.nio.ByteBuffer input) {
        self.setInput(input);
        // Duplicate so reading it here does not move the Deflater's position.
        final java.nio.ByteBuffer d = input.duplicate();
        final byte[] b = new byte[d.remaining()];
        d.get(b);
        OXI_INPUT.set(b);
    }

    @Redirect(
        method = "*",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;deflate([BII)I")
    )
    private static int oxi$deflate(Deflater self, byte[] dst, int dstOff, int dstLen) {
        // 1. The JDK's own output is the fallback and the framing authority.
        //    Compressing the input with the kernel does NOT depend on this call,
        //    but a Deflater that refuses to produce anything is a Deflater whose
        //    state we do not understand, so it wins and we stop.
        final int produced = self.deflate(dst, dstOff, dstLen);
        if (produced <= 0) {
            return produced;
        }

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
            inputLen = input == null ? 0 : input.length;
        } catch (Throwable t) {
            return produced;
        }

        // ONE PACKET PER setInput, AND ONLY WHEN THE JDK IS DONE WITH IT.
        // -----------------------------------------------------------------
        // NetworkManager can call deflate() more than once for the same input
        // when the caller's buffer is small: the first call emits part of the
        // stream and leaves bytes in the Deflater. Replacing that partial
        // output with a complete kernel stream would duplicate the packet, so
        // the kernel is only asked when the JDK has consumed every input byte
        // and has nothing left to say (needsInput() == true). Anything else is
        // the JDK's own bytes, unchanged.
        if (!self.needsInput() || self.getBytesRead() != inputLen) {
            return produced;
        }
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
