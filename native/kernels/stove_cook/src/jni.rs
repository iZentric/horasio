//! JNI surface for the stove cook kernel.
//!
//! Same rules as the spatial hash: no panic escapes, no allocation, no Java
//! object touched. Everything here takes Java array **handles** and pins them
//! for the duration of the call.
//!
//! # What was wrong here
//!
//! These exports used to be declared as
//! `fn(times: *mut i32, totals: *const i32, ...)` with no `env`/`clazz`, which
//! is not a signature the JVM can ever call: the first two machine arguments are
//! always the environment and the class, so `times` received `env` and `totals`
//! received `clazz`. See `native/jni_common.rs` for the full account.
//!
//! The arrays are *pinned*, not copied by us: the Java side allocates them once
//! in the tile entity and reuses them every tick, and the JVM decides per call
//! whether that means a pin or a copy.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{cook_step_in_place, cool_step_in_place, count_ready};

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{JniEnv, JObject};

/// Printed on the first real call, once per process.
static FIRST_CALL: jni_common::OnceLog = jni_common::OnceLog::new();

/// FFI: one lit-stove tick, in place.
///
/// # Safety
/// Called by the JVM with `env` and `clazz` first. `times` and `ready` are
/// written; `totals` and `occupied` are read. All four must be distinct arrays
/// of length at least `n`.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `expect` rather than `allow` so that if a future refactor
// drops below seven, this line fails the build and gets deleted.
#[expect(clippy::too_many_arguments)]
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_stoveCookStep"]
pub unsafe extern "C" fn ohi_stove_cook_step(
    env: JniEnv,
    _clazz: JObject,
    times: JObject,
    totals: JObject,
    occupied: JObject,
    ready: JObject,
    n: i32,
) -> i32 {
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    let mut times = match jni_common::pin_int_array(env, times) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let totals = match jni_common::pin_int_array(env, totals) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let occupied = match jni_common::pin_byte_array(env, occupied) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut ready = match jni_common::pin_byte_array(env, ready) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };

    if times.len() < n || totals.len() < n || occupied.len() < n || ready.len() < n {
        return crate::ERR_LEN;
    }

    // SAFETY: lengths checked above; four distinct arrays; no slice escapes.
    let rc = unsafe {
        match catch_unwind(AssertUnwindSafe(|| {
            cook_step_in_place(
                &mut times.as_slice_mut()[..n],
                &totals.as_slice()[..n],
                &occupied.as_slice()[..n],
                &mut ready.as_slice_mut()[..n],
                n,
            )
        })) {
            Ok(v) => v,
            Err(_) => crate::ERR_PANIC,
        }
    };

    if rc == crate::OK {
        // Both written arrays are copied back before the guards drop, and only
        // on success: a refused step must leave Java's state untouched.
        times.commit();
        ready.commit();
        FIRST_CALL.log(
            "stove_cook",
            "kernel apelat: pas de gatit pe toate sobele vii, o intrare JNI pe tick",
        );
    }
    rc
}

/// FFI: one unlit-stove cooling tick, in place.
///
/// # Safety
/// As [`ohi_stove_cook_step`], minus `occupied` and `ready`.
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_stoveCoolStep"]
pub unsafe extern "C" fn ohi_stove_cool_step(
    env: JniEnv,
    _clazz: JObject,
    times: JObject,
    totals: JObject,
    n: i32,
) -> i32 {
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    let mut times = match jni_common::pin_int_array(env, times) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let totals = match jni_common::pin_int_array(env, totals) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };

    if times.len() < n || totals.len() < n {
        return crate::ERR_LEN;
    }

    // SAFETY: lengths checked above; two distinct arrays; no slice escapes.
    let rc = unsafe {
        match catch_unwind(AssertUnwindSafe(|| {
            cool_step_in_place(&mut times.as_slice_mut()[..n], &totals.as_slice()[..n], n)
        })) {
            Ok(v) => v,
            Err(_) => crate::ERR_PANIC,
        }
    };

    if rc == crate::OK {
        times.commit();
        FIRST_CALL.log(
            "stove_cook",
            "kernel apelat: pas de racire pe sobele stinse, o intrare JNI pe tick",
        );
    }
    rc
}

/// FFI: count of slots flagged ready after [`ohi_stove_cook_step`].
///
/// # Safety
/// `ready` must be a byte array of length at least `n`.
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_stoveCountReady"]
pub unsafe extern "C" fn ohi_stove_count_ready(
    env: JniEnv,
    _clazz: JObject,
    ready: JObject,
    n: i32,
) -> i32 {
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;
    let ready = match jni_common::pin_byte_array(env, ready) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    if ready.len() < n {
        return crate::ERR_LEN;
    }
    // SAFETY: length checked above; read-only; no slice escapes.
    let rc = unsafe {
        match catch_unwind(AssertUnwindSafe(|| count_ready(&ready.as_slice()[..n], n))) {
            Ok(v) => v,
            Err(_) => crate::ERR_PANIC,
        }
    };
    if rc >= 0 {
        FIRST_CALL.log(
            "stove_cook",
            "kernel apelat: numarare sobe gata, o intrare JNI pe tick",
        );
    }
    rc
}

/// FFI: ABI version, checked once by `NativeProbe` before any other call.
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_stoveAbiVersion"]
pub extern "C" fn ohi_stove_abi_version(_env: JniEnv, _clazz: JObject) -> i32 {
    crate::ABI_VERSION
}
