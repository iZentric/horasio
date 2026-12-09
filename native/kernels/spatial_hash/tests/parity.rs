//! Parity tests for the spatial hash.
//!
//! These are the tests that must pass before the kernel may be enabled. They
//! mirror `native/oracle/parity_reference.py` case for case, on purpose: the
//! Python file is what could actually be executed while writing this, and a
//! divergence between the two would mean the Rust drifted from the proof.

use oxihybrid_spatial_hash::{
    brute_force_pairs, cell_of, choose_cell_size, hashed_pairs, read_box, Aabb, CellSize,
    FLOATS_PER_BOX, HashedScratch,
};

fn box_at(cx: f64, cy: f64, cz: f64, w: f64, h: f64, d: f64) -> [f64; FLOATS_PER_BOX] {
    [
        cx - w / 2.0,
        cy,
        cz - d / 2.0,
        cx + w / 2.0,
        cy + h,
        cz + d / 2.0,
    ]
}

fn flat(boxes: &[[f64; FLOATS_PER_BOX]]) -> Vec<f64> {
    boxes.iter().flatten().copied().collect()
}

/// Run both paths and assert they agree on set *and* order.
fn assert_parity(name: &str, boxes: &[f64], cells: Option<CellSize>) {
    let count = boxes.len() / FLOATS_PER_BOX;
    let cap = (count * count.max(1) + 8) * 2;

    let mut oracle = vec![0i32; cap];
    let oracle_n = brute_force_pairs(boxes, &mut oracle);
    assert!(oracle_n >= 0, "{name}: oracle returned {oracle_n}");

    let cells = match cells {
        Some(c) => c,
        None => choose_cell_size(boxes).expect("snapshot should yield a cell size"),
    };

    let mut fast = vec![0i32; cap];
    let mut scratch = HashedScratch::new();
    let fast_n = hashed_pairs(boxes, &cells, &mut fast, &mut scratch);
    assert!(fast_n >= 0, "{name}: kernel returned error {fast_n}");
    assert_eq!(
        oracle_n, fast_n,
        "{name}: pair count differs (oracle {oracle_n}, kernel {fast_n}) with cells {cells:?}"
    );

    let n = (oracle_n as usize) * 2;
    assert_eq!(
        &oracle[..n],
        &fast[..n],
        "{name}: pair list differs with cells {cells:?}"
    );
}

#[test]
fn empty_snapshot() {
    let boxes: Vec<f64> = vec![];
    let mut out = [0i32; 2];
    assert_eq!(brute_force_pairs(&boxes, &mut out), 0);
    assert!(choose_cell_size(&boxes).is_none());
}

#[test]
fn single_box_has_no_pairs() {
    assert_parity("single", &flat(&[box_at(0.0, 0.0, 0.0, 1.0, 2.0, 1.0)]), None);
}

#[test]
fn identical_boxes_intersect() {
    let b = box_at(0.0, 0.0, 0.0, 1.0, 2.0, 1.0);
    assert_parity("identical", &flat(&[b, b]), None);
}

#[test]
fn touching_edges_do_not_intersect() {
    // Vanilla uses strict inequalities, so [0,1] and [1,2] must not pair.
    let a = [0.0, 0.0, 0.0, 1.0, 1.0, 1.0];
    let b = [1.0, 0.0, 0.0, 2.0, 1.0, 1.0];
    assert_parity("touching", &flat(&[a, b]), None);
}

#[test]
fn negative_coordinates_use_floor_division() {
    // Truncation instead of floor would put -0.5 and +0.5 in the same cell
    // and scatter real neighbours. This case exists to catch that swap.
    let a = box_at(-10.0, -10.0, -10.0, 1.0, 2.0, 1.0);
    let b = box_at(-9.5, -10.0, -10.0, 1.0, 2.0, 1.0);
    assert_parity("negative", &flat(&[a, b]), None);
    assert_eq!(cell_of(-0.5, 1.0), -1);
    assert_eq!(cell_of(0.5, 1.0), 0);
}

#[test]
fn zero_width_box_does_not_pair() {
    let degenerate = [0.0, 0.0, 0.0, 0.0, 2.0, 1.0];
    let normal = box_at(0.0, 0.0, 0.0, 1.0, 2.0, 1.0);
    assert_parity("zero-width", &flat(&[degenerate, normal]), None);
}

#[test]
fn large_spanning_box_pairs_with_every_small_box_it_overlaps() {
    let mut boxes = vec![box_at(0.0, 0.0, 0.0, 40.0, 40.0, 40.0)];
    for k in 0..20 {
        boxes.push(box_at(
            -18.0 + 1.9 * k as f64,
            0.5,
            -18.0 + 1.7 * k as f64,
            0.6,
            1.8,
            0.6,
        ));
    }
    assert_parity("spanning", &flat(&boxes), None);
}

#[test]
fn dense_stack_has_every_pair() {
    let b = box_at(0.0, 0.0, 0.0, 1.0, 2.0, 1.0);
    let boxes: Vec<[f64; FLOATS_PER_BOX]> = std::iter::repeat(b).take(30).collect();
    let data = flat(&boxes);
    assert_parity("dense-stack", &data, None);

    let mut out = vec![0i32; 30 * 29 * 2];
    assert_eq!(brute_force_pairs(&data, &mut out), 30 * 29 / 2);
}

#[test]
fn realistic_mob_pen_matches_across_cell_sizes() {
    let mut boxes = Vec::new();
    for k in 0..200 {
        boxes.push(box_at(
            (k % 20) as f64 * 0.5,
            0.0,
            (k / 20) as f64 * 0.5,
            0.6,
            1.8,
            0.6,
        ));
    }
    let data = flat(&boxes);

    // Correctness must not depend on the cell size. An undersized cell is a
    // performance defect only, because the window is inflated by the maximum
    // span. This asserts that property directly rather than trusting a
    // comment.
    let suggested = choose_cell_size(&data).expect("pen has extent on every axis");
    for scale in [0.01, 0.25, 1.0, 4.0, 16.0] {
        let cells = CellSize {
            x: suggested.x * scale,
            y: suggested.y * scale,
            z: suggested.z * scale,
        };
        assert_parity("mob-pen", &data, Some(cells));
    }
}

#[test]
fn per_axis_cells_agree_with_cubic_cells() {
    // The two cell choices must produce identical pairs; only the amount of
    // work differs. The rejection-count measurement that motivated per-axis
    // cells lives in native/oracle/parity_reference.py, which can instrument
    // the loop; this test only guards that the outputs stay identical.
    let mut boxes = Vec::new();
    for k in 0..200 {
        boxes.push(box_at(
            (k % 20) as f64 * 0.5,
            0.0,
            (k / 20) as f64 * 0.5,
            0.6,
            1.8,
            0.6,
        ));
    }
    let data = flat(&boxes);
    let per_axis = choose_cell_size(&data).expect("pen has extent");
    let cubic = CellSize {
        x: per_axis.y,
        y: per_axis.y,
        z: per_axis.y,
    };
    assert_parity("per-axis", &data, Some(per_axis));
    assert_parity("cubic", &data, Some(cubic));
}

#[test]
fn rejects_bad_layout() {
    let data = flat(&[box_at(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)]);
    let mut out = [0i32; 8];

    // Length not a multiple of 6.
    assert_eq!(
        brute_force_pairs(&data[..5], &mut out),
        oxihybrid_spatial_hash::code::ERR_BOX_LAYOUT
    );

    // Cell size of zero must be refused, not divided by.
    let zero = CellSize {
        x: 0.0,
        y: 1.0,
        z: 1.0,
    };
    assert_eq!(
        hashed_pairs(&data, &zero, &mut out, &mut HashedScratch::new()),
        oxihybrid_spatial_hash::code::ERR_BAD_CELL
    );

    // NaN coordinate must be refused before it can poison cell maths.
    let poisoned = [f64::NAN, 0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0];
    let ok_cells = CellSize {
        x: 1.0,
        y: 1.0,
        z: 1.0,
    };
    assert_eq!(
        hashed_pairs(&poisoned, &ok_cells, &mut out, &mut HashedScratch::new()),
        oxihybrid_spatial_hash::code::ERR_NON_FINITE
    );
}

#[test]
fn reads_match_flat_layout() {
    let b = box_at(1.0, 2.0, 3.0, 4.0, 5.0, 6.0);
    let expect = Aabb {
        min_x: b[0],
        min_y: b[1],
        min_z: b[2],
        max_x: b[3],
        max_y: b[4],
        max_z: b[5],
    };
    assert_eq!(read_box(&b, 0), Some(expect));
    assert_eq!(read_box(&b, 1), None);
}
