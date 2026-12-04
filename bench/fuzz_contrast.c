/*
 * The same kernels, written the way a careful C programmer writes them WITHOUT
 * the guards — and why Rust would still be safe where this is not.
 *
 * THE OWNER'S CLAIM, TESTED
 *
 * "The chance it crashes is lower in Rust than in C." That is right, and the
 * usual response is a paragraph. A paragraph is not evidence. This file is the
 * evidence: it builds two versions of the same loop, one with the guards our
 * kernels actually have and one without, and runs both under
 * AddressSanitizer + UndefinedBehaviorSanitizer.
 *
 *   guarded   -> every hostile input returns a documented error code
 *   unguarded -> the sanitizer aborts on the first one
 *
 * Then the honest part, which is the reason this file exists rather than a
 * paragraph: the guards here were *copied* from Rust that has them in its
 * types and its overflow semantics. Rust does not need the author to remember.
 * `i32::MAX.checked_add(1)` returning `None` is not a defensive style, it is
 * the default arithmetic in our release profile (`overflow-checks = true`),
 * and a slice index out of range is a panic, not a read past the end.
 *
 * WHAT THIS DOES NOT SAY
 *
 *   - That C is unusable. The transliterations in bench/ are the C side of a
 *     semantic test and they carry the guards.
 *   - That Rust is immune to logic bugs. It is not; `counter_past_total` was a
 *     logic question in both languages.
 *   - That a sanitizer equals Rust's guarantee. ASan only sees the inputs a
 *     test actually runs. Rust enforces the property for *every* input,
 *     including the ones no test reaches. That is the real difference, and it
 *     is a difference of kind, not degree.
 *
 * Build and see both:
 *   gcc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
 *       -o /tmp/contrast bench/fuzz_contrast.c -lm
 *   /tmp/contrast guarded     # exits 0, prints what the guards returned
 *   /tmp/contrast unguarded   # aborts inside the sanitizer, exit code != 0
 *
 * The verifier `bench/verify_safety.py` runs both and asserts:
 *   guarded exits 0, AND unguarded does NOT exit 0.
 * A test that only checked the first half would be worthless.
 */

#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SLOTS 6

/* ---------------------------------------------------------------------
 * Version A: the guards that exist in the shipped kernels.
 * ------------------------------------------------------------------- */

static int stove_guarded(int32_t *times, int slots) {
    if (slots < 0 || slots > SLOTS) return -1;
    for (int i = 0; i < slots; i++) {
        if (times[i] < 0) return -2;
        if (times[i] == INT32_MAX) return -3;   /* checked_add */
        times[i] += 1;
    }
    return 0;
}

/* ---------------------------------------------------------------------
 * Version B: no guards. This is what the same code looks like when the
 * author trusts the caller. Nothing here is a strawman: every missing line
 * is a line that a real, reviewed C codebase has been missing.
 * ------------------------------------------------------------------- */

static int stove_unguarded(int32_t *times, int slots) {
    for (int i = 0; i < slots; i++) {
        times[i] += 1;          /* signed overflow is UB at INT32_MAX */
    }
    return 0;
}

static int sum_unguarded(const int32_t *a, int n) {
    int32_t acc = 0;
    for (int i = 0; i < n; i++) acc += a[i];   /* overflow is UB */
    return acc;
}

int main(int argc, char **argv) {
    const int mode_guarded = (argc > 1 && strcmp(argv[1], "guarded") == 0);

    /* ---- case 1: a slot index past the end ---------------------------- */
    /*
     * A caller with an off-by-one in its slot count. In Rust:
     *   `ready[i]` with i >= ready.len() is a panic, caught at the boundary
     *   by catch_unwind and turned into ERR_PANIC.
     * In C, unguarded: a write past the end of a stack array.
     */
    {
        int32_t times[SLOTS] = {1, 2, 3, 4, 5, 6};
        uint8_t ready[SLOTS] = {0};
        int slots = SLOTS + 4;                    /* the off-by-one */
        if (mode_guarded) {
            int rc = stove_guarded(times, slots);
            printf("guarded   slot-index : refused, rc=%d\n", rc);
        } else {
            for (int i = 0; i < slots; i++) ready[i] = 1;   /* past the end */
            printf("unguarded slot-index : wrote past ready[%d] (UB)\n", SLOTS);
        }
    }

    /* ---- case 2: signed overflow in a counter ------------------------- */
    /*
     * In Rust: `checked_add` -> None -> ERR_OVERFLOW. In the release profile
     * overflow-checks makes even bare `+` a panic rather than a wrap.
     * In C, unguarded: signed overflow, which the standard calls undefined
     * and which -O2 is entitled to exploit.
     */
    {
        int32_t times[SLOTS] = {INT32_MAX, 0, 0, 0, 0, 0};
        if (mode_guarded) {
            int rc = stove_guarded(times, SLOTS);
            printf("guarded   overflow   : refused, rc=%d\n", rc);
        } else {
            int rc = stove_unguarded(times, SLOTS);
            printf("unguarded overflow   : wrapped to %d (UB, rc=%d)\n", times[0], rc);
        }
    }

    /* ---- case 3: an accumulator over hostile values -------------------- */
    {
        int32_t vals[4] = {INT32_MAX, INT32_MAX, INT32_MAX, INT32_MAX};
        if (mode_guarded) {
            int32_t acc = 0;
            int bad = 0;
            for (int i = 0; i < 4; i++) {
                if (vals[i] > 0 && acc > INT32_MAX - vals[i]) { bad = 1; break; }
                acc += vals[i];
            }
            printf("guarded   accumulate : %s\n", bad ? "refused, rc=-4" : "ok");
        } else {
            int s = sum_unguarded(vals, 4);
            printf("unguarded accumulate : sum=%d (UB)\n", s);
        }
    }

    printf("%s finished\n", mode_guarded ? "guarded" : "unguarded");
    return 0;
}
