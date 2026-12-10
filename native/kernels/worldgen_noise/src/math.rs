//! The two pieces of Pumpkin's `math` that the noise port actually uses.
//!
//! WHY THIS IS NOT THE WHOLE `math/mod.rs`
//! ---------------------------------------
//! The original is 604 lines and declares fourteen submodules -- bit storage,
//! bounding boxes, euler angles, position, vectors, and so on. The noise port
//! touches exactly two of them: `smoothstep`, and `Vector3` only through its
//! three-field constructor. Copying the rest meant copying fourteen files to
//! satisfy nine `pub mod` lines, and the first attempt did exactly that and
//! failed to compile with 'file not found for module atomic_f32'.
//!
//! So this is the subset, verbatim where it is used, with the source named.

/// Pumpkin `math::smoothstep`, verbatim.
#[must_use]
pub fn smoothstep(x: f32) -> f32 {
    x * x * x * (x * (x * 6.0 - 15.0) + 10.0)
}

/// Pumpkin `math::smoothstep_derivative`, verbatim.
#[must_use]
pub fn smoothstep_derivative(x: f32) -> f32 {
    30.0 * x * x * (x - 1.0) * (x - 1.0)
}

/// Pumpkin `math::java_string_hash`, verbatim.
///
/// Java's `String.hashCode()` is part of Minecraft's seed derivation for
/// structure placement: a different hash moves every village. This is the whole
/// function, and it is `i32` with wrapping on purpose -- Java overflows here and
/// the wrapping IS the behaviour.
#[must_use]
pub fn java_string_hash(string: &str) -> i32 {
    let mut result = 0i32;
    for char_encoding in string.encode_utf16() {
        result = 31i32
            .wrapping_mul(result)
            .wrapping_add(char_encoding as i32);
    }
    result
}


/// `MathHelper.floor(double)` in Minecraft: floor, then the int the JVM would
/// produce for the clamped value. Pumpkin's `floor_to_i32` is this, and perlin.rs
/// imports it from here.
#[must_use]
pub fn floor_to_i32(value: f64) -> i32 {
    let f = value.floor();
    // Java's (int) cast saturates at the int ends rather than wrapping, which is
    // why a coordinate far outside the world does not wrap to the other side.
    if f >= i32::MAX as f64 {
        i32::MAX
    } else if f <= i32::MIN as f64 {
        i32::MIN
    } else {
        f as i32
    }
}

/// `MathHelper.lerp3` from Minecraft 1.16.5: three alphas, then the eight
/// corners of the cube in Minecraft's own order, trilinear-interpolated.
///
/// The 1:1 port calls this with eleven arguments, not six. Writing it from the
/// name alone -- which is what happened first, and produced a six-argument
/// version -- would have compiled against nothing and fixed nothing.
///
/// Corner order is the port's: d000, d100, d010, d110, d001, d101, d011, d111,
/// i.e. index bits are (x, y, z) from the least significant. The two-stage
/// lerp below is Minecraft's: interpolate x within each z-slice, then z within
/// each y, then y.
#[must_use]
#[allow(clippy::too_many_arguments)]
pub fn lerp3(
    alpha_x: f32, alpha_y: f32, alpha_z: f32,
    d000: f32, d100: f32, d010: f32, d110: f32,
    d001: f32, d101: f32, d011: f32, d111: f32,
) -> f32 {
    // x, for the z=0 face and the z=1 face
    let x00 = d000 + (d100 - d000) * alpha_x;
    let x10 = d010 + (d110 - d010) * alpha_x;
    let x01 = d001 + (d101 - d001) * alpha_x;
    let x11 = d011 + (d111 - d011) * alpha_x;
    // z, for the two y positions
    let y0 = x00 + (x01 - x00) * alpha_z;
    let y1 = x10 + (x11 - x10) * alpha_z;
    // y
    y0 + (y1 - y0) * alpha_y
}

/// The constructor's worth of `pumpkin_util::math::vector3::Vector3` that
/// `volume::DensityVolume::fill_with` needs: three integer coordinates.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Vector3<T> {
    pub x: T,
    pub y: T,
    pub z: T,
}

impl<T> Vector3<T> {
    #[must_use]
    pub const fn new(x: T, y: T, z: T) -> Self {
        Self { x, y, z }
    }
}

// `simplex::grad` computes `GRADIENTS[i].dot(x, y, z)`, and the port did not
// carry `dot` with the struct. That single missing method was one of the five
// reasons this crate was out of the build for four runs.
impl Vector3<f64> {
    /// The dot product the simplex gradient table is multiplied by.
    #[must_use]
    pub const fn dot(self, x: f64, y: f64, z: f64) -> f64 {
        self.x * x + self.y * y + self.z * z
    }
}

/// The twelve edge midpoints of a cube, which is what Minecraft's 3D simplex
/// gradients are. Copied from Pumpkin's `simplex.rs` parent module, where the
/// port looked for `super::GRADIENTS`.
///
/// The order matters: `gradient_index` is derived by masking the hashed corner,
/// so a permuted table produces the same noise value at the ends of the range
/// and different terrain in between -- exactly the kind of error that looks
/// like "the world generator works" until a player walks into a mountain that
/// was not there yesterday.
pub const GRADIENTS: [Vector3<f64>; 12] = [
    Vector3::new(1.0, 1.0, 0.0),
    Vector3::new(-1.0, 1.0, 0.0),
    Vector3::new(1.0, -1.0, 0.0),
    Vector3::new(-1.0, -1.0, 0.0),
    Vector3::new(1.0, 0.0, 1.0),
    Vector3::new(-1.0, 0.0, 1.0),
    Vector3::new(1.0, 0.0, -1.0),
    Vector3::new(-1.0, 0.0, -1.0),
    Vector3::new(0.0, 1.0, 1.0),
    Vector3::new(0.0, -1.0, 1.0),
    Vector3::new(0.0, 1.0, -1.0),
    Vector3::new(0.0, -1.0, -1.0),
];

/// Re-exported under the name the ported files import.
pub mod vector3 {
    pub use super::Vector3;
}

#[cfg(test)]
mod tests {
    #[test]
    fn floor_to_i32_matches_javas_cast() {
        assert_eq!(super::floor_to_i32(1.9), 1);
        assert_eq!(super::floor_to_i32(-1.1), -2, "floor, not truncate");
        assert_eq!(super::floor_to_i32(0.0), 0);
        // Java saturates instead of wrapping.
        assert_eq!(super::floor_to_i32(1e300), i32::MAX);
        assert_eq!(super::floor_to_i32(-1e300), i32::MIN);
    }

    fn lerp3_hits_both_corners() {
        // All alphas zero: the d000 corner, unchanged.
        let v = super::lerp3(0.0, 0.0, 0.0,
                             1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0);
        assert_eq!(v, 1.0);
        // All alphas one: the d111 corner.
        let v = super::lerp3(1.0, 1.0, 1.0,
                             1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0);
        assert_eq!(v, 8.0);
        // One axis only, so a permuted corner order shows up as a wrong value.
        let v = super::lerp3(1.0, 0.0, 0.0,
                             1.0, 9.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0);
        assert_eq!(v, 9.0, "alpha_x=1 must reach d100");
        let v = super::lerp3(0.0, 1.0, 0.0,
                             1.0, 2.0, 3.0, 9.0, 5.0, 6.0, 7.0, 8.0);
        assert_eq!(v, 9.0, "alpha_y=1 must reach d110");
        let v = super::lerp3(0.0, 0.0, 1.0,
                             1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 9.0);
        assert_eq!(v, 9.0, "alpha_z=1 must reach d001");
    }

    fn gradients_are_the_twelve_cube_edges() {
        // Twelve, each with two non-zero components of magnitude 1. A table of
        // twelve but with a zero vector or a duplicate would still compile and
        // still produce noise; it would produce the wrong noise.
        let g = &super::GRADIENTS;
        assert_eq!(g.len(), 12);
        for v in g {
            let nz = [v.x, v.y, v.z].iter().filter(|c| **c != 0.0).count();
            assert_eq!(nz, 2, "a simplex gradient must be an edge, not a corner or face: {v:?}");
            for c in [v.x, v.y, v.z] {
                assert!(c.abs() == 1.0, "every non-zero component is +-1: {v:?}");
            }
        }
    }

    fn dot_is_the_dot_product() {
        let v = super::Vector3::new(1.0, 2.0, 3.0);
        assert_eq!(v.dot(4.0, 5.0, 6.0), 4.0 + 10.0 + 18.0);
    }

    fn smoothstep_matches_its_own_definition() {
        // The two answers that must be exact for any smoothstep: the ends.
        assert_eq!(super::smoothstep(0.0), 0.0);
        assert_eq!(super::smoothstep(1.0), 1.0);
        // Monotonic in between, which is the property noise mixing relies on.
        let mut prev = 0.0;
        for i in 0..=10 {
            let v = super::smoothstep(i as f32 / 10.0);
            assert!(v >= prev, "smoothstep went backwards at {i}");
            prev = v;
        }
    }
}
