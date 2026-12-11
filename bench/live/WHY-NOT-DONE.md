# De ce nu a ajuns la Done

Generat: 2026-12-11T23:37:42Z

## procese java
```
2436353      64 1041544 /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8 -jar catserver.jar nogui
```

## pid din fisier
```
2436342
```

## live.log
```
marime: 36099 bytes
--- primele 40:
Loading libraries, please wait...
2026-12-12 00:36:39,951 main WARN Advanced terminal features are not available in this environment
[00:36:40] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:36:40] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 1.8.0_422 by Temurin
[00:36:40] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:36:40] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:36:43] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:36:43] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:36:44] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:36:44] [main/INFO]: Applied Forge config corruption patch
[00:36:46] [main/INFO]: Initializing MixinExtras via org.embeddedt.modernfix.forge.shadow.mixinextras.service.MixinExtrasServiceImpl(version=0.3.2).
[00:36:47] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".
[00:36:47] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: Defaulting to no-operation (NOP) logger implementation
[00:36:47] [main/INFO]: [org.slf4j.helpers.Util:report:128]: SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.
[00:36:47] [main/INFO]: ModernFix reached bootstrap stage (9.675 s after launch)
[00:36:49] [main/INFO]: Injecting BlockStateBase cache population hook into getOpacityIfCached from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:36:49] [main/INFO]: Injecting BlockStateBase cache population hook into isConditionallyFullOpaque from ca.spottedleaf.starlight.mixin.common.blockstate.AbstractBlockStateMixin
[00:36:49] [main/INFO]: Using Java 8 class definer
[00:36:54] [main/INFO]: Vanilla bootstrap took 7043 milliseconds
[00:36:55] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[00:36:55] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[00:36:57] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[00:36:58] [main/WARN]: Configuration file /home/mcrunner/live-server/config/mapperbase-common.toml is not correct. Correcting
[00:36:58] [main/WARN]: Incorrect key bitumen was corrected from null to its default, SimpleCommentedConfig:{}. 
[00:36:58] [main/WARN]: Incorrect key bitumen.bitumenGeneration was corrected from null to its default, true. 
[00:36:58] [main/WARN]: Incorrect key bitumen.bitumenSize was corrected from null to its default, 24. 
[00:36:58] [main/WARN]: Incorrect key bitumen.bitumenChance was corrected from null to its default, 1. 
[00:36:58] [main/WARN]: Incorrect key bitumen.bitumenMinHeight was corrected from null to its default, 60. 
[00:36:58] [main/WARN]: Incorrect key bitumen.bitumenMaxHeight was corrected from null to its default, 68. 
[00:36:58] [main/WARN]: Incorrect key blacklist was corrected from null to its default, SimpleCommentedConfig:{}. 
[00:36:58] [main/WARN]: Incorrect key blacklist.bitumenWhitelist was corrected from null to its default, false. 
[00:36:58] [main/WARN]: Incorrect key blacklist.bitumenBiomeBlacklist was corrected from null to its default, [minecraft:mountains, minecraft:wooded_mountains, minecraft:modified_gravelly_mountains, minecraft:snowy_taiga_mountains, minecraft:gravelly_mountains, minecraft:shattered_savanna_plateau, minecraft:shattered_savanna, minecraft:badlands_plateau, minecraft:modified_badlands_plateau, minecraft:wooded_badlands_plateau, minecraft:modified_wooded_badlands_plateau, minecraft:nether_wastes, minecraft:soul_sand_valley, minecraft:basalt_deltas, minecraft:crimson_forest, minecraft:warped_forest, minecraft:the_end, minecraft:end_barrens, minecraft:end_midlands, minecraft:end_highlands, minecraft:small_end_islands, minecraft:the_void]. 
[00:36:58] [main/WARN]: Configuration file /home/mcrunner/live-server/config/modernfix-common.toml is not correct. Correcting
[00:36:58] [main/WARN]: Incorrect key blacklist_async_jei_plugins was corrected from null to its default, [jepb:jei_plugin]. 
[00:36:58] [main/WARN]: Configuration file /home/mcrunner/live-server/config/forge-common.toml is not correct. Correcting
[00:36:58] [main/WARN]: Incorrect key general was corrected from null to its default, SimpleCommentedConfig:{}. 
[00:36:58] [main/WARN]: Incorrect key general.defaultWorldType was corrected from null to its default, default. 
[00:36:58] [main/WARN]: Configuration file /home/mcrunner/live-server/config/supplementaries-common.toml is not correct. Correcting
[00:36:58] [main/WARN]: Incorrect key blocks was corrected from null to its default, SimpleCommentedConfig:{}. 
[00:36:58] [main/WARN]: Incorrect key blocks.globe was corrected from null to its default, SimpleCommentedConfig:{}. 
--- ultimele 20:
[00:37:32] [Worker-Main-1/INFO]: Preparing spawn area: 50%
[00:37:32] [Worker-Main-4/INFO]: Preparing spawn area: 54%
[00:37:33] [Worker-Main-3/INFO]: Preparing spawn area: 55%
[00:37:33] [Worker-Main-6/INFO]: Preparing spawn area: 57%
[00:37:34] [Worker-Main-8/INFO]: Preparing spawn area: 60%
[00:37:34] [Worker-Main-3/INFO]: Preparing spawn area: 64%
[00:37:35] [Worker-Main-6/INFO]: Preparing spawn area: 68%
[00:37:35] [Worker-Main-6/INFO]: Preparing spawn area: 71%
[00:37:36] [Worker-Main-8/INFO]: Preparing spawn area: 73%
[00:37:36] [Worker-Main-5/INFO]: Preparing spawn area: 76%
[00:37:37] [Worker-Main-4/INFO]: Preparing spawn area: 81%
[00:37:37] [Worker-Main-8/INFO]: Preparing spawn area: 84%
[00:37:38] [Worker-Main-10/INFO]: Preparing spawn area: 87%
[00:37:38] [Worker-Main-3/INFO]: Preparing spawn area: 90%
[00:37:39] [Worker-Main-2/INFO]: Preparing spawn area: 93%
[00:37:39] [Worker-Main-8/INFO]: Preparing spawn area: 96%
[00:37:40] [Server thread/INFO]: Time elapsed: 20915 ms
[00:37:40] [Server thread/INFO]: Done (28.330s)! For help, type "help"
[00:37:40] [Server thread/WARN]: Dedicated server took 62.161 seconds to load
[00:37:40] [VoiceChatServerThread/INFO]: Server started at port 24454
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
2026-12-12 00:37:44,985 main WARN Advanced terminal features are not available in this environment
[00:37:45] [main/INFO]: ModLauncher running: args [--gameDir, ., --launchTarget, fmlserver, --fml.forgeVersion, 36.2.39, --fml.mcpVersion, 20210115.111550, --fml.mcVersion, 1.16.5, --fml.forgeGroup, net.minecraftforge, nogui]
[00:37:45] [main/INFO]: ModLauncher 8.1.3+8.1.3+main-8.1.x.c94d18ec starting: java version 21.0.13.1 by Eclipse Adoptium
[00:37:46] [main/INFO]: Added Lets Encrypt root certificates as additional trust
[00:37:46] [main/INFO]: SpongePowered MIXIN Subsystem Version=0.8.4 Source=file:/home/mcrunner/live-server/libraries/org/spongepowered/mixin/0.8.4/mixin-0.8.4.jar Service=ModLauncher Env=SERVER
[00:37:48] [main/INFO]: Successfully loaded Mixin Connector [ca.spottedleaf.starlight.mixin.MixinConnector]
[00:37:48] [main/INFO]: Launching target 'fmlserver' with arguments [--gameDir, ., nogui]
[00:37:48] [main/INFO]: Loaded configuration file for ModernFix 5.18.0+mc1.16.5: 89 options available, 0 override(s) found
[00:37:48] [main/INFO]: Applying Nashorn fix
[00:37:49] [main/INFO]: Applied Forge config corruption patch
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/util/Map$Entry (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.Map$Entry)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/util/concurrent/ForkJoinPool$ForkJoinWorkerThreadFactory (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.util.concurrent.ForkJoinPool$ForkJoinWorkerThreadFactory)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
[00:37:50] [main/WARN]: Error loading class: java/lang/invoke/MethodHandles$Lookup (java.lang.IllegalArgumentException: Class file major version 65 is not supported by active ASM (version 9.0 supports class version 61), reading java.lang.invoke.MethodHandles$Lookup)
(a expirat sau a esuat rc=1)
```
