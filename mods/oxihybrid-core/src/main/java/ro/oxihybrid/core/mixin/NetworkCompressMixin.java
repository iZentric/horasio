package ro.oxihybrid.core.mixin;

import net.minecraft.network.NettyCompressionEncoder;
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
// NOT IN THE CONFIG ANY MORE, AND THE REASON IS MEASURED, NOT PREFERRED.
// ---------------------------------------------------------------------
// This mixin redirects `new Deflater` inside NettyCompressionEncoder, and Mixin
// said it could not find it:
//
//   Redirector oxi$levelOne ... failed injection check, (0/1) succeeded.
//   Scanned 1 target(s).
//
// The cost of leaving it in is not "a hook that does not work". It is worse:
// MethodProbe asked the running JVM what that class looks like, and got
//
//   NettyCompressionEncoder: could not read the class (MixinTransformerError)
//
// A mixin whose injection fails leaves the class in a state that cannot even be
// reflected on. PacketDeflateMixin targets `encode` on that same class, and its
// counter reports `seen=0` on a server with connected players and compression
// announced seven times per run. The failing mixin is not sitting harmlessly
// beside the working one -- it is why the other one sees nothing.
//
// What it would have done if it had applied: CompressLevelHook.enabled is
// `false` by design, so `oxi$levelOne` returns the JDK Deflater unchanged. The
// redirect changes no byte. It costs a class and returns nothing.
//
// So it is out of mixins.json, the file stays, and it goes back when there is a
// bytecode reading that says where the Deflater is actually built -- not a third
// mapping guess. PacketDeflateMixin, which needs the class to be healthy, stays
// in and is the thing this removal is meant to unblock.
//
// The verifier accepts a mixin off the config only if its source says why:
// `NOT IN THE CONFIG` in the first 4000 characters, same as unwired-native.txt.
// A debt register, not a permission.
@Mixin(NettyCompressionEncoder.class)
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
    // THE CLASS WAS WRONG, AND `require` WAS ABSENT, SO IT FAILED LOUDLY.
    // -------------------------------------------------------------------
    // This redirected `new Deflater(...)` inside NetworkManager. NetworkManager
    // does not construct a Deflater: it holds the channel and installs
    // pipelines. The Deflater lives in NettyCompressionEncoder -- mappings
    // 7242, `nc net/minecraft/network/NettyCompressionEncoder`, methods
    // `a (I)V func_179299_a` (setThreshold, which builds it) and `encode`.
    //
    // So the redirect scanned 40 methods of the wrong class and found zero
    // `NEW Deflater` instructions, and `defaultRequire: 1` from the config
    // turned that into a hard injection failure on every boot:
    //
    //   Redirector oxi$levelOne(IZ)Ljava/util/zip/Deflater; in
    //   NetworkCompressMixin failed injection check, (0/1) succeeded.
    //   Scanned 40 target(s). Using refmap oxihybrid-core.refmap.json
    //
    // `require = 0` would have hidden it, and that is the opposite of what this
    // project wants: a hook that does not apply must be visible. So the fix is
    // the right class, and the card that reports `Deflater(s) at level 1` is
    // how a future move of this constructor shows up as a number.
    // THE CONSTRUCTOR DOES NOT BUILD THE DEFLATER. `setThreshold` DOES.
    // ---------------------------------------------------------------
    // With `method = "*"` Mixin reported:
    //
    //   @Redirect ctor invocation was not found in
    //   net/minecraft/network/NettyCompressionEncoder::<init>(I)V
    //
    // It had found the class and the constructor -- and no `new Deflater` in
    // it. The Deflater is built in `func_179299_a(I)V` (mappings line 7246),
    // the only method on the class that takes an argument -- a threshold
    // change reallocates the compressor, so that is where the redirect belongs.
    //
    // THE NAME HERE IS THE SRG ONE, `func_179299_a`, AND THAT IS DELIBERATE.
    // The mappings file maps obfuscated `a` to SRG `func_179299_a`; it does not
    // carry the readable name `setThreshold`, which lives in the MCP names file
    // that is not in this repository. Writing `setThreshold` here was a guess,
    // and the boot named it:
    //
    //   @Redirect annotation on oxi$levelOne could not find any targets
    //   matching 'setThreshold' in NettyCompressionEncoder
    //
    // When only one side of a mapping is in the tree, use that side.
    //
    // `require = 0` STAYS OFF ON PURPOSE. A target that moves must fail the
    // boot and name itself, which is exactly what happened twice today and is
    // the only reason either mistake was found.
    @Redirect(
        method = "func_179299_a",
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
