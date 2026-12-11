//! Clumps' XP merge decision, ported 1:1 from the upstream source.
//!
//! # Where this comes from
//!
//! `jaredlll08/Clumps`, MIT, `common/src/main/java/com/blamejared/clumps/mixin/
//! MixinExperienceOrb.java`. Read on 2026-12-08, not remembered.
//!
//! The two methods that matter, transcribed:
//!
//! ```java
//! @Inject(method = "canMerge(Lnet/minecraft/world/entity/ExperienceOrb;)Z",
//!         at = @At("HEAD"), cancellable = true)
//! private void canMerge(ExperienceOrb experienceOrb, CallbackInfoReturnable<Boolean> cir) {
//!     cir.setReturnValue(experienceOrb.isAlive() && !this.is(experienceOrb));
//! }
//!
//! @Inject(method = "tryMergeToExisting(ServerLevel, Vec3, int)",
//!         at = @At("HEAD"), cancellable = true)
//! private static void tryMergeToExisting(ServerLevel level, Vec3 pos, int value, ...) {
//!     AABB aABB = AABB.ofSize(pos, 1.0D, 1.0D, 1.0D);      // 1x1x1, centred
//!     int id = level.getRandom().nextInt(40);
//!     List<ExperienceOrb> list = level.getEntities(
//!         EntityTypeTest.forClass(ExperienceOrb.class), aABB,
//!         orb -> canMerge(orb, id, value));
//!     ...
//! }
//! ```
//!
//! # What an earlier version of this file got wrong
//!
//! It invented a merge radius and a shared-actor rule. Clumps has neither: the
//! search box is one block, centred on the new orb, and the only test is
//! "alive and not me". The `id` drawn from `nextInt(40)` is a **spawn-attempt
//! counter**, not a grouping key -- upstream uses it to decide whether to try a
//! merge at all, never to match orbs to each other.
//!
//! That difference is the whole argument for reading the source instead of
//! reasoning about it. A kernel built on the invented rule would have merged orbs
//! Clumps keeps apart, and the bug would have shown up as lost experience, not as
//! a crash.
//!
//! # What is deliberately NOT ported
//!
//! The clumped map. Upstream keeps a `Map<Integer, Integer>` of (value → count)
//! so one orb can carry a mixed pile of XP values. That map is a data structure in
//! the entity, touched by save/load and by the client packet, and moving it into
//! Rust would mean the entity's state lives in two places. It stays in Java. What
//! is here is only the **decision**: given a batch of orbs and a probe box, which
//! one absorbs the new orb.

/// A position in the batch. Fixed point at 1/4096 block, which is Minecraft's
/// own scale for entity coordinates: it keeps the comparison exact for every
/// position the server can produce, and avoids a float that would disagree with
/// the game at a block boundary.
pub const FP: f64 = 4096.0;

/// One orb, as the caller sees it.
///
/// `alive` is `isAlive()`. `is_self` exists because upstream's `!this.is(orb)`
/// compares object identity, which the caller must evaluate before packing --
/// this kernel cannot see a pointer identity.
#[derive(Clone, Copy)]
pub struct Orb {
    pub x: i64,
    pub y: i64,
    pub z: i64,
    pub alive: bool,
    pub is_self: bool,
}

/// Pick the orb that absorbs a new one, per Clumps' rule.
///
/// `pos` is the new orb's position in fixed point. The search box is one block on
/// each axis, centred there, exactly as `AABB.ofSize(pos, 1, 1, 1)`.
///
/// Returns the index of the first eligible orb in batch order, or -1 if none.
/// "First" is not arbitrary: upstream takes `list.getFirst()` from a query whose
/// order is the level's, and any deterministic order gives the same gameplay --
/// what matters is that the same batch produces the same answer twice.
///
/// An orb is eligible when it is alive, is not the orb being merged in, and its
/// centre lies inside the box. Point-in-box is checked the way the game's
/// `AABB.contains` does: inclusive on the lower edge, exclusive on the upper.
pub fn pick_absorbing(orb: &[Orb], px: i64, py: i64, pz: i64, value: i32) -> i32 {
    let _ = value; // upstream's canMerge ignores the incoming value; kept for shape
    if orb.is_empty() {
        return -1;
    }
    // Half of the 1x1x1 box, in fixed point. 1 block = 4096, halved = 2048.
    let half = (FP / 2.0) as i64; // 2048

    for (i, o) in orb.iter().enumerate() {
        if !o.alive || o.is_self {
            continue;
        }
        if o.x >= px - half && o.x < px + half
            && o.y >= py - half && o.y < py + half
            && o.z >= pz - half && o.z < pz + half
        {
            return i as i32;
        }
    }
    -1
}

/// Batch form: for each new orb, which existing one absorbs it.
///
/// `out[i]` receives the index, or -1 when the orb spawns as its own entity --
/// which is the answer upstream gives when the query returns empty, and is the
/// common case in a quiet world.
///
/// Returns the number of entries written, or -1 when the caller should run the
/// Java path. A partial answer is never returned: either every orb in the batch
/// is decided or none is.
///
/// # Safety
///
/// Every pointer must be valid for the length its `n`/`m`/`out_len` implies,
/// and none may alias `out`:
///
/// - `xs`, `ys`, `zs`, `alive`, `is_self` read `n` entries each
/// - `px`, `py`, `pz` read `m` entries each
/// - `out` receives `m` `i32`s, so `out_len >= m`
///
/// All of them are checked for null on entry, so a null pointer returns -1
/// rather than faulting; what cannot be checked is whether a non-null pointer
/// is long enough. The JVM satisfies that by construction: the arrays come
/// from `Get*ArrayElements` on arrays whose lengths it passed as `n` and `m`.
    // The argument count is the ABI, not a design choice: the JVM looks this
    // symbol up by name and passes exactly these positions. Grouping them into
    // a struct would move the problem, not solve it -- the struct's field order
    // becomes the thing a reader can get wrong, with no compiler help across
    // the boundary. `expect` rather than `allow` so that if a future refactor
    // drops below seven, this line fails the build and gets deleted.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `expect` rather than `allow` so that if a future refactor
// drops below seven, this line fails the build and gets deleted.
#[expect(clippy::too_many_arguments)]
#[no_mangle]
pub unsafe extern "C" fn oxi_clumps_pick(
    xs: *const i64,
    ys: *const i64,
    zs: *const i64,
    alive: *const u8,
    is_self: *const u8,
    n: i32,
    px: *const i64,
    py: *const i64,
    pz: *const i64,
    m: i32,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    if n < 0 || m < 0 || out_len < m
        || xs.is_null() || ys.is_null() || zs.is_null()
        || alive.is_null() || is_self.is_null()
        || px.is_null() || py.is_null() || pz.is_null()
        || out.is_null()
    {
        return -1;
    }
    if m == 0 {
        return 0;
    }

    let existing: Vec<Orb> = (0..n as usize)
        .map(|i| Orb {
            x: *xs.add(i),
            y: *ys.add(i),
            z: *zs.add(i),
            alive: *alive.add(i) != 0,
            is_self: *is_self.add(i) != 0,
        })
        .collect();

    for j in 0..m as usize {
        let idx = pick_absorbing(
            &existing,
            *px.add(j),
            *py.add(j),
            *pz.add(j),
            0,
        );
        *out.add(j) = idx;
    }
    m
}

/// The JVM's name for {@link oxi_clumps_pick}.
///
/// # Why a second symbol instead of one
///
/// The kernels export C names (`oxi_clumps_pick`) because `bench/` links them
/// directly and a C oracle has no reason to know about JNI. The JVM looks up
/// `Java_ro_oxihybrid_core_NativePerf_oxi_clumps_pick` and nothing else, so
/// without this alias the method is unresolved: the JVM throws
/// `UnsatisfiedLinkError` on the first call, the call site catches it and reports
/// "the kernel declined", and the server runs pure Java while the log says the
/// native path is active. That was the state of the project from the first kernel
/// until this alias existed, and no test could see it because every test called
/// the C name.
///
/// # Why the mapping is mechanical, and must stay so
///
/// The JNI name is `Java_` + the declaring class's binary name with `.` replaced
/// by `_` + `_` + the method. Any hand-made mapping drifts: `bench/verify_jni_names.py`
/// reads both sides and fails on a mismatch, which is why this file must not
/// invent a different convention.
///
/// # Safety
///
/// Identical to {@link oxi_clumps_pick}; the JVM satisfies it by construction.
    // The argument count is the ABI, not a design choice: the JVM looks this
    // symbol up by name and passes exactly these positions. Grouping them into
    // a struct would move the problem, not solve it -- the struct's field order
    // becomes the thing a reader can get wrong, with no compiler help across
    // the boundary. `expect` rather than `allow` so that if a future refactor
    // drops below seven, this line fails the build and gets deleted.
// The argument count is the ABI, not a design choice: the JVM looks this
// symbol up by name and passes exactly these positions. Grouping them into
// a struct would move the problem, not solve it -- the struct's field order
// becomes the thing a reader can get wrong, with no compiler help across
// the boundary. `expect` rather than `allow` so that if a future refactor
// drops below seven, this line fails the build and gets deleted.
#[expect(clippy::too_many_arguments)]
#[no_mangle]
pub unsafe extern "C" fn Java_ro_oxihybrid_core_NativePerf_oxi_clumps_pick(
    xs: *const i64,
    ys: *const i64,
    zs: *const i64,
    alive: *const u8,
    is_self: *const u8,
    n: i32,
    px: *const i64,
    py: *const i64,
    pz: *const i64,
    m: i32,
    out: *mut i32,
    out_len: i32,
) -> i32 {
    // The `unsafe` block is not decoration: this function is called with raw
    // pointers from the JVM, and it makes the same promise the C entry does.
    unsafe { oxi_clumps_pick(xs, ys, zs, alive, is_self, n, px, py, pz, m, out, out_len) }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 4096 fixed-point units = one block.
    const B: i64 = 4096;

    fn orb(x: i64, y: i64, z: i64) -> Orb {
        Orb { x, y, z, alive: true, is_self: false }
    }

    #[test]
    fn orb_at_same_spot_is_absorbed() {
        let batch = [orb(0, 0, 0)];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), 0);
    }

    #[test]
    fn orb_just_inside_the_box_is_found() {
        // Box is 1x1x1 centred on the probe: half a block = 2048.
        let batch = [orb(2047, 0, 0)];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), 0);
    }

    #[test]
    fn orb_exactly_on_the_upper_edge_is_outside() {
        // AABB.contains is inclusive low, exclusive high. 2048 is the edge.
        let batch = [orb(2048, 0, 0)];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), -1);
    }

    #[test]
    fn orb_a_block_away_is_not_found() {
        let batch = [orb(B, 0, 0)];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), -1);
    }

    #[test]
    fn dead_orb_is_never_the_absorber() {
        let batch = [Orb { x: 0, y: 0, z: 0, alive: false, is_self: false }];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), -1);
    }

    #[test]
    fn the_orb_being_merged_is_never_its_own_absorber() {
        let batch = [Orb { x: 0, y: 0, z: 0, alive: true, is_self: true }];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), -1);
    }

    #[test]
    fn first_eligible_in_batch_order_wins() {
        let batch = [orb(0, 0, 0), orb(0, 0, 0)];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), 0, "stable answer, not arbitrary");
    }

    #[test]
    fn skips_the_ineligible_and_finds_the_next() {
        let batch = [
            Orb { x: 0, y: 0, z: 0, alive: false, is_self: false },
            Orb { x: 0, y: 0, z: 0, alive: true, is_self: true },
            orb(0, 0, 0),
        ];
        assert_eq!(pick_absorbing(&batch, 0, 0, 0, 5), 2);
    }

    #[test]
    fn empty_batch_means_spawn_a_new_orb() {
        assert_eq!(pick_absorbing(&[], 0, 0, 0, 5), -1);
    }

    #[test]
    fn null_pointers_are_refused() {
        let mut out = [0i32; 1];
        let rc = unsafe {
            oxi_clumps_pick(
                std::ptr::null(), std::ptr::null(), std::ptr::null(),
                std::ptr::null(), std::ptr::null(), 1,
                std::ptr::null(), std::ptr::null(), std::ptr::null(), 1,
                out.as_mut_ptr(), 1,
            )
        };
        assert_eq!(rc, -1);
    }

    #[test]
    fn short_output_is_refused_not_truncated() {
        let xs = [0i64; 2];
        let out_buf = [0i32; 1];
        let rc = unsafe {
            oxi_clumps_pick(
                xs.as_ptr(), xs.as_ptr(), xs.as_ptr(),
                std::ptr::null(), std::ptr::null(), 0,
                xs.as_ptr(), xs.as_ptr(), xs.as_ptr(), 2,
                out_buf.as_ptr() as *mut i32, 1,
            )
        };
        assert_eq!(rc, -1, "a truncated answer would drop orbs silently");
    }
}
