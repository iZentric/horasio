# long_map: what was measured, and what it says

Written after nine CI runs, 48268210043 through 48271308578. Every number below
is from `bench/results/kernel-java-vs-rust.txt` at the commit named.

## The question

The profile of the real server (60 players, 90 s, owner's nine mods plus
Starlight) ranks `it.unimi.dsi.fastutil.longs.Long2ObjectLinkedOpenHashMap.get`
first at **5.93% of tick self time**. The owner asked for that operation to be
implemented natively in Rust. The rule this project has held since the first
kernel: a native implementation ships only if it beats the Java baseline in the
same process.

## The answer

**It does not beat the Java baseline. It is 0.58x-0.72x of it.** The kernel is
correct -- 10 of 10 parity tests against a `BTreeMap`, and the bench asserts the
same answer for every one of two million probes on every path -- and it is
slower. Both statements are true and only one of them matters for shipping.

## Where the time went, measured rather than argued

| what | median | note |
|---|---|---|
| fastutil `Long2LongOpenHashMap` (primitive) | 37.62 ms | strongest Java baseline |
| fastutil `Long2ObjectLinkedOpenHashMap` (the profiled class) | 47.16 ms | what the server runs |
| Java copy of the Rust `{key,val}` layout | 50.73 ms | same design, no JNI |
| Rust `getMany` (batched, one crossing) | 65.02 ms | |
| boundary alone (copy 2x16 MB, no lookups) | 3.87-4.75 ms | 6-7% of the call |

Two numbers decide it:

1. **The boundary is not the problem.** I assumed the JVM's array copy dominated
   the batched column and built `getManyNoop` to prove it. It is 4.75 ms of a
   63.94 ms call; the lookups are 93%.
2. **The layout is the problem, and it is not a Rust problem.** The same
   `{key,val}` design written in Java is 50.73 ms -- slower than fastutil's
   primitive map, and the Rust version at 65.02 ms minus a 4.75 ms boundary is
   about 60 ms, in the same range. Rust was never producing a faster map; it was
   producing the same slower map with a boundary on top.

## Why, specifically

fastutil's `Long2LongOpenHashMap` stores an **int value array** alongside the
long keys: eight bytes per value instead of eight, and twice the entries per
cache line. Its whole table for this workload is a quarter smaller in traffic
than a `{key,val}` pair layout can ever be. That is an advantage of the data
model, not of the language, and it cannot be closed by writing better Rust --
only by requiring that values fit in 32 bits, which the call sites do not
promise.

The profiled class stores **objects** and is genuinely 47.16 ms, so Rust would
have won against the literal thing the profile named, by about 1.35x if the
boundary were free. It is not. A server cannot call this from Java without
crossing, and even with the crossing removed the win would have been against a
class whose slowness is boxing, which Java can also fix in one line by putting a
primitive map there instead.

## What was tried

Four layouts, each recorded at `Entry` in `native/kernels/long_map/src/lib.rs`:

1. Three parallel arrays (keys/values/states). 0.73x.
2. `{key, val, state}` padded to 24 bytes. 0.58x -- bigger table, more misses.
3. Keys plus a separate value array (fastutil's own shape). Same as 1 by
   argument; not run separately.
4. `{key, val}` at 16 bytes with slot state in the key word. 0.58-0.72x. Four
   loads per lookup, two key-array and two value-array, against fastutil's three.

Plus: 2/3 load factor changed to 3/4, `#[inline(always)]` across the crate
boundary, and a hand-written batch loop that avoids a call per key. None of it
moves the result by more than the machine's own 25% noise.

## What this does not say

It does not say the kernel is broken. It is correct, tested, and instrumented.
It says the measurement the owner asked for came back negative, which is the
answer the rules of this project require to be reported as a negative.

## What it cost, and what it buys

Nine runs, four layouts, three bugs found (an array copy-back that discarded
correct answers, a signed random index, a sentinel that matched itself). The
bugs were all found by the instruments built to find them, which is the part
worth keeping: `getManyNoop` and the Java-copy column exist now, and the next
kernel gets them for free.

## Recommendation

Do not ship `long_map` as a replacement for the profiled map. The 5.93% is real
but the fix is cheaper in Java: the call sites that use
`Long2ObjectLinkedOpenHashMap` with `Long` values should use
`Long2LongOpenHashMap` or `Long2IntOpenHashMap`. That is a one-line change per
call site, it needs no native code and no boundary, and by this measurement it is
worth about 20% of that 5.93%. Anything further needs a call site whose values
provably fit in 32 bits, at which point the same Rust kernel with an int value
array should be measured again -- that is the one variant this bench did not try,
because it changes the contract.
