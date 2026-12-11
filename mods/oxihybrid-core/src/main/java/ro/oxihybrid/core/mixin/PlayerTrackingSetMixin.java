package ro.oxihybrid.core.mixin;

import it.unimi.dsi.fastutil.objects.ObjectOpenHashSet;
import java.util.Set;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.ServerPlayerEntity;
import net.minecraft.world.server.ChunkManager;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Replace the per-entity tracker set with a layout that does not box.
 *
 * <h2>Where this comes from</h2>
 *
 * Ported from Lithium, {@code alloc/entity_tracker/EntityTrackerMixin}, read
 * from {@code 1.16.x/stable} on 2026-12-11. The whole upstream patch is the
 * five-line constructor inject below; that is not a shortcut, it is the entire
 * fix.
 *
 * <h2>Why {@code HashSet} costs more than it looks</h2>
 *
 * Minecraft creates one {@code EntityTracker} per tracked entity, and each one
 * holds the set of players that can see that entity. On a server with mobs,
 * items and players, that is thousands of sets, and every set is a
 * {@code HashMap} underneath: an array of nodes, where each node is an object
 * with a hash, a key, a value and a next pointer.
 *
 * <p>{@code ObjectOpenHashSet} keeps the same elements in a flat array and
 * probes it. Fewer objects per set, one cache line per lookup instead of a
 * pointer chase, and <b>nothing else in the server can tell the difference</b>
 * because it is still a {@code Set<ServerPlayerEntity>}.
 *
 * <p>This is the class of change the project is built on: not a faster
 * algorithm, a better layout. The measured win in Lithium's own benchmarks for
 * this patch is small per call and large in aggregate, because it is paid on
 * every entity move, every tick.
 *
 * <h2>Why an inject at RETURN instead of a field initialiser</h2>
 *
 * The vanilla constructor assigns the field itself, so a mixin that only
 * initialised it would be overwritten. Injecting at {@code RETURN} and replacing
 * the value afterwards is the only point where the field is both populated and
 * no longer about to be touched.
 *
 * <p>{@code require = 0}: if this Minecraft build does not have the constructor
 * signature we expect, the other mixins in the config must still load. The
 * patch simply does nothing, which is the correct failure mode for a
 * performance change.
 *
 * <p>The elements are the same objects, so identity comparisons and
 * {@code equals} behave exactly as before -- this changes the container, never
 * the contents.
 */
@Mixin(ChunkManager.EntityTracker.class)
public abstract class PlayerTrackingSetMixin {

    // The field's name differs between mappings: `playersTracking` in MCP,
    // `field_219423_c` in SRG. Mixin resolves @Shadow against the mappings the
    // jar was compiled with, so this name has to match THIS project's mappings.
    // The project compiles with MCP official (see the other mixins: they use
    // `net.minecraft.world.server.ServerChunkProvider`, the MCP name).
    //
    // If this name is wrong the shadow fails to apply -- and require = 0 on the
    // injector below means the mixin then does nothing, rather than aborting the
    // config and taking the compression mixins down with it. The MethodProbe
    // receipt shows whether it applied, so a wrong name is visible, not silent.
    @Mutable
    @Shadow
    @Final
    private Set<ServerPlayerEntity> playersTracking;

    /**
     * Rebuild the set with a non-boxing layout once the constructor has filled
     * it.
     *
     * <p>An {@code ObjectOpenHashSet} built from an existing collection keeps
     * the same elements and the same iteration order guarantees the callers
     * already rely on (none -- {@code HashSet} has none either).
     */
    @Inject(method = "<init>", require = 0, at = @At("RETURN"))
    private void oxihybrid$useOpenHashSet(final ChunkManager parent, final Entity entity,
                                          final int maxDistance, final int tickInterval,
                                          final boolean alwaysUpdateVelocity, final CallbackInfo ci) {
        if (this.playersTracking == null) {
            // Defensive: a vanilla change that leaves the field unset would
            // otherwise turn this patch into a NullPointerException on the
            // entity tick, on a server that worked before. Do nothing instead.
            return;
        }
        this.playersTracking = new ObjectOpenHashSet<>(this.playersTracking);
    }
}
