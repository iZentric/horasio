// The same algorithm as the kernel, as plain Rust, so the JNI and the Java can
// both be checked against a third implementation that shares no code with
// either. Prints one JSON line and exits.
use std::hint::black_box;

const FP: usize = 6;

fn cell_of(v: f64, c: f64) -> i64 {
    (v / c).floor() as i64
}

fn hashed(b: &[f64], cx: f64, cy: f64, cz: f64, out: &mut [i32]) -> i32 {
    let n = b.len() / FP;
    let (mut sx, mut sy, mut sz) = (0i64, 0i64, 0i64);
    for i in 0..n {
        let o = i * FP;
        let a = cell_of(b[o + 3], cx) - cell_of(b[o], cx);
        let bb = cell_of(b[o + 4], cy) - cell_of(b[o + 1], cy);
        let c = cell_of(b[o + 5], cz) - cell_of(b[o + 2], cz);
        if a > sx { sx = a; }
        if bb > sy { sy = bb; }
        if c > sz { sz = c; }
    }
    let mut w = 0usize;
    for i in 0..n {
        let o = i * FP;
        let (x0, y0, z0) = (b[o], b[o + 1], b[o + 2]);
        let (x1, y1, z1) = (b[o + 3], b[o + 4], b[o + 5]);
        let (min_cx, max_cx) = (cell_of(x0, cx) - sx, cell_of(x1, cx) + sx);
        let (min_cy, max_cy) = (cell_of(y0, cy) - sy, cell_of(y1, cy) + sy);
        let (min_cz, max_cz) = (cell_of(z0, cz) - sz, cell_of(z1, cz) + sz);
        for j in (i + 1)..n {
            let q = j * FP;
            if cell_of(b[q], cx) > max_cx { continue; }
            if cell_of(b[q + 3], cx) < min_cx { continue; }
            if cell_of(b[q + 1], cy) > max_cy { continue; }
            if cell_of(b[q + 4], cy) < min_cy { continue; }
            if cell_of(b[q + 2], cz) > max_cz { continue; }
            if cell_of(b[q + 5], cz) < min_cz { continue; }
            let hit = x0 < b[q + 3] && b[q] < x1
                && y0 < b[q + 4] && b[q + 1] < y1
                && z0 < b[q + 5] && b[q + 2] < z1;
            if hit {
                if w + 1 >= out.len() { return -101; }
                out[w] = i as i32;
                out[w + 1] = j as i32;
                w += 2;
            }
        }
    }
    (w / 2) as i32
}

fn main() {
    let n = 2048usize;
    let mut x: u64 = 88172645463325252;
    let mut rnd = || {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        ((x >> 11) as f64) / ((1u64 << 53) as f64)
    };
    let mut boxes = Vec::with_capacity(n * FP);
    for _ in 0..n {
        let cx = rnd() * 60.0 - 30.0;
        let cy = rnd() * 10.0 - 2.0;
        let cz = rnd() * 60.0 - 30.0;
        let hw = 0.3 + rnd() * 0.5;
        let hh = 0.9 + rnd();
        let hd = 0.3 + rnd() * 0.5;
        boxes.extend_from_slice(&[cx - hw, cy - hh, cz - hd, cx + hw, cy + hh, cz + hd]);
    }
    let mut out = vec![0i32; n * 32 * 2];
    let reps = 200;
    // warm up
    for _ in 0..50 { black_box(hashed(black_box(&boxes), 2.0, 2.0, 2.0, &mut out)); }
    let mut best = f64::MAX;
    let mut pairs = 0;
    for _ in 0..5 {
        let t0 = std::time::Instant::now();
        for _ in 0..reps {
            pairs = hashed(black_box(&boxes), 2.0, 2.0, 2.0, black_box(&mut out));
        }
        let ms = t0.elapsed().as_secs_f64() * 1000.0 / reps as f64;
        if ms < best { best = ms; }
    }
    println!("{{\"pairs\":{},\"ms_per_run\":{:.4}}}", pairs, best);
}
