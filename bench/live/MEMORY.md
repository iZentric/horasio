# Memoria masinii

Generat: 2026-12-12T01:42:38Z

```
MemTotal:          47.0 GB
MemFree:           29.8 GB
MemAvailable:      31.5 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4504  1894660 194924 java -Xms128M -XX:MaxRAMPercentage=95.0
     3597  2456789 114   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     2980  2260425 78067 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 78067 java -Xms128M -XX:MaxRAMPercentage=95.0
      663  2261259 77962 java -Xms128M -XX:MaxRAMPercentage=95.0
      145  1961045 158815 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 158826 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      127  2456462 134   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3548 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
