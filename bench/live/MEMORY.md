# Memoria masinii

Generat: 2026-12-12T01:54:27Z

```
MemTotal:          47.0 GB
MemFree:           29.7 GB
MemAvailable:      31.4 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4526  1894660 195632 java -Xms128M -XX:MaxRAMPercentage=95.0
     3648  2459637 123   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     2980  2260425 78775 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 78775 java -Xms128M -XX:MaxRAMPercentage=95.0
      663  2261259 78670 java -Xms128M -XX:MaxRAMPercentage=95.0
      146  1961045 159524 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 159534 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      127  2459299 140   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3528 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
