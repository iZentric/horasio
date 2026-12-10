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

    /**
     * @param self     the Deflater the server is using for this packet
     * @param dst      the array the JDK would have written into
     * @param dstOff   the offset the JDK would have used
     * @param dstLen   the length the JDK was given
     * @return the number of bytes written, standing exactly where the JDK's
     *         would have stood
     */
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
            input = DeflaterInput.recover(self);
            inputLen = input == null ? 0 : input.length;
        } catch (Throwable t) {
            return produced;
        }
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
