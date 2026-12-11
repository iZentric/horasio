//! Entity culling: decide, for a whole batch of entities and one viewer, which
//! ones cannot possibly be visible.
//!
//! # What this replaces, and why it is worth replacing
//!
//! `entityculling-forge-mc1.16.5-1.5.2.jar` is in the owner's pack and it is a
//! performance mod, so by the agreed rule it does not ship on the server -- we
//! do that part natively. What it does, stripped of its client half, is this:
//! for every entity, for every player, ask whether the entity's box can
//! intersect the view frustum. If not, skip it.
//!
//! The client-only half (raycasting against blocks to hide entities behind
//! walls) needs the client's chunk data and stays on the client. The frustum
//! half needs only six numbers per player and six per entity, and runs on the
//! server for every player every tick. That is the part worth moving.
//!
//! # Why a batch and not a call per entity
//!
//! A JNI call costs more than the arithmetic it wraps. One call per entity
//! would spend all its time crossing the boundary. So the Java side packs every
//! entity box into one flat `f64` buffer -- six values each, the same
//! `minX,minY,minZ,maxX,maxY,maxZ` order as `AxisAlignedBB` -- calls once, and
//! unwraps one `byte[]` of decisions.
//!
//! # The plane test, written the safe way
//!
//! A box is inside the frustum if it is not entirely on the outside of any one
//! plane. "Entirely outside" uses the positive vertex: the corner of the box
//! furthest along the plane's normal. If even that corner is behind the plane,
//! every corner is, and the box cannot be seen.
//!
//! Written with `<= 0.0` rather than `< 0.0` on purpose: a box exactly on the
//! plane is kept. Culling one box too many is a player seeing an entity vanish;
//! keeping one too many costs a draw call that was already being made. The tie
//! goes to drawing.

/// JNI bridge. Not re-exported from the crate root: `cargo test` builds the
/// rlib, where a `#[no_mangle] extern "C"` function would collide with the
/// same symbol in another kernel's test binary.
pub mod jni;

/// Six `f64` per box: `minX, minY, minZ, maxX, maxY, maxZ`.
pub const FLOATS_PER_BOX: usize = 6;

/// Six planes per frustum, four `f64` each: `nx, ny, nz, d`.
pub const FLOATS_PER_PLANE: usize = 4;

/// Planes are normalised before use, so `d` is a true distance in blocks.
pub const PLANES: usize = 6;

/// Why a batch was refused.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CullError {
    /// The box buffer is not a whole number of boxes.
    BadBoxLayout,
    /// The plane buffer is not exactly `PLANES * FLOATS_PER_PLANE` long.
    BadPlaneLayout,
    /// The output buffer is shorter than the entity count.
    ShortOutput,
}

/// One axis-aligned box, borrowed rather than copied.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Aabb {
    pub min_x: f64,
    pub min_y: f64,
    pub min_z: f64,
    pub max_x: f64,
    pub max_y: f64,
    pub max_z: f64,
}

impl Aabb {
    /// Read box `i` out of a flat buffer, or `None` if it does not fit.
    #[inline]
    pub fn from_flat(buf: &[f64], i: usize) -> Option<Self> {
        let base = i.checked_mul(FLOATS_PER_BOX)?;
        let s = buf.get(base..base + FLOATS_PER_BOX)?;
        Some(Self {
            min_x: s[0],
            min_y: s[1],
            min_z: s[2],
            max_x: s[3],
            max_y: s[4],
            max_z: s[5],
        })
    }

    /// The corner furthest along `(nx, ny, nz)`.
    ///
    /// This is the standard positive vertex: per axis, take `max` when the
    /// normal points that way and `min` when it does not. Its distance to the
    /// plane is the largest of the box's eight corners, so if it is behind the
    /// plane the whole box is.
    #[inline]
    fn positive_vertex_dot(&self, nx: f64, ny: f64, nz: f64) -> f64 {
        let x = if nx >= 0.0 { self.max_x } else { self.min_x };
        let y = if ny >= 0.0 { self.max_y } else { self.min_y };
        let z = if nz >= 0.0 { self.max_z } else { self.min_z };
        nx * x + ny * y + nz * z
    }
}

/// One plane as `nx, ny, nz, d`, already normalised.
#[derive(Debug, Clone, Copy)]
struct Plane {
    nx: f64,
    ny: f64,
    nz: f64,
    d: f64,
}

/// Is this box at least partly on the visible side of every plane?
///
/// `<= 0.0` keeps a box that is exactly on a plane. See the module note.
#[inline]
fn visible(b: &Aabb, planes: &[Plane; PLANES]) -> bool {
    for p in planes {
        let dot = b.positive_vertex_dot(p.nx, p.ny, p.nz) + p.d;
        // STRICT LESS-THAN, because vanilla's is. Frustum.isVisible (1.16.5)
        // tests `... + w < 0` and culls only then, so a box whose support point
        // lies exactly on the plane is VISIBLE to vanilla. This kernel used
        // `<= 0.0`, which culls that box -- an entity sitting precisely on the
        // frustum edge would vanish in the native path while vanilla still drew
        // it. It is a one-pixel-of-geometry bug, and it only shows up at the
        // boundary, which is exactly where nobody looks.
        //
        // NaN still falls through: every comparison with NaN is false, so a
        // broken box is kept. That is the behaviour `nan_is_kept_not_culled`
        // pins down, and strict < does not weaken it.
        if dot < 0.0 {
            return false;
        }
    }
    true
}

/// Read the six planes out of a flat buffer.
fn read_planes(buf: &[f64]) -> Result<[Plane; PLANES], CullError> {
    let mut out = [Plane { nx: 0.0, ny: 0.0, nz: 0.0, d: 0.0 }; PLANES];
    for (i, slot) in out.iter_mut().enumerate() {
        let base = i * FLOATS_PER_PLANE;
        let s = buf.get(base..base + FLOATS_PER_PLANE).ok_or(CullError::BadPlaneLayout)?;
        slot.nx = s[0];
        slot.ny = s[1];
        slot.nz = s[2];
        slot.d = s[3];
    }
    Ok(out)
}

/// Write one decision per box into `out`: `1` means "may be visible, draw it",
/// `0` means "cannot be seen, skip it".
///
/// # The one rule
///
/// A `0` is a claim that the entity is invisible. The caller acts on it by not
/// sending the entity to the player. So a `0` must be certain, and anything
/// uncertain -- a NaN coordinate, a degenerate box -- is written as `1`.
pub fn cull_boxes(
    boxes: &[f64],
    planes: &[f64],
    out: &mut [u8],
) -> Result<usize, CullError> {
    if boxes.len() % FLOATS_PER_BOX != 0 {
        return Err(CullError::BadBoxLayout);
    }
    if planes.len() != PLANES * FLOATS_PER_PLANE {
        return Err(CullError::BadPlaneLayout);
    }
    let n = boxes.len() / FLOATS_PER_BOX;
    if out.len() < n {
        return Err(CullError::ShortOutput);
    }
    let p = read_planes(planes)?;
    // Indexed by enumerate, not by a range loop with `out[i] = ...`: clippy's
    // needless_range_loop is right that a counter variable plus subscript is
    // two chances to be wrong where one iterator is none, and here the index is
    // still needed -- `Aabb::from_flat` reads box `i` out of the flat array --
    // so `enumerate` is the shape that keeps the index without the subscript.
    for (i, slot) in out.iter_mut().enumerate().take(n) {
        // A box that cannot be read is kept, not culled.
        *slot = match Aabb::from_flat(boxes, i) {
            Some(b) => {
                // NaN-safe: any comparison against NaN is false, so a box with
                // a NaN corner fails `<= 0.0` on every plane and is kept.
                if visible(&b, &p) { 1 } else { 0 }
            }
            None => 1,
        };
    }
    Ok(n)
}

/// How many of `n` boxes a naive all-pairs version would test, for the receipt.
///
/// Present so a benchmark can state what was avoided rather than only what was
/// done. Pure arithmetic; no buffer, so it can be called before any allocation.
pub fn pairs_avoided(n: usize, kept: usize) -> usize {
    n.saturating_sub(kept)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn identity_planes() -> Vec<f64> {
        // A box around the origin, inside a 64-block cube spanning -32..32.
        // Normal points inward, so `d` is the distance from the plane to the
        // origin with a positive sign.
        vec![
            1.0, 0.0, 0.0, 32.0,
            -1.0, 0.0, 0.0, 32.0,
            0.0, 1.0, 0.0, 32.0,
            0.0, -1.0, 0.0, 32.0,
            0.0, 0.0, 1.0, 32.0,
            0.0, 0.0, -1.0, 32.0,
        ]
    }

    fn box_at(x: f64, y: f64, z: f64) -> Vec<f64> {
        vec![x - 0.3, y, z - 0.3, x + 0.3, y + 1.8, z + 0.3]
    }

    #[test]
    fn a_box_at_the_origin_is_kept() {
        let mut out = [0u8; 1];
        let n = cull_boxes(&box_at(0.0, 0.0, 0.0), &identity_planes(), &mut out).unwrap();
        assert_eq!(n, 1);
        assert_eq!(out[0], 1, "a box in front of the viewer must be kept");
    }

    #[test]
    fn a_box_far_behind_is_culled() {
        let mut out = [0u8; 1];
        cull_boxes(&box_at(0.0, 0.0, -1000.0), &identity_planes(), &mut out).unwrap();
        assert_eq!(out[0], 0, "a box a thousand blocks behind is not visible");
    }

    #[test]
    fn a_box_exactly_on_the_plane_is_kept() {
        // THE ORIGINAL VERSION OF THIS TEST NEVER TOUCHED THE PLANE.
        //
        // The cube's -z wall is the plane (0, 0, -1, d = 32), so the support
        // point along that normal is the box's SMALLEST z, not its largest. The
        // original box was [-0.3, 0, -32.3, 0.3, 1.8, -32.0]: the support point
        // is min_z = -32.3 and the dot is (-1)(-32.3) + 32 = 64.3, i.e. 32
        // blocks inside the cube. It asserted "kept" on a box that was never
        // near the boundary, so it would pass for any implementation that kept
        // everything -- including one with no culling at all.
        //
        // To sit exactly ON the plane the support point must give dot == 0:
        // (-1)(min_z) + 32 == 0  ->  min_z = 32. So the box straddles z = 32.
        let b = vec![-0.3, 0.0, 32.0, 0.3, 1.8, 32.6];
        let mut out = [0u8; 1];
        cull_boxes(&b, &identity_planes(), &mut out).unwrap();
        assert_eq!(out[0], 1, "dot == 0 is the tie, and the tie goes to drawing");
    }

    #[test]
    fn a_box_just_outside_that_plane_is_culled() {
        // The pair to the test above: one millimetre further out and the
        // decision must flip. Without this, "kept on the boundary" cannot be
        // told apart from "kept always".
        let b = vec![-0.3, 0.0, 32.001, 0.3, 1.8, 32.6];
        let mut out = [0u8; 1];
        cull_boxes(&b, &identity_planes(), &mut out).unwrap();
        assert_eq!(out[0], 0, "past the plane by 1 mm is outside");
    }

    #[test]
    fn nan_is_kept_not_culled() {
        let b = vec![f64::NAN, 0.0, 0.0, f64::NAN, 1.8, 0.3];
        let mut out = [0u8; 1];
        cull_boxes(&b, &identity_planes(), &mut out).unwrap();
        assert_eq!(out[0], 1, "an entity with a broken box must never vanish");
    }

    #[test]
    fn a_batch_of_many_is_decided_correctly() {
        let mut boxes = Vec::new();
        let mut expect = Vec::new();
        for i in 0..100 {
            let x = (i as f64) * 2.0 - 100.0;
            boxes.extend(box_at(x, 0.0, 0.0));
            expect.push(if (-32.0..=32.0).contains(&x) { 1u8 } else { 0 });
        }
        let mut out = vec![7u8; 100];
        let n = cull_boxes(&boxes, &identity_planes(), &mut out).unwrap();
        assert_eq!(n, 100);
        assert_eq!(out, expect);
    }

    #[test]
    fn a_short_output_is_an_error_not_a_partial_write() {
        let mut out = [0u8; 2];
        let mut boxes = Vec::new();
        for i in 0..5 {
            boxes.extend(box_at(i as f64, 0.0, 0.0));
        }
        assert_eq!(
            cull_boxes(&boxes, &identity_planes(), &mut out),
            Err(CullError::ShortOutput)
        );
    }

    #[test]
    fn a_ragged_box_buffer_is_refused() {
        let mut out = [0u8; 1];
        // five floats: not a whole box
        assert_eq!(
            cull_boxes(&[0.0; 5], &identity_planes(), &mut out),
            Err(CullError::BadBoxLayout)
        );
    }

    #[test]
    fn pairs_avoided_counts_what_was_skipped() {
        assert_eq!(pairs_avoided(200, 34), 166);
        assert_eq!(pairs_avoided(10, 10), 0);
        assert_eq!(pairs_avoided(5, 9), 0, "cannot go negative");
    }
}
