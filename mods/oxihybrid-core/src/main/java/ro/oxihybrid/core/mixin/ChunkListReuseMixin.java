package ro.oxihybrid.core.mixin;

import com.google.common.collect.Iterators;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;
import net.minecraft.world.server.ChunkHolder;
import net.minecraft.world.server.ServerChunkProvider;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Stop {@code ServerChunkProvider.tick} from allocating a fresh
 * {@code ArrayList} of every chunk, <b>every single tick</b>.
 *
 * <h2>Where this comes from</h2>
 *
 * Ported from Lithium, {@code alloc/chunk_ticking/ServerChunkManagerMixin}, read
 * from the {@code 1.16.x/stable} branch on 2026-12-11:
 *
 * <pre>{@code
 * private final ArrayList<ChunkHolder> cachedChunkList = new ArrayList<>();
 *
 * @Redirect(method = "tick",
 *           at = @At(value = "INVOKE", remap = false,
 *                    target = "Lcom/google/common/collect/Lists;newArrayList(Ljava/lang/Iterable;)Ljava/util/ArrayList;"))
 * private ArrayList<ChunkHolder> redirectChunksListClone(Iterable<? extends ChunkHolder> elements) { ... }
 *
 * @Inject(method = "tick", at = @At("HEAD"))
 * private void preTick(BooleanSupplier shouldKeepTicking, CallbackInfo ci) { this.cachedChunkList.clear(); }
 * }</pre>
 *
 * <h2>The difference between this and a memory leak</h2>
 *
 * Allocation rate is not the same thing as live set. This list does not leak:
 * it becomes garbage immediately and the GC eats it, so it never shows up in a
 * heap graph. What it does do is <b>pay the allocator and the collector twenty
 * times a second, forever</b>, and each of those allocations moves a young-gen
 * pointer forward. Over a day that is millions of dead ArrayLists.
 *
 * <p>That is the kind of cost this project exists to remove: not a bug, just a
 * line nobody looked at.
 *
 * <h2>Why the cached list is safe, and what would make it unsafe</h2>
 *
 * The list is cleared twice on purpose -- once at the top of every tick and
 * again before refilling it. Belt and braces, and both are needed:
 *
 * <ul>
 *   <li>The {@code HEAD} clear publishes nothing between ticks. If the list is
 *       only cleared in the redirect, anything that reads it between ticks (a
 *       crash handler walking loaded chunks, for instance) keeps stale
 *       {@code ChunkHolder} references and can hold a whole chunk in memory for
 *       an entire tick.</li>
 *   <li>The redirect clear protects against an early return inside
 *       {@code tick} that skips the next {@code HEAD}. Without it, a
 *       partial list from the previous tick is appended to.</li>
 * </ul>
 *
 * <p>{@code require = 0} on both injectors: if this Minecraft build inlines or
 * renames the call, the mixin must not abort the config and block the other two
 * mixins. A performance patch that fails loudly and takes the compression with
 * it is worse than a performance patch that quietly does nothing.
 *
 * <p>An important limit: this reuses the list <b>within one thread</b>. The
 * chunk tick runs on the server thread, and if a future change moved it, two
 * threads would share this field and interleave their fills. That would not
 * corrupt a chunk -- it would hand the wrong holders to the tick loop, which is
 * worse. If chunk ticking ever becomes concurrent, this mixin must be deleted
 * before that happens, not after.
 */
@Mixin(ServerChunkProvider.class)
public abstract class ChunkListReuseMixin {

    /**
     * Reused for the life of the server. One list, one allocation, ever.
     *
     * <p>Not {@code static}: a {@code ServerChunkProvider} per dimension means
     * one list per dimension, which is also what keeps it thread-correct.
     */
    private final ArrayList<ChunkHolder> oxihybrid$cachedChunkList = new ArrayList<>(512);

    /**
     * Replaces {@code Lists.newArrayList(iterable)} with a refill of the cached
     * list.
     *
     * <p>The Guava call is the one to redirect rather than the field it lands
     * in: the local variable holds the result, so handing back our own list is
     * enough, and nothing else in the method needs to change.
     */
    // TICKCHUNKS DOES NOT EXIST IN 1.16.5, AND THE MAPPINGS SAY SO.
    // ---------------------------------------------------------
    // The named `tickChunks` is the per-tick chunk-list build in later
    // versions. In 1.16.5 the per-tick entry point is `tick(BooleanSupplier)`,
    // and the field the list lands in is built inside it. The previous version
    // named `tickChunks` with `require = 0`, so it matched nothing and said
    // nothing -- a redirect that silently does not exist.
    //
    // The refmap pairs `tick(Z)V` with `func_217210_a(Z)V` (mappings 12872),
    // and `require = 0` stays: this redirect is an optimisation on a Guava call
    // that a future patch could move, and a missing redirect must not stop the
    // server. The counter it feeds is what says whether it applied.
    @Redirect(
            method = "tick",
            require = 0,
            at = @At(
                    remap = false,
                    value = "INVOKE",
                    target = "Lcom/google/common/collect/Lists;newArrayList(Ljava/lang/Iterable;)Ljava/util/ArrayList;"))
    private ArrayList<ChunkHolder> oxihybrid$reuseChunkList(final Iterable<? extends ChunkHolder> elements) {
        final ArrayList<ChunkHolder> list = this.oxihybrid$cachedChunkList;
        list.clear();
        Iterators.addAll(list, elements.iterator());
        return list;
    }

    /**
     * Drops every reference at the top of the tick, so a list left over from a
     * previous tick cannot keep a chunk alive.
     */
    @Inject(method = "tick", require = 0, at = @At("HEAD"))
    private void oxihybrid$clearBetweenTicks(final BooleanSupplier shouldKeepTicking, final CallbackInfo ci) {
        this.oxihybrid$cachedChunkList.clear();
    }

    /** Read by the method probe so a receipt can show the list is being reused. */
    public int oxihybrid$cachedListSize() {
        return this.oxihybrid$cachedChunkList.size();
    }

    /** Unused at runtime; keeps the field's type visible to the compiler. */
    @SuppressWarnings("unused")
    private static List<ChunkHolder> oxihybrid$typeHint() {
        return null;
    }
}
