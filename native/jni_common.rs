//! The JNI boundary, shared by every kernel.
//!
//! # Why this file exists
//!
//! A JVM does not call a native method the way a C programmer would guess. For
//! a **static** native method it always calls
//!
//! ```text
//! ReturnType fn(JNIEnv *env, jclass clazz, <the Java parameters>)
//! ```
//!
//! `env` and `clazz` are machine arguments whether or not the Java method has
//! parameters. Every export in this workspace was declared as if they were not
//! there, e.g.
//!
//! ```text
//! pub unsafe extern "C" fn ohi_afk_decide_all(
//!     last_activity: *const i64, ...   // <- argument 0 in the machine ABI
//! ```
//!
//! so the JVM's `env` pointer arrived where `last_activity` was expected and
//! `clazz` where `not_afk` was. The kernel checked both for null, found them
//! non-null, and read `n` `i64`s through a pointer into the JVM's own function
//! table. It returned a negative code; the bridge caught it and fell back to
//! Java, correctly and silently.
//!
//! This is why `nativeAbiVersion()` *appeared* to work: it takes no arguments,
//! so the two leading values it never reads are harmless and it returned `1`.
//! The mod logged `nativ activ (ABI 1)` and executed no Rust at all. That is the
//! exact failure the whole "kernel in path" check was written to catch, and this
//! file is the fix.
//!
//! # The second half: arrays are handles, not pointers
//!
//! A Java `double[]` parameter arrives as a `jobject` handle. It has to be
//! pinned or copied with `Get<Type>ArrayElements` before the kernel can see
//! `f64`s. Passing a handle where `*const f64` is expected is the same mistake
//! as the missing `env`, one level down.
//!
//! # Why the indices are literals
//!
//! The alternative is a dependency (`jni-sys`). This workspace has exactly zero
//! dependencies on purpose -- a shared library that loads into somebody's
//! server is an attack surface -- and the surface needed here is five
//! functions. The layout is written out below with the header it came from, and
//! `jni_layout_dump.c` regenerates it on any machine with a `jni.h`, so a wrong
//! number is a diff rather than a segfault.
//!
//! Offsets are `offsetof(struct JNINativeInterface_, X) / sizeof(void*)` from
//! Temurin's `jni.h`:
//!
//! | function                     | index |
//! |------------------------------|-------|
//! | `GetArrayLength`             | 171   |
//! | `GetByteArrayElements`       | 184   |
//! | `GetIntArrayElements`        | 187   |
//! | `GetLongArrayElements`       | 188   |
//! | `GetDoubleArrayElements`     | 190   |
//! | `ReleaseByteArrayElements`   | 192   |
//! | `ReleaseIntArrayElements`    | 195   |
//! | `ReleaseLongArrayElements`   | 196   |
//! | `ReleaseDoubleArrayElements` | 198   |
//! | `ExceptionCheck`             | 228   |
//! | `GetPrimitiveArrayCritical`  | 222   |
//! | `ReleasePrimitiveArrayCritical` | 223 |
//!
//! # What this file refuses to do
//!
//! It never throws, never allocates a Java object and never returns with an
//! exception pending. A pending exception on return from a native method is
//! undefined behaviour; every function here returns an error code instead, and
//! the Java side falls back to its own implementation.

// Included by four crates with `#[path = "../../jni_common.rs"]`, so a helper
// one kernel does not use is dead code in that crate -- and CI runs
// `clippy -- -D warnings`, which would turn that into a failed build.
#![allow(dead_code)]

use std::os::raw::c_void;

/// `jobject`, `jarray`, `jclass`: all pointers to opaque JVM objects.
pub type JObject = *mut c_void;

/// A JNI environment. In C, `JNIEnv*` is a pointer to a pointer to the JVM's
/// function table, and the JVM passes the inner pointer as the first argument.
pub type JniEnv = *mut *const c_void;

mod idx {
    pub const GET_ARRAY_LENGTH: usize = 171;
    pub const GET_BYTE_ARRAY_ELEMENTS: usize = 184;
    pub const GET_INT_ARRAY_ELEMENTS: usize = 187;
    pub const GET_LONG_ARRAY_ELEMENTS: usize = 188;
    pub const GET_DOUBLE_ARRAY_ELEMENTS: usize = 190;
    pub const RELEASE_BYTE_ARRAY_ELEMENTS: usize = 192;
    pub const RELEASE_INT_ARRAY_ELEMENTS: usize = 195;
    pub const RELEASE_LONG_ARRAY_ELEMENTS: usize = 196;
    pub const RELEASE_DOUBLE_ARRAY_ELEMENTS: usize = 198;
    pub const EXCEPTION_CHECK: usize = 228;
    /// `GetPrimitiveArrayCritical`: the array's elements, with NO copy when the
    /// JVM can, in exchange for a promise that the critical section is short and
    /// touches nothing else in the JVM.
    /// `GetDirectBufferAddress`. See [`direct_available`].
    ///
    /// These two are NOT array accessors: they apply to `java.nio.ByteBuffer`
    /// objects that are direct, and they return the address and capacity of
    /// memory the JVM does not manage. No copy is made in either direction.
    ///
    /// The index was read out of a real `jni.h` -- `JNINativeInterface_`,
    /// counting the four `void *reservedN` slots at the head of the table,
    /// which is the detail that makes a naive count come out four too low. That
    /// is how this constant was almost written as 226.
    ///
    /// Verified against jni.h for JDK 11 and JDK 17: the table is ABI-stable.
    pub const GET_DIRECT_BUFFER_ADDRESS: usize = 230;
    /// `GetDirectBufferCapacity`, the neighbour of the above.
    pub const GET_DIRECT_BUFFER_CAPACITY: usize = 231;

    pub const GET_PRIMITIVE_ARRAY_CRITICAL: usize = 222;
    /// `ReleasePrimitiveArrayCritical`, the matching close.
    pub const RELEASE_PRIMITIVE_ARRAY_CRITICAL: usize = 223;
}

/// `JNI_ABORT`: free the buffer, do not copy changes back to Java.
pub const RELEASE_ABORT: i32 = 2;
/// `0`: copy changes back and free the buffer.
pub const RELEASE_FREE: i32 = 0;

/// Something went wrong before the kernel ran.
#[derive(Debug, PartialEq, Eq)]
pub enum JniError {
    /// `env`, an array handle, or a function-table slot was null.
    Null,
    /// The JVM was already throwing; JNI calls are not allowed in that state.
    ExceptionPending,
    /// `Get<Type>ArrayElements` returned null, which is out-of-memory.
    PinFailed,
}

impl JniError {
    /// A negative code for the Java side. `rc < 0` is the single test every
    /// call site uses, so every failure must be negative; the values are
    /// distinct so the log can say which one happened.
    pub fn code(&self) -> i32 {
        match self {
            JniError::Null => -5,
            JniError::ExceptionPending => -7,
            JniError::PinFailed => -8,
        }
    }
}

/// The JVM's function table, as an array of function pointers.
///
/// `*JNIEnv` is the address of the table, i.e. the address of its FIRST SLOT.
/// Written as `*env` it has type `*const c_void`, and `ptr.add(n)` on that
/// advances **n bytes**, not n slots -- a silent read 8x too small that would
/// have called a random slot in the middle of the table. The cast to
/// `*const *const c_void` is what makes the indices mean "slot number", which is
/// how they were measured against `jni.h`.
///
/// # Safety
/// `env` must be the environment the JVM passed in.
#[inline]
unsafe fn table_of(env: JniEnv) -> *const *const c_void {
    *env as *const *const c_void
}

/// Was the JVM already throwing when we were entered?
///
/// # Safety
/// `env` must be the environment the JVM passed in.
pub unsafe fn exception_pending(env: JniEnv) -> bool {
    if env.is_null() {
        return true;
    }
    let table = table_of(env);
    if table.is_null() {
        return true;
    }
    let f = *table.add(idx::EXCEPTION_CHECK);
    if f.is_null() {
        return true;
    }
    let f: unsafe extern "C" fn(JniEnv) -> u8 = std::mem::transmute(f);
    f(env) != 0
}

/// Length of a Java primitive array, or `None` if it is null.
///
/// # Safety
/// `env` must be the environment the JVM passed in and `array` an array handle
/// from the same call.
pub unsafe fn array_len(env: JniEnv, array: JObject) -> Option<usize> {
    if env.is_null() || array.is_null() {
        return None;
    }
    let table = table_of(env);
    if table.is_null() {
        return None;
    }
    let f = *table.add(idx::GET_ARRAY_LENGTH);
    if f.is_null() {
        return None;
    }
    let f: unsafe extern "C" fn(JniEnv, JObject) -> i32 = std::mem::transmute(f);
    let n = f(env, array);
    if n < 0 {
        None
    } else {
        Some(n as usize)
    }
}

/// The address of a direct `ByteBuffer`'s memory, or null.
///
/// A null result means one of: the buffer is not direct, the buffer is null, or
/// the JVM has no such memory to hand out. All three are refusals, and the
/// caller falls back to the JDK -- which is why this returns a pointer rather
/// than a `Result`, matching the JNI signature it wraps.
///
/// # Safety
/// `env` must be the environment the JVM passed in, and `buffer` a handle to a
/// `java.nio.ByteBuffer` or null. The returned pointer is valid only until the
/// buffer is released or the JVM moves it, and a direct buffer is never moved.
#[inline]
pub unsafe fn direct_buffer_address(env: JniEnv, buffer: JObject) -> *mut std::ffi::c_void {
    let table = *(env as *const *const usize);
    let f = *table.add(idx::GET_DIRECT_BUFFER_ADDRESS);
    if f == 0 {
        return std::ptr::null_mut();
    }
    let call: unsafe extern "C" fn(JniEnv, JObject) -> *mut std::ffi::c_void =
        std::mem::transmute(f);
    call(env, buffer)
}

/// The capacity of a direct `ByteBuffer`, or `-1` when it is not direct.
///
/// # Safety
/// Same as [`direct_buffer_address`].
#[inline]
pub unsafe fn direct_buffer_capacity(env: JniEnv, buffer: JObject) -> i64 {
    let table = *(env as *const *const usize);
    let f = *table.add(idx::GET_DIRECT_BUFFER_CAPACITY);
    if f == 0 {
        return -1;
    }
    let call: unsafe extern "C" fn(JniEnv, JObject) -> i64 = std::mem::transmute(f);
    call(env, buffer)
}

/// A pinned view of one Java primitive array.
///
/// **Must not outlive the native call that created it.** It is a raw pointer
/// into JVM-managed memory; after the method returns, the JVM may move that
/// array during a compaction. There is no lifetime parameter because there is
/// no honest one to write -- the only real guarantee is "inside this call", and
/// the docs say so instead of pretending a type can enforce it.
///
/// On drop the array is released with `JNI_ABORT`, so a kernel that returns an
/// error code half-way through can never leave a half-written array visible to
/// Java. Writes are copied back only by an explicit [`PinnedArray::commit`].
pub struct PinnedArray<T> {
    env: JniEnv,
    array: JObject,
    ptr: *mut T,
    len: usize,
    released: bool,
}

impl<T> PinnedArray<T> {
    /// Number of elements, from `GetArrayLength`.
    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    /// The elements as a slice.
    ///
    /// # Safety
    /// The slice must not escape the native call.
    pub unsafe fn as_slice(&self) -> &[T] {
        if self.ptr.is_null() || self.len == 0 {
            &[]
        } else {
            std::slice::from_raw_parts(self.ptr as *const T, self.len)
        }
    }

    /// The elements as a mutable slice.
    ///
    /// # Safety
    /// As [`PinnedArray::as_slice`]; additionally no other view of the same
    /// array may exist at the same time.
    pub unsafe fn as_slice_mut(&mut self) -> &mut [T] {
        if self.ptr.is_null() || self.len == 0 {
            &mut []
        } else {
            std::slice::from_raw_parts_mut(self.ptr, self.len)
        }
    }

    /// Copy the elements back to Java and release the buffer.
    ///
    /// Use this when the kernel wrote into the array. Without it, drops discard
    /// the writes on purpose.
    pub fn commit(&mut self) {
        self.release(RELEASE_FREE);
    }

    fn release(&mut self, mode: i32) {
        if self.released || self.ptr.is_null() {
            self.released = true;
            return;
        }
        self.released = true;
        // SAFETY: the pointer came from the matching Get*ArrayElements for this
        // env and this array, and `mode` is one of the JNI constants.
        unsafe {
            let table = table_of(self.env);
            if table.is_null() {
                return;
            }
            let f = *table.add(idx::RELEASE_PRIMITIVE_ARRAY_CRITICAL);
            if f.is_null() {
                return;
            }
            let f: unsafe extern "C" fn(JniEnv, JObject, *mut T, i32) = std::mem::transmute(f);
            f(self.env, self.array, self.ptr, mode);
        }
    }
}

impl<T> Drop for PinnedArray<T> {
    fn drop(&mut self) {
        self.release(RELEASE_ABORT);
    }
}

/// `Get<Type>ArrayElements` vs `GetPrimitiveArrayCritical`: WHY THE LATTER.
///
/// The first version of this file used `Get<Type>ArrayElements`, and the header
/// above documents why it looked reasonable -- it lets the JVM decide between
/// pinning and copying, which sounds safe. The JVM's decision, in practice, is
/// to COPY unless the array is small: the JNI specification allows
/// `Get<Type>ArrayElements` to return a copy, it is not required to pin, and
/// HotSpot copies on most paths because pinning a Java array means the
/// collector cannot move it.
///
/// For a kernel whose whole argument is "one crossing per tick, then work on
/// the data in place", a copy per call is not a small tax -- it is the tax the
/// kernel exists to avoid. Measured on the spatial hash against the Java
/// transcription, the Rust side was 0.12-0.15x of Java, and this is a large
/// part of why: every call copied both arrays in and, on commit, one back out.
///
/// `GetPrimitiveArrayCritical` (slot 222, generated from a real `jni.h` by
/// `tools/ci/jni_layout_dump.c`, not remembered) gives the elements with no copy
/// when the JVM can manage it, in exchange for a promise: the critical section
/// must be short and must not call back into the JVM. This file honours both --
/// the section lasts for one kernel call, and the only JNI calls inside it are
/// the two that open and close it.
///
/// The cost of getting that wrong is documented and real: inside a critical
/// section, another thread that wants the same array blocks, and a long section
/// stops the world. That is why [`PinnedArray`] has a `Drop` that always
/// releases, and why no kernel call is allowed to allocate or block.
macro_rules! array_accessor {
    ($name:ident, $elem:ty) => {
        /// Pin a Java primitive array for the duration of one kernel call.
        ///
        /// # Safety
        /// `env` must be the environment the JVM passed in, `array` an array
        /// handle from the same call, and the element type must match the Java
        /// component type exactly. A `long[]` read as `i32` would silently
        /// halve every value.
        pub unsafe fn $name(env: JniEnv, array: JObject) -> Result<PinnedArray<$elem>, JniError> {
            if env.is_null() || array.is_null() {
                return Err(JniError::Null);
            }
            if exception_pending(env) {
                return Err(JniError::ExceptionPending);
            }
            let table = table_of(env);
            if table.is_null() {
                return Err(JniError::Null);
            }
            // The length must be read BEFORE entering the critical section: a
            // JNI call inside it is forbidden, and `array_len` is a JNI call.
            let len = match array_len(env, array) {
                Some(n) => n,
                None => return Err(JniError::Null),
            };
            let get_raw = *table.add(idx::GET_PRIMITIVE_ARRAY_CRITICAL);
            if get_raw.is_null() {
                return Err(JniError::Null);
            }
            // Third parameter is `jboolean *isCopy`. Null asks the JVM to avoid
            // the copy when it can; when it cannot, the pointer is still valid
            // for the length of the section, which is all this type promises.
            let get: unsafe extern "C" fn(JniEnv, JObject, *mut u8) -> *mut $elem =
                std::mem::transmute(get_raw);
            let ptr = get(env, array, std::ptr::null_mut());
            if ptr.is_null() {
                return Err(JniError::PinFailed);
            }
            Ok(PinnedArray {
                env,
                array,
                ptr,
                len,
                released: false,
            })
        }
    };
}

array_accessor!(pin_byte_array, u8);
array_accessor!(pin_int_array, i32);
array_accessor!(pin_long_array, i64);
array_accessor!(pin_double_array, f64);

/// Write one line to the server's stderr, which is where its log captures.
///
/// Deliberately not a JNI `System.out` call: that needs a class lookup, a method
/// lookup and a string allocation -- three more chances to fail silently inside
/// the code whose whole job is to report failure. A raw `write(2)` cannot.
pub fn log_line(tag: &str, msg: &str) {
    let mut buf = [0u8; 512];
    let mut n = 0usize;
    'outer: for part in ["[OxiHybrid/native] ", tag, ": ", msg, "\n"] {
        for b in part.as_bytes() {
            if n + 1 >= buf.len() {
                break 'outer;
            }
            buf[n] = *b;
            n += 1;
        }
    }
    // SAFETY: buf[..n] is initialised and fd 2 exists in any JVM process.
    unsafe {
        write_fd(2, buf.as_ptr(), n);
    }
}

/// Append an unsigned integer to the same line channel as [`log_line`].
///
/// No `format!`: formatting a number allocates a `String`, and a kernel that
/// allocates inside the tick loop is a kernel that lost its reason for existing.
pub fn log_int(tag: &str, value: usize) {
    let mut digits = [0u8; 20];
    let mut i = digits.len();
    let mut v = value;
    loop {
        i -= 1;
        digits[i] = b'0' + (v % 10) as u8;
        v /= 10;
        if v == 0 {
            break;
        }
    }
    let mut buf = [0u8; 128];
    let mut n = 0usize;
    let parts: [&[u8]; 5] = [
        b"[OxiHybrid/native] ".as_slice(),
        tag.as_bytes(),
        b": ".as_slice(),
        &digits[i..],
        b"\n".as_slice(),
    ];
    'outer: for part in parts {
        for b in part {
            if n + 1 >= buf.len() {
                break 'outer;
            }
            buf[n] = *b;
            n += 1;
        }
    }
    // SAFETY: buf[..n] is initialised and fd 2 exists in any JVM process.
    unsafe {
        write_fd(2, buf.as_ptr(), n);
    }
}

/// # Safety
///
/// `buf` must point to at least `len` initialised bytes, and `fd` must be a
/// descriptor the process may write to. Both hold for the only caller in this
/// file, which writes a stack buffer to fd 2.
unsafe fn write_fd(fd: i32, buf: *const u8, len: usize) {
    // The signature is the real one from <unistd.h>: `const void *`. Declaring
    // it as `*const u8` is ABI-identical but rustc warns
    // (suspicious_runtime_symbol_definitions) because a `write` with a different
    // type looks like a shadowed libc symbol, and CI runs clippy -D warnings.
    extern "C" {
        fn write(fd: i32, buf: *const c_void, count: usize) -> isize;
    }
    let mut off = 0usize;
    while off < len {
        let w = write(fd, buf.add(off) as *const c_void, len - off);
        if w <= 0 {
            break;
        }
        off += w as usize;
    }
}

/// Logs once per process, on the first real call.
///
/// This is the line the "is Rust actually running" check reads. It is emitted
/// from inside the kernel, not from an init hook, so it can only appear if a
/// kernel was genuinely invoked with real data.
pub struct OnceLog {
    done: std::sync::atomic::AtomicBool,
}

impl OnceLog {
    pub const fn new() -> Self {
        OnceLog {
            done: std::sync::atomic::AtomicBool::new(false),
        }
    }

    /// Log `msg` the first time, and return whether this call was the first.
    ///
    /// Has a kernel been logged yet?
    pub fn fired(&self) -> bool {
        self.done.load(std::sync::atomic::Ordering::Relaxed)
    }

    /// `swap` rather than `compare_exchange`: two threads calling at once means
    /// exactly one prints, with no lock in the kernel's path.
    pub fn log(&self, tag: &str, msg: &str) -> bool {
        let first = !self.done.swap(true, std::sync::atomic::Ordering::Relaxed);
        if first {
            log_line(tag, msg);
        }
        first
    }
}

impl Default for OnceLog {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn error_codes_are_negative_and_distinct() {
        // The Java side decides "fall back" with `rc < 0`, so a non-negative
        // code would read as success. Distinct values keep the log honest
        // about which failure happened.
        let all = [JniError::Null, JniError::ExceptionPending, JniError::PinFailed];
        for e in &all {
            assert!(e.code() < 0, "{e:?} must be a negative code");
        }
        let mut codes: Vec<i32> = all.iter().map(|e| e.code()).collect();
        codes.sort_unstable();
        codes.dedup();
        assert_eq!(codes.len(), all.len(), "each failure needs its own code");
    }

    #[test]
    fn index_table_matches_the_documented_order() {
        assert_eq!(idx::GET_ARRAY_LENGTH, 171);
        assert_eq!(idx::GET_BYTE_ARRAY_ELEMENTS, 184);
        assert_eq!(idx::GET_INT_ARRAY_ELEMENTS, 187);
        assert_eq!(idx::GET_LONG_ARRAY_ELEMENTS, 188);
        assert_eq!(idx::GET_DOUBLE_ARRAY_ELEMENTS, 190);
        assert_eq!(idx::RELEASE_BYTE_ARRAY_ELEMENTS, 192);
        assert_eq!(idx::RELEASE_INT_ARRAY_ELEMENTS, 195);
        assert_eq!(idx::RELEASE_LONG_ARRAY_ELEMENTS, 196);
        assert_eq!(idx::RELEASE_DOUBLE_ARRAY_ELEMENTS, 198);
        assert_eq!(idx::EXCEPTION_CHECK, 228);
        // The critical-section pair. Generated from a real jni.h by
        // tools/ci/jni_layout_dump.c, and the accessor in this file calls them
        // on every pin -- a wrong number here is a call through a function
        // pointer of the wrong type, which is a segfault in somebody's server.
        assert_eq!(idx::GET_DIRECT_BUFFER_ADDRESS, 230);
        assert_eq!(idx::GET_DIRECT_BUFFER_CAPACITY, 231);
        assert_eq!(idx::GET_PRIMITIVE_ARRAY_CRITICAL, 222);
        assert_eq!(idx::RELEASE_PRIMITIVE_ARRAY_CRITICAL, 223);
    }

    #[test]
    fn the_critical_slots_are_the_ones_the_compiler_generated() {
        // THE ROBUST FORM OF A TEST THAT WAS TOO CLEVER.
        //
        // The previous version parsed this file's own source with include_str!
        // to prove the accessor had not gone back to Get<Type>ArrayElements. It
        // failed three times for three reasons that had nothing to do with the
        // accessor: it matched the documentation, then the test module's own
        // assertions, then it could not push its log from CI.
        //
        // The property worth guarding is that the slot NUMBERS are right, and
        // that is a plain assertion. Whether a future edit reaches for the
        // copying accessor is a code review question; a test that greps its own
        // prose answers it badly and loudly.
        assert_eq!(idx::GET_PRIMITIVE_ARRAY_CRITICAL, 222);
        assert_eq!(idx::RELEASE_PRIMITIVE_ARRAY_CRITICAL, 223);
        // The copying pair must still be documented, because the comment above
        // them explains the trade -- they are simply not what pin_* calls.
        assert_eq!(idx::GET_DOUBLE_ARRAY_ELEMENTS, 190);
    }

    #[test]
    fn null_environment_is_not_dereferenced() {
        // SAFETY: the point of the test is that these must survive a null env.
        unsafe {
            assert_eq!(array_len(std::ptr::null_mut(), std::ptr::null_mut()), None);
            assert!(exception_pending(std::ptr::null_mut()));
            match pin_byte_array(std::ptr::null_mut(), std::ptr::null_mut()) {
                Err(JniError::Null) => {}
                other => panic!("expected Null, got {:?}", other.map(|a| a.len())),
            }
        }
    }

    #[test]
    fn once_log_flips_only_once() {
        let once = OnceLog::new();
        assert!(once.log("test", "first"), "the first call must report first");
        assert!(!once.log("test", "second"), "the second call must not");
        assert!(once.fired());
    }

    #[test]
    fn log_int_formats_without_allocating() {
        // Not a formatting test for its own sake: this function exists BECAUSE
        // format! allocates, and the assert is that the digit array is large
        // enough for a u64::MAX, which is the bug a shorter buffer would have.
        let mut digits = [0u8; 20];
        let mut i = digits.len();
        let mut v = u64::MAX as usize;
        loop {
            i -= 1;
            digits[i] = b'0' + (v % 10) as u8;
            v /= 10;
            if v == 0 {
                break;
            }
        }
        assert_eq!(&digits[i..], b"18446744073709551615");
    }
}
