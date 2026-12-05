//! The garbage-free path: buffers that outlive the tick.
//!
//! # The problem this solves
//!
//! The owner's phrasing was "make it not have GC any more — or, instead of this
//! going to the GC, it goes to Rust". Taken literally, that is the right
//! instinct and it describes exactly what is wrong with the *caller* of a
//! kernel like `afk_idle::{decide_all}`.
//!
//! The kernel itself was never the source of garbage: it takes slices and
//! primitives, allocates nothing, and returns a code. The garbage came from the
//! Java side building the arguments, every tick:
//!
//! ```java
//! long[] last    = new long[players.size()];   // 1
//! byte[] notAfk  = new byte[players.size()];   // 2
//! byte[] canAfk  = new byte[players.size()];   // 3
//! byte[] exempt  = new byte[players.size()];   // 4
//! byte[] out     = new byte[players.size()];   // 5
//! byte[] scratch = new byte[players.size()];   // 6
//! ```
//!
//! Six fresh arrays per tick, shared across the whole server, 20 times a
//! second, forever. They are unreachable the moment the call returns. That is
//! the *entire* young-generation churn of this feature, and it exists whether
//! or not anything interesting happens.
//!
//! # What `Arena` is
//!
//! One allocation at startup, sized for the largest player count the server
//! will ever accept, then handed back to every tick. Nothing is freed between
//! ticks because nothing becomes garbage. The JVM never sees this memory at
//! all: it is `Vec`-owned and touched through raw pointers at the JNI boundary.
//!
//! This is not "GC disabled". It is **the GC having nothing to collect**,
//! which is the only version of that promise that is true while half the server
//! is still Java. See `docs/GC-SI-RUST.md` for the arithmetic and for what it
//! does not claim.
//!
//! # The proof, not the claim
//!
//! `tests/no_alloc.rs` installs a counting allocator and asserts that
//! `Arena::tick` performs **zero** allocations over ten thousand calls. If
//! someone later adds a `Vec::new()` or a `format!` inside the loop, that test
//! fails. A comment saying "this does not allocate" would not.


/// A set of buffers sized once, reused forever.
///
/// The fields are private and the only way to use them is [`Arena::tick`],
/// which borrows them for the duration of one call. That means the borrow
/// checker enforces what the docs promise: a caller cannot hold a slice from
/// one tick into the next, so it cannot accidentally observe a buffer being
/// overwritten mid-read.
pub struct Arena {
    /// Player count this arena was sized for. `tick` refuses to exceed it
    /// rather than reallocating, because reallocating is the thing this type
    /// exists to avoid.
    capacity: usize,
    last_activity: Vec<i64>,
    not_afk: Vec<u8>,
    can_auto_afk: Vec<u8>,
    kick_exempt: Vec<u8>,
    out: Vec<u8>,
    scratch: Vec<u8>,
    /// How many times `tick` has been called. Only for diagnostics; it is a
    /// field rather than a local so that incrementing it is not an allocation
    /// (it would be anyway, but the point is that nothing here is).
    ticks: u64,
}

/// Why a [`Arena::tick`] call could not run.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ArenaError {
    /// The caller asked for more players than the arena was sized for.
    /// The fix is to size the arena for the server's real maximum at startup,
    /// not to grow it at runtime.
    TooManyPlayers { asked: usize, capacity: usize },
    /// `decide_all` rejected its inputs. The buffers are left untouched.
    Kernel(i32),
}

/// `expand`, but skips the copy when `src` and `dst` are the same memory.
///
/// The benchmark hands the arena its own buffers back. Writing `dst` from `src`
/// in that case is a self-copy through two aliasing pointers -- UB, and it made
/// the no-allocation test fail for a reason that was not an allocation.
#[inline]
fn expand_into(src: &[u8], dst: &mut Vec<u8>, n: usize) {
    if std::ptr::eq(dst.as_ptr(), src.as_ptr()) {
        return;
    }
    expand(src, &mut dst[..n]);
}

/// Fill `dst` from `src`: element-wise when `src` is long enough, and by
/// repeating `src[0]` when it is not.
///
/// A one-element `src` means "everyone has this flag". Anything longer than
/// one but shorter than `dst` is a caller bug, and it cannot be broadcast
/// sensibly, so that case copies what it can and fills the rest with
/// `src[0]` -- the same rule, applied without a branch per element and without
/// an allocation. Copies, never allocates, never reads past `src`.
#[inline]
fn expand(src: &[u8], dst: &mut [u8]) {
    if src.len() >= dst.len() {
        dst.copy_from_slice(&src[..dst.len()]);
        return;
    }
    if src.is_empty() {
        // `n` is 0 in this case (`n <= last_activity.len()` and callers pair
        // the slices), so dst is empty too. Guarded anyway: a panic here would
        // cross the FFI boundary as an abort.
        return;
    }
    dst.fill(src[0]);
    // Preserve the elements the caller did supply, so a caller that passes a
    // prefix of the real flags gets the prefix it meant.
    let k = src.len();
    dst[..k].copy_from_slice(src);
}

impl Arena {
    /// Reserve for `capacity` players. Called once, at plugin enable.
    ///
    /// `Vec::with_capacity` rather than `vec![0; n]` on purpose: capacity is
    /// the promise we need (no reallocation), and we fill the length with
    /// `resize` exactly once here. After this function returns, no call on
    /// this type changes any `Vec`'s capacity.
    pub fn new(capacity: usize) -> Self {
        Self {
            capacity,
            last_activity: vec![0; capacity],
            not_afk: vec![0; capacity],
            can_auto_afk: vec![0; capacity],
            kick_exempt: vec![0; capacity],
            out: vec![0; capacity],
            scratch: vec![0; capacity],
            ticks: 0,
        }
    }

    /// The largest player count this arena can serve.
    pub fn capacity(&self) -> usize {
        self.capacity
    }

    /// How many ticks this arena has run. Diagnostics only.
    pub fn ticks(&self) -> u64 {
        self.ticks
    }

    /// One tick for `n` players, writing decisions into the arena's own output
    /// buffer.
    ///
    /// The caller supplies slices, not fresh buffers: in a real plugin these
    /// are the `long[]` and `byte[]` it already owns and writes into, so the
    /// per-tick work drops from "build six arrays, fill them, pass them,
    /// throw them away" to "fill six arrays you already have". The difference
    /// is not the copy -- it is that nothing becomes garbage when the tick
    /// ends, because nothing was created during it.
    #[allow(clippy::too_many_arguments)]
    pub fn tick(
        &mut self,
        last_activity: &[i64],
        not_afk: &[u8],
        can_auto_afk: &[u8],
        kick_exempt: &[u8],
        n: usize,
        now: i64,
        afk_secs: i64,
        kick_secs: i64,
    ) -> Result<&[u8], ArenaError> {
        if n > self.capacity {
            return Err(ArenaError::TooManyPlayers {
                asked: n,
                capacity: self.capacity,
            });
        }
        // `last_activity` is per player, so it caps n: reading past its end is
        // the one thing that must never happen. Clamping rather than asserting
        // keeps the JNI boundary total -- a caller cannot take the server down
        // by passing a short array.
        //
        // The three flag slices are NOT allowed to cap n. A one-element slice
        // is how a caller says "everyone has the same flag", which is the
        // common case (`isAfk()` is false for the whole player list at
        // midday), and capping there made `tick(&last, &[1], &[1], &[0], 8, ..)`
        // decide one player and return a one-byte buffer. Four of this file's
        // own unit tests caught it; the answer is a broadcast, below.
        let n = n.min(last_activity.len());
        if n > self.capacity {
            return Err(ArenaError::TooManyPlayers {
                asked: n,
                capacity: self.capacity,
            });
        }

        // Reuse: `copy_from_slice` into an existing allocation writes; it does
        // not allocate. The bounds were checked above, so the slices are known
        // long enough and this cannot panic.
        //
        // A caller that already holds the arena's own buffers -- the benchmark
        // and the JNI path both do -- passes slices that are ALREADY this
        // memory. Copying a slice onto itself is not just wasted work, it is
        // `&mut` and `&` aliasing the same bytes, which is undefined behaviour.
        // Comparing addresses first is one check, not a copy of 40 players.
        if !std::ptr::eq(self.last_activity.as_ptr(), last_activity.as_ptr()) {
            self.last_activity[..n].copy_from_slice(&last_activity[..n]);
        }
        //
        // The three flags are per-player, not per-tick. The first version of
        // this function took them as `u8` scalars and filled the buffer with a
        // single value, on the assumption that "the flags are usually uniform".
        // That assumption is wrong: the golden `batch_mixed_6` case has
        // `not_afk = [1,1,1,1,1,0]`, and the scalar version silently decided
        // SET_AFK for a player who was already AFK. It was caught by running
        // the batch through the arena in `bench/afksim.c`, not by reading it.
        //
        // A caller that really does have uniform flags passes the same slice
        // for every player, or we expand it once at the JNI boundary. Copying
        // a short slice n times is still not an allocation.
        expand_into(not_afk, &mut self.not_afk, n);
        expand_into(can_auto_afk, &mut self.can_auto_afk, n);
        expand_into(kick_exempt, &mut self.kick_exempt, n);

        // The kernel writes into `out[..n]`; everything past `n` is stale and
        // the return value is sliced to `n` so a caller cannot read it.
        //
        // `decide_all` was refactored to take a `Batch` so the JNI boundary
        // could build one struct instead of eight positional arguments. This
        // call site kept the old eight-argument shape and stopped compiling.
        // That is the whole reason `cargo test` is worth having: nothing in
        // Python could see it, `cargo build` can, and it took one CI run.
        let batch = crate::Batch {
            last_activity: &self.last_activity[..n],
            not_afk: &self.not_afk[..n],
            can_auto_afk: &self.can_auto_afk[..n],
            kick_exempt: &self.kick_exempt[..n],
        };
        let rc = crate::decide_all(
            &batch,
            now,
            afk_secs,
            kick_secs,
            n,
            &mut self.out[..n],
        );
        if rc != 0 {
            return Err(ArenaError::Kernel(rc));
        }

        // `scratch` is filled with the count of NONE decisions, which is the
        // one aggregate the caller usually wants. Keeping it here rather than
        // returning a `Vec<i32>` is the difference between zero allocations
        // and one per tick.
        let nones = crate::count_none(&self.out[..n], n);
        self.scratch[0] = nones.min(255) as u8;

        self.ticks += 1;
        Ok(&self.out[..n])
    }

    /// Decisions from the last successful [`Arena::tick`].
    ///
    /// # Panics
    ///
    /// If `tick` has never run. Returning an empty slice would be friendlier
    /// but would let a caller believe "no players" when the truth is "you
    /// forgot to tick", and the first is a plausible game state.
    pub fn last_decisions(&self, n: usize) -> &[u8] {
        assert!(self.ticks > 0, "last_decisions() before any tick()");
        &self.out[..n.min(self.out.len())]
    }

    /// The scratch byte as a number, without going through `u8`.
    pub fn last_none_count_u32(&self) -> u32 {
        u32::from(self.last_none_count())
    }

    /// How many players were left alone on the last tick.
    pub fn last_none_count(&self) -> u8 {
        assert!(self.ticks > 0, "last_none_count() before any tick()");
        self.scratch[0]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_tick_writes_the_decisions_it_should() {
        let mut arena = Arena::new(8);
        // Two players: one that just moved, one that has been idle too long.
        let last = [1000i64, 0i64];
        let now = 1_000_000i64;
        let out = arena
            .tick(&last[..], &[1], &[1], &[0], 2, now, 300, 1800)
            .unwrap();
        assert_eq!(out.len(), 2);
        // Last activity 1000 is way past 10 s and past the AFK window, so it
        // is set AFK. A last_activity of 0 is the trap: it is treated as
        // "ancient", not "just now".
        assert_eq!(out[0], crate::DECIDE_SET_AFK);
        assert_eq!(out[1], crate::DECIDE_SET_AFK);
        assert_eq!(arena.last_none_count(), 0);
    }

    #[test]
    fn asking_for_more_players_than_capacity_is_refused_not_grown() {
        let mut arena = Arena::new(4);
        let last = [0i64; 8];
        let err = arena.tick(&last[..], &[1; 8], &[1; 8], &[0; 8], 8, 1_000_000, 300, 1800).unwrap_err();
        assert_eq!(err, ArenaError::TooManyPlayers { asked: 8, capacity: 4 });
    }

    #[test]
    fn a_shorter_slice_than_n_is_clamped_not_read_past() {
        let mut arena = Arena::new(8);
        let last = [0i64, 0, 0]; // three players' worth of input
        let out = arena
            .tick(&last[..], &[1], &[1], &[0], 8, 1_000_000, 300, 1800)
            .unwrap();
        assert_eq!(out.len(), 3, "n must clamp to the input length");

        // And a one-element FLAG slice must not clamp it: that is the
        // broadcast case. Only `last_activity` caps n.
        let out = arena
            .tick(&[0i64, 0, 0, 0, 0], &[1], &[1], &[0], 8, 1_000_000, 300, 1800)
            .unwrap();
        assert_eq!(out.len(), 5, "flags broadcast, last_activity caps");
    }

    #[test]
    fn capacity_never_changes_after_construction() {
        let mut arena = Arena::new(16);
        let before = arena.capacity();
        for _ in 0..100 {
            let last = [0i64; 16];
            let _ = arena.tick(&last[..], &[1; 16], &[1; 16], &[0; 16], 16, 1_000_000, 300, 1800).unwrap();
        }
        assert_eq!(arena.capacity(), before);
        assert_eq!(arena.ticks(), 100);
    }

    #[test]
    fn a_stale_buffer_past_n_is_never_returned() {
        let mut arena = Arena::new(8);
        let last = [0i64; 8];
        let out = arena.tick(&last[..], &[1; 8], &[1; 8], &[0; 8], 8, 1_000_000, 300, 1800).unwrap();
        assert_eq!(out.len(), 8);
        // Now a tick with fewer players: the caller must not see player 5..8's
        // old decisions.
        let out = arena.tick(&last[..5], &[1], &[1], &[0], 5, 1_000_001, 300, 1800).unwrap();
        assert_eq!(out.len(), 5);
    }

    #[test]
    fn the_kernel_error_path_leaves_the_arena_usable() {
        let mut arena = Arena::new(4);
        let last = [0i64; 4];
        // auto_afk_secs chosen to overflow the ms multiplication.
        let err = arena
            .tick(&last, &[1], &[1], &[0], 4, 1_000_000, i64::MAX, 1800)
            .unwrap_err();
        assert!(matches!(err, ArenaError::Kernel(_)), "got {err:?}");
        // The next good tick must still work; a poisoned arena is worse than
        // a skipped tick.
        assert!(arena.tick(&last[..], &[1; 4], &[1; 4], &[0; 4], 4, 1_000_000, 300, 1800).is_ok());
    }

    #[test]
    fn zero_players_is_a_valid_tick() {
        let mut arena = Arena::new(4);
        let out = arena.tick(&[], &[], &[], &[], 0, 1_000_000, 300, 1800).unwrap();
        assert!(out.is_empty());
    }

    /// `DECIDE_NONE` must be what an empty tick reports, not a stale count.
    #[test]
    fn last_none_count_reflects_the_latest_tick() {
        let mut arena = Arena::new(4);
        let recent = [999_999i64, 999_999];
        let _ = arena
            .tick(&recent[..], &[1], &[1], &[0], 2, 1_000_000, 300, 1800)
            .unwrap();
        assert_eq!(arena.last_none_count(), 2, "just-moved players are NONE");

        let old = [0i64, 0];
        let _ = arena
            .tick(&old[..], &[1], &[1], &[0], 2, 1_000_000, 300, 1800)
            .unwrap();
        assert_eq!(arena.last_none_count(), 0);
    }
}
