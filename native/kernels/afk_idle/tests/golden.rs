//! Golden parity for the AFK decision kernel.
//!
//! GENERATED from `bench/golden/afk_vectors.json`, which `bench/golden/gen_afk_vectors.py`
//! produced by transcribing `EssentialsX/Essentials` @ `2.x`,
//! `Essentials/src/main/java/com/earth2me/essentials/User.java#checkActivity()`.
//! Expected values were NOT produced by this kernel. Regenerating them from the
//! kernel output would make the test vacuous.

use oxihybrid_afk_idle::*;

fn run(name: &str, last: i64, not_afk: u8, afk_s: i64, kick_s: i64,
       can: u8, exempt: u8, now: i64, want: u8) {
    let lastv = [last];
    let nafk = [not_afk];
    let canv = [can];
    let exv = [exempt];
    let mut out = [255u8];
    let b = Batch { last_activity: &lastv, not_afk: &nafk,
                    can_auto_afk: &canv, kick_exempt: &exv };
    let rc = decide_all(&b, now, afk_s, kick_s, 1, &mut out);
    assert_eq!(rc, OK, "{}: rc", name);
    assert_eq!(out[0], want, "{}: got {} want {}", name, out[0], want);
}

#[test]
fn single_player_cases_match_java() {
    run("everything_disabled",     1764825100000, 1, 0, 0, 1, 0, 1764825600000, 0);
    run("just_moved",              1764825597000, 1, 300, 1800, 1, 0, 1764825600000, 0);
    run("grace_boundary_exact",    1764825590000, 1, 300, 1800, 1, 0, 1764825600000, 0);
    run("grace_plus_one",          1764825589999, 1, 300, 1800, 1, 0, 1764825600000, 0);
    run("becomes_afk",             1764825200000, 1, 300, 1800, 1, 0, 1764825600000, 1);
    run("kick_wins_over_afk",      1764823600000, 1, 300, 1800, 1, 0, 1764825600000, 2);
    run("kick_exempt_falls_through", 1764823600000, 1, 300, 1800, 1, 1, 1764825600000, 1);
    run("kick_boundary_exact",     1764823800000, 1, 300, 1800, 0, 0, 1764825600000, 0);
    run("kick_boundary_plus_one",  1764823799999, 1, 300, 1800, 0, 0, 1764825600000, 2);
    run("last_activity_zero",      0, 1, 300, 1800, 1, 0, 1764825600000, 1);
    run("already_afk_stays",       1764824700000, 0, 300, 1800, 1, 0, 1764825600000, 0);
    run("already_afk_but_kicked",  1764823600000, 0, 300, 1800, 1, 0, 1764825600000, 2);
    run("no_auto_afk_perm",        1764824700000, 1, 300, 1800, 0, 0, 1764825600000, 0);
    run("negative_auto_afk",       1764824700000, 1, -5, 1800, 1, 0, 1764825600000, 0);
}

#[test]
fn batch_matches_java_per_player_loop() {
    // The point of batching: one call must give the same answer as the
    // per-player loop Java runs today, including order.
    let last = [1764825599000i64, 1764825200000i64, 1764823600000i64, 0i64, 1764823600000i64, 1764824700000i64];
    let nafk = [1u8, 1u8, 1u8, 1u8, 1u8, 0u8];
    let canv = [1u8, 1u8, 1u8, 1u8, 1u8, 1u8];
    let exm  = [0u8, 0u8, 0u8, 0u8, 1u8, 0u8];
    let mut out = [255u8; 6];
    let batch = Batch { last_activity: &last, not_afk: &nafk,
                        can_auto_afk: &canv, kick_exempt: &exm };
    let rc = decide_all(&batch, 1764825600000, 300, 1800, 6, &mut out);
    assert_eq!(rc, OK);
    assert_eq!(out, [0u8, 1u8, 2u8, 1u8, 1u8, 0u8]);
    assert_eq!(count_none(&out, 6), 2);
}

/// The grace period is inclusive (`<=`). Off by one and a player who moved a
/// frame ago is marked away.
#[test]
fn grace_is_inclusive() {
    let now = 1_000_000_000_000i64;
    let on = [now - 10_000];
    let off = [now - 10_001];
    let one = [1u8];
    let z = [0u8];
    let mut out = [255u8];
    decide_all(&Batch{last_activity:&on, not_afk:&one, can_auto_afk:&one, kick_exempt:&z},
               now, 300, 1800, 1, &mut out);
    assert_eq!(out[0], DECIDE_NONE);
    decide_all(&Batch{last_activity:&off, not_afk:&one, can_auto_afk:&one, kick_exempt:&z},
               now, 300, 1800, 1, &mut out);
    // Past the grace, but only 10 s idle: auto-afk is at 300 s, so still NONE.
    assert_eq!(out[0], DECIDE_NONE);
}

/// A poisoned config must be refused before any output is written, so the
/// caller cannot act on a half-decided batch.
#[test]
fn overflow_refused_before_write() {
    let last = [1i64];
    let one = [1u8];
    let z = [0u8];
    let mut out = [7u8];
    let rc = decide_all(&Batch{last_activity:&last, not_afk:&one, can_auto_afk:&one, kick_exempt:&z},
                        1_700_000_000_000, i64::MAX / 2, 1800, 1, &mut out);
    assert_eq!(rc, ERR_OVERFLOW);
    assert_eq!(out[0], 7, "output must be untouched on refusal");
}

/// The divergence from Java on `lastActivity == 0` is a *finding*, pinned.
#[test]
fn last_activity_zero_marks_afk_java_quirk() {
    // Java: now - 0 > 10000 -> grace passes; kick blocked by `> 0`;
    // afk branch fires because 0 + 300000 < now. So: SET_AFK.
    let last = [0i64];
    let one = [1u8];
    let z = [0u8];
    let mut out = [255u8];
    decide_all(&Batch{last_activity:&last, not_afk:&one, can_auto_afk:&one, kick_exempt:&z},
               1_764_825_600_000, 300, 1800, 1, &mut out);
    assert_eq!(out[0], DECIDE_SET_AFK);
}
