# Memoria masinii

Generat: 2026-12-12T01:47:30Z

```
MemTotal:          47.0 GB
MemFree:           29.4 GB
MemAvailable:      31.1 GB
SwapTotal:          0.0 GB
SwapFree:           0.0 GB

== top 8 procese dupa RSS:
   RSS_MB  PID     SEC   CMD
     4512  1894660 195215 java -Xms128M -XX:MaxRAMPercentage=95.0
     3880  2458054 130   /home/mcrunner/live-server/jdk8/bin/java -Xms4G -Xmx4G
     2980  2260425 78359 java -XX:+UseG1GC -XX:G1HeapRegionSize=8M
     2810  2260426 78359 java -Xms128M -XX:MaxRAMPercentage=95.0
      663  2261259 78253 java -Xms128M -XX:MaxRAMPercentage=95.0
      145  1961045 159107 /opt/actions-runner-horasio/bin/Runner.Listener run --startu
      130  1960891 159118 /home/mcrunner/actions-runner/bin/Runner.Listener run --star
      126  2457701 162   /opt/actions-runner-horasio/bin/Runner.Worker spawnclient 15

== serverul live consuma:
   VmRSS:     3544 kB
   VmSwap:    0 kB
   Threads:   1 

== OOM killer: l-a omorat ceva?
   (dmesg nu se poate citi fara root, sau nu s-a intamplat nimic)
```
