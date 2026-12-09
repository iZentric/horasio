//! What the server talks to.
//!
//! # Why this file exists, and why it is the most important one in the project
//!
//! Every kernel built so far is written *for Java*. `net_stage` takes a JNI
//! handle, `entity_cull` takes a `double[]` from the JVM, `spatial_hash`
//! returns an `int` for Java to read. They work, and they will keep working,
//! but they have a shape that assumes the thing on the other side is Java
//! forever.
//!
//! That is the mistake the owner caught. Choosing Arclight as the foundation
//! would be like writing Go because it is easier than Rust: it works today, and
//! every year after bends the project further from where it was going. The
//! kernels must not be shaped around a host we intend to leave.
//!
//! So this trait is the line. Everything below it (packets, culling, collision,
//! chunks) is Rust and knows nothing about anyone. Everything above it is a
//! *host*: today a Java server calling across JNI, later a Rust server calling
//! directly. The kernel never learns which one it is talking to.
//!
//! # The cost of getting this wrong
//!
//! If the kernels stay JNI-shaped, moving to a Rust server later means
//! rewriting them. If they are shaped like this, moving means writing a second
//! `Host` and deleting the JNI shim. Same kernels, same tests, same numbers.
//! That is the difference between a project that can grow into Rust and one
//! that has to be thrown away and rebuilt.

use std::fmt;

/// How a kernel asks its host to do something, and what the host says back.
///
/// Deliberately tiny. Every method here is something a kernel genuinely cannot
/// do for itself: allocate a handle, get the current tick, find out whether a
/// player is still connected. Anything a kernel *can* do alone stays in the
/// kernel, because every method added to this trait is a method the next host
/// has to implement.
pub trait Host: fmt::Debug {
    /// A number that identifies this tick, and never repeats.
    ///
    /// Kernels use it to notice that the world moved: the cull result from tick
    /// 41 is stale in tick 42. It is not a clock. It never goes backwards and
    /// it never returns to an old value, which is the only guarantee needed.
    fn tick(&self) -> u64;

    /// Whether a player is still connected.
    ///
    /// `net_stage` writes into a per-player buffer. If the player dropped
    /// between the packet being built and the packet being flushed, the write
    /// must be abandoned rather than delivered to whoever took their slot.
    /// This is the check that prevents that, and it belongs to the host
    /// because only the host knows who is connected.
    fn is_connected(&self, player: u64) -> bool;

    /// Hand a finished buffer back for sending.
    ///
    /// `Ok(())` means the host took ownership. `Err` means it did not, and the
    /// kernel keeps the buffer and can try again next tick. A host that returns
    /// `Ok` and then drops the bytes is the one failure this trait cannot
    /// detect, so it is written down here as the contract: take it or say no.
    fn send(&mut self, player: u64, bytes: &[u8]) -> Result<(), SendError>;

    /// Whether a player can currently see the given position.
    ///
    /// This is the frustum test. It lives on the host rather than in the kernel
    /// because the view frustum is per-player state the host already has, and
    /// copying it across the boundary every tick would cost more than the
    /// culling saves.
    fn can_see(&self, player: u64, x: f64, y: f64, z: f64) -> bool;
}

/// Why a send did not happen.
///
/// Three cases, and the kernel treats them differently. A `Full` buffer is
/// retried next tick. A `Gone` player is dropped silently. An `Unavailable`
/// host means something is badly wrong and the kernel should stop trying to
/// send anything at all until it recovers, otherwise it burns a tick rebuilding
/// buffers nobody will ever read.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SendError {
    /// The host has no room right now. Try again.
    Full,
    /// The player is gone. Do not retry.
    Gone,
    /// The host cannot send at all. Stop building.
    Unavailable,
}

impl fmt::Display for SendError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SendError::Full => f.write_str("host buffer full"),
            SendError::Gone => f.write_str("player disconnected"),
            SendError::Unavailable => f.write_str("host cannot send"),
        }
    }
}

impl std::error::Error for SendError {}

/// A host that does nothing, for tests and for the pure-Java fallback.
///
/// When the server has no Rust at all -- or when a test wants a kernel without
/// standing up a JVM -- this is what the kernel talks to. It accepts every
/// send and forgets it. The kernel cannot tell the difference, which is the
/// proof that the trait is the only coupling.
#[derive(Debug, Default)]
pub struct NullHost {
    tick: u64,
}

impl NullHost {
    #[must_use]
    pub fn new() -> Self {
        Self { tick: 0 }
    }

    /// Advance the tick. A test that wants to watch a kernel invalidate its
    /// cache calls this; nothing else does.
    pub fn advance(&mut self) {
        self.tick += 1;
    }
}

impl Host for NullHost {
    fn tick(&self) -> u64 {
        self.tick
    }

    fn is_connected(&self, _player: u64) -> bool {
        true
    }

    fn send(&mut self, _player: u64, _bytes: &[u8]) -> Result<(), SendError> {
        Ok(())
    }

    fn can_see(&self, _player: u64, _x: f64, _y: f64, _z: f64) -> bool {
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn null_host_accepts_everything() {
        let mut host = NullHost::new();
        assert_eq!(host.send(7, b"abc"), Ok(()));
        assert!(host.is_connected(7));
        assert!(host.can_see(7, 0.0, 0.0, 0.0));
    }

    #[test]
    fn null_host_tick_only_moves_forward() {
        let mut host = NullHost::new();
        let first = host.tick();
        host.advance();
        assert!(host.tick() > first);
    }

    #[test]
    fn send_errors_are_distinguishable() {
        // The kernel reacts differently to each, so they must not collapse
        // into one "it failed".
        assert_ne!(SendError::Full, SendError::Gone);
        assert_ne!(SendError::Gone, SendError::Unavailable);
        assert_eq!(SendError::Full.to_string(), "host buffer full");
    }
}
