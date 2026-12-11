//! Farmer's Delight `StoveTileEntity` cook loop, ported to Rust.
//!
//! # What exactly was ported
//!
//! Only the per-slot integer arithmetic at the top of `cookAndOutputItems()`
//! and the cooling loop in `tick()`. Nothing else. The recipe lookup, the
//! `ItemStack` handling, the particle spawn and the "blocked above -> drop
//! items" branch all stay in Java, because all of them touch the world.
//!
//! The Java code this mirrors, verbatim from
//! `vectorwing/FarmersDelight` branch `1.16.5`, `tile/StoveTileEntity.java`:
//!
//! ```java
//! // cookAndOutputItems(), per slot i
//! if (!stoveStack.isEmpty()) {
//!     ++cookingTimes[i];
//!     if (cookingTimes[i] >= cookingTimesTotal[i]) { /* recipe, output */ }
//! }
//!
//! // tick(), the unlit branch
//! if (cookingTimes[i] > 0)
//!     cookingTimes[i] = MathHelper.clamp(cookingTimes[i] - 2, 0, cookingTimesTotal[i]);
//! ```
//!
//! # Why this is a legal thing to move
//!
//! Three of the four untouchables are untouched by construction: no registry
//! ID, no packet, no NBT field changes shape. `cookingTimes` and
//! `CookingTotalTimes` stay `int[]` inside the same `CompoundNBT` keys, so the
//! world save format is byte-identical. The client never sees the difference,
//! because the client's copy of the tile entity ticks its own `addParticles`
//! path and never calls this.
//!
//! # The one behaviour that had to be preserved, not "fixed"
//!
//! Java does **not** reset `cookingTimes[i]` when an item finishes. It empties
//! the slot (`inventory.setStackInSlot(i, ItemStack.EMPTY)`) and leaves the
//! counter at or above `cookingTimesTotal[i]` until `addItem()` writes `0` on
//! the next insertion. If the port reset it, a stove that had cooked 200 items
//! would restart each new item from zero — a *fix*, and therefore a behaviour
//! change, and therefore not a port. The counter is left alone here too, and
//! `tests/golden.rs` has a case with a counter far past its total that fails if
//! anyone "improves" it.
//!
//! # The `clamp` that is not a clamp
//!
//! `MathHelper.clamp(int, int, int)` in 1.16.5 is
//! `num < min ? min : (num > max ? max : num)`. With `max == cookingTimesTotal`
//! that upper bound is *not* the array length and can be anything a datapack
//! recipe says. A negative `cookingTimesTotal` would make `clamp` return a
//! negative number, and the port reproduces that instead of guarding it,
//! because a guard here would silently diverge on exactly the pack that
//! triggers it. `ERR_NEGATIVE` is raised only for a negative *current* time,
//! which Java can never produce.

/// Contract version. The Java side refuses to call a kernel whose version it
/// does not recognise, so an old `.so` left in the plugins folder degrades to
/// Java instead of interpreting `i32`s with the wrong meaning.
pub const ABI_VERSION: i32 = 1;

/// Everything went as expected.
pub const OK: i32 = 0;
/// `n` was negative, or one of the slices is shorter than `n`.
pub const ERR_LEN: i32 = -1;
/// A `cookingTimes[i]` was negative. Java cannot produce this; the caller is
/// passing a poisoned snapshot and the JVM must fall back to Java.
pub const ERR_NEGATIVE: i32 = -2;
/// `i32` overflow while incrementing. Only reachable if a caller feeds
/// `i32::MAX`, which means the save is already corrupt.
pub const ERR_OVERFLOW: i32 = -3;
/// The kernel panicked. The JVM must fall back to Java.
pub const ERR_PANIC: i32 = -4;
/// A pointer argument was null.
pub const ERR_NULL: i32 = -5;

/// Marker in `occupied`: slot holds an item (`!stack.isEmpty()` in Java).
pub const OCCUPIED: u8 = 1;
/// Marker in `ready`: this slot just crossed its total and Java must now run
/// the recipe lookup and spawn the output.
pub const READY: u8 = 1;

/// One lit-stove tick over all slots, in place.
///
/// `occupied[i] == OCCUPIED` reproduces `!stoveStack.isEmpty()`. `ready[i]` is
/// set to `READY` exactly when the Java `if (cookingTimes[i] >= total)` would
/// have fired, so the caller knows which slots need the expensive path.
///
/// Returns `OK`, or a negative code. On any error the caller must use the Java
/// path; `times` and `ready` are left partially written and must not be read.
pub fn cook_step_in_place(
    times: &mut [i32],
    totals: &[i32],
    occupied: &[u8],
    ready: &mut [u8],
    n: usize,
) -> i32 {
    if times.len() < n || totals.len() < n || occupied.len() < n || ready.len() < n {
        return ERR_LEN;
    }

    // Four slices advance in lockstep, so the index is unavoidable and the
    // shape that keeps it is zip. `enumerate` over the first slice and
    // subscripts for the rest would satisfy clippy and defeat its point; zip
    // makes the four-slices-are-the-same-length contract true by construction,
    // and the length check above is what makes the zip complete rather than
    // truncated.
    for (((t_slot, r_slot), occup), total) in times
        .iter_mut()
        .zip(ready.iter_mut())
        .zip(occupied.iter())
        .zip(totals.iter())
        .take(n)
    {
        let mut t = *t_slot;
        if t < 0 {
            return ERR_NEGATIVE;
        }
        *r_slot = 0;
        if *occup != OCCUPIED {
            continue;
        }
        // Java `++cookingTimes[i]` on an `int` wraps at i32::MAX. We refuse
        // instead of wrapping: a wrapped counter would read as "not done yet"
        // forever, which is a silent wrong answer rather than a loud one.
        t = match t.checked_add(1) {
            Some(v) => v,
            None => return ERR_OVERFLOW,
        };
        *t_slot = t;
        // Java compares against the stored total as-is, including a total of
        // zero or less, which makes the item finish on its first tick.
        if t >= *total {
            *r_slot = READY;
        }
    }

    OK
}

/// The unlit-stove cooling tick over all slots, in place.
///
/// Reproduces `cookingTimes[i] = MathHelper.clamp(cookingTimes[i] - 2, 0, total)`
/// only for slots where Java would have entered the `if (t > 0)` branch. Slots
/// at zero are left untouched, matching Java's skip.
pub fn cool_step_in_place(times: &mut [i32], totals: &[i32], n: usize) -> i32 {
    if times.len() < n || totals.len() < n {
        return ERR_LEN;
    }

    // Two slices, one index: zip again, for the same reason.
    for (t_slot, total) in times.iter_mut().zip(totals.iter()).take(n) {
        let t = *t_slot;
        if t < 0 {
            return ERR_NEGATIVE;
        }
        if t == 0 {
            continue; // Java: `if (cookingTimes[i] > 0)` — zero is skipped.
        }
        let dec = t - 2; // t >= 1, so this cannot underflow below i32::MIN
        // MathHelper.clamp(int, int, int), in Java's exact evaluation order.
        let min = 0;
        let max = *total;
        let clamped = if dec < min {
            min
        } else if dec > max {
            max
        } else {
            dec
        };
        *t_slot = clamped;
    }

    OK
}

/// Number of slots Java would treat as "finished, needs output" in this tick.
///
/// Exposed because the caller wants to skip allocating the recipe-query path
/// entirely when it returns zero, which is the common case on an idle stove.
pub fn count_ready(ready: &[u8], n: usize) -> i32 {
    ready.iter().take(n).filter(|&&v| v == READY).count() as i32
}

/// The JNI surface. Declared so the `#[no_mangle]` exports are compiled into
/// the `cdylib`; without this line the file is dead text and the `.so` exports
/// nothing the JVM can bind to. That exact mistake was made once in
/// `spatial_hash`, where `jni.rs` sat undeclared for a whole round.
pub mod jni;
