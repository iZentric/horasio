//! JNI surface for the stove cook kernel.
//!
//! Same three rules as the spatial hash: no panic escapes, no allocation, no
//! Java object touched. Everything here takes `jint`/`jbyte` arrays that the
//! JVM already pinned and writes into them in place.
//!
//! The arrays are passed as raw pointers with an explicit `n`, never a
//! `NewIntArray`: the Java side allocates the arrays **once** in the tile
//! entity constructor and reuses them every tick. A kernel that allocated
//! would be worse than the Java loop it replaces, which allocates nothing.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{cook_step_in_place, cool_step_in_place, count_ready};

/// FFI: one lit-stove tick, in place.
///
/// # Safety
/// `times`, `totals` must each point to `n` readable/writable `i32`s;
/// `occupied`, `ready` to `n` readable/writable bytes. None may alias. The
/// caller keeps all four alive for the call. `n` must be the true slot count.
#[no_mangle]
pub unsafe extern "C" fn ohi_stove_cook_step(
    times: *mut i32,
    totals: *const i32,
    occupied: *const u8,
    ready: *mut u8,
    n: i32,
) -> i32 {
    if times.is_null() || totals.is_null() || occupied.is_null() || ready.is_null() {
        return crate::ERR_NULL;
    }
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    let times = std::slice::from_raw_parts_mut(times, n);
    let totals = std::slice::from_raw_parts(totals, n);
    let occupied = std::slice::from_raw_parts(occupied, n);
    let ready = std::slice::from_raw_parts_mut(ready, n);

    match catch_unwind(AssertUnwindSafe(|| {
        cook_step_in_place(times, totals, occupied, ready, n)
    })) {
        Ok(v) => v,
        Err(_) => crate::ERR_PANIC,
    }
}

/// FFI: one unlit-stove cooling tick, in place.
///
/// # Safety
/// Same contract as [`ohi_stove_cook_step`], minus `occupied` and `ready`.
#[no_mangle]
pub unsafe extern "C" fn ohi_stove_cool_step(times: *mut i32, totals: *const i32, n: i32) -> i32 {
    if times.is_null() || totals.is_null() {
        return crate::ERR_NULL;
    }
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    let times = std::slice::from_raw_parts_mut(times, n);
    let totals = std::slice::from_raw_parts(totals, n);

    match catch_unwind(AssertUnwindSafe(|| cool_step_in_place(times, totals, n))) {
        Ok(v) => v,
        Err(_) => crate::ERR_PANIC,
    }
}

/// FFI: count of slots flagged ready after `ohi_stove_cook_step`.
///
/// # Safety
/// `ready` must point to at least `n` readable bytes.
#[no_mangle]
pub unsafe extern "C" fn ohi_stove_count_ready(ready: *const u8, n: i32) -> i32 {
    if ready.is_null() || n <= 0 {
        return 0;
    }
    let ready = std::slice::from_raw_parts(ready, n as usize);
    match catch_unwind(AssertUnwindSafe(|| count_ready(ready, n as usize))) {
        Ok(v) => v,
        Err(_) => crate::ERR_PANIC,
    }
}

/// FFI: ABI version, checked once by `NativeProbe` before any other call.
#[no_mangle]
pub extern "C" fn ohi_stove_abi_version() -> i32 {
    crate::ABI_VERSION
}
