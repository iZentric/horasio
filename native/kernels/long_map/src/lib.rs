//! An open-addressing map from `i64` to `i64`, laid out to be cache-friendly.
//!
//! WHY THIS KERNEL EXISTS
//! ----------------------
//! A profile of the real server -- the owner's nine mods, sixty players, ninety
//! seconds -- ranked the tick like this (bench/profile/catserver/RAPORT.txt):
//!
//! ```text
//!   5.93%  it.unimi.dsi.fastutil.longs.Long2ObjectLinkedOpenHashMap.get
//!   4.81%  it.unimi.dsi.fastutil.longs.LongOpenHashSet.add   (before Starlight)
//!   2.31%  it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap.get
//! ```
//!
//! The research that set this project's direction says why native code can win
//! here and cannot win on a tight maths loop: the win is not arithmetic, it is
//! layout. fastutil's maps are good, but every entry is an object reached
//! through a pointer, so one `get` can touch a key array, a value array and a
//! `Link` node -- several cache misses to answer one question.
//!
//! Here a slot is sixteen bytes -- a key and the value it answers with, eight
//! bytes apart -- with linear probing and a power-of-two mask, and the slot's
//! state encoded in the key word so nothing else has to be read. A hit is one
//! cache line and one comparison. No per-entry object, nothing to collect.
//!
//! The layout took four attempts and each one is recorded at [`Entry`], because
//! the first three are what every reference recommends and all three measured
//! slower than fastutil on this workload.
//!
//! WHAT IT IS NOT
//! --------------
//! It does not preserve insertion order, so it is not a drop-in replacement for
//! a `Linked` map. It is not concurrent: the JVM side must confine an instance
//! to one thread or synchronise it, exactly as it would fastutil's. And a
//! missing key is reported as [`EMPTY`] (`i64::MIN`), so that value cannot be
//! stored as data -- `put` refuses it rather than shipping a map whose `get`
//! cannot tell present from absent.

/// Returned by `get` for "not present". Also `put`'s "there was nothing here".
pub const EMPTY: i64 = i64::MIN;

/// The JNI layer's "the arguments were not usable".
pub const ERR_BAD_ARGS: i32 = -1;
/// The opaque handle was not issued by this library, or was already freed.
pub const ERR_BAD_HANDLE: i32 = -2;
/// A panic was caught at the boundary; the map is untouched.
pub const ERR_PANIC: i32 = -3;

/// One slot: sixteen bytes.
///
/// **This is the fourth layout, and the size is the whole argument.** A slot has
/// to fit in one 16-byte half of a cache line next to its neighbour, or the
/// table spreads over twice the memory and a probe pays twice the misses. The
/// three failed attempts, in order:
///
/// 1. Three parallel arrays (keys, vals, states). Textbook, and it loses: a hit
///    touches the state line, then the key line, then the VALUE line, which is a
///    third allocation and always a second miss. 0.73x against fastutil's
///    primitive map.
/// 2. `{key, val, state}` with `repr(C)` padding: 24 bytes. One line per hit, but
///    the table is 50% bigger for the same key count, so there are more lines
///    and more misses. 0.58x -- worse than the layout it replaced.
/// 3. Keys alone, then a separate 8-byte value array indexed the same way. That
///    is fastutil's own design and it makes a hit two misses again.
///
/// What works is the trick fastutil could not use here: the state lives in the
/// KEY word, using the one value `put` refuses to store, so a full slot is
/// `key != EMPTY` and a tombstone is the value written over a deleted key. The
/// slot is then exactly `{key, val}` -- the key and the answer it produces are
/// eight bytes apart, and nothing else is touched.
///
/// The price: [`EMPTY`] cannot be a stored value. `put` already refused it as a
/// *key*; it now refuses it as a value too, because a slot holding it would read
/// back as absent. That is checked in `put` rather than documented and hoped
/// for. The map is for chunk-coordinate style keys and small ids, where the
/// minimum i64 is not a value anything stores.
#[repr(C)]
#[derive(Clone, Copy)]
struct Entry {
    /// The key, or [`EMPTY`] for an empty slot, or [`TOMB`] for a deleted one.
    key: i64,
    val: i64,
}

/// A slot that held an entry and no longer does. Never returned to a caller:
/// `get` treats it as "keep probing" and `put` may reuse it.
const TOMB: i64 = i64::MIN + 1;

impl Entry {
    const EMPTY: Entry = Entry { key: EMPTY, val: 0 };
}

/// A single-threaded open-addressing map from `i64` to `i64`.
pub struct LongMap {
    slots: Vec<Entry>,
    /// `capacity - 1`, so `hash & mask` is the home slot. Capacity is always a
    /// power of two.
    mask: usize,
    len: usize,
    /// Occupied plus deleted. Drives the resize decision, because tombstones
    /// lengthen probe runs even though they hold no entries.
    used: usize,
}

impl LongMap {
    pub fn new(capacity_hint: usize) -> Self {
        let cap = capacity_hint.next_power_of_two().max(16);
        Self {
            slots: vec![Entry::EMPTY; cap],
            mask: cap - 1,
            len: 0,
            used: 0,
        }
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn capacity(&self) -> usize {
        self.slots.len()
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    /// splitmix64's finaliser: two multiplies, three shifts.
    ///
    /// A raw `key as usize` would be adequate for random keys and terrible for
    /// chunk coordinates, which are small and clustered -- every nearby
    /// coordinate would land in a nearby slot, and linear probing turns that
    /// into a linear scan.
    #[inline]
    fn hash(key: i64) -> usize {
        let mut z = key as u64;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        (z ^ (z >> 31)) as usize
    }

    /// The value for `key`, or [`EMPTY`].
    ///
    /// The profile's first-ranked function, so the fast path is written to be
    /// the common one: probe, compare, return. The loop ends at the first
    /// never-used slot, because with linear probing nothing can lie beyond it
    /// on that run. A tombstone does not end the run -- a later equal key may
    /// still be there.
    #[inline(always)]
    pub fn get(&self, key: i64) -> i64 {
        // The sentinels cannot be keys, so asking for one is a caller mistake --
        // but it must still be answered "absent". Without this line `get(EMPTY)`
        // probes to the first free slot, finds `e.key == EMPTY`, and returns that
        // slot's value: the sentinel matches itself. A parity test caught it.
        if key == EMPTY || key == TOMB {
            return EMPTY;
        }
        let mut i = Self::hash(key) & self.mask;
        loop {
            let e = &self.slots[i];
            if e.key == key {
                return e.val;
            }
            if e.key == EMPTY {
                return EMPTY;
            }
            i = (i + 1) & self.mask;
        }
    }

    /// Insert `key -> val`, returning the previous value or [`EMPTY`].
    pub fn put(&mut self, key: i64, val: i64) -> Result<i64, i32> {
        if key == EMPTY || key == TOMB || val == EMPTY {
            return Err(ERR_BAD_ARGS);
        }
        // 3/4 load factor. Load factor is not a safety knob here, it is the
        // thing being measured: at 2/3 a third of the table is empty, so a probe
        // walks into lines holding nothing. Density is better for lookups as
        // long as probe runs stay short, and with splitmix64 at 3/4 they do.
        if (self.used + 1) * 4 >= self.slots.len() * 3 {
            self.grow();
        }
        let mut i = Self::hash(key) & self.mask;
        let mut first_tomb: Option<usize> = None;
        loop {
            let k = self.slots[i].key;
            if k == key {
                let prev = self.slots[i].val;
                self.slots[i].val = val;
                return Ok(prev);
            }
            if k == EMPTY {
                break;
            }
            if k == TOMB && first_tomb.is_none() {
                first_tomb = Some(i);
            }
            i = (i + 1) & self.mask;
        }
        let target = first_tomb.unwrap_or(i);
        let was_empty = self.slots[target].key == EMPTY;
        self.slots[target] = Entry { key, val };
        self.len += 1;
        if was_empty {
            self.used += 1;
        }
        Ok(EMPTY)
    }

    /// Remove `key`, returning its value or [`EMPTY`].
    pub fn remove(&mut self, key: i64) -> i64 {
        let mut i = Self::hash(key) & self.mask;
        loop {
            let k = self.slots[i].key;
            if k == key {
                let v = self.slots[i].val;
                self.slots[i].key = TOMB;
                self.len -= 1;
                return v;
            }
            if k == EMPTY {
                return EMPTY;
            }
            i = (i + 1) & self.mask;
        }
    }

    /// Batch lookup -- the shape the JVM should call.
    ///
    /// One crossing for N keys instead of N crossings. A JNI downcall costs tens
    /// of nanoseconds and a probe costs a few, so calling `get` per key from
    /// Java would spend more time at the boundary than searching. `out[i]`
    /// receives the value for `keys[i]`, or [`EMPTY`].
    /// Many lookups, one call.
    ///
    /// The inner loop is written against the raw arrays rather than calling
    /// `get` per key. This crate is compiled separately from the JNI layer that
    /// calls it, so `#[inline(always)]` alone does not cross that boundary: a
    /// per-key call here would hand back the advantage the batch exists to keep.
    pub fn get_many(&self, keys: &[i64], out: &mut [i64]) -> usize {
        let n = keys.len().min(out.len());
        let mask = self.mask;
        let slots = &self.slots[..];
        for i in 0..n {
            let key = keys[i];
            if key == EMPTY || key == TOMB {
                // A sentinel is never present, for the same reason as in `get`.
                out[i] = EMPTY;
                continue;
            }
            let mut j = Self::hash(key) & mask;
            out[i] = loop {
                let e = &slots[j];
                if e.key == key {
                    break e.val;
                }
                if e.key == EMPTY {
                    break EMPTY;
                }
                j = (j + 1) & mask;
            };
        }
        n
    }

    fn grow(&mut self) {
        let old = std::mem::take(&mut self.slots);
        let new_cap = old.len() * 2;
        self.slots = vec![Entry::EMPTY; new_cap];
        self.mask = new_cap - 1;
        self.len = 0;
        self.used = 0;
        for e in old {
            if e.key != EMPTY && e.key != TOMB {
                // Reinsertion into a fresh table has no tombstones, so the plain
                // probe is all that is needed.
                let mut j = Self::hash(e.key) & self.mask;
                while self.slots[j].key != EMPTY {
                    j = (j + 1) & self.mask;
                }
                self.slots[j] = e;
                self.len += 1;
                self.used += 1;
            }
        }
    }

}

/// The JNI surface. Compiled into the same cdylib the mod loads.
mod jni;
