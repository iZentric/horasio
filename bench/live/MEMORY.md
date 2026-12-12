# Memoria masinii

Generat: 2026-12-12T01:32:06Z

```
MemTotal:          47.0 GB
MemFree:           30.2 GB
MemAvailable:      31.3 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4542  1894660 194291 java -Xms128M -XX:MaxRAMPercentage=95.0
     3648  2453992 111   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     2980  2260425 77435 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 77435 java -Xms128M -XX:MaxRAMPercentage=95.0
      659  2261259 77329 java -Xms128M -XX:MaxRAMPercentage=95.0
      144  1961045 158183 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 158193 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      127  2453646 140   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3544 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
