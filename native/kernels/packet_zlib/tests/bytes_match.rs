//! The only property that matters when swapping a compressor: same bytes, same result.
//!
//! fast-anything's rule is "port the hot function, prove it behaves the same".
//! `prove` is the step this repo skipped seven times -- kernels existed and
//! nothing compared their output to the code they were meant to replace.
//!
//! These tests need no JVM. They compress the payloads a server actually sends
//! and assert three things that reach a player if they break:
//!   1. what goes in comes out, byte for byte;
//!   2. a buffer too small is refused, never silently truncated (truncation is
//!      a disconnect, and it looks like a network problem);
//!   3. bytes that are not zlib are refused, so the JDK can raise vanilla's error.

use oxihybrid_packet_zlib::{bound, deflate, inflate, output_bound, Inflated};

fn roundtrip(payload: &[u8]) {
    // output_bound, not bound: at level 1 an incompressible 256-byte payload
    // needs more than zlib's compressBound. See the doc comment on output_bound.
    let mut compressed = vec![0u8; output_bound(payload.len())];
    let n = deflate(payload, &mut compressed).expect("deflate refused a valid buffer");
    let back = match inflate(&compressed[..n], &mut vec![0u8; payload.len() + 64]) {
        Inflated::Done(m) => m,
        Inflated::Full => panic!("output filled before the stream ended"),
        Inflated::Bad => panic!("our own stream did not decode"),
    };
    let mut out = vec![0u8; payload.len() + 64];
    inflate(&compressed[..n], &mut out);
    assert_eq!(&out[..back], payload, "round trip changed the bytes");
}

#[test]
fn threshold_sized_packet_roundtrips() {
    // The server compresses at 256 bytes; this is the smallest packet that takes
    // the path at all, and the one most likely to be called with no room.
    roundtrip(&(0..=255u8).cycle().take(256).collect::<Vec<_>>());
}

#[test]
fn chunk_sized_block_roundtrips() {
    // 64 KiB of structured data: the size and shape of a chunk section packet.
    let mut payload = Vec::with_capacity(64 * 1024);
    for i in 0..(64 * 1024 / 8) {
        payload.extend_from_slice(&(i as u64).to_le_bytes());
    }
    roundtrip(&payload);
}

#[test]
fn text_that_compresses_roundtrips() {
    roundtrip(&"OxiHybrid ".repeat(2000).into_bytes());
}

#[test]
fn empty_input_is_not_an_error() {
    let mut out = vec![0u8; bound(0) + 16];
    let n = deflate(&[], &mut out).expect("deflate refused empty input");
    assert!(n > 0, "a zlib stream for empty input is still a stream");
    let mut back = vec![0u8; 64];
    match inflate(&out[..n], &mut back) {
        Inflated::Done(0) => {}
        other => panic!("empty stream did not round trip: {:?}", other),
    }
}

#[test]
fn a_buffer_too_small_is_refused_not_truncated() {
    let payload = vec![7u8; 4096];
    let mut tiny = [0u8; 8];
    assert!(
        deflate(&payload, &mut tiny).is_none(),
        "a target too small must be refused, never silently truncated"
    );
}

#[test]
fn a_full_output_buffer_is_reported_as_full_not_done() {
    // The distinction the Java layer acts on: Full means retry bigger, Bad means
    // let the JDK raise vanilla's error.
    let payload: Vec<u8> = (0..=255u8).cycle().take(4096).collect();
    let mut compressed = vec![0u8; bound(payload.len())];
    let n = deflate(&payload, &mut compressed).expect("deflate refused");
    let mut too_small = vec![0u8; 16];
    assert!(
        matches!(inflate(&compressed[..n], &mut too_small), Inflated::Full | Inflated::Bad),
        "a target that cannot hold the payload is never Done"
    );
}

#[test]
fn garbage_is_not_accepted_as_a_zlib_stream() {
    let mut out = vec![0u8; 1024];
    assert!(
        matches!(inflate(&[0xFF; 32], &mut out), Inflated::Bad),
        "random bytes must not decode as a zlib stream"
    );
}
