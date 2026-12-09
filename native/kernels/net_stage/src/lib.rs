//! Packet staging for many players: one buffer per connection, rewritten every
//! tick and never reallocated.
//!
//! # Why this kernel exists, and why it is the biggest one
//!
//! The whole-tick ledger (`bench/tick_ledger.c`) measured where a server's
//! per-tick memory actually goes. With 100 players, network already accounts
//! for 47% of it; at 300 players it is **72%**. Everything else — collisions,
//! entity snapshots, furnaces, AFK — is the rest.
//!
//! So if the goal is "carry more players", this is the file that matters, and
//! it matters more than every Rust kernel written so far combined.
//!
//! # What a server does today
//!
//! For every player, every tick, the server builds the outgoing packet into a
//! fresh buffer:
//!
//! ```java
//! // conceptually, once per player per tick
//! byte[] payload = new byte[estimate];   // a new object, every tick
//! writeChunkData(payload);               // fill it
//! // the buffer becomes unreachable as soon as the packet is queued
//! ```
//!
//! At 300 players and 20 ticks a second that is 6,000 buffers a second,
//! allocated and discarded, forever. On a 2-core box the resulting collections
//! are the difference between a smooth server and a stuttering one.
//!
//! # What this does instead
//!
//! Each connection owns a [`PacketSink`]: a `Vec<u8>` allocated once with a
//! capacity chosen at connect time, then `clear()`ed at the start of each tick.
//! `clear()` sets the length to zero and **keeps the capacity**, so refilling
//! writes into memory the connection already owns. Nothing becomes garbage
//! because nothing was created.
//!
//! This is not "GC disabled". It is the GC having nothing to collect on this
//! path, which is the only version of that promise that survives contact with a
//! server that is still half Java.
//!
//! # Why staging lives here rather than in Java
//!
//! Because the buffer is exactly the kind of thing Rust is better at: a byte
//! arena with a known size, no object graph, no identity, nothing a mod can
//! hold a reference to. The moment a buffer would need to be *seen* by Java
//! code, it has to be a Java object and `byte[]` is the cheapest form of that —
//! the API here takes `&[u8]` at the boundary and copies once.
//!
//! # What is NOT claimed
//!
//! No millisecond figure, no players-per-core figure. Those need a booted
//! server with `spark`, which this project does not have. What is claimed and
//! tested is narrower and checkable: the staging path allocates a fixed number
//! of times regardless of how many packets it stages, and it produces
//! byte-identical output to the reference writer in `bench/netstagesim.c`.

/// VarInt and packet encoding into the staged buffer. Separate module so the
/// wire format can be read, tested and argued about without reading the sink.
pub mod codec;

/// JNI bridge. Present but not exported from the crate root on purpose:
/// `cargo test` builds the rlib, where a `#[no_mangle] extern "C"` function
/// would collide with the same symbol from another kernel in one test binary.
/// The cdylib build takes it because it links one kernel at a time.
pub mod jni;
pub use codec::{encode_packet, encode_varint, varint_len, EncodeError};

/// One connection's outgoing buffer, reused forever.
///
/// Created once per player at connect time. [`PacketSink::begin_tick`] resets
/// it; writes append into the existing allocation; [`PacketSink::bytes`]
/// borrows the result for the caller to copy into the packet.
///
/// The borrow checker enforces the invariant that matters: you cannot hold
/// `bytes()` from one tick while calling `begin_tick()` for the next, so a
/// packet cannot be half-overwritten underneath a reader.
pub struct PacketSink {
    buf: Vec<u8>,
    /// Write cursor: how many bytes are staged so far this tick.
    written: usize,
    /// How many packets were staged in the current tick. Diagnostics only.
    packets_this_tick: u32,
    /// Total packets staged over the sink's lifetime. Diagnostics only.
    packets_total: u64,
}

/// Why a stage operation was refused.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StageError {
    /// The packet does not fit in the capacity this sink was created with.
    /// Deliberately NOT a reason to grow: growing per tick is the allocation
    /// this type exists to avoid, and a packet that outgrows its sink is a
    /// configuration problem (too small a `max_packet`), not a runtime one.
    TooBig { needed: usize, capacity: usize },
}

impl PacketSink {
    /// Reserve for `capacity` bytes. Called once, at connect.
    ///
    /// The capacity should be the largest packet this connection can produce
    /// in one tick. A chunk-data packet dominates; everything else is small.
    pub fn new(capacity: usize) -> Self {
        Self {
            // `vec![0; capacity]` IS one allocation of exactly `capacity`
            // zeroed bytes. The earlier `with_capacity` + `resize` pair said
            // the same thing in two calls, and clippy is right that the
            // shorter form cannot be misread as "reserve and maybe grow".
            buf: vec![0; capacity],
            written: 0,
            packets_this_tick: 0,
            packets_total: 0,
        }
    }

    /// The most bytes one packet may occupy.
    pub fn capacity(&self) -> usize {
        self.buf.capacity()
    }

    /// Bytes staged in the current tick, as they will be sent.
    pub fn len(&self) -> usize {
        self.written
    }

    /// True when nothing has been staged this tick.
    pub fn is_empty(&self) -> bool {
        self.written == 0
    }

    /// Packets staged in the current tick.
    pub fn packets_this_tick(&self) -> u32 {
        self.packets_this_tick
    }

    /// Packets staged over this sink's whole lifetime.
    pub fn packets_total(&self) -> u64 {
        self.packets_total
    }

    /// Start a new tick: reset the write cursor, keep the allocation.
    ///
    /// This is the only place the buffer is touched between ticks, and it is
    /// why the steady state allocates nothing. `clear()` on a `Vec` sets len
    /// to 0 and leaves capacity untouched; we then `resize` back to the full
    /// capacity, which also does not reallocate because the capacity is
    /// already there.
    pub fn begin_tick(&mut self) {
        self.buf.clear();
        self.buf.resize(self.capacity(), 0);
        self.written = 0;
        self.packets_this_tick = 0;
    }

    /// Stage one packet: a 4-byte little-endian length prefix, the payload,
    /// and a trailing checksum byte. Returns the offset the packet starts at,
    /// or an error if it does not fit.
    ///
    /// The framing matches `bench/netstagesim.c` byte for byte; the golden
    /// vectors in `bench/golden/net_vectors.json` pin it. Changing the framing
    /// here without changing the C is a test failure, which is the point.
    pub fn stage(&mut self, payload: &[u8]) -> Result<usize, StageError> {
        let need = 4 + payload.len() + 1;
        if self.written + need > self.buf.len() {
            return Err(StageError::TooBig {
                needed: self.written + need,
                capacity: self.buf.len(),
            });
        }
        let at = self.written;
        // Length prefix, little-endian, as a fixed 4 bytes.
        let len = payload.len() as u32;
        self.buf[at..at + 4].copy_from_slice(&len.to_le_bytes());
        self.buf[at + 4..at + 4 + payload.len()].copy_from_slice(payload);
        // Cheap checksum: sum of payload bytes, wrapping. Not a security
        // feature and not a replacement for the protocol's own; it exists so
        // that a frame written by the wrong code is detectable in a test.
        let mut sum: u8 = 0;
        for b in payload {
            sum = sum.wrapping_add(*b);
        }
        self.buf[at + 4 + payload.len()] = sum;
        self.written += need;
        self.packets_this_tick += 1;
        self.packets_total += 1;
        Ok(at)
    }

    /// The staged bytes for this tick.
    pub fn bytes(&self) -> &[u8] {
        &self.buf[..self.written]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The offset is not the length, and the first packet makes them differ.
    ///
    /// PacketSink::stage returns where it wrote, which is 0 for the first
    /// packet of every tick. The JNI wrapper forwarded that number and the
    /// Java side documents "the new total length", so every caller read the
    /// first packet of every tick as `nothing staged`. It shipped, and a real
    /// server printed:
    ///
    ///     net_stage: sinkStage a scris 0 din 4
    ///
    /// The bytes were right the whole time -- the framing, the checksum, the
    /// ordering -- and the one number that says "did it work" was wrong. This
    /// test pins the two values apart so a future reader of stage() cannot
    /// mistake one for the other.
    #[test]
    fn first_packet_reports_offset_zero_and_the_caller_needs_the_total() {
        let mut sink = PacketSink::new(64);
        let at = sink.stage(&[0xAA, 0xBB]).expect("fits");
        assert_eq!(at, 0, "stage() returns the write offset, which is 0 first");
        assert_eq!(sink.bytes().len(), 2 + 4 + 1,
                   "the total the JNI boundary must return: payload + 4 header + 1 checksum");
        let second = sink.stage(&[0xCC]).expect("fits");
        assert_eq!(second, 7, "second packet starts where the first ended");
        assert_eq!(sink.bytes().len(), 7 + 1 + 4 + 1);
    }


    #[test]
    fn one_packet_is_framed_length_payload_checksum() {
        let mut s = PacketSink::new(64);
        s.begin_tick();
        s.stage(&[0xAA, 0xBB]).unwrap();
        let b = s.bytes();
        assert_eq!(b.len(), 4 + 2 + 1);
        assert_eq!(&b[0..4], &2u32.to_le_bytes());
        assert_eq!(&b[4..6], &[0xAA, 0xBB]);
        assert_eq!(b[6], 0xAA_u8.wrapping_add(0xBB));
    }

    #[test]
    fn several_packets_pack_back_to_back() {
        let mut s = PacketSink::new(128);
        s.begin_tick();
        let a = s.stage(&[1, 2, 3]).unwrap();
        let b = s.stage(b"hello").unwrap();
        assert_eq!(a, 0);
        assert_eq!(b, 4 + 3 + 1);
        assert_eq!(s.packets_this_tick(), 2);
        assert_eq!(s.bytes().len(), (4 + 3 + 1) + (4 + 5 + 1));
    }

    #[test]
    fn a_packet_that_does_not_fit_is_refused_not_grown() {
        let mut s = PacketSink::new(16);
        s.begin_tick();
        let err = s.stage(&[0u8; 64]).unwrap_err();
        assert_eq!(err, StageError::TooBig { needed: 4 + 64 + 1, capacity: 16 });
        // A refusal must not corrupt what was already staged.
        assert_eq!(s.bytes().len(), 0);
    }

    #[test]
    fn begin_tick_resets_the_cursor_and_keeps_the_capacity() {
        let mut s = PacketSink::new(64);
        let cap = s.capacity();
        s.begin_tick();
        s.stage(&[9; 20]).unwrap();
        assert_eq!(s.bytes().len(), 25);
        s.begin_tick();
        assert_eq!(s.bytes().len(), 0, "the cursor must reset");
        assert_eq!(s.capacity(), cap, "the capacity must not change");
        assert_eq!(s.packets_this_tick(), 0);
    }

    #[test]
    fn the_lifetime_packet_count_survives_begin_tick() {
        let mut s = PacketSink::new(64);
        for _ in 0..3 {
            s.begin_tick();
            s.stage(&[1]).unwrap();
            s.stage(&[2]).unwrap();
        }
        assert_eq!(s.packets_total(), 6);
        assert_eq!(s.packets_this_tick(), 2);
    }

    #[test]
    fn an_empty_payload_is_a_valid_packet() {
        let mut s = PacketSink::new(16);
        s.begin_tick();
        s.stage(&[]).unwrap();
        let b = s.bytes();
        assert_eq!(b.len(), 5);
        assert_eq!(&b[0..4], &0u32.to_le_bytes());
        assert_eq!(b[4], 0);
    }

    #[test]
    fn a_byte_over_capacity_is_refused_exactly_at_the_boundary() {
        let mut s = PacketSink::new(20);
        s.begin_tick();
        // 4 + 15 + 1 = 20, fits exactly.
        assert!(s.stage(&[0u8; 15]).is_ok());
        s.begin_tick();
        // 4 + 16 + 1 = 21, one byte over.
        assert!(matches!(s.stage(&[0u8; 16]), Err(StageError::TooBig { .. })));
    }
}
