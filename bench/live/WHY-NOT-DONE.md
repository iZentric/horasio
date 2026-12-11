# De ce nu a ajuns la Done

Generat: 2026-12-11T23:47:46Z

## procese java
```
2437276     462 1082188 /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8 -jar catserver.jar nogui
```

## pid din fisier
```
2437265
```

## live.log
```
marime: 11735 bytes
--- primele 40:
Loading libraries, please wait...
2026-12-12 00:40:09,209 main WARN Advanced terminal features are not available in this environment
[00:40:09] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:40:09] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 1.8.0_422 by Temurin
[00:40:10] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:40:10] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:40:14] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:40:14] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:40:14] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:40:15] [main/INFO]: Applied Forge config corruption patch
[00:40:17] [main/INFO]: Initializing MixinExtras via org.embeddedt.modernfix.forge.shadow.mixinextras.service.MixinExtrasServiceImpl(version=0.3.2).
[00:40:18] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[00:40:18] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Defaulting to no-operation (NOP) logger implementation
[00:40:18] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.
[00:40:18] [main/INFO]: ModernFix reached bootstrap stage (15.42 s after launch)
[00:40:20] [main/INFO]: Injecting BlockStateBase cache population hook into getOpacityIfCached from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:40:20] [main/INFO]: Injecting BlockStateBase cache population hook into isConditionallyFullOpaque from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:40:20] [main/INFO]: Using Java 8 class definer
[00:40:25] [main/INFO]: Vanilla bootstrap took 6892 milliseconds
[00:40:26] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[00:40:26] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[00:40:28] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[00:40:29] [modloading-worker-4/INFO]: Mapper Base setup started!
[00:40:29] [modloading-worker-1/INFO]: RoadStuff setup started!
[00:40:29] [modloading-worker-11/INFO]: Compatibility version 15
[00:40:29] [modloading-worker-11/INFO]: Loading plugins
[00:40:29] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[00:40:29] [modloading-worker-11/INFO]: Initializing plugins
[00:40:29] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
[00:40:30] [main/WARN]: Mods loaded with 2 warnings
[00:40:30] [main/WARN]: modernfix.no_lazydfu
[00:40:30] [main/WARN]: modernfix.perf_mod_warning
[00:40:31] [main/INFO]: Environment: authHost='https://authserver.mojang.com', accountsHost='https://api.mojang.com', sessionHost='https://sessionserver.mojang.com', servicesHost='https://api.minecraftservices.com', name='PROD'
[00:40:31] [main/INFO]: Bypassed Mojang DFU
[00:40:32] [main/INFO]: Reloading ResourceManager: Default, voicechat-forge-1.16.5-2.3.23.jar, forge-1.16.5-36.2.39-universal.jar, supplementaries-1.16.5-0.18.4b.jar, starlight-forge-1.0.0-RC2-1.16.5.jar, player-animation-lib-forge-0.4.0+1.16.5.jar, mapperbase-1.16.5-2.4.0.0.jar, roadstuff-1.16.5-4.3.0.jar, ferritecore-2.1.1-forge.jar, emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar, selene-1.16.5-1.9.0.jar, modernfix-forge-5.18.0+mc1.16.5.jar, bukkit
[00:40:32] [main/INFO]: Invalidating pack caches
[00:40:33] [Worker-Main-10/ERROR]: Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is missing following references: supplementaries:planter_rich (from supplementaries-1.16.5-0.18.4b.jar)
[00:40:33] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:brass_lantern as it's serializer returned null
[00:40:33] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:gold_gate as it's serializer returned null
[00:40:33] [Worker-Main-10/INFO]: Skipping loading recipe supplementaries:candelabra_silver as it's serializer returned null
--- ultimele 20:
[00:41:05] [Worker-Main-12/INFO]: Preparing spawn area: 55%
[00:41:05] [Worker-Main-4/INFO]: Preparing spawn area: 58%
[00:41:06] [Worker-Main-3/INFO]: Preparing spawn area: 59%
[00:41:06] [Worker-Main-6/INFO]: Preparing spawn area: 65%
[00:41:07] [Worker-Main-5/INFO]: Preparing spawn area: 68%
[00:41:08] [Worker-Main-3/INFO]: Preparing spawn area: 71%
[00:41:08] [Worker-Main-12/INFO]: Preparing spawn area: 73%
[00:41:09] [Worker-Main-3/INFO]: Preparing spawn area: 77%
[00:41:09] [Worker-Main-9/INFO]: Preparing spawn area: 80%
[00:41:10] [Worker-Main-8/INFO]: Preparing spawn area: 83%
[00:41:10] [Worker-Main-7/INFO]: Preparing spawn area: 84%
[00:41:11] [Worker-Main-8/INFO]: Preparing spawn area: 86%
[00:41:11] [Worker-Main-1/INFO]: Preparing spawn area: 90%
[00:41:12] [Worker-Main-9/INFO]: Preparing spawn area: 94%
[00:41:12] [Worker-Main-4/INFO]: Preparing spawn area: 97%
[00:41:13] [Server thread/INFO]: Time elapsed: 25663 ms
[00:41:13] [Server thread/INFO]: Done (33.958s)! For help, type "help"
[00:41:13] [Server thread/WARN]: Dedicated server took 69.589 seconds to load
[00:41:13] [VoiceChatServerThread/INFO]: Server started at port 24454
[00:42:14] [Timer-1/INFO]: Join CatServer Telegram group: https://t.me/CatServer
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
2026-12-12 00:47:48,878 main WARN Advanced terminal features are not available in this environment
[00:47:49] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:47:49] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 21.0.13.1 by Eclipse Adoptium
[00:47:49] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:47:50] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:47:52] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:47:52] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:47:53] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:47:53] [main/INFO]: Applying Nashorn fix
[00:47:54] [main/INFO]: Applied Forge config corruption patch
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/util/Map$Entry (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.Map$Entry)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/util/concurrent/ForkJoinPool$ForkJoinWorkerThreadFactory (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.concurrent.ForkJoinPool$ForkJoinWorkerThreadFactory)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:47:56] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
(a expirat sau a esuat rc=1)
```
