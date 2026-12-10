# packet hook, 2026-12-10T06:26:20Z

The question: does a byte go THROUGH the Rust kernel, or does the
library only load? `backend: nativ activ` answered the second
question for every kernel in this repo and never the first.

```
OK 65536 -> 45474 bytes native
packet compress: native=1 java=0 (100.0% native) in=65536B out=45474B (30.6% smaller) refusals=0

```
