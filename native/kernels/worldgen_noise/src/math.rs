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

/// Re-exported under the name the ported files import.
pub mod vector3 {
    pub use super::Vector3;
}

#[cfg(test)]
mod tests {
    #[test]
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
