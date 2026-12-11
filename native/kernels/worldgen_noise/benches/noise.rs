// The benchmark the method requires: a stable, repeatable number for the kernel
// BEFORE and AFTER a change, so "faster" is a measurement instead of a claim.
//
// Why a plain bin and not criterion: criterion is another dependency and another
// thing that can fail on a runner. Why not `#[bench]`: it is nightly-only, and a
// kernel measured only on nightly is a kernel that is never measured on the
// toolchain that ships. This is explicit repetitions and a median, on stable.
use std::hint::black_box;
use std::time::Instant;

use oxihybrid_worldgen_noise::perlin::{BandScale, NormalNoise, Noise};
use oxihybrid_worldgen_noise::random::legacy_rand::LegacyRand;
use oxihybrid_worldgen_noise::random::RandomImpl;
use oxihybrid_worldgen_noise::volume::DensityVolume;

/// The scales this benchmark has always used, named once. They were three
/// positional literals in two call sites before `BandScale` existed, which is
/// exactly the shape a benchmark drifts out of without anyone noticing.
const BENCH_SCALE: BandScale = BandScale { xz: 0.25, y: 0.125, amplitude: 1.0 };

/// Median of the timings, in microseconds.
///
/// Median, not mean: one scheduler hiccup on a shared runner moves a mean and
/// says nothing about the kernel. The min is printed too, because on a noisy
/// machine the minimum is the closest thing to the true cost.
fn median_us(mut v: Vec<f64>) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    v[v.len() / 2]
}

fn main() {
    // A 16x256x16 column at block resolution: the shape NoiseChunkGenerator
    // fills per column in 1.16.5. 65,536 cells.
    let volume = DensityVolume::new(16, 256, 16, 0, 0, 0, 4, 8, 4);
    let cells = volume.size_x * volume.size_y * volume.size_z;
    let mut buffer = vec![0.0f32; cells];

    let mut rng = LegacyRand::from_seed(12345);
    let noise = NormalNoise::new(&mut rng, -7, &[1.0], false);

    // Warm-up: the first pass pays for lazy initialization and page faults, and
    // including it is how a benchmark ends up reporting the allocator.
    noise.add_to_volume(&mut buffer, &volume, BENCH_SCALE);

    const RUNS: usize = 15;
    let mut times = Vec::with_capacity(RUNS);
    for _ in 0..RUNS {
        buffer.fill(0.0);
        let t = Instant::now();
        noise.add_to_volume(black_box(&mut buffer), black_box(&volume), BENCH_SCALE);
        times.push(t.elapsed().as_secs_f64() * 1e6);
        black_box(&buffer);
    }
    let med = median_us(times.clone());
    let min = times.iter().cloned().fold(f64::INFINITY, f64::min);
    let max = times.iter().cloned().fold(0.0, f64::max);
    println!("volume {cells} cells: median {med:.1} us  ({:.2} ns/cell)",
             med * 1000.0 / cells as f64);
    println!("min {min:.1} us  max {max:.1} us over {RUNS} runs");
}
