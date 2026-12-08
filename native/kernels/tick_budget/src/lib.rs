//! The tick budget: which chunks actually need to simulate this tick.
//!
//! # The idea, taken from Lithium rather than invented here
//!
//! Lithium (which the owner runs as `RoadRunner`) is faster than vanilla mostly
//! because it stops doing work whose result nobody reads. The largest single
//! item is the entity and block-entity section pass: every ticking chunk walks
//! its sections every tick, and most sections in a loaded world have nothing in
//! them that can move -- no entities, no random-tickable blocks, no scheduled
//! updates, no block entities that tick.
//!
//! Vanilla asks "does this section have anything?" per section per tick. This
//! kernel answers the same question for **all sections at once**, as a bitset,
//! so the answer can be computed and consumed in one pass. That is the whole
//! port: not a new mechanic, a cheaper way to ask the existing question.
//!
//! # Why a bitset and not a list
//!
//! A list of active sections allocates once per tick, which is the cost we are
//! trying to remove. A bitset writes into a caller-owned `u64` array: no
//! allocation, no length negotiation, and the consumer can test bit `i` with a
//! shift. Sixty-four sections per word, one word per sixty-four chunks.
//!
//! # The bar this has to clear before it is wired
//!
//! `entityculling` and `out_of_sight` are client-side and stay client-side; they
//! are not the model here. The model is Lithium's own measurement discipline:
//! a patch that saves less than its bookkeeping costs is a patch that makes the
//! server slower. `bench/kernel_bench.py --tick` measures both sides, and this
//! kernel is not wired into a tick until the measured saving exceeds the call.

/// One bit per section. `flags` is caller-owned scratch, `out` is the answer.
///
/// `flags[i]` bit 0: has entities, bit 1: has block entities, bit 2: has
/// scheduled updates, bit 3: has random ticks pending, bit 4: forced.
/// Anything not forced and with all four empty bits is skipped -- that is the
/// whole decision, and it is the same one vanilla makes, batched.
///
/// Returns the number of set bits (sections that will tick), or -1 on refusal.
#[no_mangle]
pub unsafe extern "C" fn oxi_tick_activate(
    flags: *const u8,
    n: i32,
    out: *mut u64,
    out_words: i32,
) -> i32 {
    if n < 0 || flags.is_null() || out.is_null() {
        return -1;
    }
    let words_needed = (n as i64 + 63) / 64;
    if (out_words as i64) < words_needed {
        return -1;
    }
    // Clear every word first: the caller reuses one buffer, and a stale bit is a
    // chunk that ticks forever after it emptied.
    for w in 0..out_words as usize {
        *out.add(w) = 0;
    }
    if n == 0 {
        return 0;
    }

    let mut active = 0i32;
    for i in 0..n as usize {
        let f = *flags.add(i);
        // Forced sections tick regardless; empty ones do not.
        let ticks = (f & 0b10000) != 0 || (f & 0b01111) != 0;
        if ticks {
            let w = i / 64;
            let b = i % 64;
            *out.add(w) |= 1u64 << b;
            active += 1;
        }
    }
    active
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(flags: &[u8]) -> (i32, Vec<u64>) {
        let n = flags.len() as i32;
        let words = (n as usize + 63) / 64 + 1;
        let mut out = vec![0u64; words];
        let rc = unsafe { oxi_tick_activate(flags.as_ptr(), n, out.as_mut_ptr(), words as i32) };
        (rc, out)
    }

    #[test]
    fn empty_sections_are_skipped() {
        let (n, out) = run(&[0, 0, 0, 1]);
        assert_eq!(n, 1);
        assert_eq!(out[0] & 0b1000, 0b1000);
        assert_eq!(out[0] & 0b0111, 0);
    }

    #[test]
    fn forced_ticks_even_when_empty() {
        let (n, out) = run(&[0b10000]);
        assert_eq!(n, 1);
        assert_eq!(out[0] & 1, 1);
    }

    #[test]
    fn stale_bits_are_cleared_between_calls() {
        let n = 3;
        let mut out = vec![u64::MAX; 2];
        let flags = [0u8, 0, 0];
        let rc = unsafe { oxi_tick_activate(flags.as_ptr(), n, out.as_mut_ptr(), 2) };
        assert_eq!(rc, 0);
        assert_eq!(out[0], 0, "a section that emptied must not keep ticking");
    }

    #[test]
    fn spans_word_boundaries() {
        // Section 64 lives in word 1 bit 0.
        let mut flags = vec![0u8; 65];
        flags[64] = 1;
        let (n, out) = run(&flags);
        assert_eq!(n, 1);
        assert_eq!(out[1] & 1, 1);
        assert_eq!(out[0], 0);
    }

    #[test]
    fn short_output_is_refused_not_truncated() {
        let mut out = vec![0u64; 1];
        let flags = vec![1u8; 200];
        let rc = unsafe { oxi_tick_activate(flags.as_ptr(), 200, out.as_mut_ptr(), 1) };
        assert_eq!(rc, -1, "truncating a bitset silently skips chunks that must tick");
    }
}
