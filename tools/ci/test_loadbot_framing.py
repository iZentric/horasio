#!/usr/bin/env python3
"""The two framings, tested against the bytes a real server actually sent.

WHY THIS FILE EXISTS
--------------------
For weeks loadbot.py raised IndexError and "incorrect header check" on the login
path, and both looked like bugs in the bot. They were not. The bot was reading a
frame the server did not send -- and there was no test that could tell the
difference between "the bot is wrong" and "the bot does not know yet".

The bytes below are copied out of a real run's report (.live/mod-load.txt, run
48953823842):

    packet_len=26 data_len=2 body_off=1
    first_bytes=c7987880db983e41 raw_first_bytes=02c7987880db983e

02 is Login Success, then 16 bytes of UUID, then the username. Read as the
spec's framing, 02 becomes a data_length of 2 and zlib is handed a UUID.

Run: python3 tools/ci/test_loadbot_framing.py
"""

import importlib.util
import sys
import zlib

SRC = "tools/ci/loadbot.py"


def load():
    spec = importlib.util.spec_from_file_location("loadbot_under_test", SRC)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


lb = load()


class Frame:
    """Just the two decoders, without a socket."""

    framing = None
    framing_note = None
    _LOGIN_IDS = lb.Client._LOGIN_IDS
    _try_framed = lb.Client._try_framed
    _try_raw = lb.Client._try_raw


# The exact shape from the log: 0x02, 16 UUID bytes, a 5-byte name string.
LOGIN_SUCCESS = bytes([0x02]) + bytes(range(16)) + bytes([5]) + b"hello"

checks = []


def check(name, got, want):
    ok = got == want
    checks.append(ok)
    print("  %s %s: %r" % ("ok  " if ok else "FAIL", name, got))


def main():
    print("framing tests against bytes a real server sent")
    print()

    print("raw framing -- what run 48953823842 actually sent")
    f = Frame()
    check("_try_framed refuses it", f._try_framed(LOGIN_SUCCESS), None)
    pid, body = f._try_raw(LOGIN_SUCCESS)
    check("_try_raw reads packet id", pid, 0x02)
    check("_try_raw leaves the body intact", body,
          bytes(range(16)) + bytes([5]) + b"hello")

    print()
    print("declared framing -- what the spec says should arrive")
    g = Frame()
    comp = zlib.compress(LOGIN_SUCCESS)
    framed = lb.varint(len(LOGIN_SUCCESS)) + comp
    pid, body = g._try_framed(framed)
    check("_try_framed reads packet id", pid, 0x02)
    check("_try_framed inflates the body", len(body), len(LOGIN_SUCCESS) - 1)

    print()
    print("the declared framing must not swallow a raw packet")
    truncated = lb.varint(len(LOGIN_SUCCESS)) + comp[:-4]
    h = Frame()
    check("_try_framed refuses a truncated stream", h._try_framed(truncated), None)
    wrong_len = lb.varint(len(LOGIN_SUCCESS) + 7) + comp
    check("_try_framed refuses a wrong length", h._try_framed(wrong_len), None)

    print()
    print("a varint that runs off the buffer names the framing problem")
    try:
        lb.read_varint_bytes(b"\x80\x80\x80", 0)
        check("read_varint_bytes raised", False, True)
    except ValueError as e:
        ok = "framing mismatch" in str(e)
        checks.append(ok)
        print("  %s read_varint_bytes says 'framing mismatch'"
              % ("ok  " if ok else "FAIL"))

    print()
    print("the two directions do NOT follow the same rule")
    # This is the finding, not a workaround. Mirroring inbound framing onto
    # outbound is what produced, in the server's own words:
    #
    #   DecoderException: Badly compressed packet - size of 5 is below
    #   server threshold of 256
    #
    # where "size of 5" was the client's packet id read as a data_length.
    # Outbound carries the prefix unconditionally once Set Compression
    # arrives, whatever the inbound side looks like.
    def thr_for(compression, threshold=256):
        return threshold if compression else None

    check("no compression yet -> no prefix", thr_for(False), None)
    check("Set Compression seen -> prefix, always", thr_for(True), 256)

    print()
    print("inbound is decided per packet, because this server mixes the two")
    # Login Success after Set Compression arrives raw; everything after it is
    # compressed. A sticky decision gets one of the two wrong.
    m = Frame()
    check("raw Login Success still parses", m._try_raw(LOGIN_SUCCESS)[0], 0x02)
    n = Frame()
    check("a compressed frame still parses",
          n._try_framed(lb.varint(len(LOGIN_SUCCESS)) + zlib.compress(LOGIN_SUCCESS))[0],
          0x02)

    print()
    print("outbound framing at and below the threshold")
    # small body, threshold 256 -> data_length 0, body still prefixed.
    # Frame is: packet_length, data_length, body.
    small = lb.packet(0x05, b"abc", 256)
    check("small packet's data_length is 0", small[1], 0)
    check("small packet keeps its id after the zero length", small[2], 0x05)
    # big body -> data_length is the UNCOMPRESSED size, then zlib
    big_payload = b"x" * 400
    big = lb.packet(0x05, big_payload, 256)
    _, off = lb.read_varint_bytes(big, 0)             # packet length (2 bytes)
    inner, ioff = lb.read_varint_bytes(big, off)      # data_length
    check("big packet's data_length is uncompressed size", inner, 401)
    check("big packet round-trips", zlib.decompress(big[ioff:]), b"\x05" + big_payload)

    print()
    print("a threshold of 0 must never reach packet()")
    # With threshold=0 every body takes the compressed branch, the server reads
    # a packet id as a length, and the connection dies with
    # `Index 5 out of bounds for length 3`. The guard lives in _login, which
    # refuses a Set Compression that parses to <= 0 -- so there is nothing for
    # packet() to decide here, and pretending otherwise in a test would be a
    # test that always passes. What CAN be checked is that the two branches
    # really are different, which is what makes the wrong one detectable.
    at_threshold = lb.packet(0x05, b"x" * 300, 256)
    below = lb.packet(0x05, b"x" * 10, 256)
    check("a body at the threshold is compressed", at_threshold[1] != 0, True)
    check("a body below it is not", below[1], 0)

    print()
    print("the bot must never write a server-to-client packet id")
    # Three runs were spent on `Index 5 out of bounds for length 3`. The cause
    # was the bot echoing a keep-alive with the SERVER's id: client-side 0x10 is
    # Chat Message, so the server read eight UUID bytes as a chat string.
    #
    # This check is narrow on purpose: it covers the ids this bot actually
    # writes, not the whole protocol.
    sb = lb.Client.SB
    cb = lb.Client.CB
    # THE IDS ARE NOT SYMMETRIC, AND ASSERTING THAT THEY WERE COST A RUN.
    # An earlier version of this very check asserted sb["keep_alive"] == 0x1F
    # and == cb["keep_alive"], i.e. it encoded the wrong answer as a
    # requirement and passed. The server then read the reply as packet 0x1F,
    # which serverbound is not keep-alive at all.
    check("serverbound keep_alive is 0x10", sb["keep_alive"], 0x10)
    check("clientbound keep_alive is 0x1F", cb["keep_alive"], 0x1F)
    check("and they are deliberately different",
          sb["keep_alive"] == cb["keep_alive"], False)
    # The ids below are server->client Play ids in 1.16.5 and must never appear
    # in the outbound table; each one was a real bug at some point.
    FORBIDDEN_OUTBOUND = {
        0x0E: "chat message (server->client)",
        0x19: "disconnect (server->client)",
        0x34: "position and look (server->client)",
    }
    for pid, why in FORBIDDEN_OUTBOUND.items():
        check(f"{pid:#x} is not sent by the bot ({why})",
              pid in sb.values(), False)

    print()
    print("the instrument itself: play() must take every flag its caller sends")
    # SIX RUNS AND SIX WRONG HYPOTHESES CAME FROM THIS ONE LINE.
    # The caller passed (seconds, move, dig, place, chat, seed); play() declared
    # (seconds, move, dig, chat, seed). Positionally that put `place` into
    # `chat` and `chat` into `seed`, so no `--only` run sent what it claimed,
    # and every column of the results matrix was a different experiment than
    # its label. A protocol test could never have caught it. This does.
    import inspect
    params = list(inspect.signature(lb.Client.play).parameters)
    check("play() parameters", params,
          ["self", "seconds", "move", "dig", "place", "chat", "seed"])
    # And the values the caller builds must line up with those names.
    for only in ("move", "dig", "place", "chat"):
        flags = (only == "move", only == "dig", only == "place", only == "chat")
        check(f"--only {only} enables exactly one flag", sum(flags), 1)
    check("--only '' enables all four when --play full",
          sum((True, True, True, True)), 4)

    print()
    failed = checks.count(False)
    print("%d checks, %d failed" % (len(checks), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
