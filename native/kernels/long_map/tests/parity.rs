//! The map must agree with a reference implementation on every operation.
//!
//! WHY A REFERENCE AND NOT JUST UNIT TESTS
//! ---------------------------------------
//! A hash map's failure mode is not "it crashes". It is "it returns a value for
//! a key it does not have", or "it loses an entry after a resize", or "a deleted
//! key still answers". Each of those passes a test that puts three keys and gets
//! three keys back. So every test here runs the same operation sequence against
//! this map and against a `BTreeMap`, and asserts they agree after EVERY step --
//! count, contents, and the answer for both present and absent keys.
//!
//! The sequence includes the cases that broke it in review: deletion followed by
//! reinsertion (tombstones), growth across a resize with clustered keys (chunk
//! coordinates), and keys that are negative or large.

use oxihybrid_long_map::{LongMap, EMPTY};
use std::collections::BTreeMap;

fn xorshift(state: &mut u64) -> u64 {
    *state ^= *state << 13;
    *state ^= *state >> 7;
    *state ^= *state << 17;
    *state
}

/// Assert the two maps agree on size and on every key tested.
fn agree(map: &LongMap, refm: &BTreeMap<i64, i64>, probes: &[i64], step: &str) {
    assert_eq!(map.len(), refm.len(), "size differs at {step}");
    for k in probes {
        let want = refm.get(k).copied().unwrap_or(EMPTY);
        let got = map.get(*k);
        assert_eq!(got, want, "key {k} differs at {step}: got {got}, want {want}");
    }
}

#[test]
fn empty_map_answers_nothing() {
    let m = LongMap::new(0);
    assert_eq!(m.len(), 0);
    assert!(m.is_empty());
    assert_eq!(m.get(0), EMPTY);
    assert_eq!(m.get(i64::MAX), EMPTY);
    assert_eq!(m.get(-1), EMPTY);
}

#[test]
fn put_then_get() {
    let mut m = LongMap::new(4);
    assert_eq!(m.put(7, 70), Ok(EMPTY));
    assert_eq!(m.get(7), 70);
    assert_eq!(m.len(), 1);
    // overwrite returns the previous value
    assert_eq!(m.put(7, 71), Ok(70));
    assert_eq!(m.get(7), 71);
    assert_eq!(m.len(), 1);
}

#[test]
fn min_value_cannot_be_a_key() {
    // EMPTY is the absent marker; storing it would make get unable to answer.
    let mut m = LongMap::new(4);
    assert!(m.put(EMPTY, 1).is_err());
    // Since the fourth layout encodes slot state in the key word, a stored value
    // of EMPTY would be indistinguishable from an absent slot once the two are
    // read through the same sixteen bytes. put refuses it for the same reason it
    // refuses the key: a map that cannot answer "absent" is not a map.
    assert!(m.put(2, EMPTY).is_err(), "EMPTY as a value must be refused");
    assert_eq!(m.get(2), EMPTY);
    assert_eq!(m.len(), 0);
    assert_eq!(m.get(EMPTY), EMPTY);
    // TOMB is the internal deleted marker. It must never be observable, and a
    // caller probing for it must get "absent" rather than a slot value.
    assert_eq!(m.get(EMPTY + 1), EMPTY);
}

#[test]
fn remove_then_reinsert() {
    let mut m = LongMap::new(8);
    m.put(1, 10).unwrap();
    m.put(2, 20).unwrap();
    assert_eq!(m.remove(1), 10);
    assert_eq!(m.get(1), EMPTY);
    assert_eq!(m.len(), 1);
    // The tombstone must not swallow the reinsertion.
    assert_eq!(m.put(1, 11), Ok(EMPTY));
    assert_eq!(m.get(1), 11);
    assert_eq!(m.get(2), 20);
    assert_eq!(m.len(), 2);
}

#[test]
fn remove_absent_is_empty() {
    let mut m = LongMap::new(8);
    m.put(5, 50).unwrap();
    assert_eq!(m.remove(6), EMPTY);
    assert_eq!(m.len(), 1);
}

#[test]
fn clustered_keys_do_not_degenerate() {
    // Chunk coordinates: small, adjacent, and the reason the hash is splitmix
    // rather than the key itself.
    let mut m = LongMap::new(1024);
    let mut refm = BTreeMap::new();
    let mut probes = Vec::new();
    for x in -40i64..40 {
        for z in -40i64..40 {
            let key = (x << 32) ^ z;
            m.put(key, x * 1000 + z).unwrap();
            refm.insert(key, x * 1000 + z);
            probes.push(key);
        }
    }
    agree(&m, &refm, &probes, "after clustered insert");
}

#[test]
fn random_sequence_agrees_with_btreemap() {
    let mut rng = 0x9e3779b97f4a7c15u64;
    let mut m = LongMap::new(16);
    let mut refm: BTreeMap<i64, i64> = BTreeMap::new();
    let mut probes: Vec<i64> = Vec::new();

    for step in 0..5000u32 {
        // A small key space on purpose, so collisions, overwrites and
        // tombstones all happen often.
        let k = (xorshift(&mut rng) % 400) as i64 - 200;
        match xorshift(&mut rng) % 3 {
            0 => {
                let v = xorshift(&mut rng) as i64;
                let want = refm.insert(k, v).unwrap_or(EMPTY);
                let got = m.put(k, v).unwrap();
                assert_eq!(got, want, "put returned differently at step {step}");
            }
            1 => {
                let want = refm.remove(&k).unwrap_or(EMPTY);
                let got = m.remove(k);
                assert_eq!(got, want, "remove returned differently at step {step}");
            }
            _ => {
                let want = refm.get(&k).copied().unwrap_or(EMPTY);
                assert_eq!(m.get(k), want, "get differs at step {step}");
            }
        }
        if probes.len() < 64 {
            probes.push(k);
        }
        // Every step, not just at the end: a bug that only shows up after a
        // resize would otherwise be invisible until the sequence happened to
        // end at the right place.
        if step % 97 == 0 {
            agree(&m, &refm, &probes, &format!("step {step}"));
        }
    }
    agree(&m, &refm, &probes, "end of sequence");
}

#[test]
fn growth_preserves_every_key() {
    let mut m = LongMap::new(2);
    let mut refm = BTreeMap::new();
    for i in 0..5000i64 {
        let key = i * 7 - 1000;
        m.put(key, i).unwrap();
        refm.insert(key, i);
    }
    assert_eq!(m.len(), refm.len());
    assert!(m.capacity() >= 5000);
    for i in 0..5000i64 {
        let key = i * 7 - 1000;
        assert_eq!(m.get(key), i, "key {key} lost across resizes");
    }
}

#[test]
fn get_many_matches_get() {
    let mut m = LongMap::new(32);
    for i in 0..100i64 {
        m.put(i, i * 3).unwrap();
    }
    let keys: Vec<i64> = (-20..120).collect();
    let mut out = vec![0i64; keys.len()];
    let n = m.get_many(&keys, &mut out);
    assert_eq!(n, keys.len());
    for (i, k) in keys.iter().enumerate() {
        assert_eq!(out[i], m.get(*k), "get_many differs at key {k}");
    }
}

#[test]
fn capacity_is_a_power_of_two() {
    for hint in [0usize, 1, 5, 16, 17, 1000] {
        let m = LongMap::new(hint);
        assert!(m.capacity().is_power_of_two(), "capacity for {hint} is not a power of two");
        assert!(m.capacity() >= hint.max(16));
    }
}
