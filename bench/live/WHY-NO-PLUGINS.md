# De ce zero pluginuri, cu 14 jaruri pe disc

Generat: 2026-12-12T00:05:21Z

## ce e in plugins/
```
bStats 4096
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
8:plugin:
10:    enableDynmapCompatible: true
11:    enableEssentialsNewVersionCompatible: true
12:    enableMythicMobsPatcherCompatible: true
13:    enableWorldEditCompatible: true
--- marime: 386 bytes
```

## ce zice logul, in jurul lui Loading plugins
```
[00:58:06] [modloading-worker-11/INFO]: Forge mod loading, version 36.2.39, for MC 1.16.5 with MCP 20210115.111550
[00:58:06] [modloading-worker-11/INFO]: MinecraftForge v36.2.39 Initialized
[00:58:09] [main/INFO]: Potentially Dangerous alternative prefix `minecraft` for name `shulker_shell`, expected `supplementaries`. This could be a intended override, but in most cases indicates a broken mod.
[00:58:10] [modloading-worker-1/INFO]: Mapper Base setup started!
[00:58:10] [modloading-worker-2/INFO]: RoadStuff setup started!
[00:58:10] [modloading-worker-11/INFO]: Compatibility version 15
[00:58:10] [modloading-worker-11/INFO]: Loading plugins
[00:58:10] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[00:58:10] [modloading-worker-11/INFO]: Initializing plugins
[00:58:10] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
[00:58:11] [main/WARN]: Mods loaded with 2 warnings
[00:58:11] [main/WARN]: modernfix.no_lazydfu
[00:58:11] [main/WARN]: modernfix.perf_mod_warning
```

## warningurile complete despre pluginuri
```
[00:58:10] [modloading-worker-11/INFO]: Loading plugins
[00:58:10] [modloading-worker-11/INFO]: Loaded 0 plugin(s)
[00:58:10] [modloading-worker-11/INFO]: Initializing plugins
[00:58:10] [modloading-worker-11/INFO]: Initialized 0 plugin(s)
```
