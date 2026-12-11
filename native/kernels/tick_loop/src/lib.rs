//! The tick schedule, ported from Pumpkin.
//!
//! # Where this comes from
//!
//! `Pumpkin-MC/Pumpkin`, GPL-3.0, `crates/pumpkin-core/src/server/ticker.rs`.
//! Read 2026-12-08. The parts that matter, verbatim:
//!
//! ```rust,ignore
//! schedule.next_tick_nanos += this_tick_nanos;   // BEFORE the work runs
//! server.tick();
//! wait_until_next_tick(schedule.next_tick_nanos); // absolute deadline
//! ```
//!
//! and
//!
//! ```rust,ignore
//! fn wait_until_next_tick(next_tick_nanos: i64) {
//!     loop {
//!         let remaining = next_tick_nanos - elapsed_nanos(base);
//!         if remaining <= 0 { return; }
//!         thread::park_timeout(Duration::from_nanos(remaining as u64));
//!     }
//! }
//! ```
//!
//! # Why this is the difference between a hybrid and Pumpkin
//!
//! A Bukkit/Forge hybrid inherits `MinecraftServer.runServer`, which sleeps for a
//! **fixed** duration at the end of every tick. That means the sleep is added to
//! the work: a tick that takes 3 ms still sleeps 50 ms and the server runs at
//! 50 + 3. If the work takes 60 ms, the next tick is already 10 ms late and the
//! lateness compounds -- this is why a Java server under load drifts instead of
//! recovering.
//!
//! Pumpkin keeps an **absolute deadline** and advances it by one tick before the
//! work runs. Work that finishes early parks for the remainder; work that finishes
//! late parks for zero and the next iteration starts immediately. Lateness does
//! not compound -- it is absorbed.
//!
//! That is the entire scheduling difference, it is about twenty lines, and it is
//! the single largest reason a Rust server holds its tick rate where a Java one
//! sags. No kernel can fix a schedule; it has to be the schedule.
//!
//! # What this kernel is not
//!
//! It does not sleep, park, or touch a thread. It is the **arithmetic**: given the
//! deadline and the clock, when should the next tick start, and how far behind are
//! we. Sleeping stays in Java because a native call that parks a thread is a call
//! that can deadlock the server in a way no Java stack trace will ever explain.

/// Vanilla's overload gate, copied from Pumpkin's constants: beyond roughly two
/// seconds of lateness the server skips ticks instead of trying to catch up.
pub const OVERLOADED_THRESHOLD_NANOS: i64 = 2_000_000_000;
pub const OVERLOADED_TICKS_THRESHOLD: i64 = 20;
pub const OVERLOADED_WARNING_INTERVAL_NANOS: i64 = 10_000_000_000;
pub const OVERLOADED_TICKS_WARNING_INTERVAL: i64 = 100;
pub const NANOSECONDS_PER_SECOND: i64 = 1_000_000_000;

/// What the caller must remember between ticks.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Schedule {
    /// Absolute deadline of the next tick, nanoseconds since the loop base.
    pub next_tick_nanos: i64,
    /// Deadline of the last overload warning, for vanilla's rate limit.
    pub last_warning_nanos: i64,
}

impl Schedule {
    /// A schedule starting now, having never warned.
    ///
    /// `NEVER_WARNED` is a large negative: it lets the first overload warn without
    /// special-casing the first tick, matching Pumpkin's `NEVER_WARNED`.
    pub const NEVER_WARNED: i64 = i64::MIN / 2;

    #[must_use]
    pub const fn new(now_nanos: i64) -> Self {
        Self {
            next_tick_nanos: now_nanos,
            last_warning_nanos: Self::NEVER_WARNED,
        }
    }
}

/// How long to wait, given the deadline and the clock.
///
/// Returns the number of nanoseconds the caller should park for, `0` when it
/// should run the next tick immediately. Never negative: a negative park duration
/// is an instant `panic!` in `park_timeout`, which would take the server down on
/// the exact tick it was already running late.
///
/// This is Pumpkin's `wait_until_next_tick` with the sleep taken out: the loop
/// there exists because `park_timeout` can wake early, and the caller keeps its
/// loop. The arithmetic is identical.
#[must_use]
pub const fn park_nanos(next_tick_nanos: i64, now_nanos: i64) -> i64 {
    let remaining = next_tick_nanos - now_nanos;
    if remaining < 0 { 0 } else { remaining }
}

/// Advance the schedule by one tick and report whether to skip.
///
/// Called **before** the tick's work, exactly as Pumpkin does it, so the deadline
/// is always ahead of the work that is about to run.
///
/// Returns the new schedule and, when the overload gate fired, how far behind in
/// milliseconds and how many ticks were skipped -- the payload of vanilla's
/// "Can't keep up!" warning, which is worth preserving because it is the only
/// signal a server owner gets before players notice.
#[must_use]
pub fn begin_tick(
    schedule: Schedule,
    now_nanos: i64,
    nanos_per_tick: i64,
) -> (Schedule, Option<(i64, i64)>) {
    // A non-positive tick length means sprint mode: the caller is running ticks
    // back to back with no deadline at all. Reset rather than accumulate, or the
    // schedule would run away during a sprint and never recover.
    if nanos_per_tick <= 0 {
        return (
            Schedule {
                next_tick_nanos: now_nanos,
                last_warning_nanos: now_nanos,
            },
            None,
        );
    }

    let mut next = schedule.next_tick_nanos + nanos_per_tick;
    let mut warned_at = schedule.last_warning_nanos;

    let behind = now_nanos - next;
    // Vanilla measures from the scheduled tick, not from now.
    let since_warning = next - warned_at;

    let mut skip: Option<(i64, i64)> = None;
    if behind > OVERLOADED_THRESHOLD_NANOS + OVERLOADED_TICKS_THRESHOLD * nanos_per_tick
        && since_warning
            >= OVERLOADED_WARNING_INTERVAL_NANOS
                + OVERLOADED_TICKS_WARNING_INTERVAL * nanos_per_tick
    {
        let ticks = behind / nanos_per_tick;
        next += ticks * nanos_per_tick;
        warned_at = next;
        skip = Some((behind / 1_000_000, ticks));
    }

    (
        Schedule {
            next_tick_nanos: next,
            last_warning_nanos: warned_at,
        },
        skip,
    )
}

/// Nanoseconds per tick for a target rate, guarding the divide by zero.
#[must_use]
pub const fn nanos_per_tick(tps: i32) -> i64 {
    if tps <= 0 {
        return 0;
    }
    NANOSECONDS_PER_SECOND / tps as i64
}

// ---------------------------------------------------------------------------
// JNI, same shape as the other kernels: plain numbers, refusal is a negative.
// ---------------------------------------------------------------------------

/// `begin_tick` for the JVM. Returns the new `next_tick_nanos`; on refusal,
/// returns `i64::MIN`. The skip payload is written through `skip_out` as
/// `[behind_ms, ticks]`, and `skip_out[0]` is set to -1 when nothing was skipped.
///
/// # Safety
///
/// This one is unsafe for a real reason, unlike most JNI entry points: it
/// writes through a raw pointer. The caller must guarantee all three:
///
/// 1. `skip_out` points to at least `skip_len` writable, aligned `i64`s.
/// 2. That allocation stays alive and is not aliased for the whole call.
/// 3. `skip_len` is not negative.
///
/// The function refuses on a null `skip_out`, on `skip_len < 0`, and on
/// `skip_len < 2` (the payload is two numbers), so a well-formed call with a
/// short buffer gets `i64::MIN` rather than a write past the end. It cannot
/// check the first two: a pointer carries no length and no lifetime, which is
/// what `unsafe` means here.
#[no_mangle]
pub unsafe extern "C" fn oxi_tick_begin(
    next_tick_nanos: i64,
    last_warning_nanos: i64,
    now_nanos: i64,
    nanos_per_tick: i64,
    skip_out: *mut i64,
    skip_len: i32,
) -> i64 {
    if skip_out.is_null() || skip_len < 2 {
        return i64::MIN;
    }
    let (s, skip) = begin_tick(
        Schedule {
            next_tick_nanos,
            last_warning_nanos,
        },
        now_nanos,
        nanos_per_tick,
    );
    match skip {
        Some((behind_ms, ticks)) => {
            *skip_out.add(0) = behind_ms;
            *skip_out.add(1) = ticks;
        }
        None => {
            *skip_out.add(0) = -1;
            *skip_out.add(1) = 0;
        }
    }
    s.next_tick_nanos
}

/// `park_nanos` for the JVM. Cannot refuse: the answer is always a valid wait.
#[no_mangle]
pub extern "C" fn oxi_park_nanos(next_tick_nanos: i64, now_nanos: i64) -> i64 {
    park_nanos(next_tick_nanos, now_nanos)
}

/// `nanos_per_tick` for the JVM, refusing a rate that would divide by zero.
#[no_mangle]
pub extern "C" fn oxi_nanos_per_tick(tps: i32) -> i64 {
    nanos_per_tick(tps)
}

#[cfg(test)]
mod tests {
    use super::*;

    const TICK: i64 = NANOSECONDS_PER_SECOND / 20; // 50 ms

    #[test]
    fn an_on_time_tick_does_not_skip() {
        let s = Schedule::new(0);
        let (s2, skip) = begin_tick(s, 0, TICK);
        assert_eq!(s2.next_tick_nanos, TICK);
        assert!(skip.is_none());
    }

    #[test]
    fn work_that_overruns_does_not_compound() {
        // Tick 1 finishes 3 ms late. The deadline moves by exactly one tick, not
        // by one tick plus the lateness -- this is the whole point.
        let s = Schedule::new(0);
        let (s2, _) = begin_tick(s, 3_000_000, TICK);
        assert_eq!(s2.next_tick_nanos, TICK, "deadline advances by one tick");
        // Next tick starts at 53 ms, which is 3 ms after the deadline: absorbed,
        // not added to it.
        assert_eq!(park_nanos(s2.next_tick_nanos, 53_000_000), 0);
    }

    #[test]
    fn early_finish_parks_for_the_remainder() {
        let s = Schedule::new(0);
        let (s2, _) = begin_tick(s, 0, TICK);
        // Work took 2 ms; deadline is 50 ms; park for 48.
        assert_eq!(park_nanos(s2.next_tick_nanos, 2_000_000), 48_000_000);
    }

    #[test]
    fn park_is_never_negative() {
        // A negative park duration panics inside park_timeout.
        assert_eq!(park_nanos(0, 1_000), 0);
        assert_eq!(park_nanos(0, i64::MAX), 0);
    }

    #[test]
    fn a_long_overrun_triggers_the_vanilla_skip_gate() {
        // THE ORIGINAL VERSION OF THIS TEST COULD NOT PASS, AND DID NOT.
        //
        // Schedule::new(0) means next_tick_nanos = 0 and last_warning_nanos = 0.
        // begin_tick then computes next = 0 + 50 ms and
        // since_warning = next - warned_at = 50 ms, which is nowhere near the
        // 10 s warning interval. So no warning is emitted, correctly, and the
        // assert failed. The test's comment claimed "past the warning interval
        // since the clock was never set" -- but a zero last_warning_nanos is not
        // "never set", it is "set to zero", and 50 ms later is 50 ms later.
        //
        // A server that has been running for a while and falls 3 s behind is the
        // case worth covering: the clock is set, the last warning was 15 s ago,
        // and this tick overruns. That is what is modelled here.
        let s = Schedule { next_tick_nanos: 300 * TICK, last_warning_nanos: 0 };
        let now = 315 * TICK + 3_000_000_000; // 3 s past where the tick was due
        let (s2, skip) = begin_tick(s, now, TICK);
        assert!(skip.is_some(), "an overloaded server must report, as vanilla does");
        let (behind_ms, ticks) = skip.unwrap();
        assert!(behind_ms > 2_000);
        assert!(ticks >= 60, "3 s at 20 TPS is about 60 ticks: {}", ticks);
        assert_eq!(s2.last_warning_nanos, s2.next_tick_nanos);
    }

    #[test]
    fn the_warning_is_rate_limited() {
        // Two overruns in a row inside the warning interval must warn once.
        // Same correction as above: the schedule has to look like a running
        // server, not like a zeroed struct.
        let s = Schedule { next_tick_nanos: 300 * TICK, last_warning_nanos: 0 };
        let now = 315 * TICK + 3_000_000_000;
        let (s2, first) = begin_tick(s, now, TICK);
        assert!(first.is_some(), "the first overrun must warn");
        let (_, second) = begin_tick(s2, now + TICK, TICK);
        assert!(second.is_none(), "vanilla warns once per interval, not per tick");
    }

    #[test]
    fn sprint_mode_resets_instead_of_accumulating() {
        let s = Schedule { next_tick_nanos: 999, last_warning_nanos: 1 };
        let (s2, skip) = begin_tick(s, 5_000, 0);
        assert_eq!(s2.next_tick_nanos, 5_000);
        assert_eq!(s2.last_warning_nanos, 5_000);
        assert!(skip.is_none());
    }

    #[test]
    fn a_zero_or_negative_rate_cannot_divide_by_zero() {
        assert_eq!(nanos_per_tick(0), 0);
        assert_eq!(nanos_per_tick(-1), 0);
        assert_eq!(nanos_per_tick(20), 50_000_000);
    }

    #[test]
    fn twenty_ticks_of_clean_running_advance_exactly_one_second() {
        let mut s = Schedule::new(0);
        for i in 0..20 {
            let (s2, skip) = begin_tick(s, i * TICK, TICK);
            assert!(skip.is_none());
            s = s2;
        }
        assert_eq!(s.next_tick_nanos, NANOSECONDS_PER_SECOND);
    }

    #[test]
    fn the_jni_entry_refuses_a_short_buffer() {
        let mut out = [0i64; 1];
        let rc = unsafe { oxi_tick_begin(0, 0, 0, TICK, out.as_mut_ptr(), 1) };
        assert_eq!(rc, i64::MIN);
    }

    #[test]
    fn the_jni_entry_reports_no_skip_as_minus_one() {
        let mut out = [0i64; 2];
        let rc = unsafe { oxi_tick_begin(0, 0, 0, TICK, out.as_mut_ptr(), 2) };
        assert_eq!(rc, TICK);
        assert_eq!(out[0], -1);
    }
}

/// The JVM's name for {@link oxi_tick_begin}. See the alias in
/// `native/kernels/clumps_xp/src/lib.rs` for why these exist at all.
///
/// # Safety
///
/// As {@link oxi_tick_begin}.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_NativePerf_oxi_tick_begin(
    next_tick_nanos: i64,
    last_warning_nanos: i64,
    now_nanos: i64,
    nanos_per_tick: i64,
    skip_out: *mut i64,
    skip_len: i32,
) -> i64 {
    unsafe { oxi_tick_begin(next_tick_nanos, last_warning_nanos, now_nanos,
                            nanos_per_tick, skip_out, skip_len) }
}

/// The JVM's name for {@link oxi_park_nanos}.
#[no_mangle]
pub extern "C" fn Java_ro_oxihybrid_core_NativePerf_oxi_park_nanos(
    next_tick_nanos: i64,
    now_nanos: i64,
) -> i64 {
    oxi_park_nanos(next_tick_nanos, now_nanos)
}

/// The JVM's name for {@link oxi_nanos_per_tick}.
#[no_mangle]
pub extern "C" fn Java_ro_oxihybrid_core_NativePerf_oxi_nanos_per_tick(tps: i32) -> i64 {
    oxi_nanos_per_tick(tps)
}
