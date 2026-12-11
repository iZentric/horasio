# De ce nu a ajuns la Done

Generat: 2026-12-11T23:56:18Z

## procese java
```
2438413     442 976000 /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8 -jar catserver.jar nogui
```

## pid din fisier
```
2438402
```

## live.log
```
marime: 9846 bytes
--- primele 40:
Loading libraries, please wait...
2026-12-12 00:48:58,641 main WARN Advanced terminal features are not available in this environment
[00:48:58] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:48:58] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 1.8.0_422 by Temurin
[00:48:59] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:48:59] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:49:06] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:49:06] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:49:07] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:49:07] [main/INFO]: Applied Forge config corruption patch
[00:49:09] [main/INFO]: Initializing MixinExtras via org.embeddedt.modernfix.forge.shadow.mixinextras.service.MixinExtrasServiceImpl(version=0.3.2).
[00:49:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[00:49:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Defaulting to no-operation (NOP) logger implementation
[00:49:10] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.
[00:49:10] [main/INFO]: ModernFix reached bootstrap stage (14.63 s after launch)
[00:49:11] [main/INFO]: Injecting BlockStateBase cache population hook into getOpacityIfCached from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:49:11] [main/INFO]: Injecting BlockStateBase cache population hook into isConditionallyFullOpaque from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:49:11] [main/INFO]: Using Java 8 class definer
[00:49:16] [main/INFO]: Vanilla bootstrap took 6322 milliseconds
[00:49:17] [modloading-worker-4/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[00:49:17] [modloading-worker-4/INFO]: MinecraftForge v36.2.39 Initialized
[00:49:19] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[00:49:19] [modloading-worker-12/INFO]: Mapper Base setup started!
[00:49:19] [modloading-worker-11/INFO]: Compatibility version 15
[00:49:19] [modloading-worker-8/INFO]: RoadStuff setup started!
[00:49:20] [modloading-worker-11/INFO]: Loading plugins
[00:49:20] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[00:49:20] [modloading-worker-11/INFO]: Initializing plugins
[00:49:20] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
[00:49:20] [Thread-1/INFO]: Please use /mfsrc to reload any changed mod config files
[00:49:20] [main/WARN]: Mods loaded with 2 warnings
[00:49:20] [main/WARN]: modernfix.no_lazydfu
[00:49:20] [main/WARN]: modernfix.perf_mod_warning
[00:49:21] [main/INFO]: Environment: authHost='https://authserver.mojang.com', accountsHost='https://api.mojang.com', sessionHost='https://sessionserver.mojang.com', servicesHost='https://api.minecraftservices.com', name='PROD'
[00:49:21] [main/INFO]: Bypassed Mojang DFU
[00:49:22] [main/INFO]: Reloading ResourceManager: Default, voicechat-forge-1.16.5-2.3.23.jar, forge-1.16.5-36.2.39-universal.jar, supplementaries-1.16.5-0.18.4b.jar, starlight-forge-1.0.0-RC2-1.16.5.jar, player-animation-lib-forge-0.4.0+1.16.5.jar, mapperbase-1.16.5-2.4.0.0.jar, roadstuff-1.16.5-4.3.0.jar, ferritecore-2.1.1-forge.jar, emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar, selene-1.16.5-1.9.0.jar, modernfix-forge-5.18.0+mc1.16.5.jar, bukkit
[00:49:22] [main/INFO]: Invalidating pack caches
[00:49:23] [Worker-Main-10/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[00:49:23] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:brass_lantern as it's serializer returned null
[00:49:23] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:gold_gate as it's serializer returned null
--- ultimele 20:
[00:49:28] [Server thread/INFO]: Using 4 threads for Netty based IO
[00:49:28] [Server thread/INFO]: Debug logging is enabled
[00:49:29] [Server thread/INFO]: Starting locating executor service with thread pool size of 1
[00:49:29] [Server thread/INFO]: Preparing level "world"
[00:49:29] [Server thread/INFO]: Server permissions file permissions.yml is empty, ignoring it
[00:49:29] [Server thread/INFO]: Preparing start region for dimension minecraft:overworld
[00:49:34] [Server thread/INFO]: Preparing spawn area: 0%
[00:49:34] [Server thread/INFO]: Preparing spawn area: 4%
[00:49:35] [Server thread/INFO]: Preparing spawn area: 20%
[00:49:35] [Worker-Main-12/INFO]: Preparing spawn area: 83%
[00:49:39] [Worker-Main-5/INFO]: Preparing spawn area: 84%
[00:49:39] [Worker-Main-17/INFO]: Preparing spawn area: 87%
[00:49:40] [Worker-Main-3/INFO]: Preparing spawn area: 90%
[00:49:40] [Worker-Main-7/INFO]: Preparing spawn area: 94%
[00:49:41] [Worker-Main-3/INFO]: Preparing spawn area: 96%
[00:49:41] [Server thread/INFO]: Time elapsed: 11907 ms
[00:49:41] [Server thread/INFO]: Done (12.556s)! For help, type "help"
[00:49:41] [Server thread/WARN]: Dedicated server took 45.844 seconds to load
[00:49:41] [VoiceChatServerThread/INFO]: Server started at port 24454
[00:50:43] [Timer-1/INFO]: Join CatServer Telegram group: https://t.me/CatServer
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
2026-12-12 00:56:21,504 main WARN Advanced terminal features are not available in this environment
[00:56:22] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:56:22] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 21.0.13.1 by Eclipse Adoptium
[00:56:22] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:56:22] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:56:27] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:56:27] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:56:28] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:56:28] [main/INFO]: Applying Nashorn fix
[00:56:28] [main/INFO]: Applied Forge config corruption patch
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/util/Map$Entry (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.Map$Entry)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/util/concurrent/ForkJoinPool$ForkJoinWorkerThreadFactory (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.concurrent.ForkJoinPool$ForkJoinWorkerThreadFactory)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:56:31] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
(a expirat sau a esuat rc=1)
```
