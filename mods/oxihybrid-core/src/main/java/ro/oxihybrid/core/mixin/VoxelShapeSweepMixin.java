package ro.oxihybrid.core.mixin;

import net.minecraft.util.math.shapes.VoxelShape;
import net.minecraft.util.math.shapes.VoxelShapeSpliterator;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.function.Consumer;

import ro.oxihybrid.core.hook.EntityBoxHook;

/**
 * The first real consumer of a Rust kernel, in the smallest honest form.
 *
 * <p><b>What the profile said.</b> {@code VoxelShapeSpliterator} is 1.38% of
 * tick self time -- the sweep that walks every block in an entity's bounding
 * box. It is the only hot spot in the top ten where a kernel already exists and
 * is proven: {@code spatial_hash} has parity against a brute-force oracle and
 * 819 unseen holdout cases.
 *
 * <p><b>Why a mixin and not a patch.</b> The client must run the original Forge
 * mods unmodified. A mixin lives in OUR jar, applies at class-load time, and
 * changes only what runs on the dedicated server. Nothing reaches the client and
 * nothing on the client changes. That is the rule in HANDOFF.md, and this is the
 * first file that exercises it.
 *
 * <p><b>What this version does, exactly, and no more.</b> It counts. On every
 * collision sweep it asks {@link ro.oxihybrid.core.hook.EntityBoxHook} whether
 * the batch was big enough that the kernel would have been used, and records the
 * answer. It never replaces the result.
 *
 * <p>That is deliberate and it is not laziness dressed up. Replacing
 * {@code VoxelShapes.merge}'s output requires reproducing Minecraft's shape union
 * bit for bit, including the {@code VoxelShape} cache and the {@code ISelectionContext}
 * rules for what counts as solid. The kernel we have computes entity pairs, not
 * block shapes. Shipping it into the sweep without that piece would be a
 * collision bug that shows up as a player falling through a floor, and the
 * project's own rule is that a wrong optimisation is worse than none.
 *
 * <p>So this file answers the question that comes first: <b>is the mixin actually
 * applied on the real server?</b> The hook's counter is the answer, printed by
 * {@code /oxi} and in the shutdown line. A mixin that never applies and a mixin
 * that applies are indistinguishable from the outside, and this project has
 * already spent a day on exactly that class of invisibility -- five native
 * methods that were unreachable while the log said the native path was active.
 *
 * <p><b>Status: written, never loaded by a JVM.</b> No Forge toolchain exists in
 * this environment. {@code bench/verify_mixin_sources.py} compiles it against
 * stubs that mirror the real signatures, which proves it parses and that the
 * types line up -- not that it runs. The first boot with this jar is the test,
 * and the counter is how that test is read.
 */
@Mixin(VoxelShapeSpliterator.class)
public abstract class VoxelShapeSweepMixin {

    /**
     * Count one sweep, at the head of the method, without changing its result.
     *
     * <p>{@code func_241457_a_} is the MCP name of the static sweep helper in
     * 1.16.5. {@code require = 0} would hide a rename; the default is what makes
     * Forge log "mixin failed to apply" instead, which is a failure that can be
     * seen. A mixin that silently does nothing is the bug this class exists to
     * make impossible to miss.
     */
    // THE DESCRIPTOR MIXIN ASKED FOR, WRITTEN OUT.
    // -------------------------------------------
    // The previous version was `private boolean oxi$countSweep(Consumer)`, and
    // Mixin said exactly why it was wrong:
    //
    //   Invalid descriptor on VoxelShapeSweepMixin->@Inject::oxi$countSweep
    //   (Ljava/util/function/Consumer;)Z! Expected
    //   (Ljava/util/function/Consumer;CallbackInfoReturnable;)V
    //   but found (Ljava/util/function/Consumer;)Z
    //
    // An @Inject handler takes the target's parameters, then a CallbackInfo (or
    // CallbackInfoReturnable when the target returns something), and returns
    // void. It is an INSTANCE method unless the target is static; tryAdvance
    // is not, so `static` was the second mismatch on the same line:
    //
    //   'static' modifier of handler method does not match target
    //
    // The boolean the target returns is untouched: this handler never calls
    // cir.setReturnValue(), so tryAdvance returns whatever it would have.
    @Inject(method = "tryAdvance", at = @At("HEAD"))
    private void oxi$countSweep(Consumer<VoxelShape> action,
                                CallbackInfoReturnable<Boolean> cir) {
        // SAMPLED, BECAUSE THE FIRST VERSION COST 2.5x THE TICK.
        // ----------------------------------------------------
        // This method is at the head of every collision sweep in the world, and
        // the first version did this on EVERY call: six subtractions, three
        // multiplications, Math.round, two clamps, a try/catch and a static call
        // into the hook. Measured on CatServer against the stock jar: tick_p50
        // 0.053 ms -> 0.134 ms. A counter made the server two and a half times
        // slower and optimised nothing. That is the number to remember.
        //
        // The counter does not need every sweep. It needs to know whether sweeps
        // happen and how big they are, and one in 256 answers that with the same
        // conclusion and a cost the JIT can fold into an increment and a branch.
        // The mask is a power of two so there is no division; the counter is a
        // plain static long, written by one server thread.
        if ((++oxi$sweeps & 0xFF) != 0) {
            return;
        }
        try {
            EntityBoxHook.observeSweep(EntityBoxHook.SAMPLED_ONE);
        } catch (Throwable t) {
            // A COUNTER MAY NOT KILL A SERVER. Kept from the first version: this
            // sits where every collision in the world goes through.
        }
    }

    /** Incremented on every sweep, read by the 1-in-256 sampler above. */
    private static long oxi$sweeps;
}
