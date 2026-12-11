# build_mod a eșuat pe runner (48891128730)

Ultimele 200 de linii din build/diag/build.txt:
```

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
mixin compiled against mixin-annotations.jar
mixin annotations from mixin-annotations.jar
== running the compression proof
== PacketCompressProof: what this jar does to a packet
ok   the redirect returns a Deflater, not the requested one
ok   level 1 compresses 65536 bytes to 8457
ok   level 1 is larger than level 6 on the wire: 8457 vs 5162 bytes (63.8%) -- the bandwidth this buys CPU with
ok   and still compresses: 65536 -> 8457 bytes
ok   inflate(level 1 stream) == the original packet, byte for byte
ok   with the hook disabled, level 6 is exactly what the caller asked for
ok   below NATIVE_MIN -> 0, the JDK's bytes stay
ok   output smaller than bound(4096) -> 0, refused rather than truncated
ok   offset+length past the input array -> 0
ok   negative offset -> 0
ok   null input -> 0
ok   null output -> 0
ok   packetBound(1000000) = 1000145 matches the kernel's output_bound
ok   stats() names what it counts: native=0 refusals=6 mismatch=0
== PASS: level 1 produces a readable stream, and every unproven path keeps the JDK's bytes
natives: 12 from native/target/release
packed 12 native libraries: liboxihybrid_afk_idle.so liboxihybrid_clumps_xp.so liboxihybrid_entity_cull.so liboxihybrid_long_map.so liboxihybrid_net_stage.so liboxihybrid_packet_admit.so liboxihybrid_packet_zlib.so liboxihybrid_spatial_hash.so liboxihybrid_stove_cook.so liboxihybrid_tick_budget.so liboxihybrid_tick_loop.so liboxihybrid_worldgen_noise.so 
ABI witness: liboxihybrid_long_map.so
# Written by tools/ci/build_mod.sh. Not edited by hand.
library.count=12
library.0.name=liboxihybrid_long_map.so
library.0.platform=linux-x86_64
library.1.name=liboxihybrid_afk_idle.so
library.1.platform=linux-x86_64
library.2.name=liboxihybrid_clumps_xp.so
library.2.platform=linux-x86_64
library.3.name=liboxihybrid_entity_cull.so
library.3.platform=linux-x86_64
library.4.name=liboxihybrid_net_stage.so
library.4.platform=linux-x86_64
library.5.name=liboxihybrid_packet_admit.so
library.5.platform=linux-x86_64
library.6.name=liboxihybrid_packet_zlib.so
library.6.platform=linux-x86_64
library.7.name=liboxihybrid_spatial_hash.so
library.7.platform=linux-x86_64
library.8.name=liboxihybrid_stove_cook.so
library.8.platform=linux-x86_64
library.9.name=liboxihybrid_tick_budget.so
library.9.platform=linux-x86_64
library.10.name=liboxihybrid_tick_loop.so
library.10.platform=linux-x86_64
library.11.name=liboxihybrid_worldgen_noise.so
library.11.platform=linux-x86_64
library.name=liboxihybrid_long_map.so
library.platform=linux-x86_64
native.count=12
packed the mixin config: oxihybrid-core.mixins.json
jar will contain 44 entries, all named
ok   the jar contains no net/minecraft, net/minecraftforge or com/mojang class
ok   manifest names the mixin config: MixinConfigs: oxihybrid-core.mixins.json
== built mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar (14531506 bytes)
Archive:  mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar
  Length      Date    Time    Name
---------  ---------- -----   ----
      604  2026-12-11 23:42   ro/oxihybrid/jni/NativeBindings.class
     5790  2026-12-11 23:42   ro/oxihybrid/jni/NativeLoader.class
     2382  2026-12-11 23:42   ro/oxihybrid/longmap/NativeLongMap.class
     2477  2026-12-11 23:42   ro/oxihybrid/parity/CollisionKernel.class
     2189  2026-12-11 23:42   ro/oxihybrid/parity/PairSeam.class
     3087  2026-12-11 23:42   ro/oxihybrid/parity/ParityOracle.class
     1111  2026-12-11 23:42   ro/oxihybrid/parity/CollisionKernel$Codes.class
     1610  2026-12-11 23:42   ro/oxihybrid/core/NativePerf.class
     1899  2026-12-11 23:42   ro/oxihybrid/core/backend/BackendSelector$Probe.class
     1146  2026-12-11 23:42   ro/oxihybrid/core/backend/Backend.class
     3149  2026-12-11 23:42   ro/oxihybrid/core/backend/BackendSelector.class
     2247  2026-12-11 23:42   ro/oxihybrid/core/essentials/EssentialsAfkProvider$Handler.class
      269  2026-12-11 23:42   ro/oxihybrid/core/essentials/EssentialsAfkProvider$1.class
     1205  2026-12-11 23:42   ro/oxihybrid/core/essentials/EssentialsAfkProvider.class
     4098  2026-12-11 23:42   ro/oxihybrid/core/NativeSelfTest.class
     7582  2026-12-11 23:42   ro/oxihybrid/core/NativeProbe.class
     1634  2026-12-11 23:42   ro/oxihybrid/core/hook/CompressLevelHook.class
     1205  2026-12-11 23:42   ro/oxihybrid/core/hook/EntityBoxHook.class
      607  2026-12-11 23:42   ro/oxihybrid/core/NativeSelfTest$Report.class
     1822  2026-12-11 23:42   ro/oxihybrid/core/NativeLibrary.class
      982  2026-12-11 23:42   ro/oxihybrid/core/BackendState.class
     4128  2026-12-11 23:42   ro/oxihybrid/core/net/PacketCompressHook.class
     4988  2026-12-11 23:42   ro/oxihybrid/core/net/PacketCompressProof.class
     1997  2026-12-11 23:42   ro/oxihybrid/core/net/PacketBuffers.class
     1390  2026-12-11 23:42   ro/oxihybrid/core/net/PacketAdmit.class
     2672  2026-12-11 23:42   ro/oxihybrid/core/net/MethodProbe.class
     2219  2026-12-11 23:42   ro/oxihybrid/core/net/DeflaterInput.class
     5460  2026-12-11 23:42   ro/oxihybrid/core/OxiHybridCore.class
     3077  2026-12-11 23:42   META-INF/mods.toml
      425  2026-12-11 23:42   pack.mcmeta
      375  2026-12-11 23:42   oxihybrid-core.mixins.json
     1053  2026-12-11 23:42   oxihybrid-native.properties
  4640688  2026-12-11 23:42   natives/liboxihybrid_worldgen_noise.so
  4628088  2026-12-11 23:42   natives/liboxihybrid_long_map.so
  4618408  2026-12-11 23:42   natives/liboxihybrid_afk_idle.so
  4611560  2026-12-11 23:42   natives/liboxihybrid_tick_budget.so
  4611488  2026-12-11 23:42   natives/liboxihybrid_packet_admit.so
  4628720  2026-12-11 23:42   natives/liboxihybrid_spatial_hash.so
  4625760  2026-12-11 23:42   natives/liboxihybrid_net_stage.so
  4612080  2026-12-11 23:42   natives/liboxihybrid_clumps_xp.so
  4618248  2026-12-11 23:42   natives/liboxihybrid_entity_cull.so
  4617856  2026-12-11 23:42   natives/liboxihybrid_stove_cook.so
  4770432  2026-12-11 23:42   natives/liboxihybrid_packet_zlib.so
  4612112  2026-12-11 23:42   natives/liboxihybrid_tick_loop.so
      130  2026-12-11 23:42   META-INF/MANIFEST.MF
---------                     -------
 55670449                     45 files
== checks
ok   META-INF/mods.toml
ok   pack.mcmeta
ok   oxihybrid-native.properties
ok   ro/oxihybrid/core/OxiHybridCore.class
ok   oxihybrid-core.mixins.json
MISS ro/oxihybrid/core/mixin/VoxelShapeSweepMixin.class
MISS ro/oxihybrid/core/mixin/NetworkCompressMixin.class
MISS ro/oxihybrid/core/mixin/PacketDeflateMixin.class
MISS ro/oxihybrid/core/mixin/ChunkListReuseMixin.class
MISS ro/oxihybrid/core/mixin/PlayerTrackingSetMixin.class
ok   ro/oxihybrid/core/hook/EntityBoxHook.class
ok   natives/liboxihybrid_afk_idle.so
ok   natives/liboxihybrid_clumps_xp.so
ok   natives/liboxihybrid_entity_cull.so
ok   natives/liboxihybrid_long_map.so
ok   natives/liboxihybrid_net_stage.so
ok   natives/liboxihybrid_packet_admit.so
ok   natives/liboxihybrid_packet_zlib.so
ok   natives/liboxihybrid_spatial_hash.so
ok   natives/liboxihybrid_stove_cook.so
ok   natives/liboxihybrid_tick_budget.so
ok   natives/liboxihybrid_tick_loop.so
ok   natives/liboxihybrid_worldgen_noise.so
FAILED: jar is missing files listed above
   rc=1
```
