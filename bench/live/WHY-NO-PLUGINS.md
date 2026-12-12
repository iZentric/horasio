# De ce zero pluginuri, cu 14 jaruri pe disc

Generat: 2026-12-12T00:25:32Z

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
SkinsRestorer.jar 8127194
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

## ce zice logul, in jurul lui Loading plugins
```
[01:16:39] [modloading-worker-2/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[01:16:39] [modloading-worker-2/INFO]: MinecraftForge v36.2.39 Initialized
[01:16:41] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[01:16:41] [modloading-worker-4/INFO]: Compatibility version 15
[01:16:42] [modloading-worker-15/INFO]: RoadStuff setup started!
[01:16:42] [modloading-worker-8/INFO]: Mapper Base setup started!
[01:16:42] [modloading-worker-4/INFO]: Loading plugins
[01:16:42] [Thread-1/INFO]: Please use /mfsrc to reload any changed mod config files
[01:16:42] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[01:16:42] [modloading-worker-4/INFO]: Initializing plugins
[01:16:42] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[01:16:43] [main/WARN]: Mods loaded with 2 warnings
[01:16:43] [main/WARN]: modernfix.no_lazydfu
```

## warningurile complete despre pluginuri
```
[01:16:42] [modloading-worker-4/INFO]: Loading plugins
[01:16:42] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[01:16:42] [modloading-worker-4/INFO]: Initializing plugins
[01:16:42] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[01:16:52] [Server thread/ERROR]: Could not load 'plugins/LuckPerms-Bukkit-5.5.71.jar' in folder 'plugins'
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
[01:17:18] [Server thread/WARN]: [Vault] Loaded class com.earth2me.essentials.api.Economy from Essentials v2.19.7 which is not a depend, softdepend or loadbefore of this plugin.
[01:17:36] [Server thread/INFO]: [WorldEdit]  All of your plugins should still work, and the
[01:18:09] [Server thread/WARN]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[33;1m[33;1mYou can still use the plugin, but you may encounter issues that are not present in newer versions of Java.[0;39m
[01:18:17] [Server thread/INFO]: [Cuantic] Motor hibrid activ: Cuantic 1.7.7 (MC 1.16.5, API 1.16.5-R0.1-SNAPSHOT, motor CatServer) | based on: 1.16.5-1d8d6313 (MC: 1.16.5) | runtime-tech: keepSpawnInMemory=false, enableSkipEntityTick=true, enableSkipTileEntityTick=true, maxEntityCollision=2, worldGenMaxTickTime=8, disableFMLStatusModInfo=true, enableDynmapCompatible=false, enableMythicMobsPatcherCompatible=false, defaultInstallPluginSpark=false, versionCheck=false, forceSaveOnWatchdog=true, noHopperEvent=3w, autoUnloadDims=[-1,1], disableStatSaving=true, saveUserCacheOnStopOnly=true, logVillagerDeaths=false, movedWronglyThreshold=0.35, movedTooQuicklyMultiplier=25.0
```
