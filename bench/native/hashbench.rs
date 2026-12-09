// The same algorithm as the kernel, as plain Rust, so both the JNI path and the
// Java can be checked against a third implementation that shares no code with
// either. Prints one JSON line and exits.
//
// No closures and no type inference tricks: this file is compiled by the CI
// image's rustc with no Cargo manifest, and the first version failed there on a
// closure return type that was obvious to a human and not to the compiler.

const FP: usize = 6;

fn cell_of(v: f64, c: f64) -> i64 {
    (v / c).floor() as i64
}

struct Rng(u64);

impl Rng {
    fn next_f64(&mut self) -> f64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        ((self.0 >> 11) as f64) / ((1u64 << 53) as f64)
    }
}

fn hashed(b: &[f64], cx: f64, cy: f64, cz: f64, out: &mut [i32]) -> i32 {
    let n = b.len() / FP;
    let mut sx: i64 = 0;
    let mut sy: i64 = 0;
    let mut sz: i64 = 0;
    for i in 0..n {
        let o = i * FP;
        let dx = cell_of(b[o + 3], cx) - cell_of(b[o], cx);
        let dy = cell_of(b[o + 4], cy) - cell_of(b[o + 1], cy);
        let dz = cell_of(b[o + 5], cz) - cell_of(b[o + 2], cz);
        if dx > sx { sx = dx; }
        if dy > sy { sy = dy; }
        if dz > sz { sz = dz; }
    }
    let mut lo = vec![0i64; n * 3];
    let mut hi = vec![0i64; n * 3];
    for j in 0..n {
        let q = j * FP;
        lo[j * 3] = cell_of(b[q], cx);
        lo[j * 3 + 1] = cell_of(b[q + 1], cy);
        lo[j * 3 + 2] = cell_of(b[q + 2], cz);
        hi[j * 3] = cell_of(b[q + 3], cx);
        hi[j * 3 + 1] = cell_of(b[q + 4], cy);
        hi[j * 3 + 2] = cell_of(b[q + 5], cz);
    }
    let mut w: usize = 0;
    for i in 0..n {
        let o = i * FP;
        let x0 = b[o];
        let y0 = b[o + 1];
        let z0 = b[o + 2];
        let x1 = b[o + 3];
        let y1 = b[o + 4];
        let z1 = b[o + 5];
        let min_cx = lo[i * 3] - sx;
        let max_cx = hi[i * 3] + sx;
        let min_cy = lo[i * 3 + 1] - sy;
        let max_cy = hi[i * 3 + 1] + sy;
        let min_cz = lo[i * 3 + 2] - sz;
        let max_cz = hi[i * 3 + 2] + sz;
        let mut j = i + 1;
        while j < n {
            let q = j * FP;
            if lo[j * 3] > max_cx { j += 1; continue; }
            if hi[j * 3] < min_cx { j += 1; continue; }
            if lo[j * 3 + 1] > max_cy { j += 1; continue; }
            if hi[j * 3 + 1] < min_cy { j += 1; continue; }
            if lo[j * 3 + 2] > max_cz { j += 1; continue; }
            if hi[j * 3 + 2] < min_cz { j += 1; continue; }
            let hit = x0 < b[q + 3] && b[q] < x1
                && y0 < b[q + 4] && b[q + 1] < y1
                && z0 < b[q + 5] && b[q + 2] < z1;
            if hit {
                if w + 1 >= out.len() { return -101; }
                out[w] = i as i32;
                out[w + 1] = j as i32;
                w += 2;
            }
            j += 1;
        }
    }
    (w / 2) as i32
}

fn main() {
    let n = 2048usize;
    let mut rng = Rng(88172645463325252);
    let mut boxes: Vec<f64> = Vec::with_capacity(n * FP);
    for _ in 0..n {
        let cx = rng.next_f64() * 60.0 - 30.0;
        let cy = rng.next_f64() * 10.0 - 2.0;
        let cz = rng.next_f64() * 60.0 - 30.0;
        let hw = 0.3 + rng.next_f64() * 0.5;
        let hh = 0.9 + rng.next_f64();
        let hd = 0.3 + rng.next_f64() * 0.5;
        boxes.push(cx - hw);
        boxes.push(cy - hh);
        boxes.push(cz - hd);
        boxes.push(cx + hw);
        boxes.push(cy + hh);
        boxes.push(cz + hd);
    }
    let mut out = vec![0i32; n * 32 * 2];
    let reps = 200u32;

    for _ in 0..50 {
        let _ = hashed(&boxes, 2.0, 2.0, 2.0, &mut out);
    }
    let mut best = f64::MAX;
    let mut pairs = 0;
    for _ in 0..5 {
        let t0 = std::time::Instant::now();
        for _ in 0..reps {
            pairs = hashed(&boxes, 2.0, 2.0, 2.0, &mut out);
        }
        let ms = t0.elapsed().as_secs_f64() * 1000.0 / reps as f64;
        if ms < best { best = ms; }
    }
    println!("{{\"pairs\":{},\"ms_per_run\":{:.4}}}", pairs, best);
}
