//! Random-tick position selection, ported 1:1 from Lithium.
//!
//! # Where this comes from
//!
//! `CaffeineMC/lithium`, `common/src/main/java/net/caffeinemc/mods/lithium/mixin/
//! alloc/chunk_random/LevelMixin.java`, read 2026-12-08. The whole method:
//!
//! ```java
//! @Mixin(Level.class)
//! public class LevelMixin implements ChunkRandomSource {
//!     @Shadow protected int randValue;
//!
//!     public void lithium$getRandomPosInChunk(int x, int y, int z, int mask,
//!                                             BlockPos.MutableBlockPos out) {
//!         this.randValue = this.randValue * 3 + 1013904223;
//!         int rand = this.randValue >> 2;
//!         out.set(x + (rand & 15), y + (rand >> 16 & mask), z + (rand >> 8 & 15));
//!     }
//! }
//! ```
//!
//! # Why this is the one worth porting
//!
//! Vanilla picks random-tick positions per section by calling into
//! `Level.random`, an `AtomicLong`-backed `RandomSource` shared by the whole
//! server. Under any concurrency that is a contended atomic on the hottest path
//! in the game, and it is asked 3 times per section per tick, tens of thousands
//! of times a second.
//!
//! Lithium's replacement is a plain integer LCG on a field of the level. Three
//! arithmetic ops, no allocation, no atomic, no lock. It is the same shape of
//! optimisation the owner asked for: **not a different game, the same question
//! answered without the cost.**
//!
//! # The part that must not drift
//!
//! The bit layout is load-bearing and is copied exactly:
//!
//! * `rand & 15`      -- x offset inside a 16-wide chunk column
//! * `rand >> 8 & 15` -- z offset, the same width
//! * `rand >> 16 & mask` -- y offset, masked by the section's height
//!
//! Change any shift and random ticks land in a different distribution: crops grow
//! at a different rate, ice forms elsewhere, leaf decay shifts. That is not a
//! crash, it is a server that feels subtly wrong, which is worse. The tests below
//! pin the exact bits for that reason.
//!
//! # The state
//!
//! `randValue` is a field of the level in Lithium, advanced across every call, so
//! the sequence is shared by everything that asks. Here it is caller-owned: the
//! Java side keeps one `int` per level and passes it in, then stores what comes
//! back. Rust holds no state between calls, because a kernel that remembers
//! something is a kernel that can disagree with the server after a reload.

/// One LCG step, exactly as upstream: multiply by 3, add the constant.
///
/// In Rust this must be wrapping: Lithium relies on Java's `int` overflow, which
/// panics in a debug build and is undefined in C. `wrapping_*` makes the intent
/// explicit and the behaviour identical to the original.
#[inline]
pub fn next_rand(state: i32) -> i32 {
    state.wrapping_mul(3).wrapping_add(1_013_904_223)
}

/// A random-tick target inside a section.
///
/// Offsets are relative to the section origin, in the range 0..15 for x and z and
/// `0..=mask` for y, which is what the game expects from `getRandomPosInChunk`.
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub struct Pos {
    pub x: i32,
    pub y: i32,
    pub z: i32,
}

/// The position, from a state that has already been advanced.
///
/// Split from [`next_rand`] so the caller can advance once and ask several times
/// if it ever needs to; upstream advances and asks in one breath, and the batch
/// entry point below does the same.
#[inline]
pub fn pos_from_rand(rand_shifted: i32, x: i32, y: i32, z: i32, mask: i32) -> Pos {
    Pos {
        x: x + (rand_shifted & 15),
        y: y + ((rand_shifted >> 16) & mask),
        z: z + ((rand_shifted >> 8) & 15),
    }
}

/// Fill `n` sections' worth of random-tick targets in one call.
///
/// `origins` is `3 * n` values: x, y, z per section. `mask` is the section height
/// mask, which the caller knows and this kernel does not need to guess.
///
/// Writes `3 * n` values into `out`, and returns the **new state** the caller
/// must store back, or a negative code on refusal.
///
/// The state is returned rather than mutated in place because a native call that
/// writes through a caller pointer is a call that can leave the caller's world
/// half-advanced if it fails midway. Returning it means the caller either takes
/// the whole new state or keeps the old one.
///
/// # Safety
///
/// `origins` must point to at least `n` `i32`s and `out` to at least
/// `3 * n`; `out_len` is the caller's promise about that second length, and a
/// value below `3 * n` returns -1 instead of writing. Both pointers are
/// null-checked on entry. Neither may alias the other: the write loop reads
/// `origins[i]` after having written earlier `out` slots, so overlapping
/// buffers would feed the function its own output.
#[no_mangle]
pub unsafe extern "C" fn oxi_random_tick_batch(
    state: i32,
    origins: *const i32,
    mask: i32,
    n: i32,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    if n < 0 || origins.is_null() || out.is_null() {
        return -1;
    }
    let need = (n as i64) * 3;
    if (out_len as i64) < need {
        return -1;
    }
    if n == 0 {
        return state;
    }
    // `mask` must be a low-bit mask; anything else would let y escape the section
    // and random ticks would address blocks that do not exist there.
    if mask < 0 || (mask & (mask.wrapping_add(1))) != 0 {
        return -1;
    }

    let mut s = state;
    for i in 0..n as usize {
        s = next_rand(s);
        let r = s >> 2;
        let x = *origins.add(i * 3);
        let y = *origins.add(i * 3 + 1);
        let z = *origins.add(i * 3 + 2);
        let p = pos_from_rand(r, x, y, z, mask);
        *out.add(i * 3) = p.x;
        *out.add(i * 3 + 1) = p.y;
        *out.add(i * 3 + 2) = p.z;
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_lcg_matches_java_int_overflow() {
        // Java: int s = 0; s = s*3 + 1013904223;
        assert_eq!(next_rand(0), 1_013_904_223);
        // One more step, computed with wrapping arithmetic by hand.
        let expected = 1_013_904_223i32
            .wrapping_mul(3)
            .wrapping_add(1_013_904_223);
        assert_eq!(next_rand(next_rand(0)), expected);
    }

    #[test]
    fn zero_state_still_advances() {
        // A state of zero must not be a fixed point; upstream has none.
        assert_ne!(next_rand(0), 0);
    }

    #[test]
    fn bit_layout_is_exactly_upstreams() {
        // Choose a state whose shifted value has known bits.
        // r & 15 == 3, (r>>8)&15 == 5, (r>>16)&1 == 1  =>  r = 0x1_0503 << 2 ... we
        // build r directly and check the three fields, since the shifts are the
        // contract.
        let r: i32 = (1 << 16) | (5 << 8) | 3;
        let p = pos_from_rand(r, 0, 0, 0, 15);
        assert_eq!(p.x, 3);
        assert_eq!(p.z, 5);
        assert_eq!(p.y, 1);
    }

    #[test]
    fn y_is_masked_by_the_section_height() {
        let r: i32 = 0x00FF_0000;
        // mask 3 allows y 0..3; anything above is clipped into the section.
        let p = pos_from_rand(r, 0, 0, 0, 3);
        assert!((0..=3).contains(&p.y), "y escaped the section: {}", p.y);
    }

    #[test]
    fn x_and_z_never_exceed_fifteen() {
        let mut s = 12345;
        for _ in 0..1000 {
            s = next_rand(s);
            let p = pos_from_rand(s >> 2, 0, 0, 0, 15);
            assert!((0..16).contains(&p.x));
            assert!((0..16).contains(&p.z));
        }
    }

    #[test]
    fn batch_returns_the_state_the_caller_must_store() {
        let origins = [0i32; 3];
        let mut out = [0i32; 3];
        let s0 = 7;
        let s1 = unsafe { oxi_random_tick_batch(s0, origins.as_ptr(), 15, 1, out.as_mut_ptr(), 3) };
        assert_eq!(s1, next_rand(s0));
    }

    #[test]
    fn batch_advances_once_per_section() {
        let origins = [0i32; 6];
        let mut out = [0i32; 6];
        let s0 = 99;
        let s2 = unsafe { oxi_random_tick_batch(s0, origins.as_ptr(), 15, 2, out.as_mut_ptr(), 6) };
        assert_eq!(s2, next_rand(next_rand(s0)));
    }

    #[test]
    fn a_bad_mask_is_refused() {
        // mask 5 is not a low-bit mask: y could land outside the section.
        let origins = [0i32; 3];
        let mut out = [0i32; 3];
        let rc = unsafe { oxi_random_tick_batch(1, origins.as_ptr(), 5, 1, out.as_mut_ptr(), 3) };
        assert_eq!(rc, -1);
    }

    #[test]
    fn short_output_is_refused_not_truncated() {
        let origins = [0i32; 6];
        let mut out = [0i32; 3];
        let rc = unsafe { oxi_random_tick_batch(1, origins.as_ptr(), 15, 2, out.as_mut_ptr(), 3) };
        assert_eq!(rc, -1);
    }

    #[test]
    fn empty_batch_returns_the_state_unchanged() {
        let mut out: [i32; 0] = [];
        let rc = unsafe {
            oxi_random_tick_batch(42, [0i32; 0].as_ptr(), 15, 0, out.as_mut_ptr(), 0)
        };
        assert_eq!(rc, 42);
    }
}

/// The JVM's name for {@link oxi_random_tick_batch}. See the alias in
/// `native/kernels/clumps_xp/src/lib.rs` for why these exist at all.
///
/// # Safety
///
/// As {@link oxi_random_tick_batch}.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_NativePerf_oxi_random_tick_batch(
    state: i32,
    origins: *const i32,
    mask: i32,
    n: i32,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    unsafe { oxi_random_tick_batch(state, origins, mask, n, out, out_len) }
}
