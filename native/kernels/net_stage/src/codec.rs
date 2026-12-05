//! VarInt and packet encoding, written straight into the outgoing sink.
//!
//! # What this is, and what it sits next to
//!
//! [`crate::PacketSink`](super::net_stage) answers *where* the bytes live: one
//! buffer per connection, reused every tick. This module answers *how they are
//! written*: no intermediate `FriendlyByteBuf`, no second copy.
//!
//! The shape this replaces, once per packet:
//!
//! ```java
//! FriendlyByteBuf buf = new FriendlyByteBuf(Unpooled.buffer()); // allocation
//! buf.writeVarInt(id);
//! buf.writeBytes(body);                                         // copy
//! sink.write(buf);                                              // copy again
//! ```
//!
//! Three touches of the same bytes and one allocation that exists only to be
//! copied and dropped. Here the varint and the body are written at the sink's
//! cursor, once.
//!
//! # The two things that are easy to get wrong
//!
//! 1. **Negative numbers are five bytes.** Minecraft encodes the full 32-bit
//!    two's complement, so `-1` is `ff ff ff ff 0f`, not `ff` and not a
//!    one-byte `81`. Java gets this from `value >>>= 7`; Rust gets it from
//!    [`i32::to_le_bytes`]-free explicit `u32` casts. A signed shift in any
//!    language is an infinite loop, and a sign-magnitude shortcut is a
//!    silently corrupt stream.
//! 2. **A refusal must write nothing.** A half-written packet with a valid
//!    length prefix is not "a partial packet"; it is a desynchronised
//!    connection, and the client disconnects a minute later with a log entry
//!    that names nothing useful. So [`packet_len`] is checked before a single
//!    byte is written.
//!
//! # 1.16.5
//!
//! This is the 1.16.5 wire format, which is unchanged from 1.7 through 1.21:
//! VarInts are VarInts. What is *not* here is the packet id table, because that
//! is a per-version constant and belongs to whoever owns the version. This
//! module promises that whatever id it is handed is laid out correctly.
//!
//! # What has not run
//!
//! `cargo test` still has not run on this file. The logic is pinned instead by
//! `bench/packetsim.c`, which is a transliteration of exactly this code against
//! the same vectors, and by `bench/packet_parity.c`, which links the vendorable
//! C and re-checks the bytes. `scripts/verify-all.sh` reports the gap as
//! BLOCKED rather than passing it.

/// Number of bytes `v` occupies as a VarInt.
///
/// Always 1..=5: the whole `i32` range fits in five 7-bit groups.
pub fn varint_len(v: i32) -> usize {
    let mut u = v as u32;
    let mut n = 1;
    while u >= 0x80 {
        u >>= 7;
        n += 1;
    }
    n
}

/// Write `v` at `at` and return the new cursor.
///
/// The caller must have room for [`varint_len(v)`](varint_len) bytes. This
/// function deliberately does not bounds-check: its only caller checks first,
/// and a second check is one more branch on the hottest path in the network
/// code. It panics rather than writing out of bounds, because Rust indexing
/// does that anyway and `overflow-checks` is on in the release profile.
pub fn encode_varint(out: &mut [u8], at: usize, v: i32) -> usize {
    // The unsigned cast is the whole trap. `v >> 7` on a negative i32 shifts
    // the sign bit back in and the loop never terminates.
    let mut u = v as u32;
    let mut at = at;
    while u >= 0x80 {
        out[at] = (u & 0x7F) as u8 | 0x80;
        at += 1;
        u >>= 7;
    }
    out[at] = u as u8;
    at + 1
}

/// Why a packet could not be encoded.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EncodeError {
    /// `id` plus `body` does not fit between `start` and `capacity`.
    /// Nothing was written.
    TooBig {
        /// Bytes the packet needed in total.
        needed: usize,
        /// Bytes available from `start`.
        available: usize,
    },
}

/// Encode `id` then `body` into `out` starting at `start`.
///
/// All-or-nothing: on `Err`, not one byte of `out` has changed. Returns the
/// cursor after the packet, which is where the next packet starts.
///
/// `out` is the connection's staged buffer, so this writes into memory the
/// connection already owns. No allocation happens in this function, at any
/// size, for any input.
pub fn encode_packet(
    out: &mut [u8],
    start: usize,
    id: i32,
    body: &[u8],
) -> Result<usize, EncodeError> {
    let need = varint_len(id) + body.len();
    if start + need > out.len() {
        return Err(EncodeError::TooBig {
            needed: need,
            available: out.len().saturating_sub(start),
        });
    }
    let mut at = encode_varint(out, start, id);
    out[at..at + body.len()].copy_from_slice(body);
    at += body.len();
    Ok(at)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The VarInt boundaries. Every one of these is a case where a writer that
    /// is "obviously right" is wrong on exactly one side of the boundary.
    #[test]
    fn varint_boundaries() {
        let cases: &[(i32, &[u8])] = &[
            (0, &[0x00]),
            (1, &[0x01]),
            (127, &[0x7F]),
            (128, &[0x80, 0x01]),
            (255, &[0xFF, 0x01]),
            (16383, &[0xFF, 0x7F]),
            (16384, &[0x80, 0x80, 0x01]),
            (2097151, &[0xFF, 0xFF, 0x7F]),
            (i32::MAX, &[0xFF, 0xFF, 0xFF, 0xFF, 0x07]),
            // Five bytes. This is the one a sign-magnitude writer gets wrong
            // and the one a signed shift hangs on.
            (-1, &[0xFF, 0xFF, 0xFF, 0xFF, 0x0F]),
            (i32::MIN, &[0x80, 0x80, 0x80, 0x80, 0x08]),
        ];
        for (v, want) in cases {
            let mut out = [0u8; 16];
            let at = encode_varint(&mut out, 0, *v);
            assert_eq!(at, want.len(), "length for {v}");
            assert_eq!(&out[..at], *want, "bytes for {v}");
            assert_eq!(varint_len(*v), want.len(), "varint_len for {v}");
        }
    }

    #[test]
    fn a_packet_is_id_then_body() {
        let mut out = [0u8; 32];
        let at = encode_packet(&mut out, 0, 1, b"AB").unwrap();
        assert_eq!(&out[..at], &[0x01, b'A', b'B']);
    }

    #[test]
    fn a_two_byte_id_goes_first() {
        let mut out = [0u8; 32];
        let at = encode_packet(&mut out, 0, 300, &[]).unwrap();
        assert_eq!(&out[..at], &[0xAC, 0x02]);
    }

    #[test]
    fn packets_are_laid_back_to_back() {
        let mut out = [0u8; 32];
        let at = encode_packet(&mut out, 0, 1, b"A").unwrap();
        let at = encode_packet(&mut out, at, 2, b"B").unwrap();
        assert_eq!(&out[..at], &[0x01, b'A', 0x02, b'B']);
    }

    #[test]
    fn a_refusal_writes_nothing() {
        let mut out = [0xEEu8; 4];
        let err = encode_packet(&mut out, 0, 1, b"ABCD").unwrap_err();
        assert_eq!(
            err,
            EncodeError::TooBig {
                needed: 5,
                available: 4
            }
        );
        assert_eq!(out, [0xEEu8; 4], "a refused packet must not touch the buffer");
    }

    #[test]
    fn an_empty_body_is_still_a_packet() {
        let mut out = [0u8; 8];
        let at = encode_packet(&mut out, 0, 7, &[]).unwrap();
        assert_eq!(&out[..at], &[0x07]);
    }

    /// The negative case exists on its own because it is the one that hangs a
    /// naive implementation, and a hang in a test suite looks like "slow",
    /// not "broken", until someone notices the timeout.
    #[test]
    fn negative_ids_are_five_bytes_and_terminate() {
        let mut out = [0u8; 16];
        let at = encode_varint(&mut out, 0, -1);
        assert_eq!(at, 5);
        assert_eq!(&out[..5], &[0xFF, 0xFF, 0xFF, 0xFF, 0x0F]);
    }
}
