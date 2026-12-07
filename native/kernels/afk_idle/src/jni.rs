//! JNI surface for the AFK decision kernel.
//!
//! One call per **batch of players**, never one per player. That is the rule
//! from the brief: a JNI call costs more than the arithmetic it wraps, so the
//! caller packs the whole online list and makes one call per tick.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{decide_all, Batch};

/// FFI: decide for `n` players in one call.
///
/// `last_activity` is `i64` because Java's `long` is `i64`. Narrowing it to
/// `i32` would be a silent overflow on any realistic `currentTimeMillis()`,
/// and the whole point of a port is that it does not silently change values.
///
/// # Safety
/// Each pointer must reference at least `n` elements of the stated type,
/// readable except `out` which is writable, and none may alias another.
// The JVM computes this name from `ro.oxihybrid.core.NativeLibrary.afkDecideAll`
// and nothing else. A `#[no_mangle]` export called `ohi_afk_decide_all` loads
// fine and then throws UnsatisfiedLinkError on the first call -- the library is
// correct and the optimisation is silently zero.
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_afkDecideAll"]
pub unsafe extern "C" fn ohi_afk_decide_all(
    last_activity: *const i64,
    not_afk: *const u8,
    can_auto_afk: *const u8,
    kick_exempt: *const u8,
    now: i64,
    auto_afk_secs: i64,
    auto_kick_secs: i64,
    out: *mut u8,
    n: i32,
) -> i32 {
    if last_activity.is_null()
        || not_afk.is_null()
        || can_auto_afk.is_null()
        || kick_exempt.is_null()
        || out.is_null()
    {
        return crate::ERR_NULL;
    }
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    let batch = Batch {
        last_activity: std::slice::from_raw_parts(last_activity, n),
        not_afk: std::slice::from_raw_parts(not_afk, n),
        can_auto_afk: std::slice::from_raw_parts(can_auto_afk, n),
        kick_exempt: std::slice::from_raw_parts(kick_exempt, n),
    };
    let out = std::slice::from_raw_parts_mut(out, n);

    match catch_unwind(AssertUnwindSafe(|| {
        decide_all(&batch, now, auto_afk_secs, auto_kick_secs, n, out)
    })) {
        Ok(v) => v,
        Err(_) => crate::ERR_PANIC,
    }
}

/// FFI: count of `DECIDE_NONE` in a result buffer.
///
/// # Safety
/// `out` must point to at least `n` readable bytes.
#[no_mangle]
pub unsafe extern "C" fn ohi_afk_count_none(out: *const u8, n: i32) -> i32 {
    if out.is_null() || n <= 0 {
        return 0;
    }
    let out = std::slice::from_raw_parts(out, n as usize);
    match catch_unwind(AssertUnwindSafe(|| crate::count_none(out, n as usize))) {
        Ok(v) => v,
        Err(_) => crate::ERR_PANIC,
    }
}

/// FFI: ABI version.
#[no_mangle]
pub extern "C" fn ohi_afk_abi_version() -> i32 {
    crate::ABI_VERSION
}
