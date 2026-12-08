//! The ported function, as a library.
//!
//! fast-anything's generated crate has a `lib.rs` that adds a JSON entry point
//! on top of `port.rs`. That glue needs serde, and it is only useful to the
//! tool's own replay harness. What has to exist for a human and for `cargo
//! test` is much smaller: the function, and the tests that pin its bits.
//!
//! The C original this replaces is in `port.rs`, above the port itself.

pub mod port;

pub use port::warm_loop;
