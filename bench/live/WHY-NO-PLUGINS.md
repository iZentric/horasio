# De ce zero pluginuri, cu 14 jaruri pe disc

Generat: 2026-12-12T02:01:48Z

## ce e in plugins/
```
Chunky 4096
Chunky-1.2.217.jar 221676
ClaimChunk 4096
Cuantic-Brand-1.7.7.jar 4721
Essentials 4096
EssentialsX-2.19.7.jar 2967617
EssentialsXAntiBuild-2.19.7.jar 18204
EssentialsXChat-2.19.7.jar 27011
EssentialsXProtect-2.19.7.jar 25713
EssentialsXSpawn-2.19.7.jar 18119
ProtocolLib 4096
ProtocolLib.jar 4977063
SkinsRestorer 4096
SkinsRestorer.jar 8016648
Vault 4096
Vault.jar 272259
WorldEdit 4096
WorldGuard 4096
bStats 4096
claimchunk-0.0.22.jar 164534
update 4096
worldedit-bukkit-7.2.5-dist.jar 4399399
worldguard-bukkit-7.0.5-dist.jar 1145050
```

## configurile pe care CatServer le citeste
```
/home/mcrunner/live-server/config/fml.toml
/home/mcrunner/live-server/config/modernfix-mixins.properties
/home/mcrunner/live-server/config/modernfix-common.toml
/home/mcrunner/live-server/config/emotecraft_emote_map.json
/home/mcrunner/live-server/config/supplementaries-registry.toml
/home/mcrunner/live-server/config/mapperbase-common.toml
/home/mcrunner/live-server/config/supplementaries-common.toml
/home/mcrunner/live-server/config/forge-common.toml
/home/mcrunner/live-server/config/ferritecore-mixin.toml
/home/mcrunner/live-server/config/emotecraft.json
--- catserver.yml?
/home/mcrunner/live-server/catserver.yml
```

## catserver.yml -- ce spune despre pluginuri
```
world:
  keepSpawnInMemory: true
  forceSaveOnWatchdog: true
fakePlayer:
  permissions:
  - essentials.build
  eventPass: false
plugin:
  patcher:
    enableDynmapCompatible: true
    enableEssentialsNewVersionCompatible: true
    enableMythicMobsPatcherCompatible: true
    enableWorldEditCompatible: true
disableFMLStatusModInfo: false
disableAsyncCatchWarn: false
versionCheck: true
--- marime: 386 bytes
```

## fiecare jar: ce declara despre el
```
Chunky-1.2.217.jar -> name: Chunky version: 1.2.217 main: org.popcraft.chunky.ChunkyBukkit api-version: 1.13 
Cuantic-Brand-1.7.7.jar -> name: Cuantic-Brand main: cloud.cuantic.brand.CuanticBrandPlugin version: 1.7.7 api-version: 1.16 
EssentialsX-2.19.7.jar -> name: Essentials main: com.earth2me.essentials.Essentials version: 2.19.7 api-version: "1.13" 
EssentialsXAntiBuild-2.19.7.jar -> name: EssentialsAntiBuild main: com.earth2me.essentials.antibuild.EssentialsAntiBuild version: 2.19.7 api-version: "1.13" 
EssentialsXChat-2.19.7.jar -> name: EssentialsChat main: com.earth2me.essentials.chat.EssentialsChat version: 2.19.7 api-version: 1.13 
EssentialsXProtect-2.19.7.jar -> name: EssentialsProtect main: com.earth2me.essentials.protect.EssentialsProtect version: 2.19.7 api-version: 1.13 
EssentialsXSpawn-2.19.7.jar -> name: EssentialsSpawn main: com.earth2me.essentials.spawn.EssentialsSpawn version: 2.19.7 api-version: 1.13 
ProtocolLib.jar -> name: ProtocolLib version: 4.8.0 main: com.comphenix.protocol.ProtocolLib api-version: "1.13" 
SkinsRestorer.jar -> name: SkinsRestorer main: net.skinsrestorer.bukkit.SRBukkitBootstrap version: 15.12.6 api-version: 1.13 
Vault.jar -> name: Vault version: 1.7.3-b131 api-version: 1.13 main: net.milkbowl.vault.Vault 
claimchunk-0.0.22.jar -> name: 'ClaimChunk' main: 'com.cjburkey.claimchunk.ClaimChunk' version: '0.0.21' api-version: '1.13' 
worldedit-bukkit-7.2.5-dist.jar -> name: WorldEdit main: com.sk89q.worldedit.bukkit.WorldEditPlugin version: "7.2.5+57d5ac9" api-version: 1.13 
worldguard-bukkit-7.0.5-dist.jar -> name: WorldGuard main: com.sk89q.worldguard.bukkit.WorldGuardPlugin version: "7.0.5+3827266" api-version: 1.16 
```

## toate warningurile si erorile din log
```
2026-12-12 02:58:31,367 main WARN Advanced terminal features are not available in this environment
[02:58:38] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[02:58:48] [main/WARN]: Mods loaded with 2 warnings
[02:58:48] [main/WARN]: modernfix.no_lazydfu
[02:58:48] [main/WARN]: modernfix.perf_mod_warning
[02:58:50] [main/INFO]: Invalidating pack caches
[02:58:51] [Worker-Main-11/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[02:59:12] [Server thread/WARN]: [Vault] Loaded class com.earth2me.essentials.api.Economy from Essentials v2.19.7 which is not a depend, softdepend or loadbefore of this plugin.
[02:59:32] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou are running an outdated Java version, please update it to at least Java 21 (your version is 8).[0;39m
[02:59:32] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mSkinsRestorer no longer officially supports this version of Java, you are currently using an unsupported compatibility build.[0;39m
[02:59:32] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou can still use the plugin, but you may encounter issues that are not present in newer versions of Java.[0;39m
[02:59:40] [Server thread/WARN]: Missing userdata folder, aborting
[02:59:41] [Server thread/WARN]: Initializing Legacy Material Support. Unless you have legacy plugins and/or data this is a bug!
[02:59:58] [Server thread/WARN]: Dedicated server took 89.98 seconds to load
[03:00:00] [Craft Scheduler Thread - 3/WARN]: There is a new EssentialsX version available for download: 2.22.0.
[03:00:00] [Craft Scheduler Thread - 3/WARN]: Download it here: https://essentialsx.net/downloads.html?branch=stable
```

## ce zice logul, in jurul lui Loading plugins
```
[02:58:45] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[02:58:45] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[02:58:47] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[02:58:47] [modloading-worker-4/INFO]: Compatibility version 15
[02:58:47] [modloading-worker-2/INFO]: RoadStuff setup started!
[02:58:47] [modloading-worker-6/INFO]: Mapper Base setup started!
[02:58:47] [modloading-worker-4/INFO]: Loading plugins
[02:58:47] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[02:58:47] [modloading-worker-4/INFO]: Initializing plugins
[02:58:47] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[02:58:48] [Thread-1/INFO]: Please use /mfsrc to reload any changed mod config files
[02:58:48] [main/WARN]: Mods loaded with 2 warnings
[02:58:48] [main/WARN]: modernfix.no_lazydfu
```

## warningurile complete despre pluginuri
```
[02:58:47] [modloading-worker-4/INFO]: Loading plugins
[02:58:47] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[02:58:47] [modloading-worker-4/INFO]: Initializing plugins
[02:58:47] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[02:59:12] [Server thread/WARN]: [Vault] Loaded class com.earth2me.essentials.api.Economy from Essentials v2.19.7 which is not a depend, softdepend or loadbefore of this plugin.
[02:59:19] [Server thread/INFO]: [WorldEdit]  All of your plugins should still work, and the
[02:59:32] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou can still use the plugin, but you may encounter issues that are not present in newer versions of Java.[0;39m
[02:59:38] [Server thread/INFO]: [Cuantic] Motor hibrid activ: Cuantic 1.7.7 (MC 1.16.5, API 1.16.5-R0.1-SNAPSHOT, motor CatServer) | based on: 1.16.5-1d8d6313 (MC: 1.16.5) | runtime-tech: keepSpawnInMemory=false, enableSkipEntityTick=true, enableSkipTileEntityTick=true, maxEntityCollision=2, worldGenMaxTickTime=8, disableFMLStatusModInfo=true, enableDynmapCompatible=false, enableMythicMobsPatcherCompatible=false, defaultInstallPluginSpark=false, versionCheck=false, forceSaveOnWatchdog=true, noHopperEvent=3w, autoUnloadDims=[-1,1], disableStatSaving=true, saveUserCacheOnStopOnly=true, logVillagerDeaths=false, movedWronglyThreshold=0.35, movedTooQuicklyMultiplier=25.0
[02:59:41] [Server thread/WARN]: Initializing Legacy Material Support. Unless you have legacy plugins and/or data this is a bug!
```
