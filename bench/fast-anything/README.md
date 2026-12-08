# fast-anything, with our own port in it

`scan` finds the hot function, `port` scaffolds a crate and records the real
calls the app made, `verify` replays those calls against the port and compares.

The one part a human writes is `src/port.rs`. In the sandbox the pipeline stops
at `verify` because there is no cargo; on a runner it does not.

`warm_loop` is the demo function fast-anything profiles (`bench/verify_fast_anything.py`).
Porting it proves the loop, not the product. The product is the server's own
hotspot, which needs a loaded server to appear -- that is the next step, not
this one.
