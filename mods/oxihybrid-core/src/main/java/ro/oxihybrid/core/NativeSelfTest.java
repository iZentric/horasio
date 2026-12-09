package ro.oxihybrid.core;

/**
 * Calls a kernel once at startup, on a batch this class owns, and reports what
 * came back.
 *
 * <p><b>Why this exists.</b> Every previous report said "native active" because
 * {@link NativeProbe} had loaded the library and asked it for its ABI version.
 * That method takes no arguments and returned {@code 1} correctly even while
 * every kernel call in the same library was unusable: the exports were declared
 * without the {@code JNIEnv*}/{@code jclass} leading arguments the JVM always
 * passes, so the kernel read the environment pointer as an array of timestamps
 * and returned an error. The bridge caught the error and fell back to Java, the
 * server ran fine, and the log said {@code native}. Two rounds of measurements
 * were taken on servers where not one line of Rust had executed.
 *
 * <p>So the question "is the native side usable" is not answered by loading.
 * It is answered by making a real call and checking the answer against what the
 * Java implementation of the same decision would return. That is what
 * {@link #run} does, once, at boot, on four synthetic players. It costs
 * microseconds and it is the difference between a log line that is true and one
 * that merely looks reassuring.
 *
 * <p><b>Why a fixed batch.</b> A self-test that took its inputs from the live
 * server would be unverifiable: the expected answer would depend on who was
 * online. Four players with known timestamps have one correct answer, and
 * {@link #run} compares against it exactly. A server with nobody connected still
 * proves the boundary.
 *
 * <p><b>What it does not do.</b> It does not decide anything for a real player,
 * does not touch the world, and does not run again. The result is a
 * {@link Report} for the log and for {@code bench/lineup/verify_kernels_in_path.py}.
 */
final class NativeSelfTest {


    /**
     * Stage one packet and drain it back. Returns a note for the log line.
     *
     * <p>Deliberately tiny: this is the "does the boundary carry bytes" test,
     * not a benchmark. It runs once per process, allocates one sink and frees
     * it, and never touches a connection.
     */
    private static String sinkSelfTest() {
        final long handle;
        try {
            handle = ro.oxihybrid.jni.NativeBindings.sinkCreate(64);
        } catch (UnsatisfiedLinkError e) {
            return "; net_stage: simbolul nu se leaga (" + e.getMessage() + ")";
        } catch (Throwable t) {
            return "; net_stage: apelul a aruncat " + t.getClass().getSimpleName();
        }
        if (handle <= 0) {
            return "; net_stage: sinkCreate a refuzat (cod " + handle + ")";
        }
        try {
            final byte[] payload = {0x10, 0x2A, 0x7F, 0x01};
            // The frame is payload + a 4-byte little-endian length + 1 checksum.
            // sinkStage returns the running total; sinkDrain returns how many
            // bytes it copied -- the whole frame, not the payload. Both numbers
            // were compared to payload.length once and both printed false
            // alarms on a real server ("a scris 9 din 4", "a intors 9, asteptam
            // 4"). Reading the frame back apart is the check that cannot be
            // fooled by a denominator.
            final int frameOverhead = 5;
            final int frameLen = payload.length + frameOverhead;
            final int staged = ro.oxihybrid.jni.NativeBindings.sinkStage(handle, payload, payload.length);
            if (staged != frameLen) {
                return "; net_stage: sinkStage a scris " + staged + " octeti, asteptam "
                        + frameLen + " (" + payload.length + " payload + " + frameOverhead + " cadru)";
            }
            final byte[] frame = new byte[64];
            final int drained = ro.oxihybrid.jni.NativeBindings.sinkDrain(handle, frame, frame.length);
            if (drained != frameLen) {
                return "; net_stage: sinkDrain a intors " + drained + " octeti, asteptam " + frameLen;
            }
            final int declared = (frame[0] & 0xFF) | (frame[1] & 0xFF) << 8
                    | (frame[2] & 0xFF) << 16 | (frame[3] & 0xFF) << 24;
            if (declared != payload.length) {
                return "; net_stage: antetul declara " + declared + " octeti, payload-ul are " + payload.length;
            }
            int sum = 0;
            for (int i = 0; i < payload.length; i++) {
                if (frame[4 + i] != payload[i]) {
                    return "; net_stage: octetul " + i + " s-a intors " + frame[4 + i]
                            + " in loc de " + payload[i];
                }
                sum = (sum + payload[i]) & 0xFF;
            }
            if (frame[4 + payload.length] != (byte) sum) {
                return "; net_stage: checksum-ul e " + (frame[4 + payload.length] & 0xFF)
                        + ", calculat " + sum;
            }
            return "; net_stage: 4 octeti incadrati corect si parsati la intoarcere";
        } catch (Throwable t) {
            return "; net_stage: " + t.getClass().getSimpleName();
        } finally {
            try {
                ro.oxihybrid.jni.NativeBindings.sinkDestroy(handle);
            } catch (Throwable ignored) {
                // A failed destroy is a leak note, not a boot failure.
            }
        }
    }

    /**
     * What happened when the kernel was asked to do real work.
     *
     * <p>Deliberately not a boolean: "the call threw", "the call returned an
     * error code" and "the call returned the wrong answer" are three different
     * bugs with three different fixes, and a single {@code false} would hide
     * which one is happening.
     */
    static final class Report {

        /** True only if the kernel returned the expected decisions. */
        final boolean ran;
        /** What to print. Always ends with either {@code kernel apelat} or a reason. */
        final String detail;

        private Report(boolean ran, String detail) {
            this.ran = ran;
            this.detail = detail;
        }

        static Report ran(String detail) {
            return new Report(true, detail);
        }

        static Report failed(String detail) {
            return new Report(false, detail);
        }
    }

    private NativeSelfTest() {
    }

    /**
     * Runs one real kernel call and checks the answer.
     *
     * <p>Never throws. A failure is {@link Report#failed}; the mod is optional
     * by design and a server must boot even when the native half is broken —
     * which is exactly the situation this method exists to make visible.
     */
    static Report run() {
        // Four players, a fixed clock. Written out rather than derived so the
        // expected answer below is checkable by reading this method alone.
        final long now = 1_000_000_000_000L;
        final long autoAfkSecs = 60L;
        final long autoKickSecs = 0L; // no kicks: this must never look like a kick test
        final int n = 4;

        final long[] lastActivity = {
                now - 120_000L, // 2 minutes idle  -> auto-AFK
                now - 130_000L, // 130 s idle      -> auto-AFK
                now - 90_000L,  // 90 s idle       -> auto-AFK
                now - 1L,       // 1 ms idle       -> inside the 10 s grace, no action
        };
        final byte[] notAfk = {1, 1, 1, 1};
        final byte[] canAutoAfk = {1, 1, 1, 1};
        final byte[] kickExempt = {0, 0, 0, 0};
        final byte[] out = new byte[n];

        // DECIDE_NONE = 0, DECIDE_SET_AFK = 1, DECIDE_KICK = 2, from the kernel.
        final byte none = 0;
        final byte setAfk = 1;

        try {
            final int rc = NativeLibrary.afkDecideAll(
                    lastActivity, notAfk, canAutoAfk, kickExempt,
                    now, autoAfkSecs, autoKickSecs, out, n);
            if (rc != 0) {
                // The kernel refused the batch. That is a failure of the call
                // itself, not of the answer, and it is what every call has done
                // since the first build: the boundary was mis-declared.
                return Report.failed("kernel-ul a refuzat lotul (cod " + rc
                        + "); serverul ruleaza pe Java pur");
            }
            if (out[0] != setAfk || out[1] != setAfk || out[2] != setAfk || out[3] != none) {
                // A wrong answer is worse than a refusal: a refusal falls back
                // to Java, a wrong answer would silently mark an active player
                // AFK. Say so loudly.
                return Report.failed("kernel-ul a raspuns, dar raspunsul e gresit ("
                        + "asteptat 1,1,1,0; primit " + out[0] + "," + out[1] + ","
                        + out[2] + "," + out[3] + "); NU se foloseste");
            }
            // AND ONE PACKET THROUGH net_stage. The AFK kernel proved the JNI
            // boundary; it proves nothing about the other eight crates. The
            // sink family declared nine symbols that no jar contained until
            // today, so the honest claim after moving them in is "and the
            // packet path also answered", not "and therefore all of it works".
            //
            // Four bytes in, the same four out. A staging kernel that loses or
            // reorders bytes is the failure that matters, and the round trip
            // checks it at the cheapest point we have.
            final String sinkNote = sinkSelfTest();
            return Report.ran("kernel apelat: 4 jucatori de proba, 3 decizii AFK si 1 in gratie"
                    + sinkNote);
        } catch (UnsatisfiedLinkError e) {
            // Loaded, symbol present, but the JVM could not bind it. Different
            // failure from a refusal: the export is missing or misnamed.
            return Report.failed("simbolul nu se leaga (" + e.getMessage() + ")");
        } catch (Throwable t) {
            // RealThrowable, not Exception: a bad native call can surface as
            // anything, including errors. Nothing about the native half may
            // stop the server from booting.
            return Report.failed("apelul nativ a aruncat " + t.getClass().getSimpleName()
                    + (t.getMessage() == null ? "" : ": " + t.getMessage()));
        }
    }
}
