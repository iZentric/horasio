# Memoria masinii

Generat: 2026-12-12T02:10:58Z

```
MemTotal:          47.0 GB
MemFree:           29.7 GB
MemAvailable:      31.4 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4486  1894660 196623 java -Xms128M -XX:MaxRAMPercentage=95.0
     3664  2462642 134   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     3011  2260425 79767 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2822  2260426 79767 java -Xms128M -XX:MaxRAMPercentage=95.0
      663  2261259 79661 java -Xms128M -XX:MaxRAMPercentage=95.0
      146  1961045 160515 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      131  1960891 160526 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      127  2462314 151   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3552 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
