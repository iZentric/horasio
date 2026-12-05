# OxiHybrid native workspace

One crate today, room for more. Every kernel follows the same contract, which
is stricter than "it is faster":

1. **Caller-owned buffers.** The Java side allocates a direct `ByteBuffer` per
   tick and reuses it. No Rust allocation, ever.
2. **No panic across the boundary.** Every export body sits inside
   `catch_unwind` and returns a negative code instead. The JVM reads a
   negative code as "run the Java path".
3. **Exact or off.** A kernel that changes an observable result ships
   disabled and is documented as such.
4. **The oracle is the reference.** The brute-force implementation lives in
   the same crate as the fast one, so the parity test cannot drift away from
   what it is checking.

## Status

| Crate | Compiled here? | Why |
|---|---|---|
| `kernels/spatial_hash` | **No** | This sandbox cannot obtain a Rust toolchain. `rustup` and `static.rust-lang.org` are unreachable, and the npm `rustc` package fetches its payload from the same unreachable host. |

That is a statement about the sandbox, not about the code. The algorithm
contract is verified independently by `bench/oracle/parity_reference.py`, which
implements the same two paths in Python and runs here. It proves the pair
ordering and set-equality contract; it does not prove the Rust compiles.

## Build

```bash
cargo build --release
```

Release profile is set in the workspace `Cargo.toml`: LTO on, one codegen
unit, no CPU-specific target, so the artifact runs on the owner's i7-14700F
and on a Ryzen alike.
## Nota din vechiul director `nativ/`

Era gol (un README, zero cod). Scos ca să nu existe două directoare care par a fi "locul unde stă Rust-ul": `native/` e singurul.

Reguli care se aplică din prima linie:
- un singur apel JNI per tick per kernel (nu per entitate, nu per bloc)
- date împachetate în direct ByteBuffer, refolosit între tick-uri
- `catch_unwind` pe fiecare funcție exportată, coduri de eroare în loc de panic
- zero alocare în buclele fierbinți
- nicio mutare de lume din cod nativ
- rezultate deterministe
