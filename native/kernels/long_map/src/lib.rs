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
//! Here keys, values and slot states are three parallel arrays with linear
//! probing and a power-of-two mask. One probe touches one cache line of keys and
//! the value is at the same index in the array next door. No per-entry object,
//! nothing to collect.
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

/// Slot states. One byte each, so the state array is cheap to scan and the
/// keys array stays free of sentinels -- which is the bug this replaces: the
/// first draft used `i64::MIN` in the key array for both "empty" and "deleted"
/// and hid the difference in the value array, where a legitimate value could
/// collide with it.
const SLOT_EMPTY: u8 = 0;
const SLOT_FULL: u8 = 1;
const SLOT_TOMB: u8 = 2;

/// A single-threaded open-addressing map from `i64` to `i64`.
pub struct LongMap {
    keys: Vec<i64>,
    vals: Vec<i64>,
    state: Vec<u8>,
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
            keys: vec![0; cap],
            vals: vec![0; cap],
            state: vec![SLOT_EMPTY; cap],
            mask: cap - 1,
            len: 0,
            used: 0,
        }
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn capacity(&self) -> usize {
        self.keys.len()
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
        let mut i = Self::hash(key) & self.mask;
        loop {
            match self.state[i] {
                SLOT_FULL => {
                    if self.keys[i] == key {
                        return self.vals[i];
                    }
                }
                SLOT_EMPTY => return EMPTY,
                _ => {} // tombstone: keep probing
            }
            i = (i + 1) & self.mask;
        }
    }

    /// Insert `key -> val`, returning the previous value or [`EMPTY`].
    pub fn put(&mut self, key: i64, val: i64) -> Result<i64, i32> {
        if key == EMPTY {
            return Err(ERR_BAD_ARGS);
        }
        // 3/4 load factor, tombstones included.
        //
        // The first version used 2/3 and lost to fastutil's PRIMITIVE map, which
        // runs about 87% full. Load factor here is not a safety knob, it is the
        // thing being measured: at 2/3 a third of the table is empty, so a probe
        // walks into cache lines holding nothing, and 200k keys were spread over
        // 524288 slots instead of 262144. Density is strictly better for lookups
        // as long as probe runs stay short, and with splitmix64 at 3/4 they do.
        if (self.used + 1) * 4 >= self.keys.len() * 3 {
            self.grow();
        }
        let home = Self::hash(key) & self.mask;
        let mut i = home;
        let mut first_tomb: Option<usize> = None;
        loop {
            match self.state[i] {
                SLOT_FULL => {
                    if self.keys[i] == key {
                        let prev = self.vals[i];
                        self.vals[i] = val;
                        return Ok(prev);
                    }
                }
                SLOT_EMPTY => break,
                _ => {
                    if first_tomb.is_none() {
                        first_tomb = Some(i);
                    }
                }
            }
            i = (i + 1) & self.mask;
            if i == home {
                break; // table full of tombstones and mismatches
            }
        }
        let target = first_tomb.unwrap_or(i);
        let was_empty = self.state[target] == SLOT_EMPTY;
        self.keys[target] = key;
        self.vals[target] = val;
        self.state[target] = SLOT_FULL;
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
            match self.state[i] {
                SLOT_FULL => {
                    if self.keys[i] == key {
                        let v = self.vals[i];
                        self.state[i] = SLOT_TOMB;
                        self.len -= 1;
                        return v;
                    }
                }
                SLOT_EMPTY => return EMPTY,
                _ => {}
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
        let karr = &self.keys[..];
        let varr = &self.vals[..];
        let sarr = &self.state[..];
        for i in 0..n {
            let key = keys[i];
            let mut j = Self::hash(key) & mask;
            out[i] = loop {
                match sarr[j] {
                    SLOT_FULL => {
                        if karr[j] == key {
                            break varr[j];
                        }
                    }
                    SLOT_EMPTY => break EMPTY,
                    _ => {}
                }
                j = (j + 1) & mask;
            };
        }
        n
    }

    fn grow(&mut self) {
        let old_keys = std::mem::take(&mut self.keys);
        let old_vals = std::mem::take(&mut self.vals);
        let old_state = std::mem::take(&mut self.state);
        let new_cap = old_keys.len() * 2;
        self.keys = vec![0; new_cap];
        self.vals = vec![0; new_cap];
        self.state = vec![SLOT_EMPTY; new_cap];
        self.mask = new_cap - 1;
        self.len = 0;
        self.used = 0;
        for i in 0..old_keys.len() {
            if old_state[i] == SLOT_FULL {
                // Reinsertion into a fresh table has no tombstones, so the
                // plain probe is all that is needed.
                let mut j = Self::hash(old_keys[i]) & self.mask;
                while self.state[j] != SLOT_EMPTY {
                    j = (j + 1) & self.mask;
                }
                self.keys[j] = old_keys[i];
                self.vals[j] = old_vals[i];
                self.state[j] = SLOT_FULL;
                self.len += 1;
                self.used += 1;
            }
        }
    }
}

/// The JNI surface. Compiled into the same cdylib the mod loads.
mod jni;
