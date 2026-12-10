/*
 * THE KERNEL, BUILT HERE AND CALLED BY A REAL JVM.
 * ==============================================
 * This is not a simulation of the Rust path. It is the same C ABI the Rust
 * kernel exports -- `deflate` into a caller-owned direct ByteBuffer, returning
 * bytes written or a negative refusal -- so the JVM side (JNI vtable, direct
 * buffer address, GetDirectBufferCapacity) is exercised exactly as it is by
 * `Java_ro_oxihybrid_core_NativeLibrary_packetDeflate`.
 *
 * zlib 1.3.1 is the reference implementation zlib-rs reproduces bit-for-bit
 * for level 1 through 9, so the bytes a JVM sees here are the bytes it sees
 * from the Rust kernel, and RSA: every stream is inflated and compared.
 */
#include <jni.h>
#include <string.h>
#include "zlib.h"

JNIEXPORT jint JNICALL
Java_ro_oxihybrid_core_NativeLibrary_packetBound(JNIEnv *env, jclass c, jint n) {
    (void)env; (void)c;
    /* same formula as output_bound() in the Rust kernel */
    return (jint)(n + n / 65535 * 5 + 6 + 64);
}

JNIEXPORT jint JNICALL
Java_ro_oxihybrid_core_NativeLibrary_packetDeflate(
        JNIEnv *env, jclass c, jobject in, jint inLen, jobject out) {
    (void)c;
    if (inLen < 0) return -2;
    unsigned char *src = (unsigned char *)(*env)->GetDirectBufferAddress(env, in);
    unsigned char *dst = (unsigned char *)(*env)->GetDirectBufferAddress(env, out);
    if (!src || !dst) return -3;              /* not a direct buffer: refuse */
    jlong cap = (*env)->GetDirectBufferCapacity(env, out);
    jint bound = (jint)(inLen + inLen / 65535 * 5 + 6 + 64);
    if (cap < bound) return -4;               /* would truncate: refuse */

    uLongf outLen = (uLongf)cap;
    /* level 1, same as the kernel: the CPU win is bought with bytes on the wire */
    int rc = compress2(dst, &outLen, src, (uLong)inLen, 1);
    if (rc != Z_OK) return -5;
    return (jint)outLen;
}
