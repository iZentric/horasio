# De ce zero pluginuri, cu 14 jaruri pe disc

Generat: 2026-12-12T00:35:37Z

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
LuckPerms-Bukkit-5.5.71.jar 1501521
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
LuckPerms-Bukkit-5.5.71.jar -> name: LuckPerms version: 5.5.71 main: me.lucko.luckperms.bukkit.loader.BukkitLoaderPlugin api-version: 1.13 
ProtocolLib.jar -> name: ProtocolLib version: 4.8.0 main: com.comphenix.protocol.ProtocolLib api-version: "1.13" 
SkinsRestorer.jar -> name: SkinsRestorer main: net.skinsrestorer.bukkit.SRBukkitBootstrap version: 15.12.6 api-version: 1.13 
Vault.jar -> name: Vault version: 1.7.3-b131 api-version: 1.13 main: net.milkbowl.vault.Vault 
claimchunk-0.0.22.jar -> name: 'ClaimChunk' main: 'com.cjburkey.claimchunk.ClaimChunk' version: '0.0.21' api-version: '1.13' 
worldedit-bukkit-7.2.5-dist.jar -> name: WorldEdit main: com.sk89q.worldedit.bukkit.WorldEditPlugin version: "7.2.5+57d5ac9" api-version: 1.13 
worldguard-bukkit-7.0.5-dist.jar -> name: WorldGuard main: com.sk89q.worldguard.bukkit.WorldGuardPlugin version: "7.0.5+3827266" api-version: 1.16 
```

## toate warningurile si erorile din log
```
2026-12-12 01:27:06,383 main WARN Advanced terminal features are not available in this environment
[01:27:14] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[01:27:27] [main/WARN]: Mods loaded with 2 warnings
[01:27:27] [main/WARN]: modernfix.no_lazydfu
[01:27:27] [main/WARN]: modernfix.perf_mod_warning
[01:27:30] [main/INFO]: Invalidating pack caches
[01:27:31] [Worker-Main-7/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[01:27:38] [Server thread/ERROR]: Could not load 'plugins/LuckPerms-Bukkit-5.5.71.jar' in folder 'plugins'
org.bukkit.plugin.InvalidPluginException: Cannot find main class `me.lucko.luckperms.bukkit.loader.BukkitLoaderPlugin'
Caused by: java.lang.ClassNotFoundException: Failed to remap class me.lucko.luckperms.bukkit.loader.BukkitLoaderPlugin
Caused by: java.lang.UnsupportedClassVersionError: me/lucko/luckperms/bukkit/loader/BukkitLoaderPlugin has been compiled by a more recent version of the Java Runtime (class file version 55.0), this version of the Java Runtime only recognizes class file versions up to 52.0
[01:27:55] [Server thread/WARN]: [Vault] Loaded class com.earth2me.essentials.api.Economy from Essentials v2.19.7 which is not a depend, softdepend or loadbefore of this plugin.
[01:28:23] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou are running an outdated Java version, please update it to at least Java 21 (your version is 8).[0;39m
[01:28:23] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mSkinsRestorer no longer officially supports this version of Java, you are currently using an unsupported compatibility build.[0;39m
[01:28:23] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou can still use the plugin, but you may encounter issues that are not present in newer versions of Java.[0;39m
[01:28:31] [Server thread/WARN]: Missing userdata folder, aborting
[01:28:31] [Server thread/WARN]: Initializing Legacy Material Support. Unless you have legacy plugins and/or data this is a bug!
[01:28:51] [Server thread/WARN]: Dedicated server took 111.121 seconds to load
[01:28:54] [Craft Scheduler Thread - 4/WARN]: There is a new EssentialsX version available for download: 2.22.0.
[01:28:54] [Craft Scheduler Thread - 4/WARN]: Download it here: https://essentialsx.net/downloads.html?branch=stable
```

## ce zice logul, in jurul lui Loading plugins
```
[01:27:23] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[01:27:23] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[01:27:25] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[01:27:26] [modloading-worker-11/INFO]: Compatibility version 15
[01:27:26] [modloading-worker-2/INFO]: Mapper Base setup started!
[01:27:26] [modloading-worker-10/INFO]: RoadStuff setup started!
[01:27:26] [modloading-worker-11/INFO]: Loading plugins
[01:27:26] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[01:27:26] [modloading-worker-11/INFO]: Initializing plugins
[01:27:26] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
[01:27:26] [Thread-1/INFO]: Please use /mfsrc to reload any changed mod config files
[01:27:27] [main/WARN]: Mods loaded with 2 warnings
[01:27:27] [main/WARN]: modernfix.no_lazydfu
```

## warningurile complete despre pluginuri
```
[01:27:26] [modloading-worker-11/INFO]: Loading plugins
[01:27:26] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[01:27:26] [modloading-worker-11/INFO]: Initializing plugins
[01:27:26] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
[01:27:38] [Server thread/ERROR]: Could not load 'plugins/LuckPerms-Bukkit-5.5.71.jar' in folder 'plugins'
org.bukkit.plugin.InvalidPluginException: Cannot find main class `me.lucko.luckperms.bukkit.loader.BukkitLoaderPlugin'
	at org.bukkit.plugin.java.PluginClassLoader.<init>(PluginClassLoader.java:94) ~[forge:?]
	at org.bukkit.plugin.java.JavaPluginLoader.loadPlugin(JavaPluginLoader.java:135) ~[forge:?]
	at org.bukkit.plugin.SimplePluginManager.loadPlugin(SimplePluginManager.java:397) ~[forge:?]
	at org.bukkit.plugin.SimplePluginManager.loadPlugins(SimplePluginManager.java:304) ~[forge:?]
	at org.bukkit.craftbukkit.v1_16_R3.CraftServer.loadPlugins(CraftServer.java:298) ~[forge:1.16.5-1d8d6313]
Caused by: java.lang.ClassNotFoundException: Failed to remap class me.lucko.luckperms.bukkit.loader.BukkitLoaderPlugin
	at org.bukkit.plugin.java.PluginClassLoader.remappedFindClass(PluginClassLoader.java:261) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.findClass(PluginClassLoader.java:163) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.findClass(PluginClassLoader.java:124) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.<init>(PluginClassLoader.java:92) ~[forge:?]
Caused by: java.lang.UnsupportedClassVersionError: me/lucko/luckperms/bukkit/loader/BukkitLoaderPlugin has been compiled by a more recent version of the Java Runtime (class file version 55.0), this version of the Java Runtime only recognizes class file versions up to 52.0
	at org.bukkit.plugin.java.PluginClassLoader.remappedFindClass(PluginClassLoader.java:253) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.findClass(PluginClassLoader.java:163) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.findClass(PluginClassLoader.java:124) ~[forge:?]
	at org.bukkit.plugin.java.PluginClassLoader.<init>(PluginClassLoader.java:92) ~[forge:?]
[01:27:55] [Server thread/WARN]: [Vault] Loaded class com.earth2me.essentials.api.Economy from Essentials v2.19.7 which is not a depend, softdepend or loadbefore of this plugin.
[01:28:10] [Server thread/INFO]: [WorldEdit]  All of your plugins should still work, and the
[01:28:23] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou can still use the plugin, but you may encounter issues that are not present in newer versions of Java.[0;39m
[01:28:29] [Server thread/INFO]: [Cuantic] Motor hibrid activ: Cuantic 1.7.7 (MC 1.16.5, API 1.16.5-R0.1-SNAPSHOT, motor CatServer) | based on: 1.16.5-1d8d6313 (MC: 1.16.5) | runtime-tech: keepSpawnInMemory=false, enableSkipEntityTick=true, enableSkipTileEntityTick=true, maxEntityCollision=2, worldGenMaxTickTime=8, disableFMLStatusModInfo=true, enableDynmapCompatible=false, enableMythicMobsPatcherCompatible=false, defaultInstallPluginSpark=false, versionCheck=false, forceSaveOnWatchdog=true, noHopperEvent=3w, autoUnloadDims=[-1,1], disableStatSaving=true, saveUserCacheOnStopOnly=true, logVillagerDeaths=false, movedWronglyThreshold=0.35, movedTooQuicklyMultiplier=25.0
```
