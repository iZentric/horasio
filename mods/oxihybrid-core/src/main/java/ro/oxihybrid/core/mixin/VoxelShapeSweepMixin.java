package ro.oxihybrid.core.mixin;

import net.minecraft.entity.Entity;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.shapes.ISelectionContext;
import net.minecraft.util.math.shapes.VoxelShape;
import net.minecraft.util.math.shapes.VoxelShapes;
import net.minecraft.world.IBlockReader;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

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
@Mixin(VoxelShapes.class)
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
    @Inject(method = "func_241457_a_", at = @At("HEAD"))
    private static void oxi$countSweep(IBlockReader world, Entity entity, AxisAlignedBB box,
                                       ISelectionContext context,
                                       CallbackInfoReturnable<VoxelShape> cir) {
        // The box volume in blocks is an upper bound on the shapes the sweep will
        // consider. An over-estimate only means the hook reports "the kernel
        // would have been asked" for a sweep Java handles fine; that is the safe
        // direction for a counter.
        final double volume = (box.maxX - box.minX) * (box.maxY - box.minY)
                * (box.maxZ - box.minZ);
        final int approx = (int) Math.min(Integer.MAX_VALUE, Math.max(1, Math.round(volume)));
        try {
            EntityBoxHook.observeSweep(approx);
        } catch (Throwable t) {
            // A COUNTER MAY NOT KILL A SERVER.
            // This mixin sits at the head of a method that every collision in the
            // world goes through. If anything in the hook throws -- a linkage
            // error from a class that did not make it into the jar, an OOM, a
            // missing native -- the throwable unwinds out of the sweep and into
            // Main, and the server dies before Done. That is a counter taking the
            // world down with it. Swallow it; the counter is the only thing lost.
            return;
        }
    }
}
