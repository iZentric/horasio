//! JNI surface for entity culling.
//!
//! # The shape, and why it is a batch
//!
//! One call decides a whole player's entity list. A JNI call costs more than
//! the float math it wraps; per-entity calls would spend their time crossing
//! the boundary. The Java side packs every candidate box into one `double[]`,
//! the frustum into a fixed 24-float block, and reads back one `byte[]`.
//!
//! # The failure rule
//!
//! Every entry point returns a negative code and never throws. A culling kernel
//! that fails must leave the server drawing everything, because the opposite --
//! culling on a guess -- makes entities vanish for players and looks like a
//! world bug. `rc < 0` means "run the Java path", and the Java path always
//! keeps the entity.
//!
//! # The buffer contract
//!
//! `boxes` is `entity_count * 6` floats. `planes` is exactly 24: six planes of
//! four floats. `out` is at least `entity_count` bytes. A caller that gets the
//! sizes wrong gets a negative code, not a partial write: `out` is only written
//! after every length has been checked.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::{cull_boxes, CullError, FLOATS_PER_BOX, FLOATS_PER_PLANE, PLANES};

#[path = "../../../jni_common.rs"]
mod jni_common;

use self::jni_common::{log_int, pin_byte_array, pin_double_array, JniEnv, JObject, OnceLog};

/// Printed on the first real decision, once per process.
///
/// A load hook would prove the `.so` was mapped, which is the weaker claim that
/// let two earlier kernels sit bound-but-unused while the receipts said "native".
static FIRST_CULL: OnceLog = OnceLog::new();

const ERR_PANIC: i32 = -1;
const ERR_BAD_BOXES: i32 = -2;
const ERR_BAD_PLANES: i32 = -3;
const ERR_SHORT_OUT: i32 = -4;
const ERR_ARGS: i32 = -6;

fn code_for(e: CullError) -> i32 {
    match e {
        CullError::BadBoxLayout => ERR_BAD_BOXES,
        CullError::BadPlaneLayout => ERR_BAD_PLANES,
        CullError::ShortOutput => ERR_SHORT_OUT,
    }
}

/// Decide visibility for `entity_count` boxes against one frustum.
///
/// Returns `entity_count` on success, or a negative code meaning "draw
/// everything". Writes `1` (draw) or `0` (cull) per box into `out`.
///
/// # Safety
/// Called by the JVM with `env` and `clazz` first. All three arrays must be
/// handles from this call and must not be modified concurrently.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_entity_NativeCull_cullEntities(
    env: JniEnv,
    _clazz: JObject,
    boxes: JObject,
    boxes_len: i32,
    planes: JObject,
    planes_len: i32,
    out: JObject,
    out_len: i32,
    entity_count: i32,
) -> i32 {
    if boxes_len < 0 || planes_len < 0 || out_len < 0 || entity_count < 0 {
        return ERR_ARGS;
    }
    let expect_boxes = (entity_count as usize).saturating_mul(FLOATS_PER_BOX);
    if boxes_len as usize != expect_boxes {
        return ERR_BAD_BOXES;
    }
    let expect_planes = PLANES * FLOATS_PER_PLANE;
    if planes_len as usize != expect_planes {
        return ERR_BAD_PLANES;
    }
    if (out_len as usize) < entity_count as usize {
        return ERR_SHORT_OUT;
    }

    let box_arr = match pin_double_array(env, boxes) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let plane_arr = match pin_double_array(env, planes) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };
    let mut out_arr = match pin_byte_array(env, out) {
        Ok(a) => a,
        Err(e) => return e.code(),
    };

    let rc = catch_unwind(AssertUnwindSafe(|| {
        let n = entity_count as usize;
        // Slices are bounded by the pinned lengths, which the checks above have
        // already matched to the declared layout.
        let b = &box_arr.as_slice()[..expect_boxes];
        let p = &plane_arr.as_slice()[..expect_planes];
        let o = &mut out_arr.as_slice_mut()[..entity_count as usize];
        match cull_boxes(b, p, o) {
            Ok(n_decided) => {
                if FIRST_CULL.log("entity_cull", "first batch decided on the native path") {
                    log_int("entity_cull", n_decided);
                }
                n_decided as i32
            }
            Err(e) => code_for(e),
        }
    }))
    .unwrap_or(ERR_PANIC);

    if rc >= 0 {
        out_arr.commit();
    }
    rc
}

/// Decided batches since process start. Diagnostics: if the Java side counted a
/// thousand batches and this says nine hundred, a hundred ran on the Java path.
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_entity_NativeCull_abiVersion(
    _env: JniEnv,
    _clazz: JObject,
) -> i32 {
    1
}
