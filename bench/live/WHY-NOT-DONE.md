# De ce nu a ajuns la Done

Generat: 2026-12-12T02:15:18Z

## procese java
```
2462642     394 3751760 /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8 -jar catserver.jar nogui
```

## pid din fisier
```
watchdog (bash, ~3 MB): 2462631
java (serverul, GB):    2462642
```

## live.log
```
marime: 21820 bytes
--- primele 40:
Loading libraries, please wait...
2026-12-12 03:08:47,335 main WARN Advanced terminal features are not available in this environment
[03:08:47] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[03:08:47] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 1.8.0_422 by Temurin
[03:08:48] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[03:08:48] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[03:08:53] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[03:08:53] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[03:08:53] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[03:08:54] [main/INFO]: Applied Forge config corruption patch
[03:08:56] [main/INFO]: Initializing MixinExtras via org.embeddedt.modernfix.forge.shadow.mixinextras.service.MixinExtrasServiceImpl(version=0.3.2).
[03:08:57] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[03:08:57] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Defaulting to no-operation (NOP) logger implementation
[03:08:57] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.
[03:08:57] [main/INFO]: ModernFix reached bootstrap stage (13.89 s after launch)
[03:08:58] [main/INFO]: Injecting BlockStateBase cache population hook into getOpacityIfCached from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[03:08:58] [main/INFO]: Injecting BlockStateBase cache population hook into isConditionallyFullOpaque from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[03:08:59] [main/INFO]: Using Java 8 class definer
[03:09:09] [main/INFO]: Vanilla bootstrap took 11628 milliseconds
[03:09:10] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[03:09:10] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[03:09:12] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[03:09:12] [modloading-worker-4/INFO]: Compatibility version 15
[03:09:12] [modloading-worker-13/INFO]: Mapper Base setup started!
[03:09:12] [modloading-worker-2/INFO]: RoadStuff setup started!
[03:09:13] [Thread-1/INFO]: Please use /mfsrc to reload any changed mod config files
[03:09:13] [modloading-worker-4/INFO]: Loading plugins
[03:09:13] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[03:09:13] [modloading-worker-4/INFO]: Initializing plugins
[03:09:13] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[03:09:14] [main/WARN]: Mods loaded with 2 warnings
[03:09:14] [main/WARN]: modernfix.no_lazydfu
[03:09:14] [main/WARN]: modernfix.perf_mod_warning
[03:09:14] [main/INFO]: Environment: authHost='https://authserver.mojang.com', accountsHost='https://api.mojang.com', sessionHost='https://sessionserver.mojang.com', servicesHost='https://api.minecraftservices.com', name='PROD'
[03:09:15] [main/INFO]: Bypassed Mojang DFU
[03:09:16] [main/INFO]: Reloading ResourceManager: Default, voicechat-forge-1.16.5-2.3.23.jar, forge-1.16.5-36.2.39-universal.jar, supplementaries-1.16.5-0.18.4b.jar, starlight-forge-1.0.0-RC2-1.16.5.jar, player-animation-lib-forge-0.4.0+1.16.5.jar, mapperbase-1.16.5-2.4.0.0.jar, roadstuff-1.16.5-4.3.0.jar, ferritecore-2.1.1-forge.jar, emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar, selene-1.16.5-1.9.0.jar, modernfix-forge-5.18.0+mc1.16.5.jar, bukkit
[03:09:16] [main/INFO]: Invalidating pack caches
[03:09:17] [Worker-Main-11/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[03:09:17] [Worker-Main-11/INFO]: Skipping loading recipe supplementaries:brass_lantern as it's serializer returned null
[03:09:17] [Worker-Main-11/INFO]: Skipping loading recipe supplementaries:gold_gate as it's serializer returned null
--- ultimele 20:
[03:10:55] [Server thread/INFO]: Essentials found a compatible payment resolution method: Vault Compatibility Layer (v1.7.3-b131)!
[03:10:55] [Craft Scheduler Thread - 3/INFO]: Fetching version information...
[03:10:55] [Craft Scheduler Thread - 2/INFO]: [Vault] Checking for Updates ... 
[03:10:56] [Craft Scheduler Thread - 2/INFO]: [Vault] No new version available
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m----------------------------------------------[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    +===================+[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |   SkinsRestorer   |[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |-------------------|[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |  [34;1m[4m[21mStandalone Mode[0;39m[32;1m  |[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    +===================+[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m----------------------------------------------[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[36;1m    Version: [32;1m15.12.7[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[36;1m    Commit: [32;1m14fdec7[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    This is the latest version![0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m----------------------------------------------[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[34;1mDo you have issues? Read our troubleshooting guide: [33;1mhttps://skinsrestorer.net/docs/troubleshooting[0;39m
[03:10:57] [Craft Scheduler Thread - 1/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[34;1mWant to support SkinsRestorer or receive priority support? Become a supporter: [33;1mhttps://skinsrestorer.net/pricing[0;39m
[03:10:57] [Craft Scheduler Thread - 3/WARN]: There is a new EssentialsX version available for download: 2.22.0.
[03:10:57] [Craft Scheduler Thread - 3/WARN]: Download it here: https://essentialsx.net/downloads.html?branch=stable
[03:11:02] [Craft Scheduler Thread - 0/INFO]: [ClaimChunk] An update for ClaimChunk is available! Your version: 0.0.21 | Latest version: 0.1.0-RC1
```

## java
```
/usr/bin/java
openjdk version "21.0.13.1" 2026-11-17 LTS
OpenJDK Runtime Environment Temurin-21.0.13.1+2 (build 21.0.13.1+2-LTS)
OpenJDK 64-Bit Server VM Temurin-21.0.13.1+2 (build 21.0.13.1+2-LTS, mixed mode, sharing)
rc=0
```

## jar-ul
```
-rw-r--r-- 1 mcrunner mcrunner 8009491 Dec 12 00:14 /home/mcrunner/live-server/catserver.jar
zip: valid
```

## java -jar direct, 20 secunde
```
Loading libraries, please wait...
Current Java version (21.0.13.1) is not supported, please replace to Java8-16
2026-12-12 03:15:23,440 main WARN Advanced terminal features are not available in this environment
[03:15:24] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[03:15:24] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 21.0.13.1 by Eclipse Adoptium
[03:15:24] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[03:15:24] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[03:15:28] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[03:15:28] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[03:15:28] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[03:15:28] [main/INFO]: Applying Nashorn fix
[03:15:29] [main/INFO]: Applied Forge config corruption patch
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/util/Map$Entry (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.Map$Entry)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/util/concurrent/ForkJoinPool$ForkJoinWorkerThreadFactory (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.concurrent.ForkJoinPool$ForkJoinWorkerThreadFactory)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[03:15:32] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
(a expirat sau a esuat rc=1)
```
