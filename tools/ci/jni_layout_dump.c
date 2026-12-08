/* Regenerate the function-table indices in native/jni_common.rs.
 *
 * WHY THIS FILE EXISTS
 * --------------------
 * `native/jni_common.rs` calls JNI functions by their slot in the JVM's
 * `JNINativeInterface_` table, because this workspace has zero dependencies and
 * does not link against `jni.h`. The cost of that choice is that ten integers
 * are now load-bearing: a wrong one is not a compile error, it is a call
 * through a function pointer of the wrong type, i.e. a segfault inside somebody's
 * server.
 *
 * So the numbers are not remembered, they are produced. Compile and run this on
 * any machine with a JDK installed:
 *
 *   gcc -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
 *       -o /tmp/jni_layout_dump tools/jni_layout_dump.c
 *   /tmp/jni_layout_dump
 *
 * and compare the output with the table in `jni_common.rs`. If they differ, the
 * table is wrong. This was run against Temurin 25.0.5 and Temurin 11.0.13 when
 * the table was written; the layout has been stable across both.
 *
 * It is NOT part of the build: nothing compiles C in CI, and a build step that
 * needs a JDK *and* a C compiler to check a constant would be skipped long
 * before it was useful.
 */
#include <jni.h>
#include <stddef.h>
#include <stdio.h>

#define IDX(field) (offsetof(struct JNINativeInterface_, field) / sizeof(void *))

int main(void) {
    printf("/* generated from jni.h; paste into native/jni_common.rs */\n");
    printf("GET_ARRAY_LENGTH              = %zu\n", IDX(GetArrayLength));
    printf("GET_BYTE_ARRAY_ELEMENTS       = %zu\n", IDX(GetByteArrayElements));
    printf("GET_INT_ARRAY_ELEMENTS        = %zu\n", IDX(GetIntArrayElements));
    printf("GET_LONG_ARRAY_ELEMENTS       = %zu\n", IDX(GetLongArrayElements));
    printf("GET_DOUBLE_ARRAY_ELEMENTS     = %zu\n", IDX(GetDoubleArrayElements));
    printf("RELEASE_BYTE_ARRAY_ELEMENTS   = %zu\n", IDX(ReleaseByteArrayElements));
    printf("RELEASE_INT_ARRAY_ELEMENTS    = %zu\n", IDX(ReleaseIntArrayElements));
    printf("RELEASE_LONG_ARRAY_ELEMENTS   = %zu\n", IDX(ReleaseLongArrayElements));
    printf("RELEASE_DOUBLE_ARRAY_ELEMENTS = %zu\n", IDX(ReleaseDoubleArrayElements));
    printf("EXCEPTION_CHECK               = %zu\n", IDX(ExceptionCheck));
    return 0;
}
