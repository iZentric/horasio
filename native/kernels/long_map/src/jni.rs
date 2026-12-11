//! JNI surface for the long-keyed map.
//!
//! HANDLES, NOT PEEERS
//! -------------------
//! The map lives in Rust and Java holds an opaque `i64`. Every entry point
//! validates the handle against a registry this file owns, so a stale handle --
//! one whose map was freed, or one invented by a caller -- returns
//! `ERR_BAD_HANDLE` instead of dereferencing memory that may now hold a
//! different map. The generation in the high 32 bits makes a reused slot
//! detectable, which a plain index would not.
//!
//! BATCHED, NOT PER-KEY
//! --------------------
//! `getMany` takes N keys in one crossing. A JNI downcall costs tens of
//! nanoseconds and a probe costs a few, so a per-key API would spend more time
//! at the boundary than in the map -- which is the mistake the frustum port in
//! a neighbouring project made and measured at 0.8x.
//!
//! NOTHING HERE THROWS
//! -------------------
//! Every failure is a negative code and a written reason. A map is called from
//! inside tick code; an exception crossing into it would come back as a server
//! crash that looks like a game bug.

use crate::{
    LongMap, ERR_BAD_ARGS, ERR_BAD_HANDLE, ERR_PANIC, EMPTY,
};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::{Mutex, OnceLock};

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{log_int, pin_long_array, JniEnv, JObject, OnceLog};

/// Handle registry. One lock, held for the duration of a call.
///
/// A registry of live maps rather than a raw pointer handed to Java: the pointer
/// would be impossible to validate, and a use-after-free in a JVM plugin is a
/// crash with no useful stack.
struct Registry {
    /// slot -> (generation, map)
    slots: Vec<Option<(u32, LongMap)>>,
    /// Free slot indices, reused before growing.
    free: Vec<usize>,
}

static REGISTRY: OnceLock<Mutex<Registry>> = OnceLock::new();

fn registry() -> &'static Mutex<Registry> {
    REGISTRY.get_or_init(|| {
        Mutex::new(Registry {
            slots: Vec::new(),
            free: Vec::new(),
        })
    })
}

fn make_handle(slot: usize, generation: u32) -> i64 {
    // Slot in the low 32 bits, generation in the high 32. Never zero, so zero
    // can mean "no handle" to a caller.
    let h = ((generation as i64) << 32) | (slot as i64 + 1);
    if h == 0 { 1 } else { h }
}

fn split_handle(handle: i64) -> Option<(usize, u32)> {
    if handle <= 0 {
        return None;
    }
    let slot = ((handle & 0xffff_ffff) - 1) as usize;
    let generation = (handle >> 32) as u32;
    Some((slot, generation))
}

/// Create a map sized for `capacity_hint`. Returns a handle, or `ERR_BAD_ARGS`.
/// The same pinning and bounds checks as `getMany`, with no lookups.
///
/// This is a MEASUREMENT instrument, not an API. It exists because the batched
/// column mixes two costs -- the map's probes and the JVM's array copy -- and a
/// number that mixes them cannot say which one to fix. With this the floor is
/// visible: anything above it belongs to the map, and the part below it belongs
/// to a boundary that no layout change can move.
///
/// It writes EMPTY everywhere, so a caller that forgets it is a no-op gets
/// obviously wrong answers rather than plausible ones.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
    // The argument count is the ABI, not a design choice: the JVM looks this
    // symbol up by name and passes exactly these positions. Grouping them into
    // a struct would move the problem, not solve it -- the struct's field order
    // becomes the thing a reader can get wrong, with no compiler help across
    // the boundary. `expect` rather than `allow` so that if a future refactor
    // drops below seven, this line fails the build and gets deleted.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `expect` rather than `allow` so that if a future refactor
// drops below seven, this line fails the build and gets deleted.
#[expect(clippy::too_many_arguments)]
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_getManyNoop(
    env: JniEnv,
    _clazz: JObject,
    handle: i64,
    keys: JObject,
    keys_len: i32,
    out: JObject,
    out_len: i32,
) -> i32 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE;
    };
    if keys_len < 0 || out_len < 0 || keys_len > out_len {
        return ERR_BAD_ARGS;
    }
    let keys_arr = match pin_long_array(env, keys) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out_arr = match pin_long_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE;
        }
        match &reg.slots[slot] {
            Some((g, _map)) if *g == generation => {
                let n = (keys_len as usize).min(out_arr.len()).min(keys_arr.len());
                // SAFETY: lengths checked above; neither slice escapes the call.
                let o = unsafe { &mut out_arr.as_slice_mut()[..n] };
                o.fill(EMPTY);
                out_arr.commit();
                n as i32
            }
            _ => ERR_BAD_HANDLE,
        }
    }));
    rc.unwrap_or(ERR_PANIC)
}

///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_create(
    _env: JniEnv,
    _clazz: JObject,
    capacity_hint: i32,
) -> i64 {
    if capacity_hint < 0 {
        return ERR_BAD_ARGS as i64;
    }
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let mut reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC as i64,
        };
        let map = LongMap::new(capacity_hint as usize);
        let slot = match reg.free.pop() {
            Some(s) => {
                let gen = reg.slots[s].as_ref().map(|(g, _)| *g).unwrap_or(0) + 1;
                reg.slots[s] = Some((gen, map));
                (s, gen)
            }
            None => {
                reg.slots.push(Some((1, map)));
                (reg.slots.len() - 1, 1)
            }
        };
        make_handle(slot.0, slot.1)
    }));
    rc.unwrap_or(ERR_PANIC as i64)
}

/// Free a map. A second call with the same handle reports a miss.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_destroy(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
) -> i32 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE;
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let mut reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE;
        }
        let matches = matches!(reg.slots[slot], Some((g, _)) if g == generation);
        if !matches {
            return ERR_BAD_HANDLE;
        }
        reg.slots[slot] = None;
        reg.free.push(slot);
        0
    }));
    rc.unwrap_or(ERR_PANIC)
}

/// `put`. Returns the previous value, or [`EMPTY`], or a negative code.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_put(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
    key: i64,
    value: i64,
) -> i64 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE as i64;
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let mut reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC as i64,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE as i64;
        }
        match &mut reg.slots[slot] {
            Some((g, map)) if *g == generation => match map.put(key, value) {
                Ok(prev) => prev,
                Err(code) => code as i64,
            },
            _ => ERR_BAD_HANDLE as i64,
        }
    }));
    rc.unwrap_or(ERR_PANIC as i64)
}

/// `get`. Returns the value, [`EMPTY`], or a negative code.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_get(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
    key: i64,
) -> i64 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE as i64;
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC as i64,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE as i64;
        }
        match &reg.slots[slot] {
            Some((g, map)) if *g == generation => map.get(key),
            _ => ERR_BAD_HANDLE as i64,
        }
    }));
    rc.unwrap_or(ERR_PANIC as i64)
}

/// `getMany`. Fills `out[i]` for `keys[i]`. Returns how many were written.
///
/// The entry point that matters: one crossing, N probes.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
    // The argument count is the ABI, not a design choice: the JVM looks this
    // symbol up by name and passes exactly these positions. Grouping them into
    // a struct would move the problem, not solve it -- the struct's field order
    // becomes the thing a reader can get wrong, with no compiler help across
    // the boundary. `expect` rather than `allow` so that if a future refactor
    // drops below seven, this line fails the build and gets deleted.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `expect` rather than `allow` so that if a future refactor
// drops below seven, this line fails the build and gets deleted.
#[expect(clippy::too_many_arguments)]
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_getMany(
    env: JniEnv,
    _clazz: JObject,
    handle: i64,
    keys: JObject,
    keys_len: i32,
    out: JObject,
    out_len: i32,
) -> i32 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE;
    };
    if keys_len < 0 || out_len < 0 || keys_len > out_len {
        return ERR_BAD_ARGS;
    }
    let keys_arr = match pin_long_array(env, keys) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out_arr = match pin_long_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };

    let rc = catch_unwind(AssertUnwindSafe(|| {
        let reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE;
        }
        match &reg.slots[slot] {
            Some((g, map)) if *g == generation => {
                let n = (keys_len as usize).min(out_arr.len()).min(keys_arr.len());
                // SAFETY: lengths checked above; neither slice escapes the call.
                let k = unsafe { &keys_arr.as_slice()[..n] };
                let o = unsafe { &mut out_arr.as_slice_mut()[..n] };
                let written = map.get_many(k, o);
                if FIRST_GET_MANY.log("long_map", "first batched lookup on the native path") {
                    log_int("long_map", written);
                }
                // The pinned view is a COPY of the Java array, and its drop
                // discards writes on purpose. Without this the batch computed
                // the right answers and threw them away -- which is exactly what
                // the bench caught: parity on the scalar path to the digit, then
                // "batched result differs at 0".
                out_arr.commit();
                written as i32
            }
            _ => ERR_BAD_HANDLE,
        }
    }));
    rc.unwrap_or(ERR_PANIC)
}

/// Entries in the map, or a negative code.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_longmap_NativeLongMap_size(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
) -> i32 {
    let Some((slot, generation)) = split_handle(handle) else {
        return ERR_BAD_HANDLE;
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let reg = match registry().lock() {
            Ok(g) => g,
            Err(_) => return ERR_PANIC,
        };
        if slot >= reg.slots.len() {
            return ERR_BAD_HANDLE;
        }
        match &reg.slots[slot] {
            Some((g, map)) if *g == generation => map.len() as i32,
            _ => ERR_BAD_HANDLE,
        }
    }));
    rc.unwrap_or(ERR_PANIC)
}

/// The ABI witness for this library. The probe loads this first.
///
/// # Safety
///
/// Same contract for every entry point in this file: `handle` is the opaque
/// pointer [`Java_ro_oxihybrid_longmap_NativeLongMap_create`] returned, and
/// passing anything else -- a stale handle, a double-free, null -- is caught by
/// the null check and the registry lookup, which answer with a negative code
/// rather than faulting. Array pointers must be valid for the lengths the JVM
/// passed alongside them; the JVM guarantees that by construction, because they
/// come from pinned arrays whose `.len()` it passed in the same call.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion(
    _env: JniEnv,
    _clazz: JObject,
) -> i32 {
    1
}

static FIRST_GET_MANY: OnceLog = OnceLog::new();

/// `EMPTY` as the JVM sees it, so the constant is defined once.
#[no_mangle]
pub extern "C" fn oxi_long_map_empty() -> i64 {
    EMPTY
}
