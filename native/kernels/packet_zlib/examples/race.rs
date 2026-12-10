//! The same three payloads as `bench/zlib/ZlibRace.java`, compressed the same
//! way, timed the same way, so the two numbers can be subtracted.
//!
//! Deliberately not a criterion bench: criterion reports statistics, and what is
//! needed here is one number per case that a script can read next to Java's. A
//! statistic comparing two different programs' output formats is a comparison
//! nobody can act on.
//!
//! The shape matters and is copied from the Java side on purpose: the real path
//! creates a `Deflater` per call, so the Rust side resets its thread-local
//! compressor per call rather than reusing one warm. Measuring a warm loop
//! against a cold one is how a benchmark lies in the kernel's favour.

use std::time::Instant;

use oxihybrid_packet_zlib::{bound, deflate};

const WARMUP: usize = 2_000;
const ITERATIONS: usize = 20_000;
const ROUNDS: usize = 5;

fn chunk_payload() -> Vec<u8> {
    let mut p = vec![0u8; 64 * 1024];
    for i in 0..p.len() / 8 {
        let v = i as u64;
        p[i * 8..i * 8 + 8].copy_from_slice(&v.to_le_bytes());
    }
    p
}

fn batch_payload() -> Vec<u8> {
    let mut p = vec![0u8; 4096];
    let mut s: u64 = 0x9E37_79B9_7F4A_7C15;
    for b in p.iter_mut() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        *b = s as u8;
    }
    p
}

fn threshold_payload() -> Vec<u8> {
    (0..=255u8).collect()
}

fn race(name: &str, payload: &[u8]) {
    let mut out = vec![0u8; bound(payload.len())];
    for _ in 0..WARMUP {
        let _ = deflate(payload, &mut out).expect("deflate refused");
    }

    let mut best = u128::MAX;
    let mut total = 0usize;
    for _ in 0..ROUNDS {
        let t0 = Instant::now();
        for _ in 0..ITERATIONS {
            total += deflate(payload, &mut out).expect("deflate refused");
        }
        let dt = t0.elapsed().as_nanos();
        if dt < best {
            best = dt;
        }
    }
    let per_op = best / ITERATIONS as u128;
    println!("{} {} {}", name, payload.len(), per_op);
    // keep the optimiser honest: the bytes are used, so the loop cannot vanish
    std::hint::black_box(total);
}

fn main() {
    println!("# zlib-rs level 6 via the kernel, same payloads as ZlibRace.java");
    race("chunk64k", &chunk_payload());
    race("batch4k", &batch_payload());
    race("threshold256", &threshold_payload());
}
