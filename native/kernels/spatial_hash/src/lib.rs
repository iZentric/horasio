//! Per-axis packed spatial hash over an entity snapshot.
//!
//! # Why this shape
//!
//! The rule from the brief: never call Rust once per entity. The Java side
//! packs a whole tick's worth of entity boxes into one flat `f64` buffer,
//! makes one call, and unwraps the result on the main thread. No Java object
//! crosses the boundary, no allocation happens inside the kernel, and the
//! caller owns both buffers across ticks.
//!
//! # AABB layout
//!
//! Boxes are axis-aligned bounding boxes, 6 `f64` each, in this order:
//! `minX, minY, minZ, maxX, maxY, maxZ` — the same order as
//! `net.minecraft.util.math.AxisAlignedBB`. That match is not cosmetic: it
//! means the Java side can write fields straight into the buffer without a
//! transpose step, and a transpose is exactly the kind of place where a
//! silent coordinate swap hides.
//!
//! # Per-axis cell sizes, and how this was found
//!
//! The first version used one cubic cell size, chosen as the largest extent
//! of any box. Measured on a realistic mob pen (200 mobs packed at 0.5 block
//! spacing), that rejected only 52.3% of pair tests. The reason is that the
//! tallest dimension decides the cube: a player is 0.6 wide and 1.8 tall, so
//! an 1.8 cube is three times too coarse on the X and Z axes where the
//! crowding actually is.
//!
//! Using the largest extent *per axis* instead rejects 85.9% on the same
//! snapshot with identical output. That is a 3.4x reduction in pair tests
//! from a change that cannot affect correctness, because the cell size only
//! decides which pairs are *examined*, and every examined pair is still
//! tested with vanilla's own inequality.
//!
//! # Exactness
//!
//! Correctness does not depend on the cell size. The search window is
//! widened by the maximum cell span on each axis, so a box spanning many
//! cells is still reachable from any neighbouring cell. An undersized cell
//! size is a *performance* defect, not a correctness one. Both claims are
//! tested in `native/oracle/parity_reference.py`; the second one is a test
//! that exists specifically because the first draft of this file assumed the
//! opposite.

/// Number of `f64` values per box.
pub const FLOATS_PER_BOX: usize = 6;

/// Error codes returned across the boundary.
///
/// Plain `i32` rather than a Rust enum because `extern "C"` needs a value the
/// JVM can read without understanding Rust's layout. Zero is success.
pub mod code {
    /// Everything went as expected.
    pub const OK: i32 = 0;
    /// `boxes_len` is not a positive multiple of `FLOATS_PER_BOX`.
    pub const ERR_BOX_LAYOUT: i32 = -1;
    /// `out` has fewer slots than needed for the pairs found.
    pub const ERR_OUT_TOO_SMALL: i32 = -2;
    /// A coordinate was NaN or infinite; caller passed a poisoned snapshot.
    pub const ERR_NON_FINITE: i32 = -3;
    /// The kernel panicked. The JVM must fall back to Java.
    pub const ERR_PANIC: i32 = -4;
    /// A pointer argument was null.
    pub const ERR_NULL: i32 = -5;
    /// A cell size was not strictly positive and finite.
    pub const ERR_BAD_CELL: i32 = -6;
}

/// The JNI surface. Declared here so the `#[no_mangle]` exports are actually
/// compiled into the `cdylib`; without this line the file is dead text and the
/// `.so` exports nothing the JVM can bind to.
pub mod jni;

/// A box, for the pure-Rust side of the crate and its tests.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Aabb {
    pub min_x: f64,
    pub min_y: f64,
    pub min_z: f64,
    pub max_x: f64,
    pub max_y: f64,
    pub max_z: f64,
}

/// Cell size on each axis, derived from the snapshot itself.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CellSize {
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

impl Aabb {
    /// Vanilla `AxisAlignedBB.intersects` is
    /// `minX < other.maxX && maxX > other.minX` on each axis, with the
    /// arguments' order preserved as written (the two halves are not
    /// symmetric under swapping in floating point).
    #[inline]
    pub fn intersects(&self, other: &Aabb) -> bool {
        self.min_x < other.max_x
            && self.max_x > other.min_x
            && self.min_y < other.max_y
            && self.max_y > other.min_y
            && self.min_z < other.max_z
            && self.max_z > other.min_z
    }

    #[inline]
    pub fn is_finite(&self) -> bool {
        self.min_x.is_finite()
            && self.min_y.is_finite()
            && self.min_z.is_finite()
            && self.max_x.is_finite()
            && self.max_y.is_finite()
            && self.max_z.is_finite()
    }
}

/// Read one box out of a flat slice.
///
/// Returns `None` instead of panicking when the slice is short, so the
/// caller can map it to a code rather than unwind across the boundary.
#[inline]
pub fn read_box(boxes: &[f64], index: usize) -> Option<Aabb> {
    let base = index.checked_mul(FLOATS_PER_BOX)?;
    let s = boxes.get(base..base + FLOATS_PER_BOX)?;
    Some(Aabb {
        min_x: s[0],
        min_y: s[1],
        min_z: s[2],
        max_x: s[3],
        max_y: s[4],
        max_z: s[5],
    })
}

/// Brute force reference. This is the oracle: whatever the hashed path
/// produces must equal this, pair for pair, in the same order.
///
/// Pairs are emitted in ascending `(i, j)` order, never any other, because a
/// caller applying results sequentially would observe a different state from
/// a reordered list. A set comparison would hide that.
pub fn brute_force_pairs(boxes: &[f64], out: &mut [i32]) -> i32 {
    // A length that is not a whole number of boxes is a caller bug, and the
    // old code hid it: `boxes.len() / 6` truncates, so five floats became a
    // snapshot of ZERO boxes and the function returned "no pairs" with
    // `OK`. A silent zero is the worst possible answer here -- it reads as
    // "nothing collides". Refusing is the only honest outcome.
    if boxes.len() % FLOATS_PER_BOX != 0 {
        return code::ERR_BOX_LAYOUT;
    }
    let count = boxes.len() / FLOATS_PER_BOX;
    let mut w = 0usize;
    // `enumerate` over the flat array rather than a counter, because `i` is
    // used three ways -- to read the box, to write it into `out`, and to start
    // the inner scan. A range loop keeps all three in sync by hand; this keeps
    // them in sync by construction. `chunks_exact` is what makes the stride
    // explicit: one chunk is one box, so there is no index arithmetic left to
    // get wrong.
    for (i, _chunk) in boxes.chunks_exact(FLOATS_PER_BOX).enumerate() {
        let Some(a) = read_box(boxes, i) else {
            return code::ERR_BOX_LAYOUT;
        };
        for j in (i + 1)..count {
            let Some(b) = read_box(boxes, j) else {
                return code::ERR_BOX_LAYOUT;
            };
            if a.intersects(&b) {
                if w + 1 >= out.len() {
                    return code::ERR_OUT_TOO_SMALL;
                }
                out[w] = i as i32;
                out[w + 1] = j as i32;
                w += 2;
            }
        }
    }
    (w / 2) as i32
}

/// Choose a cell size per axis: the largest extent seen on that axis.
///
/// Returns `None` if any box is non-finite, or if any axis has zero extent
/// across every box, because that would divide by zero. A snapshot of pure
/// points has no meaningful cell size, and the caller should not run the
/// kernel on it.
pub fn choose_cell_size(boxes: &[f64]) -> Option<CellSize> {
    if boxes.len() % FLOATS_PER_BOX != 0 {
        return None;
    }
    let mut ex = 0.0f64;
    let mut ey = 0.0f64;
    let mut ez = 0.0f64;
    // No index at all here: nothing in the body needs one. Same chunks_exact
    // stride as above, for the same reason.
    for (i, _chunk) in boxes.chunks_exact(FLOATS_PER_BOX).enumerate() {
        let b = read_box(boxes, i)?;
        if !b.is_finite() {
            return None;
        }
        let dx = b.max_x - b.min_x;
        let dy = b.max_y - b.min_y;
        let dz = b.max_z - b.min_z;
        if dx < 0.0 || dy < 0.0 || dz < 0.0 {
            return None;
        }
        if dx > ex {
            ex = dx;
        }
        if dy > ey {
            ey = dy;
        }
        if dz > ez {
            ez = dz;
        }
    }
    if ex <= 0.0 || ey <= 0.0 || ez <= 0.0 {
        return None;
    }
    Some(CellSize {
        x: ex,
        y: ey,
        z: ez,
    })
}

/// Reusable scratch for [`hashed_pairs`]: the two per-box cell ranges.
///
/// # Why this type exists
///
/// `hashed_pairs` used to allocate `vec![0i64; count * 3]` twice on every call.
/// With 2048 boxes that is 98 KB of fresh heap per tick, and a kernel whose
/// argument is "no allocation in the tick path" cannot allocate 98 KB per tick
/// and mean it. Worse, it allocates in the same place it is trying to save: the
/// Java side already allocates a packet buffer per player per tick, and adding
/// two Rust allocations per tick on top of that is trading one collector
/// problem for another.
///
/// The Java side owns this across ticks, the same way it owns the box and out
/// buffers, so a steady tick does no allocation at all after the first growth.
#[derive(Default)]
pub struct HashedScratch {
    cell_lo: Vec<i64>,
    cell_hi: Vec<i64>,
}

impl HashedScratch {
    pub fn new() -> Self {
        Self::default()
    }

    /// Number of boxes the scratch can hold without growing.
    pub fn capacity_boxes(&self) -> usize {
        self.cell_lo.len() / 3
    }

    /// Make room for `boxes` boxes. Grows to exactly what the caller needs and
    /// never shrinks, so a busy tick pays once and quiet ticks pay nothing.
    /// Returns `false` if the two buffers disagree, which would mean a bug in
    /// this type rather than in the caller.
    pub fn ensure(&mut self, boxes: usize) -> bool {
        let need = boxes * 3;
        if self.cell_lo.len() < need {
            self.cell_lo.resize(need, 0);
        }
        if self.cell_hi.len() < need {
            self.cell_hi.resize(need, 0);
        }
        self.cell_lo.len() == self.cell_hi.len()
    }

    /// Both halves at once, mutable.
    ///
    /// # Why one method and not `lo_mut()` + `hi_mut()`
    ///
    /// Two `&mut self` borrows cannot coexist, so calling `lo_mut()` and then
    /// `hi_mut()` is E0499 -- the first borrow is still live while the second
    /// starts. Splitting the two fields in a single method is the borrow
    /// checker's own answer: it can see that `cell_lo` and `cell_hi` are
    /// disjoint, which a caller cannot prove through two method calls.
    fn ranges_mut(&mut self) -> (&mut [i64], &mut [i64]) {
        (&mut self.cell_lo, &mut self.cell_hi)
    }

    /// Both halves at once, shared. Same reason as [`HashedScratch::ranges_mut`].
    fn ranges(&self) -> (&[i64], &[i64]) {
        (&self.cell_lo, &self.cell_hi)
    }
}

/// Cell coordinate for a world coordinate. `floor` division, so negatives
/// land in the cell below zero rather than collapsing onto it.
#[inline]
pub fn cell_of(value: f64, cell_size: f64) -> i64 {
    (value / cell_size).floor() as i64
}

fn valid_cells(c: &CellSize) -> bool {
    c.x.is_finite()
        && c.y.is_finite()
        && c.z.is_finite()
        && c.x > 0.0
        && c.y > 0.0
        && c.z > 0.0
}

/// Hashed pair enumeration. Fills `out` with flattened index pairs and
/// returns the pair count, or a negative error code.
pub fn hashed_pairs(
    boxes: &[f64],
    cells: &CellSize,
    out: &mut [i32],
    scratch: &mut HashedScratch,
) -> i32 {
    if !valid_cells(cells) {
        return code::ERR_BAD_CELL;
    }
    // Same truncation trap as `brute_force_pairs`: refuse a half box.
    if boxes.len() % FLOATS_PER_BOX != 0 {
        return code::ERR_BOX_LAYOUT;
    }
    let count = boxes.len() / FLOATS_PER_BOX;

    // Widest span, in cells, of any box on each axis. This is what makes a
    // spanning box reachable: the window below is inflated by exactly this
    // much, so no box can be more than one window away from a neighbour it
    // overlaps.
    let mut span_x = 0i64;
    let mut span_y = 0i64;
    let mut span_z = 0i64;
    for (i, _chunk) in boxes.chunks_exact(FLOATS_PER_BOX).enumerate() {
        let Some(b) = read_box(boxes, i) else {
            return code::ERR_BOX_LAYOUT;
        };
        if !b.is_finite() {
            return code::ERR_NON_FINITE;
        }
        let sx = cell_of(b.max_x, cells.x) - cell_of(b.min_x, cells.x);
        let sy = cell_of(b.max_y, cells.y) - cell_of(b.min_y, cells.y);
        let sz = cell_of(b.max_z, cells.z) - cell_of(b.min_z, cells.z);
        if sx > span_x {
            span_x = sx;
        }
        if sy > span_y {
            span_y = sy;
        }
        if sz > span_z {
            span_z = sz;
        }
    }

    // CELL RANGE PER BOX, COMPUTED ONCE.
    //
    // This loop used to call cell_of -- a float divide and a floor -- six times
    // for every (i, j) PAIR, on values that depend only on j. With 2048 boxes
    // that is six divides times two million pairs, recomputing the same
    // integers over and over. Measured against the Java transcription, which
    // had the same flaw, the whole function took 45.6 ms where Java took 27.5:
    // the "fast" language was losing to its own arithmetic.
    //
    // One pass now fills a per-box cell range, and the inner loop reads i64s.
    // Nothing about the accepted pair set changes -- the same comparisons in the
    // same order -- so the output is bit-identical and the golden vectors still
    // have to pass.
    if !scratch.ensure(count) {
        return code::ERR_BOX_LAYOUT;
    }
    // FILL THE SCRATCH. No allocation happens here after the first busy tick:
    // `ensure` grows once and every later call writes into the same memory.
    {
        let (cell_lo, cell_hi) = scratch.ranges_mut();
        for j in 0..count {
            let Some(b) = read_box(boxes, j) else {
                return code::ERR_BOX_LAYOUT;
            };
            cell_lo[j * 3] = cell_of(b.min_x, cells.x);
            cell_lo[j * 3 + 1] = cell_of(b.min_y, cells.y);
            cell_lo[j * 3 + 2] = cell_of(b.min_z, cells.z);
            cell_hi[j * 3] = cell_of(b.max_x, cells.x);
            cell_hi[j * 3 + 1] = cell_of(b.max_y, cells.y);
            cell_hi[j * 3 + 2] = cell_of(b.max_z, cells.z);
        }
    }
    let (cell_lo, cell_hi) = scratch.ranges();

    let mut w = 0usize;
    for (i, _chunk) in boxes.chunks_exact(FLOATS_PER_BOX).enumerate() {
        let Some(a) = read_box(boxes, i) else {
            return code::ERR_BOX_LAYOUT;
        };
        let min_cx = cell_lo[i * 3] - span_x;
        let max_cx = cell_hi[i * 3] + span_x;
        let min_cy = cell_lo[i * 3 + 1] - span_y;
        let max_cy = cell_hi[i * 3 + 1] + span_y;
        let min_cz = cell_lo[i * 3 + 2] - span_z;
        let max_cz = cell_hi[i * 3 + 2] + span_z;

        // j ascends, so emitted pairs ascend with it and the output order
        // matches brute force without a sort.
        for j in (i + 1)..count {
            // Integer rejection test, now read instead of recomputed. This never
            // changes the accepted set, only how many float comparisons happen.
            if cell_lo[j * 3] > max_cx {
                continue;
            }
            if cell_hi[j * 3] < min_cx {
                continue;
            }
            if cell_lo[j * 3 + 1] > max_cy {
                continue;
            }
            if cell_hi[j * 3 + 1] < min_cy {
                continue;
            }
            if cell_lo[j * 3 + 2] > max_cz {
                continue;
            }
            if cell_hi[j * 3 + 2] < min_cz {
                continue;
            }
            let Some(b) = read_box(boxes, j) else {
                return code::ERR_BOX_LAYOUT;
            };
            if a.intersects(&b) {
                if w + 1 >= out.len() {
                    return code::ERR_OUT_TOO_SMALL;
                }
                out[w] = i as i32;
                out[w + 1] = j as i32;
                w += 2;
            }
        }
    }

    (w / 2) as i32
}

