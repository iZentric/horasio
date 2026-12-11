//! JNI surface for the packet sink.
//!
//! # Why this file is the important one
//!
//! `net_stage` is the kernel that addresses the two worst problems the hybrids
//! have. Sorted by how long people have been complaining, the top of the list
//! is not collisions or furnaces:
//!
//! * Tenet #1950, 23 comments: `Badly compressed packet - size of 4376076 is
//!   larger than maximum allowed`. A packet outgrows its buffer because the
//!   buffer is rebuilt per player per tick.
//! * CatServer #699, 8 comments: `Attempted to send packet over maximum
//!   protocol size`. The same failure with a different sentence.
//! * Tenet #1772, 32 comments: connection problems.
//!
//! The tick ledger measured the same thing from the other side: at 100 players
//! network is 47% of per-tick memory, at 300 it is 72%. This kernel is worth
//! more than every other Rust kernel here combined, and until now it had no
//! bridge to Java at all -- `lib.rs` and `codec.rs` with zero callers.
//!
//! # The ownership problem, and why it decided the design
//!
//! A `PacketSink` is state: one buffer, one write cursor, alive for the
//! duration of a connection. JNI hands out `jlong` handles, so the naive shape
//! is `Box::into_raw` on create and `Box::from_raw` on destroy. That leaks
//! every sink whose connection dies without a clean disconnect -- a crashed
//! client never calls `destroy`, and a server that leaks 300 buffers of chunk
//! size per restart is a worse bug than the one being fixed.
//!
//! So the tables below own the sinks, a handle is an index, and
//! `sinkCount`/`sinkCapacity` let the Java side assert that the table is empty
//! when the world unloads. An index reused after free cannot dangle because the
//! generation is carried in the high half of the handle: a stale handle points
//! at a slot whose generation has moved on and is rejected rather than writing
//! into whatever connection took that slot.
//!
//! # What is NOT here
//!
//! No compression. The kernel stages bytes; zlib is the transport's job and
//! doing it here would mean copying the buffer to give the compressor a slice,
//! which is the allocation the whole design avoids.

use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;

use crate::PacketSink;

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{
    log_int, pin_byte_array, JniEnv, JObject, OnceLog,
};

/// Printed once per process, so a receipt proves the native path ran rather
/// than the Java fallback silently taking over.
static FIRST_STAGE: OnceLog = OnceLog::new();

/// Handle is `(generation << 32) | slot`. Zero means "no such sink": slot 0 is
/// never handed out, so a zero-initialised `long` in Java is a safe miss.
const SLOT_SHIFT: u32 = 32;
const MAX_SLOTS: usize = 4096;

struct Slot {
    /// `None` after free, so an index can be reused.
    sink: Option<PacketSink>,
    /// Bumped on every free. A handle carrying the old value is stale.
    generation: u32,
}

fn table() -> &'static Mutex<Vec<Slot>> {
    static TABLE: std::sync::OnceLock<Mutex<Vec<Slot>>> = std::sync::OnceLock::new();
    TABLE.get_or_init(|| Mutex::new(Vec::new()))
}

/// How many sinks were created over the whole process. Diagnostics only; the
/// live count is what the leak check reads.
fn created() -> &'static AtomicU64 {
    static CREATED: AtomicU64 = AtomicU64::new(0);
    &CREATED
}

fn make_handle(slot: usize, generation: u32) -> i64 {
    ((generation as i64) << SLOT_SHIFT) | (slot as i64)
}

fn split_handle(handle: i64) -> Option<(usize, u32)> {
    if handle <= 0 {
        return None;
    }
    let slot = (handle & 0xFFFF_FFFF) as usize;
    let generation = (handle >> SLOT_SHIFT) as u32;
    if slot == 0 || slot > MAX_SLOTS {
        return None;
    }
    Some((slot, generation))
}

// ---------------------------------------------------------------------------
// Error codes. Every one is negative so `rc < 0` stays the single test on the
// Java side, and distinct so the log names the failure.
// ---------------------------------------------------------------------------
const ERR_PANIC: i32 = -1;
const ERR_HANDLE: i32 = -9;
const ERR_TOO_BIG: i32 = -10;
const ERR_LOCKED: i32 = -11;
const ERR_BAD_ARGS: i32 = -12;

/// Create a sink and return its handle, or a negative code.
///
/// `capacity` is the largest number of bytes one tick may stage for this
/// connection. It is reserved once, here, and never grown: a packet that
/// outgrows it is a `max_packet` misconfiguration and says so, rather than
/// silently reallocating in the hot path the type exists to keep clean.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkCreate(
    _env: JniEnv,
    _clazz: JObject,
    capacity: i32,
) -> i64 {
    let cap = match capacity {
        c if c > 0 => c as usize,
        _ => return ERR_BAD_ARGS as i64,
    };
    let result = catch_unwind(AssertUnwindSafe(|| {
        let mut t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED as i64,
        };
        // Reuse a free slot before growing the table; a server that churns
        // connections must not grow an index forever.
        if let Some((i, s)) = t
            .iter_mut()
            .enumerate()
            .skip(1)
            .find(|(_, s)| s.sink.is_none())
        {
            s.generation = s.generation.wrapping_add(1);
            s.sink = Some(PacketSink::new(cap));
            created().fetch_add(1, Ordering::Relaxed);
            return make_handle(i, s.generation);
        }
        if t.len() >= MAX_SLOTS {
            return ERR_BAD_ARGS as i64;
        }
        let i = t.len().max(1);
        // slot 0 is a placeholder so a zero handle can never be valid
        if t.is_empty() {
            t.push(Slot { sink: None, generation: 0 });
        }
        t.push(Slot { sink: Some(PacketSink::new(cap)), generation: 1 });
        created().fetch_add(1, Ordering::Relaxed);
        make_handle(i, 1)
    }));
    result.unwrap_or(ERR_PANIC as i64)
}

/// Free a sink. Idempotent: a second call with the same handle reports a miss,
/// which is what a double-disconnect produces and must not be an error path.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkDestroy(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
) -> i32 {
    let (slot, generation) = match split_handle(handle) {
        Some(v) => v,
        None => return ERR_HANDLE,
    };
    catch_unwind(AssertUnwindSafe(|| {
        let mut t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED,
        };
        match t.get_mut(slot) {
            Some(s) if s.generation == generation && s.sink.is_some() => {
                s.sink = None;
                s.generation = s.generation.wrapping_add(1);
                0
            }
            _ => ERR_HANDLE,
        }
    }))
    .unwrap_or(ERR_PANIC)
}

/// How many sinks are alive. The world unload asserts this is zero; a non-zero
/// number after everyone disconnected is a leak, and this is how it is caught
/// in the receipt instead of in production three restarts later.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkCount(
    _env: JniEnv,
    _clazz: JObject,
) -> i32 {
    catch_unwind(AssertUnwindSafe(|| {
        match table().lock() {
            Ok(t) => t.iter().filter(|s| s.sink.is_some()).count() as i32,
            Err(_) => ERR_LOCKED,
        }
    }))
    .unwrap_or(ERR_PANIC)
}

/// Total sinks created since process start. `sinkCount` live + `created` total
/// together prove every handle was returned.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkCreated(
    _env: JniEnv,
    _clazz: JObject,
) -> i64 {
    created().load(Ordering::Relaxed) as i64
}

/// Reset the sink for a new tick. Returns bytes written last tick, so the Java
/// side can check its own accounting against the kernel's.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkBeginTick(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
) -> i32 {
    let (slot, generation) = match split_handle(handle) {
        Some(v) => v,
        None => return ERR_HANDLE,
    };
    catch_unwind(AssertUnwindSafe(|| {
        let mut t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED,
        };
        match t.get_mut(slot) {
            Some(s) if s.generation == generation => match s.sink.as_mut() {
                Some(sink) => {
                    let written = sink.len();
                    sink.begin_tick();
                    written as i32
                }
                None => ERR_HANDLE,
            },
            _ => ERR_HANDLE,
        }
    }))
    .unwrap_or(ERR_PANIC)
}

/// Append one packet to the sink. Returns the new total length, or a negative
/// code. `TooBig` is the failure the two worst tracker issues report, so it is
/// a named code (-10) and the receipt prints it rather than a bare negative.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkStage(
    env: JniEnv,
    _clazz: JObject,
    handle: i64,
    payload: JObject,
    payload_len: i32,
) -> i32 {
    let (slot, generation) = match split_handle(handle) {
        Some(v) => v,
        None => return ERR_HANDLE,
    };
    if payload_len < 0 {
        return ERR_BAD_ARGS;
    }
    let pinned = match pin_byte_array(env, payload) {
        Ok(p) => p,
        Err(e) => return e.code(),
    };
    catch_unwind(AssertUnwindSafe(|| {
        let n = (payload_len as usize).min(pinned.len());
        let bytes = match pinned.as_slice().get(..n) {
            Some(b) => b,
            None => return ERR_BAD_ARGS,
        };
        let mut t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED,
        };
        match t.get_mut(slot) {
            Some(s) if s.generation == generation => match s.sink.as_mut() {
                // PacketSink::stage returns the OFFSET it wrote at, which is
                // the natural thing for a buffer to report and the wrong thing
                // for this method: NativeBindings.sinkStage documents "the new
                // total length", every caller reads it that way, and the C
                // transliteration returns 0 for success. So the first packet
                // of every tick returned 0 and every caller read that as
                // "nothing staged" -- caught on a real server as
                // "sinkStage a scris 0 din 4".
                //
                // The bytes were always correct; only the number was wrong,
                // which is the quietest kind of bug in this project so far.
                Some(sink) => match sink.stage(bytes) {
                    Ok(_offset) => sink.bytes().len() as i32,
                    Err(_) => ERR_TOO_BIG,
                },
                None => ERR_HANDLE,
            },
            _ => ERR_HANDLE,
        }
    }))
    .unwrap_or(ERR_PANIC)
}

/// Copy the staged bytes of one tick into a caller-owned array.
///
/// Two-phase on purpose. The Java side allocates the destination once per
/// connection and reuses it, which keeps the single allocation outside the
/// kernel -- exactly the shape `spatial_hash` uses. Returns the number of bytes
/// copied, or a negative code.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkDrain(
    env: JniEnv,
    _clazz: JObject,
    handle: i64,
    out: JObject,
    out_len: i32,
) -> i32 {
    let (slot, generation) = match split_handle(handle) {
        Some(v) => v,
        None => return ERR_HANDLE,
    };
    if out_len < 0 {
        return ERR_BAD_ARGS;
    }
    let mut pinned = match pin_byte_array(env, out) {
        Ok(p) => p,
        Err(e) => return e.code(),
    };
    let rc = catch_unwind(AssertUnwindSafe(|| {
        let cap = (out_len as usize).min(pinned.len());
        let mut t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED,
        };
        let src = match t.get_mut(slot) {
            Some(s) if s.generation == generation => match s.sink.as_ref() {
                Some(sink) => sink,
                None => return ERR_HANDLE,
            },
            _ => return ERR_HANDLE,
        };
        let bytes = src.bytes();
        let n = bytes.len().min(cap);
        // Safe: `pinned` was checked non-null by the accessor and `n <= cap`.
        let dst = &mut pinned.as_slice_mut()[..n];
        dst.copy_from_slice(&bytes[..n]);
        n as i32
    }))
    .unwrap_or(ERR_PANIC);
    if rc >= 0 {
        pinned.commit();
    }
    rc
}

/// How many packets the sink has staged over its life. Diagnostics: if the
/// Java side thinks it staged 1 200 packets and this says 1 198, two went
/// through the fallback path and the receipt should show it.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkPackets(
    _env: JniEnv,
    _clazz: JObject,
    handle: i64,
) -> i64 {
    let (slot, generation) = match split_handle(handle) {
        Some(v) => v,
        None => return ERR_HANDLE as i64,
    };
    catch_unwind(AssertUnwindSafe(|| {
        let t = match table().lock() {
            Ok(g) => g,
            Err(_) => return ERR_LOCKED as i64,
        };
        match t.get(slot) {
            Some(s) if s.generation == generation => match s.sink.as_ref() {
                Some(sink) => sink.packets_total() as i64,
                None => ERR_HANDLE as i64,
            },
            _ => ERR_HANDLE as i64,
        }
    }))
    .unwrap_or(ERR_PANIC as i64)
}

/// Print, once, that the native staging path is live.
///
/// Called by the Java side on the first staged packet of a process. Without it
/// a receipt cannot distinguish "Rust staged every packet" from "Rust was
/// loaded and Java did the work anyway", which is precisely how the spatial
/// hash kernel sat unused and looked healthy.
///
/// # Safety
///
/// Every `extern "C"` JNI entry point is `unsafe` by ABI, not by body: the
/// JVM calls it with whatever it has, and Rust cannot check that. Each
/// parameter that is a `JObject` is a local reference valid only for this
/// call, and every array is pinned for the duration and released by the Drop
/// impl on the pinned view. A caller that keeps one of these handles past the
/// return, or that passes an array of the wrong element type, is outside what
/// this signature can promise -- which is exactly the contract JNI already
/// states, restated here so the requirement is written where the code is.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_jni_NativeBindings_sinkAnnounce(
    _env: JniEnv,
    _clazz: JObject,
    capacity: i32,
) {
    if FIRST_STAGE.fired() {
        return;
    }
    if FIRST_STAGE.log("net_stage", "staging live -- first packet on the native path") {
        log_int("net_stage", capacity.max(0) as usize);
    }
}
