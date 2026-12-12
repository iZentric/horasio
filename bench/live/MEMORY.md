# Memoria masinii

Generat: 2026-12-12T01:38:44Z

```
MemTotal:          47.0 GB
MemFree:           29.7 GB
MemAvailable:      31.4 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4504  1894660 194690 java -Xms128M -XX:MaxRAMPercentage=95.0
     3701  2455465 117   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     2980  2260425 77833 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 77833 java -Xms128M -XX:MaxRAMPercentage=95.0
      659  2261259 77727 java -Xms128M -XX:MaxRAMPercentage=95.0
      144  1961045 158581 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 158592 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      126  2455136 133   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3544 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
