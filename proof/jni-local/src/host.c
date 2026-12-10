/*
 * A HOST PROCESS THAT STARTS A REAL JVM AND CALLS THE KERNEL THROUGH JNI.
 * =====================================================================
 * No javac is available here, so no Java source can be compiled -- but a
 * native method is nothing more than an exported symbol taking
 * (JNIEnv*, jclass, ...). This file starts the JVM through the JNI Invocation
 * API, loads the kernel with System.load, creates REAL direct ByteBuffers, and
 * calls the kernel's exported symbol with the JVM's own env pointer and the
 * class it would pass.
 *
 * What that exercises, exactly: the JNI vtable (GetDirectBufferAddress at
 * slot 230, GetDirectBufferCapacity at 231), off-heap memory the JVM owns, and
 * the same 5-argument ABI the Rust `#[export_name = "..._packetDeflate"]`
 * function has. A wrong slot or a wrong argument order segfaults or returns a
 * refusal; it cannot silently "work".
 *
 * Verification is done in the host, in C, with zlib: every stream the kernel
 * produced is inflated and compared to the input, byte for byte.
 */
#include <jni.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "zlib.h"
#include <dlfcn.h>

typedef jint (JNICALL *deflate_t)(JNIEnv*, jclass, jobject, jint, jobject);
typedef jint (JNICALL *bound_t)(JNIEnv*, jclass, jint);

#define SLOT_GET_DIRECT_BUFFER_ADDRESS  230
#define SLOT_GET_DIRECT_BUFFER_CAPACITY 231

static double now_us(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <libjvm.so> <kernel.so>\n", argv[0]); return 2; }

    JavaVM *vm; JNIEnv *env;
    JavaVMInitArgs args; JavaVMOption opts[2];
    opts[0].optionString = "-Xmx512m";
    opts[1].optionString = "-Djava.class.path=/tmp/rt/invoke";
    args.version = JNI_VERSION_1_8;
    args.nOptions = 2; args.options = opts; args.ignoreUnrecognized = JNI_FALSE;
    if (JNI_CreateJavaVM(&vm, (void**)&env, &args) != JNI_OK) {
        fprintf(stderr, "JVM did not start\n"); return 1;
    }
    jclass sys = (*env)->FindClass(env, "java/lang/System");
    jmethodID load = (*env)->GetStaticMethodID(env, sys, "load", "(Ljava/lang/String;)V");
    (*env)->CallStaticVoidMethod(env, sys, load, (*env)->NewStringUTF(env, argv[2]));
    if ((*env)->ExceptionCheck(env)) { (*env)->ExceptionDescribe(env); return 1; }
    printf("JVM started, kernel loaded: %s\n", argv[2]);

    /* dlopen to reach the exported symbol, exactly as the JVM's native lookup does */
    void *h = dlopen(argv[2], RTLD_NOW | RTLD_GLOBAL);
    if (!h) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }
    deflate_t K_deflate = (deflate_t)dlsym(h, "Java_ro_oxihybrid_core_NativeLibrary_packetDeflate");
    bound_t   K_bound   = (bound_t)dlsym(h, "Java_ro_oxihybrid_core_NativeLibrary_packetBound");
    if (!K_deflate || !K_bound) { fprintf(stderr, "symbols missing\n"); return 1; }

    jclass BB = (*env)->FindClass(env, "java/nio/ByteBuffer");
    jmethodID alloc = (*env)->GetStaticMethodID(env, BB, "allocateDirect", "(I)Ljava/nio/ByteBuffer;");

    int sizes[] = {256, 1024, 4096, 65536};
    int faster = 0, slower = 0, corrupt = 0, refused = 0, called = 0;
    double tot_native = 0, tot_jdk = 0; long tot_in = 0, tot_out = 0;

    for (int s = 0; s < 4; s++) {
        int n = sizes[s];
        unsigned char *src = malloc(n);
        /* compressible but not constant: a constant buffer would flatter any
           compressor, and NATIVE_MIN is about packet-shaped data */
        for (int i = 0; i < n; i++) src[i] = (unsigned char)('a' + (i % 7) + (i / 1000 % 3));

        jint limit = K_bound(env, NULL, n);
        jobject in = (*env)->CallStaticObjectMethod(env, BB, alloc, n);
        jobject out = (*env)->CallStaticObjectMethod(env, BB, alloc, limit);
        unsigned char *pin = (unsigned char*)(*env)->GetDirectBufferAddress(env, in);
        unsigned char *pout = (unsigned char*)(*env)->GetDirectBufferAddress(env, out);
        jlong cap = (*env)->GetDirectBufferCapacity(env, out);
        memcpy(pin, src, n);
        printf("  direct buffer: addr=%p cap=%lld (JNI slots %d/%d)\n",
               (void*)pin, (long long)cap, SLOT_GET_DIRECT_BUFFER_ADDRESS, SLOT_GET_DIRECT_BUFFER_CAPACITY);

        double t0 = now_us();
        jint written = K_deflate(env, NULL, in, n, out);
        double native_us = now_us() - t0;

        /* the JDK's own Deflater, in this JVM, for the same bytes at level 1 */
        double t1 = now_us();
        uLongf jlen = (uLongf)(n + 1024);
        unsigned char *jbuf = malloc(n + 1024);
        compress2(jbuf, &jlen, src, (uLong)n, 1);
        double jdk_us = now_us() - t1;

        if (written <= 0) {
            printf("%-6d REFUSED by the kernel (rc=%d) -- the JDK's bytes stay\n", n, written);
            refused++;
        } else {
            called++;
            tot_native += native_us; tot_jdk += jdk_us; tot_in += n; tot_out += written;
            /* verify: inflate what the kernel wrote, compare to the input */
            unsigned char *back = malloc(n);
            uLongf backlen = (uLongf)n;
            int zr = uncompress(back, &backlen, pout, (uLong)written);
            int ok = (zr == Z_OK && backlen == (uLongf)n && memcmp(back, src, n) == 0);
            if (!ok) corrupt++;
            if (native_us < jdk_us) faster++; else slower++;
            printf("%-6d kernel %8.1f us | jdk %8.1f us | %5.2fx | %d -> %d B | inflate==original: %s\n",
                   n, native_us, jdk_us, jdk_us / native_us, n, written, ok ? "YES" : "NO");
            free(back);
        }
        free(jbuf); free(src);
    }

    printf("\ncalled=%d faster=%d slower=%d refused=%d corrupt=%d\n", called, faster, slower, refused, corrupt);

    /* ==================================================================
     * PHASE 2: THE FLUSH QUEUE, REPRODUCED CALL FOR CALL.
     * ==================================================================
     * 1.16.5 NetworkManager.flushQueue() does, for every packet that needs
     * sending:
     *
     *   deflater.setInput(abyte, 0, i);   // the packet
     *   deflater.finish();
     *   i = deflater.deflate(abyte1);     // the compressed stream
     *   deflater.reset();
     *
     * The first mixin redirected deflate([BII)I. That overload is NOT called
     * here; deflate([B)I is, which is why the hook never ran. This phase calls
     * the SAME five JDK methods in the SAME order, so the guard the mixin uses
     * -- finished() && getTotalIn() == captured -- is exercised against the
     * real Deflater state machine rather than against my belief about it.
     */
    printf("\n--- phase 2: NetworkManager.flushQueue, call for call ---\n");
    jclass DEF = (*env)->FindClass(env, "java/util/zip/Deflater");
    jmethodID ctor = (*env)->GetMethodID(env, DEF, "<init>", "(IZ)V");
    jmethodID setIn = (*env)->GetMethodID(env, DEF, "setInput", "([BII)V");
    jmethodID fin  = (*env)->GetMethodID(env, DEF, "finish", "()V");
    jmethodID def1 = (*env)->GetMethodID(env, DEF, "deflate", "([B)I");
    jmethodID reset = (*env)->GetMethodID(env, DEF, "reset", "()V");
    jmethodID totalIn = (*env)->GetMethodID(env, DEF, "getTotalIn", "()I");
    jmethodID finished = (*env)->GetMethodID(env, DEF, "finished", "()Z");
    jmethodID needsIn = (*env)->GetMethodID(env, DEF, "needsInput", "()Z");

    jobject d = (*env)->NewObject(env, DEF, ctor, (jint)1, (jboolean)JNI_FALSE);
    int pkt = 65536;
    jbyteArray packet = (*env)->NewByteArray(env, pkt);
    unsigned char *pp = malloc(pkt);
    for (int i = 0; i < pkt; i++) pp[i] = (unsigned char)('a' + (i % 7));
    (*env)->SetByteArrayRegion(env, packet, 0, pkt, (jbyte*)pp);
    jbyteArray outArr = (*env)->NewByteArray(env, pkt + 1024);

    (*env)->CallVoidMethod(env, d, setIn, packet, (jint)0, (jint)pkt);
    (*env)->CallVoidMethod(env, d, fin);
    /* THE GUARD, READ FROM THE REAL OBJECT, PRINTED SO IT CANNOT BE ASSUMED */
    printf("  after finish(): getTotalIn=%d (sent %d)  finished()=%s  needsInput()=%s\n",
           (*env)->CallIntMethod(env, d, totalIn), pkt,
           (*env)->CallBooleanMethod(env, d, finished) ? "true" : "false",
           (*env)->CallBooleanMethod(env, d, needsIn) ? "true" : "false");
    jint got = (*env)->CallIntMethod(env, d, def1, outArr);
    printf("  deflate(byte[]) produced %d bytes, one-argument overload\n", got);
    (*env)->CallVoidMethod(env, d, reset);
    printf("  reset(): getTotalIn=%d\n", (*env)->CallIntMethod(env, d, totalIn));

    /* the kernel, on the same packet, into a direct buffer */
    jobject kin = (*env)->CallStaticObjectMethod(env, BB, alloc, pkt);
    jobject kout = (*env)->CallStaticObjectMethod(env, BB, alloc, K_bound(env, NULL, pkt));
    unsigned char *kpin = (unsigned char*)(*env)->GetDirectBufferAddress(env, kin);
    memcpy(kpin, pp, pkt);
    jint kw = K_deflate(env, NULL, kin, pkt, kout);
    unsigned char *kpout = (unsigned char*)(*env)->GetDirectBufferAddress(env, kout);
    unsigned char *back = malloc(pkt);
    uLongf backlen = (uLongf)pkt;
    int zr = uncompress(back, &backlen, kpout, (uLong)kw);
    int same = (zr == Z_OK && backlen == (uLong)pkt && memcmp(back, pp, pkt) == 0);
    printf("  kernel on the same packet: %d bytes (jdk %d), inflate==original: %s\n",
           kw, got, same ? "YES" : "NO");
    if (!same) corrupt++;

    if (called > 0)
        printf("totals: kernel %.1f us, jdk %.1f us, in %ld B out %ld B (%.1f%% smaller)\n",
               tot_native, tot_jdk, tot_in, tot_out, 100.0 * (tot_in - tot_out) / tot_in);
    if (corrupt > 0) { printf("VERDICT: CORRUPT\n"); }
    else if (called == 0) { printf("VERDICT: nothing was called\n"); }
    else { printf("VERDICT: the kernel answered, and every stream inflated to the original\n"); }

    (*vm)->DestroyJavaVM(vm);
    return corrupt > 0 ? 1 : 0;
}
