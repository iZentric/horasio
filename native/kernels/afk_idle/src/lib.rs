//! EssentialsX auto-AFK / auto-kick decision, batched across all players.
//!
//! # What exactly was ported
//!
//! `com.earth2me.essentials.User#checkActivity()` from
//! `EssentialsX/Essentials` branch `2.x`, and nothing else. Every branch that
//! touches Bukkit stays in Java: `setAfk()` fires `AfkStatusChangeEvent`,
//! `kickPlayer()` talks to the network layer, `dispatchCommand()` runs for
//! every configured `afk-timeout-command`. What is here is the **decision**,
//! for a whole online list in one call.
//!
//! Java, transcribed from the branch above:
//!
//! ```java
//! public void checkActivity() {
//!     if (System.currentTimeMillis() - lastActivity <= 10000) return;
//!     final long autoafktimeout = ess.getSettings().getAutoAfkTimeout();
//!     if (autoafktimeout > 0
//!             && lastActivity > 0 && (lastActivity + (autoafktimeout * 1000)) < System.currentTimeMillis()
//!             && !isAuthorized("essentials.kick.exempt")
//!             && !isAuthorized("essentials.afk.kickexempt")) {
//!         lastActivity = 0;
//!         ...kick or dispatch commands...
//!     }
//!     final long autoafk = ess.getSettings().getAutoAfk();
//!     if (!isAfk() && autoafk > 0 && lastActivity + autoafk * 1000 < System.currentTimeMillis()
//!             && isAuthorizedCached("essentials.afk.auto")) {
//!         setAfk(true, AfkStatusChangeEvent.Cause.ACTIVITY);
//!     }
//! }
//! ```
//!
//! # Why this is worth moving at all, and why "worth" is a measurement
//!
//! `EssentialsTimer` walks every online player every tick and does this per
//! player. The Java version allocates nothing per player, so the win is not
//! allocation — it is loop overhead and the cache misses of chasing `User`
//! objects that are spread across the heap. Whether that clears the 2% bar is
//! **not known** and is not claimed. `bench/kernel_bench.py --afk` measures the
//! reduction (players whose decision is "nothing", the common case) so the
//! decision can be made on a number instead of a hunch.
//!
//! # The two places the port is deliberately *not* a transcription
//!
//! 1. **`lastActivity` is not mutated.** Java sets `lastActivity = 0` after
//!    kicking. That write stays in Java, because it races with the chat/join
//!    hooks that set the same field on other threads. The kernel returns
//!    `DECIDE_KICK` and Java applies both the write and the kick, on the main
//!    thread, where it already happens today.
//! 2. **No permission check.** `isAuthorizedCached` reads a permission cache
//!    that can be invalidated by LuckPerms at any moment. Reading it from Rust
//!    would mean either a JNI callback per player (slower than Java) or a
//!    stale copy (wrong). The caller passes two booleans that it read itself,
//!    on the main thread, this tick.
//!
//! # The `lastActivity == 0` trap, and what Java actually does
//!
//! Java's grace check is `now - lastActivity <= 10000`. When `lastActivity` is
//! `0` — the value Java itself writes after a kick, and a value a join can
//! leave for one tick — that difference is `now`, roughly 1.8e12, so the guard
//! does **not** fire and the player is past the grace period immediately.
//! Then the kick branch is blocked by `lastActivity > 0`, but the auto-afk
//! branch is *not*: `0 + autoafk*1000 < now` is true, so a player whose
//! timestamp is `0` is marked AFK on the very next tick.
//!
//! That is surprising enough that the first version of this port got it wrong:
//! it assumed the kick branch also swallowed the afk branch. `tests/golden.rs`
//! caught it, and `last_activity_zero -> DECIDE_SET_AFK` is now pinned. Do not
//! "simplify" that case away.

/// Contract version, checked before the first call.
pub const ABI_VERSION: i32 = 1;

pub const OK: i32 = 0;
/// `n` was negative or a slice was too short.
pub const ERR_LEN: i32 = -1;
/// `now + timeout*1000` overflowed `i64`. Java would wrap; we refuse.
pub const ERR_OVERFLOW: i32 = -2;
/// The kernel panicked. Fall back to Java.
pub const ERR_PANIC: i32 = -3;
/// A pointer was null.
pub const ERR_NULL: i32 = -4;

/// Nothing to do for this player.
pub const DECIDE_NONE: u8 = 0;
/// Java must call `setAfk(true, Cause.ACTIVITY)`.
pub const DECIDE_SET_AFK: u8 = 1;
/// Java must kick (or dispatch `afk-timeout-command`) and set `lastActivity = 0`.
pub const DECIDE_KICK: u8 = 2;

/// Inputs for one batch. All slices must have length >= `n`; index `i` is one
/// player.
pub struct Batch<'a> {
    /// `User.lastActivity`, epoch milliseconds. `0` is meaningful (see module
    /// docs) and must be passed through, not filtered.
    pub last_activity: &'a [i64],
    /// `!user.isAfk()`.
    pub not_afk: &'a [u8],
    /// `isAuthorizedCached("essentials.afk.auto")`.
    pub can_auto_afk: &'a [u8],
    /// `isAuthorized("essentials.kick.exempt") || isAuthorized("essentials.afk.kickexempt")`.
    pub kick_exempt: &'a [u8],
}

/// Decide for every player in one pass.
///
/// `now` is `System.currentTimeMillis()` sampled **once** by the caller. Java
/// samples it once per `checkActivity()` call, so a batch of 100 players made
/// two milliseconds apart would diverge at the boundary; sampling once is what
/// makes the batch equivalent to the per-player loop rather than merely close
/// to it.
///
/// `auto_afk_secs` and `auto_kick_secs` are the two config values in seconds,
/// already resolved from `Settings`. Zero or negative disables each feature,
/// exactly as in Java.
pub fn decide_all(
    batch: &Batch<'_>,
    now: i64,
    auto_afk_secs: i64,
    auto_kick_secs: i64,
    n: usize,
    out: &mut [u8],
) -> i32 {
    if out.len() < n
        || batch.last_activity.len() < n
        || batch.not_afk.len() < n
        || batch.can_auto_afk.len() < n
        || batch.kick_exempt.len() < n
    {
        return ERR_LEN;
    }

    // Pre-compute the two thresholds once per batch, not once per player. A
    // checked multiply here means the refusal happens before any write, so a
    // poisoned config cannot leave `out` half-decided.
    let afk_window = match auto_afk_secs.checked_mul(1000) {
        Some(v) => v,
        None => return ERR_OVERFLOW,
    };
    let kick_window = match auto_kick_secs.checked_mul(1000) {
        Some(v) => v,
        None => return ERR_OVERFLOW,
    };

    // `enumerate` over the output slice instead of `for i in 0..n`: the
    // indices are only used to read the four input arrays, and clippy's
    // needless_range_loop is right that this is the same loop with fewer
    // places to get an index wrong. Nothing is allocated; the iterators are
    // over slices the caller already owns.
    for (i, slot) in out.iter_mut().enumerate().take(n) {
        *slot = DECIDE_NONE;
        let last = batch.last_activity[i];

        // Java: `if (now - lastActivity <= 10000) return;`
        // In Java this is `long` subtraction and can wrap; here it is checked.
        // A wrap means the clock moved backwards, which is a bug worth
        // refusing rather than reproducing.
        let since = match now.checked_sub(last) {
            Some(v) => v,
            None => return ERR_OVERFLOW,
        };
        if since <= 10_000 {
            continue;
        }

        // Kick first, and on a kick we stop: Java sets `lastActivity = 0`
        // inside this branch, and the following afk check re-reads the field,
        // so it can no longer fire. Reproducing the write as "skip the afk
        // branch" is equivalent here and keeps the write on the Java side,
        // where the main thread already owns it.
        if auto_kick_secs > 0 && last > 0 && batch.kick_exempt[i] == 0 {
            let deadline = match last.checked_add(kick_window) {
                Some(v) => v,
                None => return ERR_OVERFLOW,
            };
            if deadline < now {
                *slot = DECIDE_KICK;
                continue;
            }
        }

        if batch.not_afk[i] != 0 && auto_afk_secs > 0 && batch.can_auto_afk[i] != 0 {
            let deadline = match last.checked_add(afk_window) {
                Some(v) => v,
                None => return ERR_OVERFLOW,
            };
            if deadline < now {
                *slot = DECIDE_SET_AFK;
            }
        }
    }

    OK
}

/// How many players need no Java work at all this tick.
///
/// This is the number that decides whether the port earns its place: on a
/// quiet server it should be close to `n`, and on a server where everyone is
/// moving it should be `n` exactly.
pub fn count_none(out: &[u8], n: usize) -> i32 {
    // `iter().take(n)` instead of indexing: clippy's
    // needless_range_loop is right here, and the iterator compiles to the
    // same loop. The bound is still `n.min(len)`.
    out.iter().take(n).filter(|&&v| v == DECIDE_NONE).count() as i32
}

/// The JNI surface. Declared so the `#[no_mangle]` exports are compiled into
/// the `cdylib`; without this line the file is dead text and the `.so` exports
/// nothing the JVM can bind to. That exact mistake was made once in
/// `spatial_hash`, where `jni.rs` sat undeclared for a whole round.
pub mod arena;
pub mod jni;
