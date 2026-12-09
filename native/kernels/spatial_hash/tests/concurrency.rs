//! Does the spatial hash work when several threads call it at the same time?
//!
//! This kernel is the one most likely to be given to a thread pool: "find the
//! entity pairs that overlap" is the textbook thing to split across cores, and
//! Arclight's tick has several places that could hand it out. The question a
//! test has to answer before that is safe is not "is the algorithm right" --
//! parity.rs covers that -- but **"does calling it concurrently give the same
//! answer as calling it alone"**.
//!
//! The design says yes, and for a specific reason: `hashed_pairs` keeps its
//! working state in a `&mut HashedScratch` that the CALLER owns. There is no
//! `static`, no `thread_local!`, no interior mutability anywhere in the crate.
//! That is a deliberate choice -- the first version of the fast path used a
//! `static SCRATCH` and was rewritten precisely because a shared scratch buffer
//! is a data race waiting for a thread pool to be pointed at it.
//!
//! This test would not catch that race if the crate still had one, because a
//! race does not need to be present to compile. What it does catch is the
//! regression where somebody "optimises" the scratch back into a static: that
//! either fails to compile (a `static mut` in Rust 2021 is an error at the
//! point of use) or makes this test flaky in a way that shows up here rather
//! than on the owner's server at 3 am.
//!
//! It is also, separately, a check that the answer does not depend on thread
//! identity, ordering, or how many threads are running -- which is the property
//! that lets the Java side shuffle work between threads without changing the
//! game.

use oxihybrid_spatial_hash::{brute_force_pairs, hashed_pairs, CellSize, HashedScratch};
use std::sync::Arc;
use std::thread;

/// A deterministic little generator. No rand crate: the workspace has no
/// dependencies and this file is not a reason to add one.
fn boxes(seed: u64, n: usize) -> Vec<f64> {
    let mut state = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
    let mut next = || {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        ((state >> 33) as f64) / ((1u64 << 31) as f64)
    };
    let mut out = Vec::with_capacity(n * 6);
    for _ in 0..n {
        let x = next() * 64.0 - 32.0;
        let y = next() * 64.0 - 32.0;
        let z = next() * 64.0 - 32.0;
        // Sizes from 0.1 to 2.1, so some boxes span cells and some do not.
        let w = 0.1 + next() * 2.0;
        let h = 0.1 + next() * 2.0;
        let d = 0.1 + next() * 2.0;
        out.extend_from_slice(&[x, y, z, x + w, y + h, z + d]);
    }
    out
}

/// The single-threaded answer for a snapshot, already sorted.
fn reference(snapshot: &[f64]) -> Vec<i32> {
    let mut out = vec![0i32; snapshot.len() / 6 * 8];
    let mut scratch = HashedScratch::new();
    let n = hashed_pairs(snapshot, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
    assert!(n >= 0, "the reference call itself failed with {n}");
    out.truncate(n as usize * 2);
    out.sort_unstable();
    out
}

#[test]
fn the_same_snapshot_on_eight_threads_gives_the_single_threaded_answer() {
    // One snapshot, eight worker threads, each with its own scratch, each
    // producing the pair list for the WHOLE snapshot. If the kernel had shared
    // state this is where two workers would interleave into a different answer.
    let snapshot = Arc::new(boxes(1, 400));
    let expected = Arc::new(reference(&snapshot));

    let mut handles = Vec::new();
    for _ in 0..8 {
        let snap = Arc::clone(&snapshot);
        let want = Arc::clone(&expected);
        handles.push(thread::spawn(move || {
            // Each thread builds its own scratch. Nothing is shared but the
            // read-only input and the expected answer.
            let mut out = vec![0i32; snap.len() / 6 * 8];
            let mut scratch = HashedScratch::new();
            let n = hashed_pairs(&snap, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
            assert!(n >= 0, "thread failed with {n}");
            let mut got = out[..n as usize * 2].to_vec();
            got.sort_unstable();
            assert_eq!(got, *want, "a thread disagreed with the single-threaded answer");
        }));
    }
    for h in handles {
        h.join().expect("a worker thread panicked");
    }
}

#[test]
fn different_snapshots_at_the_same_time_do_not_bleed_into_each_other() {
    // The stronger version: eight threads, eight DIFFERENT snapshots, so a
    // scratch buffer reused across threads would not merely reorder a list --
    // it would produce pairs from somebody else's input. A race here shows up
    // as an answer that is wrong for its own snapshot.
    let snapshots: Vec<Arc<Vec<f64>>> = (0..8).map(|i| Arc::new(boxes(100 + i as u64, 150))).collect();
    let expected: Vec<Arc<Vec<i32>>> = snapshots.iter().map(|s| Arc::new(reference(s))).collect();

    let mut handles = Vec::new();
    for (i, snap) in snapshots.iter().enumerate() {
        let snap = Arc::clone(snap);
        let want = Arc::clone(&expected[i]);
        handles.push(thread::spawn(move || {
            // Several rounds per thread, so the threads overlap for longer than
            // a single call takes. One call each would mostly finish before the
            // others started on a fast machine.
            for round in 0..25 {
                let mut out = vec![0i32; snap.len() / 6 * 8];
                let mut scratch = HashedScratch::new();
                let n = hashed_pairs(&snap, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
                assert!(n >= 0, "round {round} failed with {n}");
                let mut got = out[..n as usize * 2].to_vec();
                got.sort_unstable();
                assert_eq!(got, *want, "round {round} disagreed for snapshot {i}");
            }
        }));
    }
    for h in handles {
        h.join().expect("a worker thread panicked");
    }
}

#[test]
fn a_reused_scratch_gives_the_same_answer_as_a_fresh_one() {
    // Not about threads, but about the same underlying worry: the scratch is
    // state, and state that is reused must not carry anything forward. The
    // fast path grows the scratch on the first busy tick and reuses it after;
    // the first call and the hundredth must agree.
    let snapshot = boxes(7, 300);
    let expected = reference(&snapshot);

    let mut scratch = HashedScratch::new();
    let mut out = vec![0i32; snapshot.len() / 6 * 8];
    for round in 0..100 {
        let n = hashed_pairs(&snapshot, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
        assert!(n >= 0, "round {round} failed with {n}");
        let mut got = out[..n as usize * 2].to_vec();
        got.sort_unstable();
        assert_eq!(got, expected, "round {round} drifted");
    }
}

#[test]
fn shrinking_the_snapshot_back_does_not_keep_stale_cells() {
    // A busy tick grows the scratch to 400 boxes; the next tick has 20. If the
    // fill loop only wrote the first 20 slots and the read side walked the old
    // length, the extra 380 would collide with everything.
    let big = boxes(3, 400);
    let small = boxes(4, 20);
    let want = reference(&small);

    let mut scratch = HashedScratch::new();
    let mut out = vec![0i32; big.len() / 6 * 8];
    let n = hashed_pairs(&big, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
    assert!(n >= 0);

    let n = hashed_pairs(&small, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut out, &mut scratch);
    assert!(n >= 0);
    let mut got = out[..n as usize * 2].to_vec();
    got.sort_unstable();
    assert_eq!(got, want, "a shrunk snapshot answered with the old tick's boxes");
}

#[test]
fn the_hashed_answer_matches_the_brute_force_answer() {
    // The pair count is the honest cross-check: two completely different
    // algorithms over the same boxes must find the same overlaps. If the hash
    // silently dropped a pair, a concurrent test would happily confirm the
    // wrong answer eight times over.
    for (seed, n) in [(11u64, 50usize), (12, 120), (13, 260)] {
        let snapshot = boxes(seed, n);
        let mut brute = vec![0i32; n * n * 2];
        let nb = brute_force_pairs(&snapshot, &mut brute);
        assert!(nb >= 0, "brute force failed with {nb}");
        let mut brute_pairs = brute[..nb as usize * 2].to_vec();
        brute_pairs.sort_unstable();

        let mut hashed = vec![0i32; n * n * 2];
        let mut scratch = HashedScratch::new();
        let nh = hashed_pairs(&snapshot, &CellSize { x: 4.0, y: 4.0, z: 4.0 }, &mut hashed, &mut scratch);
        assert!(nh >= 0, "hashed failed with {nh}");
        let mut hashed_pairs_v = hashed[..nh as usize * 2].to_vec();
        hashed_pairs_v.sort_unstable();

        assert_eq!(brute_pairs, hashed_pairs_v, "the two algorithms disagree for seed {seed}, n {n}");
    }
}
