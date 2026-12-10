#!/usr/bin/env python3
"""Does PacketCompressHook compress, or does it only look like it does?

The repo has seven kernels that were written, packed, and never called. This
script exists so the eighth cannot join them: it builds a tiny Java program that
calls the hook directly, with the real .so from the Rust build, and checks three
things that a log line cannot fake:

  1. a 64 KiB packet comes back compressed and SMALLER           (native ran)
  2. a 256-byte packet returns null                              (fallback works)
  3. the decompressed bytes are identical to the input           (same result)

Check 1 is the one that matters most. `backend: nativ activ` proved the library
LOADED. It has never proved a byte went through it. `native=0` in the stats line
is the failure this whole file is here to catch.

Runs where a JDK and a Rust toolchain both exist -- CI. Not in the sandbox,
where there is neither.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SO_DIR = ROOT / "native" / "target" / "release"
MAIN = ROOT / "mods" / "oxihybrid-core" / "src" / "main" / "java"

PROBE = r'''
import java.util.zip.*;
import ro.oxihybrid.core.net.PacketCompressHook;

public class Probe {
    public static void main(String[] a) throws Exception {
        // LOAD THE LIBRARY, THEN SAY SO.
        // The first version of this probe called the hook without loading anything
        // and got "native did not compress a 64 KiB packet" -- the hook was right,
        // the test was wrong. NativeLibrary.isLoaded() is false until the real
        // loader has vouched for the ABI, so a test that skips the loading is
        // measuring the fallback and calling the kernel broken.
        for (String so : a) {
            try {
                System.load(so);
            } catch (Throwable t) {
                System.out.println("note: could not load " + so + ": " + t);
            }
        }
        try {
            ro.oxihybrid.core.NativeLibrary.markLoaded();
        } catch (Throwable t) {
            System.out.println("FAIL could not mark the library loaded: " + t);
            System.exit(1);
        }
        // 64 KiB, structured like a chunk section.
        byte[] big = new byte[64 * 1024];
        for (int i = 0; i < big.length / 8; i++)
            for (int b = 0; b < 8; b++) big[i * 8 + b] = (byte) (i >>> (b * 8));

        byte[] got = PacketCompressHook.compress(big);
        if (got == null) {
            System.out.println("FAIL native did not compress a 64 KiB packet");
            System.exit(1);
        }
        if (got.length >= big.length) {
            System.out.println("FAIL output is not smaller: " + got.length + " vs " + big.length);
            System.exit(1);
        }
        // The bytes must survive a real decompressor, not just our own reader.
        Inflater inf = new Inflater();
        inf.setInput(got);
        byte[] back = new byte[big.length];
        int n = inf.inflate(back);
        inf.end();
        if (n != big.length) {
            System.out.println("FAIL decompressed length " + n + " != " + big.length);
            System.exit(1);
        }
        for (int i = 0; i < big.length; i++) {
            if (back[i] != big[i]) {
                System.out.println("FAIL byte " + i + " differs after round trip");
                System.exit(1);
            }
        }

        // Below the threshold the hook must decline, so the caller uses the JDK.
        byte[] small = new byte[256];
        for (int i = 0; i < small.length; i++) small[i] = (byte) i;
        if (PacketCompressHook.compress(small) != null) {
            System.out.println("FAIL a 256-byte packet went native; the measurement says that is slower");
            System.exit(1);
        }

        if (!PacketCompressHook.proven()) {
            System.out.println("FAIL proven() is false after a successful native call");
            System.exit(1);
        }

        System.out.println("OK " + big.length + " -> " + got.length + " bytes native");
        System.out.println(PacketCompressHook.stats());
    }
}
'''


def main() -> int:
    if not shutil.which("java") or not shutil.which("javac"):
        print("no JDK here: this check runs in CI", file=sys.stderr)
        return 0
    sos = list(SO_DIR.glob("*.so"))
    if not sos:
        print(f"no .so in {SO_DIR}: build the kernels first", file=sys.stderr)
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = pathlib.Path(tmp)
        (tmp_p / "Probe.java").write_text(PROBE)

        # Compile the hook and the library loader, not the whole mod: this test is
        # about one class and one .so, and dragging Forge in would make it untestable.
        srcs = [
            MAIN / "ro" / "oxihybrid" / "core" / "net" / "PacketCompressHook.java",
            MAIN / "ro" / "oxihybrid" / "core" / "NativeLibrary.java",
        ]
        missing = [s for s in srcs if not s.exists()]
        if missing:
            print(f"missing sources: {missing}", file=sys.stderr)
            return 1

        cp = subprocess.run(
            ["javac", "-nowarn", "-d", str(tmp_p / "classes"),
             str(tmp_p / "Probe.java")] + [str(s) for s in srcs],
            capture_output=True, text=True, cwd=ROOT)
        if cp.returncode != 0:
            print("javac failed", file=sys.stderr)
            print(cp.stdout[-2000:], cp.stderr[-3000:], file=sys.stderr)
            return 1

        # Every .so from the workspace on the library path, so the loader finds
        # whichever one exports the hook's symbols.
        res = subprocess.run(
            ["java", "-Djava.library.path=" + str(SO_DIR),
             "-cp", str(tmp_p / "classes"), "Probe"] + [str(x) for x in sos],
            capture_output=True, text=True, cwd=ROOT)
        print(res.stdout)
        if res.returncode != 0:
            print(res.stderr[-3000:], file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main())
