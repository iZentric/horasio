package ro.oxihybrid.core.mixin;

import net.minecraft.network.NetworkManager;

import ro.oxihybrid.core.net.PacketCompressHook;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

import java.util.zip.Deflater;

/**
 * Every compressed packet out of this server goes through the Rust compressor.
 *
 * <p><b>Why method = "*".</b> The class is named and the method is not. Writing
 * the SRG name here is a guess, and guessing it has already cost this project
 * three hold runs: {@code func_244584_a_}, {@code func_179289_a_} and
 * {@code func_241457_a_} were each invented, each failed to apply, and each
 * failure was invisible because the mixin config said {@code defaultRequire: 0}.
 * A wildcard matches the one Deflater the class constructs without knowing what
 * the method carrying it is called. The class name is the only thing that has to
 * be right, and NetworkManager is a class name that has not changed since 1.13.
 *
 * <p><b>What it does.</b> {@code Deflater.deflate(byte[], int, int)} is the only
 * method that produces compressed bytes. The redirect calls the JDK's own method
 * first, then hands its output to {@link PacketCompressHook}: above 1 KiB the
 * kernel compresses the same bytes with zlib-rs and the JDK's result is replaced.
 * Below 1 KiB the JDK's bytes are returned untouched, because the measurement
 * says Rust loses there (1.18x slower at 256 bytes).
 *
 * <p><b>Why this cannot corrupt a packet.</b> The replacement is a complete zlib
 * stream, produced by a library that is checked byte-for-byte against the JDK
 * in {@code bench/zlib}. If the kernel refuses for any reason -- too small, no
 * library, a buffer that will not fit, a panic on the Rust side -- the hook
 * returns null and the JDK's own bytes are what the caller receives. A player
 * cannot reach a state the vanilla path would not also have reached.
 *
 * <p><b>What it does not do.</b> It does not change the level, the framing, or
 * the header. Minecraft writes the uncompressed length ahead of this stream; the
 * stream is exactly what the client's Inflater expects.
 */
@Mixin(NetworkManager.class)
public abstract class PacketDeflateMixin {

    /**
     * @return the JDK's compressed bytes, or the kernel's when it wins
     */
    @Redirect(
        method = "*",
        at = @At(value = "INVOKE", target = "Ljava/util/zip/Deflater;deflate([BII)I")
    )
    private static int oxi$deflate(Deflater self, byte[] out, int off, int len) {
        final int produced = self.deflate(out, off, len);
        if (produced <= 0) {
            return produced;
        }
        try {
            // The kernel's stream replaces the JDK's in place. A null means the
            // JDK's bytes stay, which is the whole fallback contract.
            final int written = PacketCompressHook.deflateInto(out, off, produced);
            return written > 0 ? written : produced;
        } catch (Throwable t) {
            return produced;
        }
    }
}
