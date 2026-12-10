| payload | bytes | JDK ns/call | Rust ns/call | Rust vs JDK |
|---|---|---|---|---|
| chunk64k | 65536 | 4319091 | 2234129 | 0.52x faster |
| batch4k | 4096 | 58460 | 50163 | 0.86x faster |
| threshold256 | 256 | 18161 | 21463 | 1.18x slower |

VERDICT: faster on 2/3 payloads.
Wiring is justified only for the payloads that won, and the hook must
fall back for the rest -- a slower case inside a hot loop is worse than
no kernel at all.

Measured 2026-12-10T00:53:12Z on 4 cores, AMD EPYC 7763 64-Core Processor.
Both programs built and run in this job, on this machine.
