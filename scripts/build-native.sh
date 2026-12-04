#!/usr/bin/env bash
# Build the native kernels. Fails loudly if the toolchain is missing instead of
# producing a jar that silently runs pure Java.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v cargo >/dev/null 2>&1; then
    echo "error: cargo not found." >&2
    echo "  install: curl https://sh.rustup.rs -sSf | sh   (Rust 1.88 or newer)" >&2
    echo "  then:    rustup toolchain install 1.88" >&2
    echo "  This script will not install it for you: piping a downloaded script" >&2
    echo "  into a shell is exactly what the project's safety rules forbid." >&2
    exit 1
fi

required="1.88"
have="$(rustc --version | awk '{print $2}')"
if [ "$(printf '%s\n%s\n' "$required" "$have" | sort -V | head -1)" != "$required" ]; then
    echo "error: rustc $have is older than the required $required" >&2
    exit 1
fi

echo "==> cargo build --release"
cargo build --release --manifest-path native/Cargo.toml

echo "==> cargo test"
cargo test --manifest-path native/Cargo.toml --all-targets

echo "==> cargo clippy"
if command -v cargo-clippy >/dev/null 2>&1; then
    cargo clippy --manifest-path native/Cargo.toml --all-targets -- -D warnings
else
    echo "    clippy component not installed, skipped (install: rustup component add clippy)"
fi

echo "==> artifacts"
ls -la native/target/release/*.so native/target/release/*.dylib native/target/release/*.dll 2>/dev/null || \
    echo "    no shared library produced; check crate-type in the kernel Cargo.toml"
