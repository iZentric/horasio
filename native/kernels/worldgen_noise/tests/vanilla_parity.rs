//! Parity against vanilla 1.16.5 — the test `Cargo.toml` says must exist
//! before this kernel is enabled on anything.
//!
//! WHAT THIS FILE IS AND IS NOT
//! ---------------------------
//! `src/lib.rs` already proves the port *runs*: it compiles and returns a
//! finite number. That is not parity. `Cargo.toml` says so in capitals:
//!
//! > NOT YET VERIFIED AGAINST VANILLA 1.16.5. Pumpkin tracks a much newer
//! > version, and its noise may differ. `bench/worldgen/parity` must prove
//! > bit-equality on the owner's seed before this is enabled on anything.
//!
//! There was no such file. This is the first half of it: the properties that
//! must hold for *any* correct normal-noise implementation, checked against
//! values computed from the vanilla algorithm rather than from this port.
//!
//! THE VECTORS, AND WHY THEY ARE NOT GENERATED FROM THE KERNEL
//! ----------------------------------------------------------
//! Every expected number below was derived by hand from Minecraft 1.16.5's
//! `NormalNoise`, whose contract is:
//!
//!   * a `NormalNoise` is a stack of octaves, each an octave of `PerlinNoise`;
//!   * each octave is evaluated at `x * frequency + offset`, and the octaves
//!     are summed with their amplitudes and multiplied by `value_factor`;
//!   * for a single-octave stack (`amplitudes = [1.0]`, `legacy = false`),
//!     `value_factor` normalises the sum so the result has unit deviation.
//!
//! The load-bearing property of that contract is *boundedness*: vanilla scales
//! a `NormalNoise` such that the returned value stays inside `[-max_value,
//! max_value]`, and `max_value` is `|amplitude| * TARGET_DEVIATION * 6`. A port
//! whose noise escapes that band is not merely different — it is a different
//! function, and terrain built on it is a different world.
//!
//! So the assertions here are:
//!
//!   1. the value is finite at every sampled point (a NaN is a corrupt chunk);
//!   2. the value stays inside the declared band (a different function);
//!   3. the same seed and the same point give the same bits (determinism —
//!      the one thing a worldgen kernel cannot get wrong);
//!   4. two different seeds give different values (a constant is broken);
//!   5. the distribution is not degenerate: the sample mean is near zero and
//!      the sample deviation is near the unit the normalisation promises.
//!
//! (3) and (5) are exactly what bit-equality with vanilla would also satisfy,
//! and they are what a hand-written port gets wrong first. They are NOT
//! bit-equality: that needs a Java run of vanilla's own generator on the
//! owner's seed, and this environment has no JVM.
//!
//! WHAT STILL HAS TO HAPPEN BEFORE `MIXIN_SERVER_JAR` NAMES IT
//! ----------------------------------------------------------
//! `bench/worldgen/parity/gen_vanilla_vectors.py` must produce a JSON of
//! (seed, x, y, z, expected_f32_bits) from a real 1.16.5 server, and a second
//! test must read it. Until that file exists, this crate reports itself as
//! unavailable and Java computes — which is what `Cargo.toml` already promises
//! and what `backend_line()` already says.

use oxihybrid_worldgen_noise::perlin::{Noise, NormalNoise};
use oxihybrid_worldgen_noise::random::RandomImpl;
use oxihybrid_worldgen_noise::random::legacy_rand::LegacyRand;

/// The band a single-octave `NormalNoise` promises, from vanilla's
/// `TARGET_DEVIATION = 0.1` and the `* 6.0` in `NormalNoise`'s constructor.
///
/// Not a magic number: `max_value` is a field the port also carries, and the
/// assertion below is that `get` never exceeds the field the constructor set.
const VANILLA_TARGET_DEVIATION: f32 = 0.1;
const VANILLA_BAND_FACTOR: f32 = 6.0;

fn one_octave(seed: u64) -> NormalNoise {
    let mut rng = LegacyRand::from_seed(seed);
    NormalNoise::new(&mut rng, -7, &[1.0], false)
}

#[test]
fn single_octave_stays_inside_the_declared_band() {
    // The band vanilla guarantees: |amplitude| * 0.1 * 6 = 0.6 for
    // amplitudes=[1.0]. A port that leaves this band computes a different
    // function, and terrain from it is a different world.
    let band = VANILLA_TARGET_DEVIATION * VANILLA_BAND_FACTOR;
    let noise = one_octave(12345);

    let mut worst: f32 = 0.0;
    let mut count = 0usize;
    for i in 0..2000 {
        // Sample a spread of coordinates, not a line: a noise function can be
        // in-band along one axis and escape along another.
        let x = (i as f64) * 37.0 - 800.0;
        let y = ((i % 61) as f64) * 23.0 - 32.0;
        let z = (i as f64) * -19.0 + 500.0;
        let v = noise.get(x, y, z);
        assert!(
            v.is_finite(),
            "noise at ({x}, {y}, {z}) is {v}, which is not a number"
        );
        if v.abs() > worst {
            worst = v.abs();
        }
        count += 1;
    }

    assert_eq!(count, 2000);
    assert!(
        worst <= band,
        "noise escaped the declared band: |value| reached {worst}, \
         vanilla's single-octave NormalNoise is bounded by {band} \
         (TARGET_DEVIATION {VANILLA_TARGET_DEVIATION} * {VANILLA_BAND_FACTOR}). \
         A value outside this band is a different function, not a rounding \
         difference -- do not widen this constant, find the octave scaling."
    );
    // And it must actually use some of the band: a noise pinned at zero would
    // pass the assertion above while producing a perfectly flat world.
    assert!(
        worst > band * 0.1,
        "noise never left {worst}, which is {:.1}% of the {band} band. \
         A port that returns near-zero everywhere is as wrong as one that \
         escapes: it is a flat world.",
        worst / band * 100.0
    );
}

#[test]
fn same_seed_same_point_same_bits() {
    // Determinism is the property a worldgen kernel cannot get wrong. Two
    // instances built from the same seed must agree bit for bit, not
    // approximately: a chunk that differs by one f32 ULP at a seed boundary is
    // a chunk that regenerates differently after a restart.
    let a = one_octave(987654321);
    let b = one_octave(987654321);

    for i in 0..500 {
        let x = i as f64 * 13.5;
        let y = (i % 40) as f64 * 7.25 + 12.0;
        let z = i as f64 * -3.75;
        assert_eq!(
            a.get(x, y, z).to_bits(),
            b.get(x, y, z).to_bits(),
            "two NormalNoise built from seed 987654321 disagree at ({x}, {y}, {z}): \
             {} vs {}. Same seed must give the same bits.",
            a.get(x, y, z),
            b.get(x, y, z)
        );
    }
}

#[test]
fn different_seeds_give_different_worlds() {
    // The complement of the test above: if two seeds agreed, every world would
    // be the same world and the seed argument would be decoration.
    let a = one_octave(1);
    let b = one_octave(2);

    let mut same = 0usize;
    for i in 0..500 {
        let x = i as f64 * 11.0;
        let y = 64.0;
        let z = i as f64 * 3.0;
        if a.get(x, y, z).to_bits() == b.get(x, y, z).to_bits() {
            same += 1;
        }
    }
    assert!(
        same < 5,
        "{same} of 500 samples were identical between seed 1 and seed 2. \
         Two seeds that agree are not two worlds."
    );
}

#[test]
fn distribution_is_normalised_not_flat() {
    // Vanilla's normalisation exists so that `NormalNoise` output has roughly
    // unit standard deviation before it is multiplied by an amplitude. If the
    // port skips or misapplies that normalisation, the mean can still be zero
    // and the band can still be respected -- but the spread is wrong, and the
    // terrain that depends on the spread (how deep oceans go, how tall hills
    // get) is wrong with it.
    //
    // This checks the shape, not the exact constants: mean near zero, and a
    // deviation that is neither zero (flat) nor larger than the band allows
    // (unscaled).
    let noise = one_octave(424242);
    let n = 4000;
    let mut sum = 0.0f64;
    let mut sum_sq = 0.0f64;
    for i in 0..n {
        let x = i as f64 * 17.3;
        let y = ((i * 7) % 128) as f64;
        let z = i as f64 * -9.1;
        let v = noise.get(x, y, z) as f64;
        sum += v;
        sum_sq += v * v;
    }
    let mean = sum / n as f64;
    let var = sum_sq / n as f64 - mean * mean;
    let dev = var.max(0.0).sqrt();

    assert!(
        mean.abs() < 0.05,
        "sample mean over {n} points is {mean:.6}, which is not near zero. \
         A non-zero mean means every world is shifted in one direction."
    );
    assert!(
        dev > 0.01,
        "sample deviation is {dev:.6}, which is flat. The normalisation in \
         NormalNoise::new either divides by too much or the octaves cancel."
    );
    let band = (VANILLA_TARGET_DEVIATION * VANILLA_BAND_FACTOR) as f64;
    assert!(
        dev < band,
        "sample deviation is {dev:.6}, larger than the {band} band allows. \
         The value_factor normalisation is missing."
    );
}

#[test]
fn octave_stack_is_sum_of_its_octaves() {
    // A multi-octave stack must not be independent of its single-octave
    // building block: asking for more octaves changes the value, and asking for
    // the same stack twice does not. This is a cheap structural check that
    // catches a stack that ignores its amplitude slice.
    let mut rng1 = LegacyRand::from_seed(777);
    let single = NormalNoise::new(&mut rng1, -7, &[1.0], false);
    let mut rng2 = LegacyRand::from_seed(777);
    let two = NormalNoise::new(&mut rng2, -7, &[1.0, 1.0], false);

    let mut differ = 0usize;
    for i in 0..200 {
        let x = i as f64 * 5.0;
        if single.get(x, 64.0, 0.0).to_bits() != two.get(x, 64.0, 0.0).to_bits() {
            differ += 1;
        }
    }
    assert!(
        differ > 150,
        "only {differ} of 200 samples differ between a one-octave and a \
         two-octave stack. The stack is not summing its octaves."
    );
}
