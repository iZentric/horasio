# Memoria masinii

Generat: 2026-12-12T02:00:07Z

```
MemTotal:          47.0 GB
MemFree:           29.6 GB
MemAvailable:      31.3 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4536  1894660 195972 java -Xms128M -XX:MaxRAMPercentage=95.0
     3616  2461140 98    /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     3010  2260425 79116 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 79116 java -Xms128M -XX:MaxRAMPercentage=95.0
      663  2261259 79010 java -Xms128M -XX:MaxRAMPercentage=95.0
      146  1961045 159864 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 159875 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      124  2460814 113   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3544 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
