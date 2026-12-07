//! JNI surface for the spatial hash kernel.
//!
//! Three rules hold for everything exported here:
//! 1. No Rust panic escapes. Each body runs inside `catch_unwind` and turns a
//!    panic into `ERR_PANIC`, which the JVM side translates into "use Java".
//! 2. No allocation. The Java side owns the buffers and reuses them across
//!    ticks; this file pins them and writes in place.
//! 3. No Java object is touched beyond pinning the arrays that were passed in.
//!
//! # The signature rule, which this file used to break
//!
//! A static native is called as `fn(env, clazz, <Java parameters>)`. `env` and
//! `clazz` are always first, and a Java `double[]` is a *handle*, not a pointer
//! to elements. The previous version declared `boxes: *const f64` as argument
//! zero; the JVM put `env` there, the kernel read `env` as floating-point
//! coordinates and returned a negative code. Every caller caught it and fell
//! back to Java, so the kernel was correct and never once used. See
//! `native/jni_common.rs`.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{brute_force_pairs, choose_cell_size, code, hashed_pairs, CellSize, FLOATS_PER_BOX};

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{JniEnv, JObject};

/// Printed on the first real call, once per process.
static FIRST_CALL: jni_common::OnceLog = jni_common::OnceLog::new();

/// How many pairs fit in `out`, as a box count, or `None` on a bad layout.
fn layout_ok(boxes_len: usize, out_len: usize) -> bool {
    boxes_len > 0 && boxes_len % FLOATS_PER_BOX == 0 && out_len > 0
}

/// FFI: brute-force pair enumeration. Used as the runtime oracle.
///
/// # Safety
/// Called by the JVM with `env` and `clazz` first. `boxes` is read, `out` is
/// written; both must be distinct arrays whose lengths the kernel re-reads from
/// the JVM rather than trusting a caller-supplied count.
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_bruteForcePairs"]
pub unsafe extern "C" fn ohi_brute_force_pairs(
    env: JniEnv,
    _clazz: JObject,
    boxes: JObject,
    _boxes_len: i32,
    out: JObject,
    _out_len: i32,
) -> i32 {
    // The two length arguments are kept in the signature because the Java
    // declaration has them, and a native method whose parameters do not match
    // its declaration is undefined behaviour. They are then *ignored*: the real
    // lengths come from GetArrayLength, so a caller cannot lie its way into a
    // buffer overrun. `_boxes_len` and `_out_len` are the honest documentation
    // of that decision.
    let boxes = match jni_common::pin_double_array(env, boxes) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out = match jni_common::pin_int_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    if !layout_ok(boxes.len(), out.len()) {
        return code::ERR_BOX_LAYOUT;
    }

    // SAFETY: both lengths were read from the JVM and checked; the arrays are
    // distinct objects allocated by the Java side; no slice escapes.
    let rc = unsafe {
        let boxes_elems = boxes.as_slice();
        let out_elems = out.as_slice_mut();
        match catch_unwind(AssertUnwindSafe(|| brute_force_pairs(boxes_elems, out_elems))) {
            Ok(v) => v,
            Err(_) => code::ERR_PANIC,
        }
    };

    if rc >= 0 {
        out.commit();
        FIRST_CALL.log(
            "spatial_hash",
            "kernel apelat: perechi brute-force (oracolul de paritate) au rulat",
        );
    }
    rc
}

/// FFI: hashed pair enumeration with an explicit per-axis cell size.
///
/// The cell sizes are passed in rather than derived so the Java side can read
/// them back, log them once a minute, and choose differently without a new
/// native build.
///
/// # Safety
/// As [`ohi_brute_force_pairs`].
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_hashedPairs"]
pub unsafe extern "C" fn ohi_hashed_pairs(
    env: JniEnv,
    _clazz: JObject,
    boxes: JObject,
    _boxes_len: i32,
    cell_x: f64,
    cell_y: f64,
    cell_z: f64,
    out: JObject,
    _out_len: i32,
) -> i32 {
    let boxes = match jni_common::pin_double_array(env, boxes) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out = match jni_common::pin_int_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    if !layout_ok(boxes.len(), out.len()) {
        return code::ERR_BOX_LAYOUT;
    }
    let cells = CellSize {
        x: cell_x,
        y: cell_y,
        z: cell_z,
    };

    // SAFETY: lengths read from the JVM and checked; distinct arrays; no slice
    // escapes the call.
    let rc = unsafe {
        let boxes_elems = boxes.as_slice();
        let out_elems = out.as_slice_mut();
        match catch_unwind(AssertUnwindSafe(|| hashed_pairs(boxes_elems, &cells, out_elems))) {
            Ok(v) => v,
            Err(_) => code::ERR_PANIC,
        }
    };

    if rc >= 0 {
        out.commit();
        FIRST_CALL.log(
            "spatial_hash",
            "kernel apelat: perechi prin hash spatial, cu marime de celula pe fiecare axa",
        );
    }
    rc
}

/// FFI: fill `out3` with the suggested cell size `[x, y, z]`.
///
/// Returns `OK` or a negative code. One out-parameter keeps a single ABI shape
/// for every export instead of a three-value return.
///
/// # Safety
/// `out3` must be a `double[3]` at least.
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_suggestCellSize"]
pub unsafe extern "C" fn ohi_suggest_cell_size(
    env: JniEnv,
    _clazz: JObject,
    boxes: JObject,
    _boxes_len: i32,
    out3: JObject,
) -> i32 {
    let boxes = match jni_common::pin_double_array(env, boxes) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out3 = match jni_common::pin_double_array(env, out3) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    if boxes.is_empty() || boxes.len() % FLOATS_PER_BOX != 0 || out3.len() < 3 {
        return code::ERR_BOX_LAYOUT;
    }

    // SAFETY: lengths checked above; distinct arrays; no slice escapes.
    let rc = unsafe {
        match catch_unwind(AssertUnwindSafe(|| choose_cell_size(boxes.as_slice()))) {
            Ok(Some(c)) => {
                let o = out3.as_slice_mut();
                o[0] = c.x;
                o[1] = c.y;
                o[2] = c.z;
                code::OK
            }
            Ok(None) => code::ERR_NON_FINITE,
            Err(_) => code::ERR_PANIC,
        }
    };

    if rc == code::OK {
        out3.commit();
        FIRST_CALL.log(
            "spatial_hash",
            "kernel apelat: marime de celula calculata din snapshot",
        );
    }
    rc
}

/// Minimum `i32` slots needed for `count` boxes when every pair intersects.
///
/// Exposed so the Java layer does not reimplement the arithmetic: two copies of
/// this formula that disagree is a silent buffer overflow.
///
/// # Safety
/// Takes no array arguments; the signature still starts with `env`/`clazz`
/// because that is how the JVM calls it.
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_worstCasePairs"]
pub extern "C" fn ohi_worst_case_pairs(_env: JniEnv, _clazz: JObject, count: i32) -> i64 {
    if count < 2 {
        return 0;
    }
    let n = count as i64;
    n * (n - 1) / 2
}

// ---------------------------------------------------------------------------
// The version contract with the Java jar.
// ---------------------------------------------------------------------------
//
// Without it, a new jar and an old .so meet without knowing about each other
// and read memory with the wrong layout. The result is a segfault on the third
// tick -- in production, not in development.
//
// With it, the library refuses to be used and the server runs pure Java. An
// installation error that shows up in the log is infinitely better than a
// segfault that shows up as "the server died on its own".

/// The ABI version of this library.
///
/// Must be bumped when the signature of an export changes incompatibly. Adding
/// a new function does not require a bump: an old jar simply never calls it.
/// Must equal `BackendSelector.EXPECTED_ABI` on the Java side.
pub const ABI_VERSION: i32 = 1;

/// The ABI witness. `NativeProbe` asks this first.
///
/// It takes no Java parameters, which is precisely why it kept answering `1`
/// while every kernel call was broken -- the two leading values it never reads
/// are harmless. It proves the library is ours and the right version. It does
/// not prove anything about the kernels, and the boot log says so separately.
#[export_name = "Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion"]
pub extern "C" fn ohi_abi_version(_env: JniEnv, _clazz: JObject) -> i32 {
    ABI_VERSION
}
