# De ce nu a ajuns la Done

Generat: 2026-12-12T00:15:26Z

## procese java
```
2440731     510 3799384 /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8 -jar catserver.jar nogui
```

## pid din fisier
```
2440720
```

## live.log
```
marime: 27253 bytes
--- primele 40:
Loading libraries, please wait...
2026-12-12 01:06:58,031 main WARN Advanced terminal features are not available in this environment
[01:06:58] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[01:06:58] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 1.8.0_422 by Temurin
[01:06:58] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[01:06:58] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[01:07:04] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[01:07:04] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[01:07:06] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[01:07:07] [main/INFO]: Applied Forge config corruption patch
[01:07:09] [main/INFO]: Initializing MixinExtras via org.embeddedt.modernfix.forge.shadow.mixinextras.service.MixinExtrasServiceImpl(version=0.3.2).
[01:07:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[01:07:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Defaulting to no-operation (NOP) logger implementation
[01:07:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.
[01:07:11] [main/INFO]: ModernFix reached bootstrap stage (15.42 s after launch)
[01:07:12] [main/INFO]: Injecting BlockStateBase cache population hook into getOpacityIfCached from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[01:07:12] [main/INFO]: Injecting BlockStateBase cache population hook into isConditionallyFullOpaque from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[01:07:12] [main/INFO]: Using Java 8 class definer
[01:07:18] [main/INFO]: Vanilla bootstrap took 7261 milliseconds
[01:07:18] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[01:07:18] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[01:07:21] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[01:07:22] [modloading-worker-4/INFO]: Compatibility version 15
[01:07:22] [modloading-worker-11/INFO]: Mapper Base setup started!
[01:07:22] [modloading-worker-10/INFO]: RoadStuff setup started!
[01:07:22] [modloading-worker-4/INFO]: Loading plugins
[01:07:22] [modloading-worker-4/INFO]: Loaded 0 plugin(s)
[01:07:22] [modloading-worker-4/INFO]: Initializing plugins
[01:07:22] [modloading-worker-4/INFO]: Initialized 0 plugin(s)
[01:07:23] [main/WARN]: Mods loaded with 2 warnings
[01:07:23] [main/WARN]: modernfix.no_lazydfu
[01:07:23] [main/WARN]: modernfix.perf_mod_warning
[01:07:23] [main/INFO]: Environment: authHost='https://authserver.mojang.com', accountsHost='https://api.mojang.com', sessionHost='https://sessionserver.mojang.com', servicesHost='https://api.minecraftservices.com', name='PROD'
[01:07:24] [main/INFO]: Bypassed Mojang DFU
[01:07:25] [main/INFO]: Reloading ResourceManager: Default, voicechat-forge-1.16.5-2.3.23.jar, forge-1.16.5-36.2.39-universal.jar, supplementaries-1.16.5-0.18.4b.jar, starlight-forge-1.0.0-RC2-1.16.5.jar, player-animation-lib-forge-0.4.0+1.16.5.jar, mapperbase-1.16.5-2.4.0.0.jar, roadstuff-1.16.5-4.3.0.jar, ferritecore-2.1.1-forge.jar, emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar, selene-1.16.5-1.9.0.jar, modernfix-forge-5.18.0+mc1.16.5.jar, bukkit
[01:07:25] [main/INFO]: Invalidating pack caches
[01:07:26] [Worker-Main-10/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[01:07:26] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:brass_lantern as it's serializer returned null
[01:07:26] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:gold_gate as it's serializer returned null
[01:07:26] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:candelabra_silver as it's serializer returned null
--- ultimele 20:
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    +===================+[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |   SkinsRestorer   |[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |-------------------|[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    |  [34;1m[4m[21mStandalone Mode[0;39m[32;1m  |[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m    +===================+[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m----------------------------------------------[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[36;1m    Version: [31;1m15.12.6[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[36;1m    Commit: [31;1mc8c321f[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[36;1m    A new version ([32;1m15.12.7[36;1m) is available! Downloading update...[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[32;1m----------------------------------------------[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[34;1mDo you have issues? Read our troubleshooting guide: [33;1mhttps://skinsrestorer.net/docs/troubleshooting[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[34;1mWant to support SkinsRestorer or receive priority support? Become a supporter: [33;1mhttps://skinsrestorer.net/pricing[0;39m
[01:08:53] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[GitHubUpdate] Downloading update...[0;39m
[01:08:53] [Server thread/INFO]: [ProtocolLib] The updater found an update: 5.4.0 (Running 4.8.0). Download at https://www.spigotmc.org/resources/protocollib.1997/
[01:08:53] [Craft Scheduler Thread - 5/WARN]: There is a new EssentialsX version available for download: 2.22.0.
[01:08:53] [Craft Scheduler Thread - 5/WARN]: Download it here: https://essentialsx.net/downloads.html?branch=stable
[01:08:54] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[GitHubUpdate] Downloaded update in 1094ms[0;39m
[01:08:54] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[GitHubUpdate] Update saved as SkinsRestorer.jar[0;39m
[01:08:54] [Craft Scheduler Thread - 2/INFO]: [33;1m[[32;22mSkinsRestorer[33;1m] [0;39m[GitHubUpdate] The update will be loaded on the next server restart[0;39m
[01:08:56] [Craft Scheduler Thread - 2/INFO]: [ClaimChunk] An update for ClaimChunk is available! Your version: 0.0.21 | Latest version: 0.1.0-RC1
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
2026-12-12 01:15:29,644 main WARN Advanced terminal features are not available in this environment
[01:15:30] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[01:15:30] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 21.0.13.1 by Eclipse Adoptium
[01:15:30] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[01:15:30] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[01:15:33] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[01:15:33] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[01:15:34] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[01:15:34] [main/INFO]: Applying Nashorn fix
[01:15:34] [main/INFO]: Applied Forge config corruption patch
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/util/Map$Entry (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.Map$Entry)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/util/concurrent/ForkJoinPool$ForkJoinWorkerThreadFactory (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.concurrent.ForkJoinPool$ForkJoinWorkerThreadFactory)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[01:15:37] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
(a expirat sau a esuat rc=1)
```
