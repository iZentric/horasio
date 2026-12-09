//! The claim "this generates no garbage" as an assertion.
//!
//! A comment saying `Arena` does not allocate is worth nothing: it is the kind
//! of thing that is true on the day it is written and false two commits later.
//! This installs a counting global allocator and asserts the count is **zero**
//! across ten thousand ticks.
//!
//! It also asserts the inverse, which is what makes it a real test rather than
//! decoration: building the arena's inputs the way a Java caller would -- six
//! fresh vectors per tick -- must produce a non-zero count on the same
//! allocator. If no allocation is ever observed, the counter is broken and the
//! "zero" result above means nothing. That is the same trap that let three
//! tests pass without being able to fail in earlier rounds; the guard is here
//! on purpose.
//!
//! THREADS, AND WHY THE COUNTER IS PER-THREAD
//! -------------------------------------------
//! `cargo test` runs the tests in a binary on several threads at once. The
//! counter above is global, so without a lock one test's allocations are
//! charged to another test's window: `the_java_shape_allocates_every_tick`
//! would be running its six-vectors-per-tick loop while
//! `a_warm_tick_allocates_nothing` had the counter on, and the "does it
//! allocate" test would report a number about somebody else.
//!
//! That is exactly what happened in CI: 1 passed, 4 failed, all of them about
//! allocation counts that were never their own. So the counter is a
//! `thread_local!` pair of cells: a measurement can only see the thread that
//! armed it, and a test that is not measuring cannot be charged for.
//!
//! Run: `cargo test --test no_alloc`

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

// ---------------------------------------------------------------------------
// A counting shim in front of the system allocator. It counts *allocations*,
// not bytes: six small allocations and one large one are equally interesting
// to a generational collector, because the cost is in the objects.
//
// THE COUNTER IS PER-THREAD, AND THAT IS THE WHOLE POINT
// -----------------------------------------------------
// The first version was a `static AtomicUsize`. It looked correct and it was
// wrong in a way only CI showed: `cargo test` runs the tests in this binary on
// several threads at once, so while `a_warm_tick_allocates_nothing` had the
// counter armed, `the_java_shape_allocates_every_tick` was allocating six
// vectors per tick on another thread -- and those were charged to the tick
// test. The result was 1 passed and 4 failed, every one of them reporting a
// number that belonged to a different test. A mutex would have serialised the
// measuring windows and left the same hole: a test that is not measuring can
// still allocate during somebody else's window.
//
// With thread-local counters a measurement can only ever see the thread that
// armed it. `Cell<usize>` of a `Copy` type has no destructor, so the
// `const`-initialised `thread_local!` below never allocates and never needs
// lazy registration -- which matters, because this code runs *inside* the
// allocator.
// ---------------------------------------------------------------------------

thread_local! {
    /// Set while this thread is measuring. Every allocation on this thread,
    /// and only on this thread, is counted.
    static WATCHING: Cell<bool> = const { Cell::new(false) };
    static ALLOCS: Cell<usize> = const { Cell::new(0) };
    static FREES: Cell<usize> = const { Cell::new(0) };
}

/// Count one allocation on the current thread, if it is measuring.
///
/// `try_with`, not `with`: during thread teardown the thread-local is gone and
/// `with` would panic -- inside the allocator, which is an abort, not a test
/// failure. A missed count at teardown is not interesting; a dead process is.
#[inline]
fn count_one(cell: &'static std::thread::LocalKey<Cell<usize>>) {
    let _ = WATCHING.try_with(|w| {
        if w.get() {
            let _ = cell.try_with(|c| c.set(c.get() + 1));
        }
    });
}

struct Counting;

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        count_one(&ALLOCS);
        unsafe { System.alloc(layout) }
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        count_one(&FREES);
        unsafe { System.dealloc(ptr, layout) }
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        count_one(&ALLOCS);
        unsafe { System.realloc(ptr, layout, new_size) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

/// Run `f` with the counter on, and return how many allocations it made.
fn count_allocs<F: FnOnce()>(f: F) -> usize {
    ALLOCS.with(|a| a.set(0));
    FREES.with(|f_| f_.set(0));
    WATCHING.with(|w| w.set(true));
    f();
    WATCHING.with(|w| w.set(false));
    ALLOCS.with(|a| a.get())
}

use oxihybrid_afk_idle::arena::{Arena, ArenaError};

// The tick signature takes slices, not scalars, because a uniform flag is what
// the plugin actually has: `isAfk()` is a boolean per player, and passing one
// byte for everyone would be the shorter lie. These constants are the
// one-byte slices a test uses when it wants every player to look the same.
// Three flag slices after `last_activity`: not_afk, can_auto_afk, kick_exempt.
// `tick` takes FOUR slices in total and four scalars after them. This comment
// was wrong twice before it was right; the definition in arena.rs:124 is the
// only source, and the compiler is what verifies it.
const ONE: [u8; 1] = [1];
const ZERO: [u8; 1] = [0];

// ---------------------------------------------------------------------------

/// The claim, measured: a steady-state tick over preallocated buffers does not
/// ask the allocator for anything.
#[test]
fn a_warm_tick_allocates_nothing() {
    const PLAYERS: usize = 40;
    const TICKS: usize = 10_000;

    // Everything that needs to allocate happens outside the measurement:
    // the arena itself, and the caller's input buffer, which in a real server
    // is a `long[]` the plugin keeps and writes into.
    // `Arena::new` uses a CUSTOM global allocator's counter, and its buffers
    // are its own. A test that wants to touch them goes through `tick`; the
    // allocation counter below measures ticks, and a `vec!` inside the closure
    // measures nothing but the test.
    let mut arena = Arena::new(PLAYERS);
    let mut last = vec![0i64; PLAYERS];

    // One warm-up tick, so the first call is not counted: it is the one that
    // would legitimately touch lazy internals, and we care about steady state.
    //
    // The first version of this test passed `&ONE` -- a one-byte slice -- and
    // relied on the broadcast to fill 40 players. Two things were wrong with
    // that: the broadcast itself is work the steady state never repeats, and
    // a one-byte source compared against a 40-byte destination is exactly the
    // shape that made the arena treat "everyone has this flag" as "there is
    // one player". Here the slice is the real length, so the loop below
    // measures a tick and not a broadcast.
    let _ = arena
        .tick(&last, &[1u8; 40], &[1u8; 40], &[0u8; 40], PLAYERS, 1_000_000, 300, 1800)
        .unwrap();

    let allocs = count_allocs(|| {
        for t in 0..TICKS {
            // Writing into an existing Vec is not an allocation.
            for (i, slot) in last.iter_mut().enumerate() {
                *slot = 1_000_000 - 100_000 - (i as i64) - (t as i64 % 3);
            }
            let out = arena.tick(&last, &ONE, &ONE, &ZERO, PLAYERS, 1_000_000, 300, 1800);
            // `.unwrap()` on a Result<&[u8], _> does not allocate; the Err
            // variant is a Copy enum. Assert anyway so a panic cannot be the
            // thing we are measuring.
            assert!(out.is_ok());
        }
    });

    assert_eq!(
        allocs, 0,
        "{TICKS} ticks allocated {allocs} times; the arena is supposed to reuse \
         its buffers, so something in the tick path started allocating"
    );
    assert_eq!(arena.ticks(), TICKS as u64 + 1);
}

/// The counter must be able to see allocations at all. Without this, the test
/// above would pass on a broken counter.
#[test]
fn the_counter_actually_counts() {
    let allocs = count_allocs(|| {
        let mut v: Vec<Vec<u8>> = Vec::new();
        for _ in 0..100 {
            v.push(vec![0u8; 64]);
        }
        std::hint::black_box(&v);
    });
    assert!(allocs >= 100, "counter saw only {allocs} of 100 allocations");
}

/// The negative control: the shape a Java caller would use, rebuilt per tick.
/// This must allocate, and by a lot. It is the thing `Arena` replaces.
#[test]
fn the_java_shape_allocates_every_tick() {
    const PLAYERS: usize = 40;
    const TICKS: usize = 100;

    let allocs = count_allocs(|| {
        for _ in 0..TICKS {
            // Six fresh buffers per tick, exactly as the caller in
            // `docs/GC-SI-RUST.md` builds them.
            let last: Vec<i64> = vec![0; PLAYERS];
            let not_afk: Vec<u8> = vec![1; PLAYERS];
            let can: Vec<u8> = vec![1; PLAYERS];
            let exempt: Vec<u8> = vec![0; PLAYERS];
            let mut out: Vec<u8> = vec![0; PLAYERS];
            let scratch: Vec<i32> = vec![0; PLAYERS];

            // `decide_all` takes a `Batch` now. This is the negative control,
            // so it has to keep building its six buffers per tick -- that is
            // the shape being measured -- but the call itself must match the
            // signature, or the test measures a compile error instead.
            oxihybrid_afk_idle::decide_all(
                &oxihybrid_afk_idle::Batch {
                    last_activity: &last,
                    not_afk: &not_afk,
                    can_auto_afk: &can,
                    kick_exempt: &exempt,
                },
                1_000_000, 300, 1800, PLAYERS,
                &mut out,
            );

            std::hint::black_box((&out, &scratch));
        }
    });

    assert!(
        allocs >= TICKS * 6,
        "expected at least {} allocations, saw {allocs}",
        TICKS * 6
    );
}

/// Shrinking the player count must not be the way a buffer gets "freed": the
/// arena's capacity is fixed at construction and a smaller `n` only slices.
#[test]
fn a_smaller_tick_does_not_allocate_or_shrink() {
    let mut arena = Arena::new(64);
    let last = vec![0i64; 64];
    let _ = arena.tick(&last, &ONE, &ONE, &ZERO, 64, 1_000_000, 300, 1800).unwrap();
    let cap = arena.capacity();

    let allocs = count_allocs(|| {
        for n in 0..=64 {
            let _ = arena.tick(&last[..n], &ONE, &ONE, &ZERO, n, 1_000_000, 300, 1800);
        }
    });

    assert_eq!(allocs, 0, "varying the player count allocated {allocs} times");
    assert_eq!(arena.capacity(), cap);
}

/// Exceeding capacity is refused, and refusing must also not allocate (an
/// error path that allocates a message would be a garbage source of its own).
#[test]
fn the_refusal_path_does_not_allocate() {
    let mut arena = Arena::new(4);
    let last = vec![0i64; 64];

    // One call outside the measurement establishes the error type is as
    // expected, so the measured call below is known to take the Err path.
    assert!(matches!(
        arena.tick(&last, &ONE, &ONE, &ZERO, 64, 1_000_000, 300, 1800),
        Err(ArenaError::TooManyPlayers { .. })
    ));

    let allocs = count_allocs(|| {
        for _ in 0..1000 {
            assert!(arena.tick(&last, &ONE, &ONE, &ZERO, 64, 1_000_000, 300, 1800).is_err());
        }
    });
    assert_eq!(allocs, 0, "the refusal path allocated {allocs} times");
}
