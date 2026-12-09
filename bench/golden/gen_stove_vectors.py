#!/usr/bin/env python3
"""Generate golden vectors for the stove kernel by simulating *Java* semantics.

The simulation below is transcribed line by line from
vectorwing/FarmersDelight branch 1.16.5, tile/StoveTileEntity.java, and from
MathHelper.clamp(int,int,int). It is deliberately written in Java's shape --
mutable int arrays, the same branch order, the same `>=` -- so that a reader
can diff it against the .java file by eye.

These vectors are the ground truth that tests/golden.rs asserts against.
"""
import json

def java_clamp(num, lo, hi):
    # net.minecraft.util.math.MathHelper.clamp(int,int,int) in 1.16.5
    return lo if num < lo else (hi if num > hi else num)

def java_tick_lit(times, totals, occupied):
    """cookAndOutputItems(): only the integer part, and which slots finished."""
    n = len(times)
    ready = [False]*n
    for i in range(n):
        if occupied[i]:
            times[i] = times[i] + 1
            if times[i] >= totals[i]:
                ready[i] = True
                # Java empties the SLOT here. It does NOT reset times[i].
    return ready

def java_tick_unlit(times, totals):
    for i in range(len(times)):
        if times[i] > 0:
            times[i] = java_clamp(times[i] - 2, 0, totals[i])

cases = []

def add(name, times, totals, occupied):
    t = list(times); to = list(totals); oc = list(occupied)
    ready = java_tick_lit(t, to, oc)
    cases.append({
        "name": name,
        "times_in": list(times),
        "totals": list(totals),
        "occupied": [int(x) for x in occupied],
        "times_after_lit": t,
        "ready": [int(x) for x in ready],
    })

# 1. Empty stove: nothing happens, nothing finishes.
add("empty", [0,0,0,0,0,0], [200,200,200,200,200,200], [0]*6)

# 2. One slot cooking, not yet done.
add("one_cooking", [5,0,0,0,0,0], [200,200,200,200,200,200], [1,0,0,0,0,0])

# 3. One slot crossing its total: finishes this tick, counter NOT reset.
add("one_finishes", [199,0,0,0,0,0], [200,200,200,200,200,200], [1,0,0,0,0,0])

# 4. Counter already far past total (Java never reset it). Must finish again,
#    and the counter must keep climbing. This is the case a "cleanup" breaks.
add("counter_past_total", [5000,0,0,0,0,0], [200,200,200,200,200,200], [1,0,0,0,0,0])

# 5. Total of zero: Java's `>=` fires on the very first tick.
add("total_zero", [0,0,0,0,0,0], [0,0,0,0,0,0], [1,1,1,1,1,1])

# 6. Negative total (datapack nonsense): Java fires immediately because `>=`
#    against a negative total is true on the first tick.
#
#    NOTE the input. The first version of this vector put -7 in *times*, which
#    is a value Java cannot produce and which the kernel correctly refuses with
#    ERR_NEGATIVE. The vector then demanded `rc == OK` and the Rust test would
#    have failed on its first real run — a test that had never been executed,
#    asserting something the code deliberately does not do. Found by
#    bench/stovesim.c, which transliterates both sides and runs them.
add("negative_total", [0,0,0,0,0,0], [-1,200,200,200,200,200], [1,1,1,1,1,1])

# 6b. A negative *current* time, which Java cannot produce. The kernel refuses
#     so the JVM falls back to Java; the Java side would happily increment it.
#     Asserted as a divergence, the same way overflow_guard is.
add("negative_time_guard", [0,-7,0,0,0,0], [200,200,200,200,200,200], [1,1,1,1,1,1])

# 7. Full stove, all six slots, mixed progress.
add("full_mixed", [10,199,0,400,1,0], [200,200,200,200,200,200], [1,1,1,1,1,1])

# 8. Near i32::MAX: Java wraps, we refuse. Recorded so the harness can assert
#    the DIVERGENCE deliberately instead of pretending it matches.
add("overflow_guard", [2147483647,0,0,0,0,0], [200,200,200,200,200,200], [1,0,0,0,0,0])

# Cool-down vectors, Java semantics.
cool = []
def add_cool(name, times, totals):
    t = list(times)
    java_tick_unlit(t, list(totals))
    cool.append({"name": name, "times_in": list(times), "totals": list(totals), "times_after": t})

add_cool("cool_from_10", [10,0,1,2,3,5000], [200,200,200,200,200,200])
add_cool("cool_to_zero", [1,2,0,0,3,4], [200,200,200,200,200,200])
add_cool("cool_above_total", [5000,0,0,0,0,0], [200,200,200,200,200,200])
add_cool("cool_zero_skipped", [0,0,0,0,0,0], [200,200,200,200,200,200])

def main():
    out = {"source": "vectorwing/FarmersDelight @ 1.16.5 tile/StoveTileEntity.java",
           "semantics": "Java, transcribed by hand in gen_stove_vectors.py",
           "lit": [c for c in cases
                   if c["name"] not in ("overflow_guard", "negative_time_guard")],
           "cool": cool,
           "divergence": {
               "overflow_guard": next(c for c in cases if c["name"] == "overflow_guard"),
               "why": ("Java's ++int wraps to -2147483648 and the slot then never "
                       "finishes. The kernel refuses with ERR_OVERFLOW so the JVM uses "
                       "the Java path. Recorded, not hidden."),
               "negative_time_guard": next(c for c in cases
                                           if c["name"] == "negative_time_guard"),
               "why_negative": ("A negative cookingTimes[i] is impossible in Java; it "
                                "means a poisoned snapshot. The kernel refuses with "
                                "ERR_NEGATIVE so the JVM falls back rather than "
                                "computing on garbage. Recorded, not hidden."),
           }}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
