//! JNI surface for the AFK decision kernel.
//!
//! One call per **batch of players**, never one per player: a JNI call costs
//! more than the arithmetic it wraps, so the caller packs the whole online list
//! and calls once per timer tick.
//!
//! # The signature is not negotiable
//!
//! The JVM calls a static native as `fn(env, clazz, <Java parameters>)`. `env`
//! and `clazz` come first whether or not the Java method has parameters, and
//! Java arrays arrive as **handles**, not as pointers to elements.
//!
//! The previous version of this file declared `last_activity: *const i64` as
//! its first parameter, so the JVM's `env` pointer was read as an array of
//! millisecond timestamps. Every call returned a negative code, the bridge
//! caught it, and the server ran Java -- correctly, silently, and with the log
//! saying `native`. That is why every measured "rust" row so far was the same
//! server with an extra jar in it.
//!
//! `nativeAbiVersion()` is why this hid for two rounds: it takes no arguments,
//! so the two leading values it never reads are harmless, and it answered `1`
//! on a library whose every real entry point was unusable.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{decide_all, Batch};

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{JniEnv, JObject};

/// Printed on the first real call, once per process.
///
/// Deliberately a call hook and not a load hook: a load hook proves the `.so`
/// was mapped, which is the weaker claim that fooled the last two rounds.
static FIRST_CALL: jni_common::OnceLog = jni_common::OnceLog::new();

/// FFI: decide for `n` players in one call.
///
/// Returns `OK` (0) and writes `n` decision bytes into `out`, or a negative code
/// meaning "run the Java path for the whole batch".
///
/// # Safety
/// Called by the JVM with `env` and `clazz` first. Every array handle must be
/// non-null and distinct, and `n` must not exceed any of their lengths.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `allow` because `expect` turns any disagreement about
// whether the lint fires at all into a build failure, and the count is
// already guarded by tools/ci/verify_arg_counts.py.
#[allow(clippy::too_many_arguments)]
#[export_name = "Java_ro_oxihybrid_core_NativeLibrary_afkDecideAll"]
pub unsafe extern "C" fn ohi_afk_decide_all(
    env: JniEnv,
    _clazz: JObject,
    last_activity: JObject,
    not_afk: JObject,
    can_auto_afk: JObject,
    kick_exempt: JObject,
    now: i64,
    auto_afk_secs: i64,
    auto_kick_secs: i64,
    out: JObject,
    n: i32,
) -> i32 {
    if n <= 0 {
        return crate::ERR_LEN;
    }
    let n = n as usize;

    // Every pin returns an error instead of dereferencing anything, and every
    // guard releases with JNI_ABORT on drop. If one fails, nothing was written.
    let last = match jni_common::pin_long_array(env, last_activity) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let not = match jni_common::pin_byte_array(env, not_afk) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let can = match jni_common::pin_byte_array(env, can_auto_afk) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let exempt = match jni_common::pin_byte_array(env, kick_exempt) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out = match jni_common::pin_byte_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };

    if last.len() < n || not.len() < n || can.len() < n || exempt.len() < n || out.len() < n {
        return crate::ERR_LEN;
    }

    // SAFETY: lengths were just checked against `n`; the five arrays are
    // distinct objects allocated separately by the Java side; no slice escapes
    // this function.
    let (rc, idle) = unsafe {
        let batch = Batch {
            last_activity: &last.as_slice()[..n],
            not_afk: &not.as_slice()[..n],
            can_auto_afk: &can.as_slice()[..n],
            kick_exempt: &exempt.as_slice()[..n],
        };
        let out_slice = &mut out.as_slice_mut()[..n];
        let rc = match catch_unwind(AssertUnwindSafe(|| {
            // `&mut *` is an explicit reborrow: without it the closure would
            // move `out_slice`, and the count below would be a use-after-move.
            decide_all(&batch, now, auto_afk_secs, auto_kick_secs, n, &mut *out_slice)
        })) {
            Ok(v) => v,
            Err(_) => crate::ERR_PANIC,
        };
        // Counted from the slice we just wrote, before it is handed back.
        let idle = if rc == crate::OK {
            out_slice.iter().filter(|&&v| v == crate::DECIDE_NONE).count()
        } else {
            0
        };
        (rc, idle)
    };

    if rc == crate::OK {
        // Writes are copied back only on success: a refused batch must leave
        // Java's buffer exactly as it was.
        out.commit();
        if FIRST_CALL.log(
            "afk_idle",
            "kernel apelat: decizie AFK pe tot lotul, o singura intrare JNI pe tick",
        ) {
            jni_common::log_int("afk_idle", idle); // players with nothing to do, for the log
        }
    }
    rc
}

// There is deliberately NO `Java_ro_oxihybrid_core_NativeProbe_nativeAbiVersion`
// export in this crate.
//
// The ABI witness is `liboxihybrid_spatial_hash.so`, and exactly one library may
// answer that question: the build puts the witness first in the manifest and the
// probe trusts the first answer it gets. A second library exporting the same
// symbol made the build's `nm` search find whichever came first in `ls` order,
// which is the bug that was just fixed. One witness, one answer.
