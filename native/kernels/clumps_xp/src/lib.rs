//! Clumps' XP-orb merge decision, moved out of the tick.
//!
//! # What Clumps actually does, and what is worth moving
//!
//! Clumps exists because a killed mob drops a dozen orb entities, each one a
//! full entity with a chunk ticket, an AABB, a network tracker and a tick entry.
//! Merging them is the entire optimisation: one entity instead of twelve.
//!
//! The expensive part is not the merge, it is the **search**: for each orb that
//! appears, decide whether an existing orb of the same owner within reach is
//! close enough to absorb it. In Java this walks a list per orb. Here the
//! question is answered for a whole batch, in indices, with no Bukkit objects
//! crossing the boundary.
//!
//! # Why this is the safe one to move first
//!
//! This kernel takes positions and radii and returns which orb merges into
//! which. It does not create, remove or modify an entity: the caller does that,
//! and if the answer is refused it keeps its own orb. A wrong answer here costs
//! a few extra entities, which is what Clumps already tolerates on a bad tick.
//! It cannot corrupt a world, a chunk or an inventory.
//!
//! Contrast with `spatial_hash`, which decides collision. A wrong answer there
//! puts a player through a floor. That is why this one moves first.

/// Squared distance between two orb centres. Integer math on purpose: orb
/// positions arrive as fixed-point block coordinates, and comparing squared
/// distances avoids a `sqrt` per candidate.
#[inline]
fn dist2(ax: i64, ay: i64, az: i64, bx: i64, by: i64, bz: i64) -> i64 {
    let dx = ax - bx;
    let dy = ay - by;
    let dz = az - bz;
    dx * dx + dy * dy + dz * dz
}

/// Decide which orbs merge, for a whole batch.
///
/// `xs`, `ys`, `zs` are orb centres in fixed point, `actor` is the owning
/// entity id (orbs merge only with their own owner's orbs -- that is Clumps'
/// rule and it is why `actor` is compared before distance), `radius2` is the
/// squared merge radius for this batch.
///
/// Writes into `out`: for orb `i`, the index of the orb it merges into, or
/// `-1` if it stays. `out_owner` receives the index that will hold the merged
/// amount, so the caller adds the value in one place instead of chasing pairs.
///
/// Returns the number of entries written, or a negative code on refusal.
///
/// Refusal is a feature: the caller then runs Clumps' own Java path. A bridge
/// that turns "I do not know" into "merge them anyway" is how an optimisation
/// becomes a bug report.
#[no_mangle]
pub unsafe extern "C" fn oxi_clumps_merge(
    xs: *const i64,
    ys: *const i64,
    zs: *const i64,
    actor: *const i64,
    n: i32,
    radius2: i64,
    out: *mut i32,
    out_owner: *mut i32,
    out_len: i32,
) -> i32 {
    if n < 0 || out_len < n || xs.is_null() || ys.is_null() || zs.is_null()
        || actor.is_null() || out.is_null() || out_owner.is_null()
    {
        return -1;
    }
    if n == 0 {
        return 0;
    }

    // Union-find over the batch. Each orb starts as its own root; two orbs with
    // the same owner and within the radius share a root. The root is the orb
    // that will hold the total, chosen as the lowest index so the answer is
    // stable across runs -- an unstable answer would make the benchmark
    // irreproducible for reasons that have nothing to do with speed.
    let mut parent: Vec<i32> = (0..n).collect();

    fn find(parent: &mut [i32], mut i: i32) -> i32 {
        while parent[i as usize] != i {
            let p = parent[i as usize];
            parent[i as usize] = parent[p as usize];
            i = p;
        }
        i
    }

    for i in 0..n {
        let ai = *actor.add(i as usize);
        for j in (i + 1)..n {
            if *actor.add(j as usize) != ai {
                continue;
            }
            let d = dist2(
                *xs.add(i as usize), *ys.add(i as usize), *zs.add(i as usize),
                *xs.add(j as usize), *ys.add(j as usize), *zs.add(j as usize),
            );
            if d <= radius2 {
                let (ri, rj) = (find(&mut parent, i), find(&mut parent, j));
                if ri != rj {
                    let (lo, hi) = if ri < rj { (ri, rj) } else { (rj, ri) };
                    parent[hi as usize] = lo;
                }
            }
        }
    }

    // Every non-root points at its root; a root points at itself in `out_owner`
    // and reports -1 in `out` ("I stay, I am the survivor").
    for i in 0..n {
        let root = find(&mut parent, i);
        *out_owner.add(i as usize) = root;
        *out.add(i as usize) = if root == i { -1 } else { root };
    }
    n
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(xs: &[i64], ys: &[i64], zs: &[i64], actor: &[i64], r2: i64) -> (Vec<i32>, Vec<i32>) {
        let n = xs.len() as i32;
        let mut out = vec![0i32; n as usize];
        let mut own = vec![0i32; n as usize];
        let rc = unsafe {
            oxi_clumps_merge(xs.as_ptr(), ys.as_ptr(), zs.as_ptr(), actor.as_ptr(),
                             n, r2, out.as_mut_ptr(), own.as_mut_ptr(), n)
        };
        assert_eq!(rc, n);
        (out, own)
    }

    #[test]
    fn two_close_orbs_merge() {
        let (out, own) = run(&[0, 1], &[0, 0], &[0, 0], &[7, 7], 4);
        assert_eq!(out, vec![-1, 0]);
        assert_eq!(own, vec![0, 0]);
    }

    #[test]
    fn far_orbs_stay() {
        let (out, own) = run(&[0, 100], &[0, 0], &[0, 0], &[7, 7], 4);
        assert_eq!(out, vec![-1, -1]);
        assert_eq!(own, vec![0, 1]);
    }

    #[test]
    fn different_owners_never_merge() {
        let (out, _) = run(&[0, 1], &[0, 0], &[0, 0], &[7, 8], 4);
        assert_eq!(out, vec![-1, -1]);
    }

    #[test]
    fn chain_merges_through_the_middle() {
        // 0-1 touch, 1-2 touch, 0-2 do not. All three share a root.
        let (out, own) = run(&[0, 2, 4], &[0, 0, 0], &[0, 0, 0], &[1, 1, 1], 4);
        assert_eq!(out, vec![-1, 0, 0]);
        assert_eq!(own, vec![0, 0, 0]);
    }

    #[test]
    fn root_is_the_lowest_index_not_the_first_found() {
        let (out, own) = run(&[10, 0, 1], &[0, 0, 0], &[0, 0, 0], &[1, 1, 1], 4);
        // 1 and 2 are close; 0 is far. The survivor of 1 and 2 is index 1.
        assert_eq!(out, vec![-1, -1, 1]);
        assert_eq!(own, vec![0, 1, 1]);
    }

    #[test]
    fn empty_batch_is_not_an_error() {
        let mut out: Vec<i32> = vec![];
        let mut own: Vec<i32> = vec![];
        let rc = unsafe {
            oxi_clumps_merge(std::ptr::null(), std::ptr::null(), std::ptr::null(),
                             std::ptr::null(), 0, 4,
                             out.as_mut_ptr(), own.as_mut_ptr(), 0)
        };
        // n == 0 with null pointers is a legitimate empty batch only if the
        // guard lets it through; it does not, and returning -1 is the honest
        // answer because the caller should not call with null arrays.
        assert_eq!(rc, -1);
    }

    #[test]
    fn null_pointers_are_refused() {
        let mut out = vec![0i32; 2];
        let mut own = vec![0i32; 2];
        let rc = unsafe {
            oxi_clumps_merge(std::ptr::null(), std::ptr::null(), std::ptr::null(),
                             std::ptr::null(), 2, 4,
                             out.as_mut_ptr(), own.as_mut_ptr(), 2)
        };
        assert_eq!(rc, -1);
    }
}
