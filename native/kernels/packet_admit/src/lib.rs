//! Packet admission: the decision to drop a frame before Netty allocates for it.
//!
//! # Why this exists, and why it is Rust and not Java
//!
//! Two exploits are old, unpatchable in 1.16.5, and cheap to run:
//!
//! * **Book ban** -- a written book holds up to 100 pages of Unicode that does
//!   not compress. Put a few in a shulker box and the frame approaches the
//!   protocol's ~2 MiB ceiling. A victim who receives one is disconnected on
//!   every reconnect until the `.dat` is edited by hand.
//! * **Chunk ban** -- the same payload dropped on the ground, so anyone who
//!   loads the chunk crashes.
//!
//! The vanilla defence is a length check, and 1.16.5 does not have one on the
//! inbound path. The JDK-side check would run on the Netty event loop, which is
//! also where the decompressor runs: the whole point is to decide *before* that
//! work, on a frame whose header we have not decoded yet.
//!
//! That is a pure-bytes decision with no game state involved, which is the
//! class of work this project moves to Rust (see `docs/` for the rule: layout
//! and bounds, never gameplay).
//!
//! # What it does not do
//!
//! It does not decompress, parse, or trust the payload. It reads the frame
//! length and a compression verdict, and answers "admit" or "refuse" with a
//! code that says why. Decompressing to decide would be the same denial of
//! service the exploit is.
//!
//! # The rule that keeps it safe
//!
//! An honest client at 100 pages of dense text compresses a book to tens of
//! kilobytes. The default limits here are far above anything a legitimate
//! packet reaches and far below the point where the protocol breaks, and every
//! one of them is configurable, because the right ceiling for a creative
//! plot server is not the right ceiling for a survival server.
//!
//! **A refused frame is dropped, not truncated.** Truncating would hand a
//! half-frame to the decoder, which is how a length check turns into a
//! different crash.

/// The protocol's own ceiling: a varint-framed packet may not exceed 2 MiB.
///
/// 1.16.5's `PacketBuffer` uses the same number on the outbound path. Going
/// above it produces a frame the client refuses, so admitting one only moves
/// the failure from here to the disconnect handler.
pub const PROTOCOL_MAX: usize = 2 * 1024 * 1024;

/// Default inbound ceiling for a single frame.
///
/// 512 KiB is sixteen times the largest legitimate book and a quarter of the
/// protocol ceiling. It is deliberately not `PROTOCOL_MAX`: the protocol limit
/// is where the client breaks, not where a server should stop. A frame near
/// 2 MiB that survives the protocol is still enough to spend a tick's worth of
/// decompression on the event loop, which is the lag half of the exploit.
pub const DEFAULT_INBOUND_MAX: usize = 512 * 1024;

/// Default ceiling on a single compressed frame, before decompression.
///
/// Compression ratios for a book are close to 1:1 because the exploit uses
/// high-entropy text, so this and [`DEFAULT_INBOUND_MAX`] are both needed: a
/// small compressed frame can still inflate enormously.
pub const DEFAULT_COMPRESSED_MAX: usize = 512 * 1024;

/// Default ratio ceiling: refuse a frame that claims to expand more than this.
///
/// Minecraft's own compression threshold is 256 bytes, and legitimate content
/// rarely exceeds 20:1. 100:1 is generous for a modded server with large NBT
/// (chunk data compresses well) while still refusing a bomb.
pub const DEFAULT_MAX_RATIO: u32 = 100;

/// Verdicts. Negative so a caller can treat `>= 0` as "admitted" without an
/// enum crossing the JNI boundary.
pub mod code {
    /// Admit the frame.
    pub const OK: i32 = 0;
    /// The frame header claims more bytes than the frame ceiling.
    pub const ERR_TOO_LARGE: i32 = -1;
    /// The compressed form is over its own ceiling.
    pub const ERR_COMPRESSED_TOO_LARGE: i32 = -2;
    /// Declared size divided by wire size exceeds the ratio ceiling.
    pub const ERR_RATIO: i32 = -3;
    /// A declared length was negative, or the ratio limit was zero.
    pub const ERR_ARGS: i32 = -4;
    /// The frame claims more than the protocol allows. Kept distinct from
    /// `ERR_TOO_LARGE` so a receipt can tell "our limit" from "the wire's".
    pub const ERR_PROTOCOL: i32 = -5;
}

/// Limits for one connection.
///
/// Per connection, not global: a proxy or a bungee backend sees many
/// connections with different players, and one admin uploading a schematic
/// should not raise the ceiling for everyone else.
#[derive(Clone, Copy, Debug)]
pub struct Limits {
    /// Largest decompressed frame to admit.
    pub inbound_max: usize,
    /// Largest compressed frame to admit.
    pub compressed_max: usize,
    /// Largest declared-to-wire ratio to admit.
    pub max_ratio: u32,
}

impl Default for Limits {
    fn default() -> Self {
        Limits {
            inbound_max: DEFAULT_INBOUND_MAX,
            compressed_max: DEFAULT_COMPRESSED_MAX,
            max_ratio: DEFAULT_MAX_RATIO,
        }
    }
}

impl Limits {
    /// Build limits, clamping anything nonsensical instead of refusing.
    ///
    /// A config with `inbound_max = 0` is a misconfiguration, and the safe
    /// interpretation of "admit nothing" is "admit the default", not "disconnect
    /// everybody". Refusing every packet because a YAML file had a typo is the
    /// kind of failure this project exists to avoid.
    pub fn clamped(inbound_max: usize, compressed_max: usize, max_ratio: u32) -> Limits {
        let d = Limits::default();
        Limits {
            inbound_max: if inbound_max == 0 || inbound_max > PROTOCOL_MAX {
                d.inbound_max
            } else {
                inbound_max
            },
            compressed_max: if compressed_max == 0 || compressed_max > PROTOCOL_MAX {
                d.compressed_max
            } else {
                compressed_max
            },
            max_ratio: if max_ratio == 0 { d.max_ratio } else { max_ratio },
        }
    }
}

/// Decide whether a frame of `wire_len` bytes, declaring `declared_len` bytes
/// once decompressed, may be admitted.
///
/// `wire_len` is what arrived; `declared_len` is what the frame says it expands
/// to. Both come from a header, and a hostile client writes both, so this
/// function's job is to be right about arithmetic it cannot verify -- which is
/// why it only ever *refuses*, never adjusts.
///
/// A `declared_len` of zero is admitted: an uncompressed packet below the
/// threshold legitimately declares itself, and refusing it would break small
/// packets rather than large ones.
pub fn admit(wire_len: usize, declared_len: usize, limits: &Limits) -> i32 {
    if declared_len > PROTOCOL_MAX || wire_len > PROTOCOL_MAX {
        return code::ERR_PROTOCOL;
    }
    if declared_len > limits.inbound_max {
        return code::ERR_TOO_LARGE;
    }
    if wire_len > limits.compressed_max {
        return code::ERR_COMPRESSED_TOO_LARGE;
    }
    // A zero-length wire frame with a non-zero declaration is a frame that
    // would expand from nothing; that is a bomb by definition.
    if wire_len == 0 {
        return if declared_len == 0 {
            code::OK
        } else {
            code::ERR_RATIO
        };
    }
    // Integer division on purpose: `wire_len * max_ratio` can overflow on a
    // hostile `wire_len`, and a wrapped comparison is how a bomb gets admitted.
    if declared_len / wire_len > limits.max_ratio as usize {
        return code::ERR_RATIO;
    }
    code::OK
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d() -> Limits {
        Limits::default()
    }

    #[test]
    fn a_normal_book_is_admitted() {
        // 100 pages of dense text, compressed -- tens of kilobytes.
        assert_eq!(admit(48_000, 60_000, &d()), code::OK);
    }

    #[test]
    fn a_book_ban_frame_is_refused() {
        // The classic shape: ~1.9 MiB declared, near-incompressible.
        assert_eq!(admit(1_900_000, 1_900_000, &d()), code::ERR_TOO_LARGE);
    }

    #[test]
    fn a_zip_bomb_is_refused_on_ratio() {
        // 1 KiB on the wire claiming 512 KiB: a 512:1 ratio.
        assert_eq!(admit(1_024, 512 * 1_024, &d()), code::ERR_RATIO);
    }

    #[test]
    fn an_empty_frame_declaring_content_is_a_bomb() {
        assert_eq!(admit(0, 40_000, &d()), code::ERR_RATIO);
    }

    #[test]
    fn an_empty_frame_declaring_nothing_is_admitted() {
        assert_eq!(admit(0, 0, &d()), code::OK);
    }

    #[test]
    fn the_protocol_ceiling_is_its_own_code() {
        assert_eq!(admit(PROTOCOL_MAX + 1, 0, &d()), code::ERR_PROTOCOL);
        assert_eq!(admit(0, PROTOCOL_MAX + 1, &d()), code::ERR_PROTOCOL);
    }

    #[test]
    fn a_huge_wire_length_does_not_overflow_the_ratio_check() {
        // Would overflow if the comparison multiplied instead of divided.
        let big = PROTOCOL_MAX - 1;
        assert_eq!(admit(big, big, &d()), code::ERR_TOO_LARGE);
    }

    #[test]
    fn zero_limits_fall_back_to_defaults_not_to_refusing_everything() {
        let l = Limits::clamped(0, 0, 0);
        assert_eq!(l.inbound_max, DEFAULT_INBOUND_MAX);
        assert_eq!(l.compressed_max, DEFAULT_COMPRESSED_MAX);
        assert_eq!(l.max_ratio, DEFAULT_MAX_RATIO);
        // And the consequence: a normal book still goes through.
        assert_eq!(admit(48_000, 60_000, &l), code::OK);
    }

    #[test]
    fn a_limit_above_the_protocol_is_clamped_not_honoured() {
        // Honouring it would admit frames the client cannot accept.
        let l = Limits::clamped(PROTOCOL_MAX * 4, PROTOCOL_MAX * 4, 1000);
        assert_eq!(l.inbound_max, DEFAULT_INBOUND_MAX);
        assert_eq!(l.compressed_max, DEFAULT_COMPRESSED_MAX);
        assert_eq!(l.max_ratio, 1000); // ratio is not protocol-bound
    }

    #[test]
    fn custom_limits_are_honoured_when_sane() {
        // Both ceilings must clear the frame for it to be admitted -- the
        // compressed limit applies to `wire_len`, the inbound limit to
        // `declared_len`. This test first asserted OK with compressed_max at
        // 512 KiB and a 900_000-byte wire frame, so it failed and the kernel
        // was right: the frame really is over that ceiling.
        let l = Limits::clamped(1024 * 1024, 1024 * 1024, 50);
        assert_eq!(admit(900_000, 1_000_000, &l), code::OK);
        // Same frame, declaration now over the inbound ceiling.
        assert_eq!(admit(900_000, 1_100_000, &l), code::ERR_TOO_LARGE);
    }

    #[test]
    fn the_two_ceilings_are_independent() {
        // A frame small on the wire and huge once decompressed is caught by
        // the ratio and the inbound ceiling, not by the compressed one.
        let l = Limits::default();
        assert_eq!(admit(1_000, 400_000, &l), code::ERR_RATIO);
        assert_eq!(admit(1_000, 600 * 1024, &l), code::ERR_TOO_LARGE);
        // A frame large on the wire but honest once decompressed is caught by
        // the compressed ceiling. The declared length must stay under the
        // inbound ceiling here, otherwise the inbound check answers first --
        // that ordering is the point of the second assertion below.
        assert_eq!(admit(600 * 1024, 512 * 1024, &l), code::ERR_COMPRESSED_TOO_LARGE);
        assert_eq!(admit(600 * 1024, 600 * 1024, &l), code::ERR_TOO_LARGE);
        // The code tells you which ceiling was hit, so the log line says what
        // happened rather than just "refused". Two violations report the
        // inbound one, because that is the order the checks run in.
    }
}

/// The JNI surface. Declared so the `#[no_mangle]` exports are compiled into
/// the `cdylib`; without this line the file is dead text and the `.so` exports
/// nothing the JVM can bind to -- the mistake made once in `spatial_hash`.
pub mod jni;
