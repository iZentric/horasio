package ro.oxihybrid.core.mixin;

import net.minecraft.network.NetworkManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

import java.util.zip.Deflater;

import ro.oxihybrid.core.hook.CompressLevelHook;

/**
 * The Deflater every outgoing packet goes through, built at compression level 1.
 *
 * <p><b>The measurement this comes from.</b> PacketFixer (CurseForge, server
 * side, 1.21) does exactly this: "Compression tuning: forces the Deflater to
 * level 1 via reflection (faster, slightly larger packets)". Velocity ships the
 * same knob as {@code compression-level}. The trade is known and one-directional:
 * zlib level 1 is several times cheaper in CPU than the default level 6, and the
 * packet gets a few percent bigger. On a server whose bottleneck is one tick
 * thread, that is CPU bought at the price of bandwidth.
 *
 * <p><b>Why this and not the Rust kernel, yet.</b> {@code packet_zlib} is the
 * faster compressor and it is proved byte-identical, but wiring it needs the JDK
 * Deflater object itself, which means a mixin that hands a pooled native buffer
 * INTO the Netty pipeline instead of a new byte[]. That is a change to a class
 * that already has a header and a length prefix written around its output, and
 * getting it wrong corrupts the stream. Level 1 is the same win taken with one
 * constructor argument and no byte ever leaving Java's own Deflater -- it cannot
 * produce a packet the vanilla client cannot read, because the JDK produced it.
 *
 * <p><b>What this file must NOT do.</b> It must not return a different Deflater
 * than the one it replaced unless it is deliberately configured. An earlier
 * version of this file redirected the constructor to a fresh {@code new
 * Deflater()} with the same defaults, which is a no-op dressed as an
 * optimisation; it was deleted before it shipped. This one changes exactly one
 * argument and says so.
 */
@Mixin(NetworkManager.class)
public abstract class NetworkCompressMixin {

    /**
     * @param level the argument the vanilla code passed (6, the zlib default)
     * @return a Deflater at level 1 when this is a server-side compression
     *         stream; otherwise whatever the caller asked for
     */
    /**
     * TARGETS EVERY METHOD, BECAUSE THE ONE IT NAMED DOES NOT EXIST HERE.
     *
     * <p>The previous target was {@code func_244584_a_}, which a 1.16.5 mapping
     * file calls the packet cipher setup. CatServer ships its own patched
     * classes and that name is not among them: the redirect matched nothing, and
     * with {@code defaultRequire: 0} it matched nothing in silence. Meanwhile
     * {@code VoxelShapeSweepMixin} -- which names a method that does exist --
     * has been counting collisions on this same server all along.
     *
     * <p>{@code method = "*"} keeps the same redirect but applies it in every
     * method of the class, so whichever method constructs the Deflater is
     * covered. That is not a broad change to behaviour: the hook returns the
     * level the caller asked for unless it is a server-side compression stream,
     * and it catches every Throwable so a failure here can only ever reproduce
     * vanilla.
     */
    @Redirect(
        method = "*",
        at = @At(value = "NEW", target = "java/util/zip/Deflater")
    )
    private static Deflater oxi$levelOne(int level, boolean nowrap) {
        try {
            return CompressLevelHook.deflater(level, nowrap);
        } catch (Throwable t) {
            // A redirect that throws kills the connection that was being set up.
            // The vanilla object is always a correct answer.
            return new Deflater(level, nowrap);
        }
    }
}
