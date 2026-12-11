# build_mod a eșuat pe runner (48889934173)

Ultimele 200 de linii din build/diag/build.txt:
```
test random::legacy_rand::test::next_inbetween_i32 ... ok
test random::legacy_rand::test::next_i64 ... ok
test random::xoroshiro128::tests::mix_stafford_13_test ... ok
test random::legacy_rand::test::next_i32 ... ok
test random::tests::region_seed ... ok
test random::xoroshiro128::tests::next_between_i32 ... ok
test random::xoroshiro128::tests::next_f32 ... ok
test random::xoroshiro128::tests::next_f64 ... ok
test random::xoroshiro128::tests::next_bounded_i32 ... ok
test random::xoroshiro128::tests::split ... ok
test random::xoroshiro128::tests::next_i32 ... ok
test simplex::octave_simplex_noise_sampler_test::sample ... ok
test random::xoroshiro128::tests::next_bool ... ok
test random::worldgen_random::tests::dry_grass_modifier_draws_match_vanilla ... ok
test random::xoroshiro128::tests::next_inbetween_exclusive ... ok
test random::xoroshiro128::tests::next_triangular ... ok
test simplex::simplex_noise_sampler_test::sample_3d ... ok
test random::xoroshiro128::tests::next_gaussian ... ok
test tests::the_ported_noise_runs ... ok
test random::xoroshiro128::tests::next_i64 ... ok
test simplex::simplex_noise_sampler_test::sample_2d ... ok
test simplex::simplex_noise_sampler_test::create ... ok
test simplex::octave_simplex_noise_sampler_test::new ... ok
test random::xoroshiro128::tests::intersection ... ok
test perlin::band_parity_test::bands_are_bit_identical_to_the_serial_loop ... ok

test result: ok. 36 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.02s

     Running unittests benches/noise.rs (target/release/build/oxihybrid-worldgen-noise/9bb1f3413ef8b323/out/noise_bench-9bb1f3413ef8b323)

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxi_host

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_afk_idle

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_clumps_xp

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_entity_cull

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_long_map

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_net_stage

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_packet_admit

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_packet_zlib

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_spatial_hash

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_stove_cook

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_tick_budget

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_tick_loop

running 2 tests
test kernels/tick_loop/src/lib.rs - (line 16) ... ignored
test kernels/tick_loop/src/lib.rs - (line 8) ... ignored

test result: ok. 0 passed; 0 failed; 2 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests oxihybrid_worldgen_noise

running 0 tests

test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   rc=0
== mixin annotations
fetching https://maven.minecraftforge.net/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar
mixin annotations: Maven, sha1 04ec7d77d9ab32596ca0b78bb123956734767e3a  <-- pin this
   rc=0
== build_mod
compiling the @Mod stub
the stub is compile-only; the shipped jar does not contain it, because at
runtime Forge provides the real annotation and a duplicate class in a mod
jar is how class-loading conflicts start
sources include the mixin: 5 file(s)
compiling 23 sources (decision layer)
minecraft stubs only; the annotations come from the real jar
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:3: error: package it.unimi.dsi.fastutil.objects does not exist
import it.unimi.dsi.fastutil.objects.ObjectOpenHashSet;
                                    ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:6: error: package net.minecraft.entity.player does not exist
import net.minecraft.entity.player.ServerPlayerEntity;
                                  ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:7: error: package net.minecraft.world.server does not exist
import net.minecraft.world.server.ChunkManager;
                                 ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:76: error: cannot find symbol
    private Set<ServerPlayerEntity> playersTracking;
                ^
  symbol:   class ServerPlayerEntity
  location: class PlayerTrackingSetMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:87: error: cannot find symbol
    private void oxihybrid$useOpenHashSet(final ChunkManager parent, final Entity entity,
                                                ^
  symbol:   class ChunkManager
  location: class PlayerTrackingSetMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:3: error: package com.google.common.collect does not exist
import com.google.common.collect.Iterators;
                                ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:7: error: package net.minecraft.world.server does not exist
import net.minecraft.world.server.ChunkHolder;
                                 ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:8: error: package net.minecraft.world.server does not exist
import net.minecraft.world.server.ServerChunkProvider;
                                 ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:84: error: cannot find symbol
    private final ArrayList<ChunkHolder> oxihybrid$cachedChunkList = new ArrayList<>(512);
                            ^
  symbol:   class ChunkHolder
  location: class ChunkListReuseMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:101: error: cannot find symbol
    private ArrayList<ChunkHolder> oxihybrid$reuseChunkList(final Iterable<? extends ChunkHolder> elements) {
                                                                                     ^
  symbol:   class ChunkHolder
  location: class ChunkListReuseMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:101: error: cannot find symbol
    private ArrayList<ChunkHolder> oxihybrid$reuseChunkList(final Iterable<? extends ChunkHolder> elements) {
                      ^
  symbol:   class ChunkHolder
  location: class ChunkListReuseMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:124: error: cannot find symbol
    private static List<ChunkHolder> oxihybrid$typeHint() {
                        ^
  symbol:   class ChunkHolder
  location: class ChunkListReuseMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:60: error: package ChunkManager does not exist
@Mixin(ChunkManager.EntityTracker.class)
                   ^
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:75: error: cannot find symbol
@Mixin(ServerChunkProvider.class)
       ^
  symbol: class ServerChunkProvider
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.java:96: error: cannot find symbol
        this.playersTracking = new ObjectOpenHashSet<>(this.playersTracking);
                                   ^
  symbol:   class ObjectOpenHashSet
  location: class PlayerTrackingSetMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:102: error: cannot find symbol
        final ArrayList<ChunkHolder> list = this.oxihybrid$cachedChunkList;
                        ^
  symbol:   class ChunkHolder
  location: class ChunkListReuseMixin
mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/ChunkListReuseMixin.java:104: error: cannot find symbol
        Iterators.addAll(list, elements.iterator());
        ^
  symbol:   variable Iterators
  location: class ChunkListReuseMixin
17 errors
FAILED: javac (mixin)
   rc=1
```
