//! JNI surface for the spatial hash kernel.
//!
//! Three rules hold for everything exported here:
//! 1. No Rust panic escapes. Each body runs inside `catch_unwind` and turns a
//!    panic into `ERR_PANIC`, which the JVM translates into "use Java".
//! 2. No allocation. All buffers are owned by the caller and reused across
//!    ticks.
//! 3. No Java object is touched. Only primitives, and only through the
//!    pointers the JVM hands over for the duration of the call.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{brute_force_pairs, choose_cell_size, code, hashed_pairs, CellSize, FLOATS_PER_BOX};

fn layout_ok(boxes_len: i32, out_len: i32) -> bool {
    boxes_len > 0 && boxes_len % FLOATS_PER_BOX as i32 == 0 && out_len >= 0
}

/// FFI: brute-force pair enumeration. Used as the runtime oracle.
///
/// # Safety
/// `boxes` must point to `boxes_len` readable `f64`s and `out` to `out_len`
/// writable `i32`s, both aligned and non-overlapping. The caller keeps both
/// alive for the duration of the call; neither may alias.
// The JVM does not look for a nice name. It computes one exact symbol from
// the declaring class and method:
//
//   ro.oxihybrid.jni.NativeBindings.bruteForcePairs
//     -> Java_ro_oxihybrid_jni_NativeBindings_bruteForcePairs
//
// The old names here were `ohi_*`, which no JVM would ever call, so every
// call threw UnsatisfiedLinkError and every call site caught it and fell back
// to Java. The kernels were fine; the binding was missing. Each export below
// now carries its JVM name, and `bench/verify_jni_names.py` compares the two
// lists on every push so this cannot silently regress.
#[no_mangle]
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_bruteForcePairs"]
pub unsafe extern "C" fn ohi_brute_force_pairs(
    boxes: *const f64,
    boxes_len: i32,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    if boxes.is_null() || out.is_null() {
        return code::ERR_NULL;
    }
    if !layout_ok(boxes_len, out_len) {
        return code::ERR_BOX_LAYOUT;
    }
    let boxes = std::slice::from_raw_parts(boxes, boxes_len as usize);
    let out = std::slice::from_raw_parts_mut(out, out_len as usize);

    match catch_unwind(AssertUnwindSafe(|| brute_force_pairs(boxes, out))) {
        Ok(v) => v,
        Err(_) => code::ERR_PANIC,
    }
}

/// FFI: hashed pair enumeration with an explicit per-axis cell size.
///
/// Exposed with explicit cell sizes rather than deriving them internally so
/// that the Java side can read the cell size back, log it once per minute,
/// and make a different choice without a new native build.
///
/// # Safety
/// Same contract as [`ohi_brute_force_pairs`].
#[no_mangle]
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_hashedPairs"]
pub unsafe extern "C" fn ohi_hashed_pairs(
    boxes: *const f64,
    boxes_len: i32,
    cell_x: f64,
    cell_y: f64,
    cell_z: f64,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    if boxes.is_null() || out.is_null() {
        return code::ERR_NULL;
    }
    if !layout_ok(boxes_len, out_len) {
        return code::ERR_BOX_LAYOUT;
    }
    let cells = CellSize {
        x: cell_x,
        y: cell_y,
        z: cell_z,
    };
    let boxes = std::slice::from_raw_parts(boxes, boxes_len as usize);
    let out = std::slice::from_raw_parts_mut(out, out_len as usize);

    match catch_unwind(AssertUnwindSafe(|| hashed_pairs(boxes, &cells, out))) {
        Ok(v) => v,
        Err(_) => code::ERR_PANIC,
    }
}

/// FFI: fill `out3` with the suggested cell size `[x, y, z]`.
///
/// Returns `OK` or a negative code. Returning through an out-parameter
/// instead of three return values keeps one ABI shape for every export.
///
/// # Safety
/// `boxes` must point to `boxes_len` readable `f64`s; `out3` to 3 writable
/// `f64`s.
#[no_mangle]
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_suggestCellSize"]
pub unsafe extern "C" fn ohi_suggest_cell_size(
    boxes: *const f64,
    boxes_len: i32,
    out3: *mut f64,
) -> i32 {
    if boxes.is_null() || out3.is_null() {
        return code::ERR_NULL;
    }
    if boxes_len <= 0 || boxes_len % FLOATS_PER_BOX as i32 != 0 {
        return code::ERR_BOX_LAYOUT;
    }
    let boxes = std::slice::from_raw_parts(boxes, boxes_len as usize);
    let out3 = std::slice::from_raw_parts_mut(out3, 3);

    match catch_unwind(AssertUnwindSafe(|| choose_cell_size(boxes))) {
        Ok(Some(c)) => {
            out3[0] = c.x;
            out3[1] = c.y;
            out3[2] = c.z;
            code::OK
        }
        Ok(None) => code::ERR_NON_FINITE,
        Err(_) => code::ERR_PANIC,
    }
}

/// Minimum number of `i32` slots a caller must provide for `count` boxes in
/// the worst case where every pair intersects.
///
/// Exposed so the Java layer does not reimplement the arithmetic; a mismatch
/// between two copies of this formula is a silent buffer overflow.
#[no_mangle]
#[export_name = "Java_ro_oxihybrid_jni_NativeBindings_worstCasePairs"]
pub extern "C" fn ohi_worst_case_pairs(count: i32) -> i64 {
    if count < 2 {
        return 0;
    }
    let n = count as i64;
    n * (n - 1) / 2
}

// ---------------------------------------------------------------------------
// Contractul de versiune cu jar-ul Java.
// ---------------------------------------------------------------------------
//
// Fără el, jar-ul nou și .so-ul vechi se întâlnesc fără să știe unul de altul
// și citesc memorie cu layout greșit. Rezultatul e un segfault la al treilea
// tick — adică exact în producție, nu la dezvoltare.
//
// Cu el, biblioteca refuză să fie folosită și serverul merge pe Java pur.
// O eroare de instalare care se vede în log e infinit mai bună decât un
// segfault care se vede ca „serverul a murit singur".

/// Versiunea ABI a acestei biblioteci.
///
/// Se incrementează OBLIGATORIU ori de câte ori semnătura unei funcții
/// `#[no_mangle]` se schimbă în mod incompatibil: parametri, tipuri, sensul
/// valorilor de retur. Adăugarea unei funcții noi NU cere incrementare —
/// jar-ul vechi pur și simplu nu o va apela.
///
/// Valoarea trebuie să fie egală cu `BackendSelector.EXPECTED_ABI` din Java.
pub const ABI_VERSION: i32 = 1;

#[no_mangle]
#[export_name = "Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion"]
pub extern "C" fn ohi_abi_version() -> i32 {
    ABI_VERSION
}
