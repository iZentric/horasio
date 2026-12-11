//! The JNI surface for the admission decision.
//!
//! Two exports, both pure arithmetic. No arrays are pinned and no object is
//! dereferenced, so the `JniEnv` parameter is unused on purpose -- but it is
//! still `unsafe`, because an `extern "C"` JNI entry point is unsafe by ABI
//! whether or not its body touches a handle. Writing that down here is what
//! this project does with every kernel; see `net_stage/src/jni.rs` for the long
//! form of the same note.

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{JniEnv, JObject};
use crate::{admit, Limits, PROTOCOL_MAX};

/// Refuse a frame before the caller allocates for it.
///
/// Returns `0` to admit, or one of the negative codes in [`crate::code`].
///
/// # Safety
///
/// Called by the JVM through the `JNI_OnLoad` naming convention with a valid
/// `env` and the class it was registered against. Neither is read: every
/// argument is a primitive, and the return is a primitive. The function is
/// `unsafe` because the calling convention is, not because of what the body
/// does -- there is nothing here that can dereference a bad handle.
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
// the boundary. `allow` because `expect` turns any disagreement about
// whether the lint fires at all into a build failure, and the count is
// already guarded by tools/ci/verify_arg_counts.py.
#[allow(clippy::too_many_arguments)]
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_net_PacketAdmit_admit0(
    _env: JniEnv,
    _clazz: JObject,
    wire_len: i32,
    declared_len: i32,
    inbound_max: i32,
    compressed_max: i32,
    max_ratio: i32,
) -> i32 {
    // A negative length cannot come from an honest header. Answering with the
    // argument code rather than casting to usize keeps the caller's bug
    // visible: a cast would turn -1 into a 2 MiB frame and admit it.
    if wire_len < 0 || declared_len < 0 || inbound_max < 0 || compressed_max < 0 || max_ratio < 0 {
        return crate::code::ERR_ARGS;
    }
    let limits = Limits::clamped(
        (inbound_max as usize).min(PROTOCOL_MAX),
        (compressed_max as usize).min(PROTOCOL_MAX),
        max_ratio as u32,
    );
    admit(wire_len as usize, declared_len as usize, &limits)
}

/// The ABI witness. Every kernel the jar packs exports this symbol, and only
/// this one, so a receipt can name the library that answered.
///
/// # Safety
///
/// Same contract as [`Java_ro_oxihybrid_core_net_PacketAdmit_admit0`]: a JNI
/// entry point takes no `JniEnv` it reads and returns a constant. `unsafe` for
/// the calling convention alone.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_net_PacketAdmit_abiVersion(
    _env: JniEnv,
    _clazz: JObject,
) -> i32 {
    1
}
