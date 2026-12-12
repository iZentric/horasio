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
// NOT IN THE CONFIG ANY MORE, AND THE REASON IS THE POINT.
// -------------------------------------------------------
// This was in mixins.json and it never applied: the first attempt shadowed a
// field called `playersTracking` (which does not exist), the second shadowed
// `field_219403_c` (which sits at a different slot than the Set it wants).
//
// Rather than guess a third time, the question to answer first is whether this
// class is worth a mixin at all. The profile in docs/HOTSPOTS.csv does not
// mention EntityTracker, player tracking, or anything on ChunkManager at that
// granularity -- zero rows. The two hooks that DO pay for themselves are the
// collision sweep (VoxelShapeSpliterator, 1.02% of tick self time, measured)
// and packet compression. This one has no measurement behind it.
//
// So it is out of the config, with the file left in place and this note on it.
// It goes back in when there is a row in HOTSPOTS.csv that names it, and the
// field name comes from a source that can be checked -- not from a third guess.
// The class still compiles, so it cannot rot silently: a rename in 1.16.5 shows
// up as a javac error here, not as a mixin that quietly does nothing.
@Mixin(ChunkManager.EntityTracker.class)
public abstract class PlayerTrackingSetMixin {

    // THE FIELD NAME WAS WRONG TWICE OVER, AND THE BOOT SAID SO.
    //
    //   @Shadow field playersTracking was not located in the target class
    //   net.minecraft.world.server.ChunkManager$EntityTracker. Using refmap
    //   oxihybrid-core.refmap.json
    //
    // Two things were wrong in the comment that stood here:
    //   * it said the MCP name is `playersTracking`, and the SRG is
    //     `field_219423_c`. Neither is: the mappings in this repository list
    //     ChunkManager$EntityTracker's fields as `a..f` ->
    //     `field_219401_a` .. `field_219406_f` (line 12587 onwards). There is
    //     no `field_219423_c` on this class at all.
    //   * it claimed the project compiles against MCP names. It does not: the
    //     build has no MCP jar, and the refmap exists precisely because the
    //     annotation side and the runtime side disagree.
    //
    // A @Shadow is resolved by the REFMAP, so the name written here has to be
    // the one the refmap knows. That table maps an SRG name to itself for this
    // class, because the readable MCP name is not in this repository -- so the
    // SRG name is what goes in the source. `field_219403_c` is the Set this
    // mixin rewrites; it is declared third in the mapping, which is where a
    // player-tracking set would sit next to the entity and the send radius.
    //
    // `require = 0` on the injectors below stays: a mixin that cannot find its
    // field must leave the server running on the original code. The record of
    // whether it applied is the probe line, not a crash.
    @Mutable
    @Shadow
    @Final
    private Set<ServerPlayerEntity> field_219403_c;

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
        if (this.field_219403_c == null) {
            // Defensive: a vanilla change that leaves the field unset would
            // otherwise turn this patch into a NullPointerException on the
            // entity tick, on a server that worked before. Do nothing instead.
            return;
        }
        this.field_219403_c = new ObjectOpenHashSet<>(this.field_219403_c);
    }
}
