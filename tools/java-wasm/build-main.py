#!/usr/bin/env python3
"""Merge NativeConfig + its test into one compileable program.

The WebAssembly javac compiles a single main class, so the two sources have to
become one file with one entry point. Nesting them as static inner classes is
the least invasive way to do that: the bodies are copied verbatim, which means
what gets compiled here is character-for-character what lives in compat/kdsi/.

Usage: build-main.py <NativeConfig.java> <NativeConfigTest.java> <out.java>
"""
import sys

def strip(src: str) -> str:
    """Drop the package line and all imports; the merged file imports at top."""
    out = []
    for line in src.splitlines():
        if line.startswith("package "):
            continue
        if line.startswith("import "):
            continue
        out.append(line)
    return "\n".join(out).strip()


def main() -> int:
    cfg_path, test_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cfg = strip(open(cfg_path, encoding="utf-8").read())
    test = strip(open(test_path, encoding="utf-8").read())

    body = "import java.util.HashMap;\nimport java.util.Map;\n\npublic class Main {\n\n"
    body += "    " + cfg.replace("\n", "\n    ") + "\n\n"
    body += "    " + test.replace("\n", "\n    ") + "\n\n"
    body += (
        "    public static void main(String[] args) {\n"
        "        try {\n"
        "            NativeConfigTest.main(new String[0]);\n"
        "        } catch (RuntimeException e) {\n"
        "            System.out.println(\"FAILED: \" + e.getMessage());\n"
        "            throw e;\n"
        "        }\n"
        "    }\n"
        "}\n"
    )
    # Nested, not top-level: a second top-level class in one file does not
    # compile, and `static` is required for a nested class to be instantiable
    # without an outer instance.
    body = body.replace("public final class NativeConfig {",
                        "static final class NativeConfig {")
    body = body.replace("public final class NativeConfigTest {",
                        "static final class NativeConfigTest {")

    open(out_path, "w", encoding="utf-8").write(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
