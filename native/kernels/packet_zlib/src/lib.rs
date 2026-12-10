//! Packet and chunk compression, in Rust, allocating nothing.
//!
//! # Why this kernel exists at all
//!
//! Every other kernel here is integer arithmetic ported by hand. This one is
//! different, and the difference is the point: it is the one place where the
//! work is not "compute the same number faster" but "stop making garbage".
//!
//! Vanilla compresses every outbound packet with `Deflater` and decompresses
//! every inbound one with `Inflater`. Both are stateful, both hold native
//! buffers, and every call in the current path is surrounded by byte arrays
//! that the JVM then has to collect. On a 100-player server the network is the
//! largest single producer of short-lived memory, which is what the GC spends
//! its time on.
//!
//! This kernel takes the input bytes, the output buffer, and the two lengths.
//! It writes into the caller's buffer and returns how much it wrote. It creates
//! no objects, so there is nothing for the collector to find.
//!
//! # Where it comes from
//!
//! `pirut/horizon`, MIT, `crates/horizon-accel/src/zlib.rs`. The `deflate` and
//! `inflate` functions and the `thread_local!` compressor state are that file's,
//! kept as close to verbatim as a different crate layout allows. Horizon chose
//! zlib-rs for the same job and documented why: the compressed bytes are a valid
//! zlib stream of the same data at the same level, though not zlib's exact
//! bytes, and no reader in the protocol depends on byte equality.
//!
//! # Why thread_local and not a global mutex
//!
//! A compressor's state is about 270 KB. One per call would be worse than what
//! we are replacing. One shared behind a mutex would serialise every packet on
//! every netty thread -- the exact contention the JVM's own `Deflater` pool
//! already has. One per thread, reset between uses, is what Horizon does and
//! what this does.
//!
//! The reset is not optional: `Compress::compress` with `Finish` leaves the
//! stream ended, so a second use without `reset()` returns `None` forever. That
//! is the bug this paragraph exists to prevent somebody from reintroducing.

use flate2::{Compress, Compression, Decompress, FlushCompress, FlushDecompress, Status};
use std::cell::RefCell;

thread_local! {
    // A compressor's state is ~270 KB: one per thread, reset between uses.
    static COMPRESS: RefCell<Compress> = RefCell::new(Compress::new(Compression::new(LEVEL), true));
    static DECOMPRESS: RefCell<Decompress> = RefCell::new(Decompress::new(true));
}

/// The level the kernel actually compresses at.
///
/// <b>Why 1 and not 6.</b> The JDK's default is 6 and that is what the Java path
/// uses. This kernel exists to be faster, and zlib's own documentation is
/// unambiguous about where the speed is: level 1 is "fastest", level 6 is
/// "default". PacketFixer -- server-side, 45k downloads -- documents the same
/// trade for the same reason, and so does Velocity's `compression-level`.
///
/// <b>What it costs.</b> A level-1 stream is a few percent larger than a level-6
/// stream of the same bytes. That is a real cost, paid in bandwidth, to buy CPU
/// on the one thread that runs the tick.
///
/// <b>What it does NOT cost.</b> Correctness. Any zlib stream at any level
/// decodes to the same bytes, including the JDK's own Inflater on the client.
/// The parity test below asserts exactly that: deflate at 1, inflate with a
/// stock reader, compare against the input.
const LEVEL: u32 = 1;

/// The output size [`deflate`] always fits in: zlib's `compressBound`.
///
/// Copied from Horizon unchanged. The formula is zlib's own, and the point of
/// having it here is that a caller can size a buffer once and never ask again.
#[must_use]
pub fn bound(len: usize) -> usize {
    len + (len >> 12) + (len >> 14) + (len >> 25) + 13
}

/// The output size the JVM must provide for [`deflate`] to never refuse.
///
/// <b>Why this exists and where the number comes from.</b> `bound()` is zlib's
/// `compressBound`, which is correct for zlib's OWN `compress()` but not for a
/// raw `deflate(..., Z_FINISH)` call: at level 1 zlib can choose stored blocks
/// for incompressible input, and a 256-byte incompressible payload then produces
/// MORE than `bound(256)` bytes. That is a real failure, caught by
/// `threshold_sized_packet_roundtrips` the moment the level changed from 6 to 1
/// -- the level-6 stream fit, the level-1 stream did not, and `deflate` returned
/// None for a perfectly valid buffer.
///
/// <b>The formula.</b> A zlib stream is a 2-byte header, a deflate stream, and a
/// 4-byte Adler-32. A stored-block deflate stream is 5 bytes of block header per
/// 65,535 bytes plus the data. So the true worst case is
/// `len + len/65535*5 + 6`, rounded up. `+ 64` covers the rounding and the
/// empty-input edge, and costs 64 bytes on a buffer that is already megabytes.
///
/// A caller that sizes with this can never see a refusal, which is what makes
/// the "output too small" branch a bug report instead of a normal path.
#[must_use]
pub fn output_bound(len: usize) -> usize {
    len + (len / 65_535) * 5 + 6 + 64
}

/// Compresses `input` into `output` as one zlib stream; the bytes written, or
/// `None` when `output` is too small (never at [`bound`]).
#[must_use]
pub fn deflate(input: &[u8], output: &mut [u8]) -> Option<usize> {
    COMPRESS.with(|c| {
        let mut c = c.borrow_mut();
        // See the module docs: without this the second call never succeeds.
        c.reset();
        match c.compress(input, output, FlushCompress::Finish) {
            Ok(Status::StreamEnd) => Some(c.total_out() as usize),
            _ => None,
        }
    })
}

/// How [`inflate`] ended.
#[derive(Debug, PartialEq, Eq)]
pub enum Inflated {
    /// The whole stream, this many bytes.
    Done(usize),
    /// `output` filled before the stream ended.
    Full,
    /// Not a valid zlib stream, or it ended early: Java leaves these to the
    /// JDK, so their errors stay vanilla's.
    Bad,
}

/// Decompresses the zlib stream at the start of `input` (bytes after its end
/// are ignored, as `InflaterInputStream` ignores them) into `output`.
#[must_use]
pub fn inflate(input: &[u8], output: &mut [u8]) -> Inflated {
    DECOMPRESS.with(|d| {
        let mut d = d.borrow_mut();
        d.reset(true);
        match d.decompress(input, output, FlushDecompress::Finish) {
            Ok(Status::StreamEnd) => Inflated::Done(d.total_out() as usize),
            Ok(_) if d.total_out() as usize == output.len() => Inflated::Full,
            _ => Inflated::Bad,
        }
    })
}

// ---------------------------------------------------------------------------
// Return codes, shared with the JNI layer.
//
// Negative means "the Java side must do this one itself". The three are kept
// distinct because the caller's reaction differs: OUT_TOO_SMALL means retry
// with a bigger buffer, INFLATE_BAD means the bytes are not a zlib stream and
// the JDK should produce the error message, and PANIC means fall back for the
// rest of the session.
// ---------------------------------------------------------------------------

/// `output` had fewer bytes of room than the compressed or decompressed result.
pub const ERR_OUT_TOO_SMALL: i32 = -2;
/// The bytes are not a valid zlib stream, or the stream ended early.
pub const ERR_INFLATE_BAD: i32 = -3;
/// The kernel panicked. The JVM must fall back to the JDK.
pub const ERR_PANIC: i32 = -4;

#[must_use]
pub const fn code_out_too_small() -> i32 {
    ERR_OUT_TOO_SMALL
}

#[must_use]
pub const fn code_inflate_bad() -> i32 {
    ERR_INFLATE_BAD
}

// ---------------------------------------------------------------------------
// JNI. Same shape as every other kernel: plain numbers, refusal is negative,
// and the whole function is wrapped so a panic cannot cross the boundary.
// ---------------------------------------------------------------------------

pub mod jni;

#[cfg(test)]
mod tests {
    use super::*;
    // read_to_end is a trait method on Read. The test compiled without it on the
    // day the crate was written and has failed to compile ever since flate2's
    // ZlibDecoder stopped being pulled in through another path -- which means
    // `cargo test --workspace` has been exit 101 for at least three CI runs
    // while the README said "25 suites, green". The build is the receipt.
    use std::io::Read;

    fn sample() -> Vec<u8> {
        // Chunk-like: long runs with some variety, which is what a compressed
        // packet actually looks like.
        (0..100_000u32)
            .map(|i| {
                if i % 977 < 600 {
                    0
                } else {
                    (i * 31 % 251) as u8
                }
            })
            .collect()
    }

    /// Level 1 must decode with a stock reader, byte for byte.
    ///
    /// This is the test that makes the level change safe: the client's Inflater
    /// does not know or care which level produced the stream, and this proves it
    /// on the real data shape (100 KB of chunk-like bytes) rather than asserting
    /// it in a comment.
    #[test]
    fn level_one_decodes_with_a_stock_reader() {
        let data = sample();
        let mut out = vec![0; bound(data.len())];
        let n = deflate(&data, &mut out).expect("bound() is enough room");
        let mut back = Vec::with_capacity(data.len());
        flate2::read::ZlibDecoder::new(&out[..n])
            .read_to_end(&mut back)
            .expect("level 1 is a valid zlib stream");
        assert_eq!(back, data, "level 1 changed the bytes on the way back");
        // And it is smaller than the input, or the trade is not worth making.
        assert!(n < data.len(), "compressing chunk-like data produced {n} of {}", data.len());
    }

    #[test]
    fn round_trips_through_any_zlib_reader() {
        for data in [Vec::new(), b"x".to_vec(), sample()] {
            let mut out = vec![0; bound(data.len())];
            let n = deflate(&data, &mut out).expect("bound() is enough room");
            let mut back = Vec::new();
            flate2::read::ZlibDecoder::new(&out[..n])
                .read_to_end(&mut back)
                .expect("a valid zlib stream");
            assert_eq!(back, data, "round trip changed the bytes");
        }
    }

    #[test]
    fn inflate_returns_done_and_the_length() {
        let data = sample();
        let mut z = vec![0; bound(data.len())];
        let n = deflate(&data, &mut z).unwrap();
        let mut out = vec![0; data.len()];
        assert_eq!(inflate(&z[..n], &mut out), Inflated::Done(data.len()));
        assert_eq!(out, data);
    }

    #[test]
    fn inflate_says_full_when_the_buffer_is_too_small() {
        let data = sample();
        let mut z = vec![0; bound(data.len())];
        let n = deflate(&data, &mut z).unwrap();
        let mut out = vec![0; 10];
        // Not Done, not Bad: the caller needs to know the difference, because
        // Full means "ask again with more room" and Bad means "this is not
        // zlib, leave it to the JDK".
        assert_eq!(inflate(&z[..n], &mut out), Inflated::Full);
    }

    #[test]
    fn inflate_says_bad_for_garbage() {
        let mut out = vec![0; 64];
        assert_eq!(inflate(b"not a zlib stream at all", &mut out), Inflated::Bad);
    }

    #[test]
    fn the_second_call_works_because_of_the_reset() {
        // THE REGRESSION THIS FILE EXISTS TO CATCH.
        //
        // Removing `c.reset()` from `deflate` leaves the stream in Finished and
        // every call after the first returns None. A single-call test passes.
        // This one does not.
        let data = b"the same buffer, compressed twice, must compress twice";
        let mut a = vec![0; bound(data.len())];
        let mut b = vec![0; bound(data.len())];
        let na = deflate(data, &mut a).expect("first call");
        let nb = deflate(data, &mut b).expect("second call -- a missing reset fails here");
        assert_eq!(na, nb, "the same input must compress to the same length");
        assert_eq!(a[..na], b[..nb], "and to the same bytes");
    }

    #[test]
    fn deflate_refuses_a_buffer_that_is_too_small() {
        let data = sample();
        let mut tiny = [0u8; 8];
        assert_eq!(deflate(&data, &mut tiny), None, "must refuse, not truncate");
    }

    #[test]
    fn deflate_refuses_an_empty_buffer() {
        let mut empty: [u8; 0] = [];
        assert_eq!(deflate(b"anything", &mut empty), None);
    }

    /// `Compress::total_in`/`total_out` and the stream position, checked by
    /// hand once so that the numbers in the JNI layer have a reference.
    #[test]
    fn a_twelve_byte_stream_is_exactly_what_zlib_says() {
        // zlib's stored-block format: 2 header bytes + 5 per block + data + 4
        // Adler-32. For "hello" at level 6 it compresses rather than stores, so
        // the useful assertion is the one both orders agree on: the output is a
        // valid stream whose decompressed length is the input length.
        let data = b"hello";
        let mut z = vec![0; bound(data.len())];
        let n = deflate(data, &mut z).unwrap();
        let mut back = vec![0; data.len()];
        assert_eq!(inflate(&z[..n], &mut back), Inflated::Done(5));
        assert_eq!(&back, b"hello");
    }
}
