/* Call the real, cargo-built stove kernel through the REAL JNI contract --
 * without a JVM.
 *
 * WHY THIS FILE EXISTS
 * --------------------
 * The kernels are reached through JNI: the JVM calls
 * `fn(JNIEnv *env, jclass clazz, <Java parameters>)`, and a Java `int[]`
 * arrives as a handle that has to be pinned with `GetIntArrayElements` before
 * the kernel may touch the elements.
 *
 * Two rounds of measurement were taken on servers where this contract was
 * declared as `fn(int32_t *times, ...)`: no `env`, no `clazz`, and raw pointers
 * where handles belong. Every call returned an error, every caller fell back to
 * Java, and the log still said "native". Nothing in `cargo test` could catch it,
 * because the Rust tests call the pure functions directly and never cross the
 * boundary.
 *
 * So this probe crosses it: a fake `JNINativeInterface_` table, with the ten
 * slots the kernels use filled in at the same indices `native/jni_common.rs`
 * uses, and everything else left null so a wrong index is a crash here rather
 * than on somebody's server. `tools/ci/run_stove_harness.py` compiles and runs
 * it.
 *
 * WHAT IT PROVES
 * --------------
 *   * the exported symbols are the ones the JVM computes from the Java
 *     declarations (dlsym with `Java_...`, not `ohi_...`);
 *   * the function-table indices are right (a wrong one reads a null slot and
 *     the call fails, loudly);
 *   * the kernel reproduces Java semantics on every golden vector, including
 *     the two deliberate divergences;
 *   * writes made by the kernel reach the caller's array, and a refused call
 *     leaves the array untouched.
 *
 * WHAT IT CANNOT PROVE
 * --------------------
 * That the JVM's own `GetIntArrayElements` behaves exactly like this stand-in
 * on a real server -- that is what the `mod jar` job's live Arclight boot does.
 * This probe isolates the contract; the boot proves the integration.
 *
 * Build+run: python3 tools/ci/run_stove_harness.py --expect native
 */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------------------------------------------------------------------------
 * The fake JVM.
 *
 * `JNIEnv` is a pointer to a pointer to this table. Only the slots the kernels
 * use carry a function; every other slot is a null pointer ON PURPOSE. If the
 * Rust reads index 187 where it should read 190, it calls null and this program
 * dies immediately with a clear address, instead of reading eight bytes of some
 * other entry and returning nonsense.
 *
 * The indices are the same numbers as native/jni_common.rs, and they were
 * measured from Temurin's jni.h with tools/jni_layout_dump.c.
 * ------------------------------------------------------------------------- */
#define IDX_GET_ARRAY_LENGTH 171
#define IDX_GET_BYTE_ARRAY_ELEMENTS 184
#define IDX_GET_INT_ARRAY_ELEMENTS 187
#define IDX_GET_LONG_ARRAY_ELEMENTS 188
#define IDX_GET_DOUBLE_ARRAY_ELEMENTS 190
#define IDX_RELEASE_BYTE_ARRAY_ELEMENTS 192
#define IDX_RELEASE_INT_ARRAY_ELEMENTS 195
#define IDX_RELEASE_LONG_ARRAY_ELEMENTS 196
#define IDX_RELEASE_DOUBLE_ARRAY_ELEMENTS 198
#define IDX_EXCEPTION_CHECK 228
/* GetPrimitiveArrayCritical / ReleasePrimitiveArrayCritical: the pair the
 * kernels actually call. Added after the jni_common rewrite moved pin_* off
 * the copying accessors -- without these two slots the table answered null
 * and every check came back ERR_NULL (-5). */
#define IDX_GET_PRIMITIVE_ARRAY_CRITICAL 222
#define IDX_RELEASE_PRIMITIVE_ARRAY_CRITICAL 223
#define TABLE_SLOTS 240

typedef void *jobject;
typedef void *jclass;

/* What a "Java array" is here: a header the probe owns, so the stand-in table
 * can hand the kernel a real element pointer and later prove it was released. */
typedef struct {
    int32_t kind;      /* 1 = int[], 2 = byte[], 3 = long[], 4 = double[] */
    int32_t length;
    void *elements;
    int pins;          /* how many times it was pinned and not released */
    int copies_back;   /* releases with mode 0 (copy changes back) */
} FakeArray;

static FakeArray *as_array(jobject o) { return (FakeArray *)o; }

static int32_t fake_get_array_length(void *env, jobject o) {
    (void)env;
    return o ? as_array(o)->length : 0;
}

static void *pin(jobject o, int32_t want_kind) {
    if (!o) return NULL;
    FakeArray *a = as_array(o);
    if (a->kind != want_kind) {
        printf("  [FAIL] array kind mismatch: kernel asked for kind %d, this is %d\n",
               want_kind, a->kind);
        exit(97);
    }
    a->pins++;
    return a->elements;
}

/* The generic pin, for GetPrimitiveArrayCritical. It has no type tag to check
 * against -- which is the point of that call -- so it hands over whatever the
 * object holds and lets the checks below catch a wrong read. */
static void *pin_any(jobject o) {
    if (!o) return NULL;
    FakeArray *a = as_array(o);
    a->pins++;
    return a->elements;
}

static void unpin(jobject o, int32_t mode) {
    if (!o) return;
    FakeArray *a = as_array(o);
    a->pins--;
    /* JNI_COMMIT (1) and 0 both copy back; JNI_ABORT (2) discards. */
    if (mode == 0 || mode == 1) a->copies_back++;
}

static void *fake_get_byte_elements(void *env, jobject o, uint8_t *is_copy) {
    (void)env; if (is_copy) *is_copy = 0; return pin(o, 2);
}
static void *fake_get_int_elements(void *env, jobject o, uint8_t *is_copy) {
    (void)env; if (is_copy) *is_copy = 0; return pin(o, 1);
}
static void *fake_get_long_elements(void *env, jobject o, uint8_t *is_copy) {
    (void)env; if (is_copy) *is_copy = 0; return pin(o, 3);
}
static void *fake_get_double_elements(void *env, jobject o, uint8_t *is_copy) {
    (void)env; if (is_copy) *is_copy = 0; return pin(o, 4);
}
/* GetPrimitiveArrayCritical has the same shape as Get*ArrayElements in this
 * stand-in: an object goes in, a pointer to its storage comes out. The real one
 * also takes a jboolean *isCopy, but this probe passes null for it and the
 * kernels do too, so the third argument is accepted and ignored.
 *
 * It is NOT the same function in a real JVM -- the real one may hand back a
 * pointer straight into the heap and forbid other JNI calls until release --
 * but for checking that a kernel reads and writes the right offsets in the
 * right arrays, it is exactly equivalent. */
static void *fake_get_critical(void *env, jobject o, uint8_t *is_copy)
{
    (void)env; if (is_copy) *is_copy = 0;
    /* The type tag is on the header; the probe pins by whatever the object is. */
    return pin_any(o);
}
static void fake_release_critical(void *env, jobject o, void *p, int32_t m)
{
    (void)env; (void)p; unpin(o, m);
}

static void fake_release_byte(void *env, jobject o, void *p, int32_t m) { (void)env; (void)p; unpin(o, m); }
static void fake_release_int(void *env, jobject o, void *p, int32_t m) { (void)env; (void)p; unpin(o, m); }
static void fake_release_long(void *env, jobject o, void *p, int32_t m) { (void)env; (void)p; unpin(o, m); }
static void fake_release_double(void *env, jobject o, void *p, int32_t m) { (void)env; (void)p; unpin(o, m); }
static uint8_t fake_exception_check(void *env) { (void)env; return 0; }

static void *slots[TABLE_SLOTS];
static void *table[1];   /* the JNIEnv value is &slots[0], a pointer to slot 0 */

static void build_table(void) {
    memset(slots, 0, sizeof(slots));
    slots[IDX_GET_ARRAY_LENGTH] = (void *)fake_get_array_length;
    slots[IDX_GET_BYTE_ARRAY_ELEMENTS] = (void *)fake_get_byte_elements;
    slots[IDX_GET_INT_ARRAY_ELEMENTS] = (void *)fake_get_int_elements;
    slots[IDX_GET_LONG_ARRAY_ELEMENTS] = (void *)fake_get_long_elements;
    slots[IDX_GET_DOUBLE_ARRAY_ELEMENTS] = (void *)fake_get_double_elements;
    slots[IDX_RELEASE_BYTE_ARRAY_ELEMENTS] = (void *)fake_release_byte;
    slots[IDX_RELEASE_INT_ARRAY_ELEMENTS] = (void *)fake_release_int;
    slots[IDX_RELEASE_LONG_ARRAY_ELEMENTS] = (void *)fake_release_long;
    slots[IDX_RELEASE_DOUBLE_ARRAY_ELEMENTS] = (void *)fake_release_double;
    slots[IDX_EXCEPTION_CHECK] = (void *)fake_exception_check;
    slots[IDX_GET_PRIMITIVE_ARRAY_CRITICAL] = (void *)fake_get_critical;
    slots[IDX_RELEASE_PRIMITIVE_ARRAY_CRITICAL] = (void *)fake_release_critical;
    table[0] = slots;
}

/* ------------------------------------------------------------------------- */

/* The real signatures. Wrong here and this program is the bug, not the kernel. */
typedef int32_t (*cook_fn)(void *, jclass, jobject, jobject, jobject, jobject, int32_t);
typedef int32_t (*cool_fn)(void *, jclass, jobject, jobject, int32_t);
typedef int32_t (*abi_fn)(void *, jclass);

static void *ENV;
static int failures = 0;
static int checks = 0;

static void check(const char *what, int ok, const char *detail) {
    checks++;
    if (!ok) {
        failures++;
        printf("  [FAIL] %s%s%s\n", what, detail ? ": " : "", detail ? detail : "");
    } else {
        printf("  [ok  ] %s\n", what);
    }
}

static FakeArray *make_int_array(int32_t *elems, int32_t n) {
    FakeArray *a = calloc(1, sizeof(FakeArray));
    a->kind = 1; a->length = n; a->elements = calloc((size_t)n, sizeof(int32_t));
    memcpy(a->elements, elems, (size_t)n * sizeof(int32_t));
    return a;
}
static FakeArray *make_byte_array(uint8_t *elems, int32_t n) {
    FakeArray *a = calloc(1, sizeof(FakeArray));
    a->kind = 2; a->length = n; a->elements = calloc((size_t)n, 1);
    memcpy(a->elements, elems, (size_t)n);
    return a;
}
static int32_t *ints_of(FakeArray *a) { return (int32_t *)a->elements; }
static uint8_t *bytes_of(FakeArray *a) { return (uint8_t *)a->elements; }
static void drop(FakeArray *a) { free(a->elements); free(a); }

/* One lit-stove tick, through the boundary, exactly as Java would call it. */
static void lit_case(const char *name, const int32_t *before, const int32_t *totals,
                     const uint8_t *occupied, const int32_t *want_times,
                     const uint8_t *want_ready, int32_t want_rc, cook_fn cook) {
    int32_t t6[6], tot6[6];
    uint8_t occ6[6], ready6[6];
    memcpy(t6, before, sizeof(t6));
    memcpy(tot6, totals, sizeof(tot6));
    memcpy(occ6, occupied, 6);
    memset(ready6, 0xFF, sizeof(ready6));

    FakeArray *times = make_int_array(t6, 6);
    FakeArray *tots = make_int_array(tot6, 6);
    FakeArray *occ = make_byte_array(occ6, 6);
    FakeArray *ready = make_byte_array(ready6, 6);

    int32_t rc = cook(ENV, NULL, times, tots, occ, ready, 6);

    char detail[160];
    snprintf(detail, sizeof(detail), "%s: rc %d", name, rc);
    check(name, rc == want_rc, detail);

    if (rc == 0) {
        check("  times written back", memcmp(ints_of(times), want_times, sizeof(t6)) == 0,
              "result differs from Java");
        check("  ready written back", memcmp(bytes_of(ready), want_ready, 6) == 0,
              "result differs from Java");
    }
    check("  every pin released", times->pins == 0 && tots->pins == 0
          && occ->pins == 0 && ready->pins == 0, "a pin leaked");
    if (rc == 0) {
        check("  writes copied back on success",
              times->copies_back > 0 && ready->copies_back > 0, "commit was skipped");
    } else {
        check("  refused call left the arrays alone",
              times->copies_back == 0 && ready->copies_back == 0,
              "a refused call wrote anyway -- Java would see half a tick");
    }

    drop(times); drop(tots); drop(occ); drop(ready);
}

static void cool_case(const char *name, int32_t *before, const int32_t *totals,
                      const int32_t *want, int32_t want_rc, cool_fn cool) {
    FakeArray *times = make_int_array(before, 6);
    FakeArray *tots = make_int_array((int32_t *)totals, 6);
    int32_t rc = cool(ENV, NULL, times, tots, 6);
    char detail[160];
    snprintf(detail, sizeof(detail), "%s: rc %d", name, rc);
    check(name, rc == want_rc, detail);
    if (rc == 0) {
        check("  times written back", memcmp(ints_of(times), want, sizeof(int32_t) * 6) == 0,
              "result differs from Java");
    }
    check("  every pin released", times->pins == 0 && tots->pins == 0, "a pin leaked");
    drop(times); drop(tots);
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: %s /path/to/liboxihybrid_stove_cook.so\n", argv[0]);
        return 2;
    }
    build_table();
    ENV = table;

    void *h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        printf("FAIL: dlopen: %s\n", dlerror());
        return 1;
    }
    printf("dlopen %s: ok\n", argv[1]);

    /* The names the JVM computes from the Java declarations. `ohi_*` is gone on
     * purpose: a name no JVM would call is a kernel that never runs. */
    cook_fn cook = (cook_fn)dlsym(h, "Java_ro_oxihybrid_core_NativeLibrary_stoveCookStep");
    cool_fn cool = (cool_fn)dlsym(h, "Java_ro_oxihybrid_core_NativeLibrary_stoveCoolStep");
    abi_fn abi = (abi_fn)dlsym(h, "Java_ro_oxihybrid_core_NativeLibrary_stoveAbiVersion");

    check("symbol stoveCookStep", cook != NULL, dlerror());
    check("symbol stoveCoolStep", cool != NULL, dlerror());
    check("symbol stoveAbiVersion", abi != NULL, dlerror());
    if (!cook || !cool || !abi) {
        printf("FAIL: %d/%d\n", failures, checks);
        return 1;
    }

    check("ABI version is 1", abi(ENV, NULL) == 1, "not 1");

    /* ---- the lit tick: generated * the same vectors the Rust test asserts.
     * Regenerate with tools/ci/gen_stove_probe_vectors.py. ---- */
    {
        int32_t before[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        int32_t want[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        uint8_t wantr[6] = {(uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        lit_case("empty", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)5, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        int32_t want[6] = {(int32_t)6, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        uint8_t wantr[6] = {(uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        lit_case("one_cooking", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)199, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        int32_t want[6] = {(int32_t)200, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        uint8_t wantr[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        lit_case("one_finishes", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)5000, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        int32_t want[6] = {(int32_t)5001, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        uint8_t wantr[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        lit_case("counter_past_total", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1};
        int32_t want[6] = {(int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1};
        uint8_t wantr[6] = {(uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1};
        lit_case("total_zero", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)-1, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1};
        int32_t want[6] = {(int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1, (int32_t)1};
        uint8_t wantr[6] = {(uint8_t)1, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0, (uint8_t)0};
        lit_case("negative_total", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {(int32_t)10, (int32_t)199, (int32_t)0, (int32_t)400, (int32_t)1, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        uint8_t occ[6] = {(uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1, (uint8_t)1};
        int32_t want[6] = {(int32_t)11, (int32_t)200, (int32_t)1, (int32_t)401, (int32_t)2, (int32_t)1};
        uint8_t wantr[6] = {(uint8_t)0, (uint8_t)1, (uint8_t)0, (uint8_t)1, (uint8_t)0, (uint8_t)0};
        lit_case("full_mixed", before, totals, occ, want, wantr, 0, cook);
    }
    {
        /* length mismatch: the kernel must refuse and leave arrays untouched */
        int32_t t[2] = {5, 5};
        int32_t tot[2] = {200, 200};
        uint8_t o[2] = {1, 1};
        uint8_t r[2] = {0, 0};
        FakeArray *times = make_int_array(t, 2);
        FakeArray *tots = make_int_array(tot, 2);
        FakeArray *occ = make_byte_array(o, 2);
        FakeArray *ready = make_byte_array(r, 2);
        int32_t rc = cook(ENV, NULL, times, tots, occ, ready, 6); /* n > length */
        check("n longer than the array is refused", rc < 0, "it was accepted");
        check("  and nothing was written", times->copies_back == 0 && ready->copies_back == 0,
              "a refused call wrote anyway");
        drop(times); drop(tots); drop(occ); drop(ready);
    }
    {
        /* a null handle must be refused, not dereferenced */
        int32_t rc = cook(ENV, NULL, NULL, NULL, NULL, NULL, 6);
        check("null arrays are refused", rc < 0, "it was accepted");
    }

    /* ---- cooling: also generated * Regenerate with tools/ci/gen_stove_probe_vectors.py. ---- */
    {
        int32_t before[6] = {(int32_t)10, (int32_t)0, (int32_t)1, (int32_t)2, (int32_t)3, (int32_t)5000};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        int32_t want[6] = {(int32_t)8, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)1, (int32_t)200};
        cool_case("cool_from_10", before, totals, want, 0, cool);
    }
    {
        int32_t before[6] = {(int32_t)1, (int32_t)2, (int32_t)0, (int32_t)0, (int32_t)3, (int32_t)4};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        int32_t want[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)1, (int32_t)2};
        cool_case("cool_to_zero", before, totals, want, 0, cool);
    }
    {
        int32_t before[6] = {(int32_t)5000, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        int32_t want[6] = {(int32_t)200, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        cool_case("cool_above_total", before, totals, want, 0, cool);
    }
    {
        int32_t before[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        int32_t totals[6] = {(int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200, (int32_t)200};
        int32_t want[6] = {(int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0, (int32_t)0};
        cool_case("cool_zero_skipped", before, totals, want, 0, cool);
    }

    printf("%s: %d checks, %d failed\n", failures ? "FAIL" : "PASS", checks, failures);
    return failures ? 1 : 0;
}
