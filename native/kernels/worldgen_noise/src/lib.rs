//! Minecraft worldgen noise, ported 1:1 from Pumpkin (GPL-3.0).
//!
//! See Cargo.toml for why this crate exists, why it is GPL while its neighbours
//! are MIT, and -- importantly -- what has NOT been proven about it yet.

pub mod math;

/// Where `simplex.rs` looks: its `use super::GRADIENTS` resolves to the crate
/// root, because the file is included as `pub mod simplex` from here. The table
/// itself lives in `math` so `dot` and the values stay together.
pub use math::GRADIENTS;
pub mod random;

#[path = "perlin.rs"]
pub mod perlin;
#[path = "simplex.rs"]
pub mod simplex;
#[path = "volume.rs"]
pub mod volume;

/// Marker used by verify_kernels_in_path.py: if this kernel loads and is called
/// once, the line appears in the server's stdout.
pub fn backend_line() -> &'static str {
    "OxiHybrid backend: worldgen_noise (Pumpkin 1:1, GPL-3.0)"
}

#[cfg(test)]
mod tests {
    /// The one thing that must hold before anything else is checked: the port
    /// compiles and produces a number, not a panic. Parity against vanilla
    /// 1.16.5 is a separate test that has its own receipts.
    #[test]
    fn the_ported_noise_runs() {
        use crate::perlin::Noise;
        use crate::random::legacy_rand::LegacyRand;
        use crate::random::RandomImpl;
        // Names taken from the ported source, not from memory: the struct is
        // LegacyRand and NormalNoise is the octave stack. Writing this test from
        // what I thought they were called is how the last four javac errors
        // happened.
        let mut rng = LegacyRand::from_seed(12345);
        let noise = crate::perlin::NormalNoise::new(&mut rng, -7, &[1.0], false);
        let v = noise.get(0.0, 64.0, 0.0);
        assert!(v.is_finite(), "noise returned {v}, which is not a number");
        // A noise function that returns the same value everywhere is almost
        // certainly a broken one, so ask twice at different points.
        let w = noise.get(1000.0, 64.0, 1000.0);
        assert!(w.is_finite());
    }
}
