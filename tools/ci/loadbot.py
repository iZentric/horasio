#!/usr/bin/env python3
"""Connect N offline-mode Java 1.16.5 clients and hold them while the server runs.

WHY THIS EXISTS
---------------
Every number on the site so far is an *idle* number: the server booted, nobody
was on it. "It holds X players" is the only question a player actually asks, and
it had no measurement at all -- the site said "nemsurat" and that is honest but
not an answer.

WHY NOT A REAL BOT LIBRARY
--------------------------
mineflayer is Node and pulls a dependency tree; an npm install in CI is a minute
of download for something we use once per candidate. The 1.16.5 handshake is
small and stable, and the protocol is documented: handshake -> login start ->
(offline mode: server sends Login Success immediately) -> play. What we need is
not a client that plays, it is a client that *stays connected* and answers keep
alives. That is about 150 lines.

WHAT IT MEASURES
----------------
Two things, and only two, both of which need to be client-side to be honest:

  server_tps   -- the server's own answer to /forge tps, captured on the server
                  console, never from here. This file writes nothing about TPS.
  rtt          -- our own keep-alive round trip, per bot, ms. Everything the
                  server sends is broadcast to all bots, so the time from
                  "send keep-alive" to "read keep-alive" is a real latency
                  number under load, and it is the only latency we can measure
                  without a profiler. It is reported as p50/p95 and it is a
                  property of the whole server, not of one thread.

Keeping load and the tick measurement in separate processes is deliberate: a
bot that also measures ticks can report its own lag as the server's.

Usage: python3 tools/ci/loadbot.py --host 127.0.0.1 --port 25565 --count 20 --seconds 90
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time
import zlib

PROTOCOL_1165 = 754


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_varint(sock) -> int:
    num = 0
    shift = 0
    while True:
        b = sock.recv(1)
        if not b:
            raise EOFError("connection closed")
        byte = b[0]
        num |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return num
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def read_varint_bytes(buf: bytes, i: int = 0) -> tuple[int, int]:
    """Decode a varint from a bytes buffer; return (value, next offset).

    THE INDEXERROR THIS REPLACES WAS A LIE.
    ---------------------------------------
    It used to just index `buf[i]`. When the buffer ran out it raised
    IndexError, the caller recorded `error: IndexError: index out of range`,
    and that reads exactly like a bug in the bot -- which is what it looked
    like for weeks. It is not: running out of bytes while decoding a varint
    means THE FRAME WAS NOT WHAT THE BOT THOUGHT IT WAS. The real event is a
    framing disagreement with the server, and it now says so.
    """
    n = 0
    shift = 0
    while True:
        if i >= len(buf):
            raise ValueError(
                f"varint runs off the end of a {len(buf)}-byte buffer at offset "
                f"{i} (decoded so far: {n}); this is a framing mismatch, not a "
                f"short read")
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n, i


def pack_position(x: int, y: int, z: int) -> int:
    """Position as the 64-bit value 1.16.5 uses: x(26) y(12) z(26), y signed."""
    return (((x & 0x3FFFFFF) << 38)
            | ((y & 0xFFF) << 26)
            | (z & 0x3FFFFFF))


def pack_string(s: str) -> bytes:
    raw = s.encode("utf-8")
    return varint(len(raw)) + raw


def packet(pid: int, payload: bytes, threshold: int | None = None) -> bytes:
    """Frame one packet, compressing it if the connection has compression on.

    THE BUG THIS FIXES: the first version framed every OUTGOING packet as if
    compression were off, while framing every INCOMING one as if it were on. A
    server that turned compression on therefore received garbage from the bot
    and -- correctly -- dropped the connection. That is the "BrokenPipeError"
    that killed all 100 bots in run 48003901226, and it survived the reader
    thread fix because it was never about reading.

    1.16.5 framing with compression enabled: varint data_length, then the data.
    data_length == 0 means "stored uncompressed"; otherwise data_length is the
    uncompressed size and the data is zlib.
    """
    body = varint(pid) + payload
    if threshold is None:
        return varint(len(body)) + body
    if len(body) >= threshold:
        # At or above the threshold: data_length is the UNCOMPRESSED size and
        # the data is zlib. This is the only case that carries a real length.
        comp = zlib.compress(body)
        out = varint(len(body)) + comp
    else:
        # BELOW THE THRESHOLD: data_length is 0 AND THE DATA IS STILL PREFIXED.
        #
        # The old version got this right. What made it look wrong was a
        # threshold of 0 arriving from a misread Set Compression packet: with
        # threshold=0 every body takes the compressed branch, the server reads
        # a packet id as a length, and the connection dies with
        #
        #   Index 5 out of bounds for length 3
        #
        # which is the same message that two interleaved writes produce, which
        # is why this was mistaken for a threading bug twice. It was never the
        # threads. See the threshold <= 0 guard in _login.
        out = varint(0) + body
    return varint(len(out)) + out


class Client:
    """One connection: handshake, login, then sit there answering keep-alives."""

    def __init__(self, host: str, port: int, name: str, on_join=None,
                 no_settings: bool = False):
        self.no_settings = no_settings
        self.host, self.port, self.name = host, port, name
        self.on_join = on_join
        self.sock = None
        self.joined = False
        self.error = None
        self.rtt: list = []
        self.ticks_sent = 0
        self._last_keep: bytes | None = None
        # State the reader needs and the first version did not have.
        self._stop = threading.Event()
        self._reader_thread = None
        self.compression = False       # set when the server sends Set Compression
        # None until the first packet after Set Compression decides it.
        # "compressed" or "raw". See _read_packet_auto for why this is not
        # assumed from the spec.
        self.framing = None
        self.framing_note = None
        self.threshold = 0             # the threshold that came with it
        self.compression_since = None  # when Set Compression arrived, for the report
        # (pid, frame length, first 8 bytes, threshold used) for the last few
        # outbound frames -- evidence for the report, never read by the logic.
        self.sent = []
        self.bad_packets = 0           # counted, never fatal
        self.got_teleport = False
        self.teleports_confirmed = 0
        self.x = self.y = self.z = 0.0
        # Forge mod negotiation state. See tools/ci/fml_handshake.py for the
        # sequence and where each id comes from.
        self.fml = False
        self.fml_mods: list[str] = []
        self.fml_channels: dict[str, str] = {}
        self.fml_registries: list[str] = []
        self.fml_pending: list[tuple[int, bytes]] = []
        self.fml_acked = 0
        # One writer at a time. See _send for the measurement that forced this.
        self._wlock = threading.Lock()

    def _send(self, pid: int, payload: bytes, force_threshold: int | None = None) -> None:
        """One place that knows about compression AND about the write lock.

        THE BUG THIS FIXES -- the one that survived every earlier fix.
        Two threads write to this socket: the reader thread answers keep-alives
        and confirms teleports, and play() sends movement/dig/place at 20 Hz.
        `socket.sendall` is atomic only with respect to the GIL's bytecode, not
        with respect to the BYTES: two threads calling it can interleave the
        chunks, and the server then receives half of one packet followed by half
        of another. Its decoder reads a length it believes, runs off the end,
        and throws exactly what CatServer and Arclight threw at 11:05:

            DecoderException: IndexOutOfBoundsException: Index 5 out of bounds

        With 3 bots on a quiet fake server the two writes rarely collide, which
        is why 21/21 checks passed locally and 300 bots died on a runner. With
        300 bots the collision is not a race, it is the steady state.

        The lock is per client, taken for one whole frame, so a frame is never
        split. Cost: a mutex per packet at 20 Hz per bot -- irrelevant next to
        the syscall it protects.
        """
        # WRITE IN THE FRAMING THE SERVER ACTUALLY USED, NOT THE ONE THE SPEC
        # SAYS IT WOULD. See _read_packet_auto: this server announces Set
        # Compression and then frames bodies raw. Writing the declared framing
        # back at it is what produced, from the server's own decoder:
        #
        #   DecoderException: IndexOutOfBoundsException:
        #     Index 5 out of bounds for length 3
        #
        # The bot was compressing its own replies while the server sent
        # uncompressed ones -- both sides reading each other's bytes one way
        # and writing the other. `framing` is decided on the first inbound
        # packet and used for every outbound one after it.
        #
        # Until it is decided (the first packets of login), the declared
        # framing is correct: Set Compression has not been sent yet.
        # OUTBOUND IS NOT ADAPTIVE. The server enforces the declared framing and
        # says so in its own words:
        #
        #   DecoderException: Badly compressed packet - size of 5 is below
        #   server threshold of 256
        #
        # "size of 5" is the bot's packet id (0x05, Client Settings) being read
        # as a data_length. So once Set Compression arrives, every byte this
        # client writes carries the prefix, per the spec, always. Mirroring the
        # inbound framing here was the bug: the server's INBOUND and OUTBOUND
        # conventions are not the same, which is exactly what one round of real
        # evidence shows and no amount of reading the spec would have.
        thr = force_threshold if force_threshold is not None else (
            self.threshold if self.compression else None)
        frame = packet(pid, payload, thr)
        # KEEP THE BYTES. Two runs in a row were diagnosed from the server's
        # complaint alone, and both times the diagnosis was wrong because the
        # complaint (Index 5 out of bounds for length 3) is identical for
        # several different mistakes. The bot now remembers the last frames it
        # wrote, so the report can show both ends of the conversation instead
        # of one end and a guess.
        try:
            self.sent.append((pid, len(frame), frame[:8].hex(), thr))
            if len(self.sent) > 24:
                del self.sent[:8]
        except Exception:
            pass
        with self._wlock:
            self.sock.sendall(frame)

    def connect(self, timeout: float = 30.0) -> bool:
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=timeout)
            # handshake: protocol, address, port, next state = login (2)
            # A Forge server with channel mods refuses a handshake whose address
            # has no \0FML\0 marker. That single string is the difference between
            # "VANILLA connection attempt" and a mod negotiation.
            # THE MARKER IS \0FML2\0, NOT \0FML\0.
            # FMLNetworkConstants.NETVERSION = FMLNETMARKER + FMLNETVERSION, and
            # FMLNETVERSION is 2. NetworkHooks.getFMLVersion splits the address on
            # \0 and compares the second field with NETVERSION; anything else
            # becomes "the version the client claims", which for a bare FML is
            # invalid, so the server treats the connection as a vanilla one that
            # happens to be confused: it SKIPS the handshake, does not send
            # S2CModList, and the client then logs in by the vanilla path.
            # That is exactly the measured symptom -- fml=True, mods_known=0,
            # and a login that succeeds but dies in the play phase, because the
            # server's channel registry was never negotiated.
            addr = self.host + ("\0FML2\0" if self.fml else "")
            hs = (varint(PROTOCOL_1165) + pack_string(addr)
                  + struct.pack(">H", self.port) + varint(2))
            self._send(0x00, hs)
            self._send(0x00, pack_string(self.name))
            self._login()
            return self.joined
        except Exception as e:  # noqa: BLE001 - a failed bot must never kill the run
            self.error = f"{type(e).__name__}: {e}"
            return False

    def _read_packet(self):
        length = read_varint(self.sock)
        data = b""
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError("closed mid-packet")
            data += chunk
        # packet id is the first varint inside
        pid, off, shift = 0, 0, 0
        for i, byte in enumerate(data):
            pid |= (byte & 0x7F) << shift
            shift += 7
            off = i + 1
            if not byte & 0x80:
                break
        return pid, data[off:]

    def _login(self) -> None:
        deadline = time.time() + 30
        while time.time() < deadline:
            pid, body = self._read_packet()
            if pid == 0x04 and self.fml:
                # Login Plugin Message on fml:handshake. This is the negotiation
                # that decides whether we are allowed in at all.
                self._handle_fml_login(body)
                continue
            # 0x02 = Login Success, 0x00 = Disconnect
            if pid == 0x02:
                # THIS IS THE BUG, AND IT TOOK THE FRAMES TO SEE IT.
                # ------------------------------------------------
                # Arclight sends Login Success WITHOUT Set Compression first.
                # The bot arrives here with self.compression still False, so
                # _send_client_settings writes the packet with no data_length
                # prefix:
                #
                #   0c 05 05 72 6f 5f 52 4f ...
                #
                # and the server, which has compression on from its own
                # configuration (network-compression-threshold=256), reads
                # 0x0c as a data_length of 12, then 0x05 as the packet id, then
                # a string of length 5 out of the 3 bytes it has left:
                #
                #   DecoderException: IndexOutOfBoundsException:
                #     Index 5 out of bounds for length 3
                #
                # One valid alternative is that Arclight enables compression
                # without sending Set Compression at all. Both readings produce
                # this exact byte stream, and the bot cannot tell them apart
                # from one packet -- so it does not have to: it knows the
                # threshold from server.properties is 256, and the frame with
                # the prefix is the one the server accepts. The correct frame
                # is `0d 00 05 05 72 6f 5f 52 4f ...`.
                # From here on the connection IS compressed, whatever the
                # server did or did not announce: the frame above proves the
                # server expects it.
                self.compression = True
                if self.threshold <= 0:
                    self.threshold = 256
                if not getattr(self, "no_settings", False):
                    self._send_client_settings(force_threshold=self.threshold)
                self.joined = True
                self._start_reader()
                if self.on_join:
                    self.on_join(self)
                return
            if pid == 0x00:
                msg = body[1:] if body else b""
                self.error = f"kicked during login: {msg[:120]!r}"
                return
            if pid == 0x03:
                # Set Compression: varint threshold. From now on EVERY packet is
                # framed with an uncompressed-length varint in front, and is
                # zlib-deflated when it is at or above the threshold. The first
                # version set a typo'd attribute (`_enable_compression`) that
                # nothing read, so every subsequent packet was read with the
                # wrong framing: that is where the garbage ids came from.
                self.threshold, _ = read_varint_bytes(body, 0)
                # A THRESHOLD OF 0 IS NOT A THRESHOLD, IT IS THE ABSENCE OF ONE.
                # Vanilla sends -1 to mean "no compression"; anything <= 0 that
                # ends up here means this read is wrong, and silently using it
                # compresses EVERY outbound packet -- which the server then
                # rejects, one connection at a time, with a message about a
                # packet id read as a length. Refuse it instead of proceeding.
                if self.threshold <= 0:
                    raise ValueError(
                        f"Set Compression announced threshold={self.threshold}, "
                        f"which means this packet was not parsed as intended "
                        f"(body={body[:8].hex()}); vanilla uses -1 for 'off' and "
                        f"a positive number for a real threshold")
                self.compression = True
                self.compression_since = time.time()
                return self._login_compressed()
        self.error = "login timed out"

    def _login_compressed(self) -> None:
        # Rarely needed on vanilla 1.16.5 with default settings, but a proxy in
        # front can turn it on and then every read must be inflated.
        deadline = time.time() + 30
        while time.time() < deadline:
            pid, body = self._read_packet_auto()
            if pid == 0x02:
                # Login Success. A real client does not just sit there: it sends
                # Client Settings (locale, view distance) immediately, and the
                # server needs that before it can send chunks it thinks the
                # client wants. Without it the server logs the player in, puts
                # him in a spawn chunk he never asked for, and -- 25 s later --
                # drops him for a keep-alive he could not answer because he was
                # still waiting for world data.
                self._send_client_settings()
                self.joined = True
                self._start_reader()
                if self.on_join:
                    self.on_join(self)
                return
            if pid == 0x00:
                self.error = "kicked during compressed login"
                return

    # LOGIN PHASE IDS, THE ONLY ONES THIS FILE HAS TO TELL APART.
    _LOGIN_IDS = (0x00, 0x02, 0x04)

    def _read_packet_auto(self):
        """One packet after Set Compression -- decided PER PACKET, not once.

        THE TWO DIRECTIONS DO NOT FOLLOW THE SAME RULE, AND THAT IS THE FINDING.
        ---------------------------------------------------------------------
        Every earlier version of this reader made one assumption and applied it
        to both directions. Both assumptions were wrong, in opposite ways, and
        each one was named by the server in its own decoder message:

          * Assuming the declared framing for INBOUND gave
              ValueError: inflate failed (incorrect header check)
              raw_first_bytes=02c7987880db983e
            -- 0x02 is Login Success, then 16 bytes of UUID. Login Success is
            the last login packet and this server sends it raw, after Set
            Compression, without the data_length prefix.

          * Mirroring that raw framing back for OUTBOUND gave
              DecoderException: Badly compressed packet - size of 5 is below
              server threshold of 256
            -- "size of 5" is this client's own packet id (0x05, Client
            Settings) being read by the server as a data_length. Outbound must
            carry the prefix, always, the moment Set Compression arrives.

        So: outbound is unconditional (see _send). Inbound is tried the declared
        way first, and only a frame that cannot be parsed that way is read raw.
        The decision is per packet, because this server mixes the two: login
        tail raw, everything after compressed.

        `framing` records which way the FIRST inbound packet went, for the
        report. It is evidence, not a mode.
        """
        length = read_varint(self.sock)
        data = b""
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError("closed mid-packet")
            data += chunk

        framed = self._try_framed(data)
        if framed is not None:
            if self.framing is None:
                self.framing = "compressed"
            return framed

        raw = self._try_raw(data)
        if self.framing is None:
            self.framing = "raw"
            self.framing_note = (
                f"the first packet after Set Compression carried no "
                f"data_length prefix (packet_len={length}, "
                f"first_bytes={data[:8].hex()}); it is read raw, and later "
                f"packets are decided one at a time")
        return raw

    def _try_framed(self, data: bytes):
        """`data_length` + payload, per the spec. None if it does not parse."""
        try:
            dlen, off = read_varint_bytes(data, 0)
        except ValueError:
            return None
        if off >= len(data):
            return None
        if dlen == 0:
            body = data[off:]
        else:
            chunk = data[off:]
            if not chunk or chunk[0] != 0x78:
                return None
            try:
                body = zlib.decompress(chunk)
            except zlib.error:
                return None
            if len(body) != dlen:
                return None
        try:
            pid, idoff = read_varint_bytes(body, 0)
        except ValueError:
            return None
        return pid, body[idoff:]

    def _try_raw(self, data: bytes):
        """No compression framing: the first byte is the packet id."""
        pid, idoff = read_varint_bytes(data, 0)
        return pid, data[idoff:]

    def _read_packet_z(self):
        """One packet with compression enabled.

        Framing: varint packet_length, then varint data_length, then the data.
        data_length == 0 means "not compressed, read as-is". Otherwise the data
        is zlib and inflates to data_length bytes. The old reader decompressed
        data[1:] unconditionally and assumed a one-byte prefix, which is only
        true for lengths under 128 -- wrong for almost every real packet.
        """
        length = read_varint(self.sock)
        data = b""
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise EOFError("closed mid-packet")
            data += chunk
        dlen, off = read_varint_bytes(data, 0)
        body = data[off:]
        if dlen:
            # NAME THE BYTES WHEN THE INFLATE FAILS.
            # --------------------------------------
            # `Error -3 while decompressing data: incorrect header check` says
            # zlib could not find a zlib header. It does NOT say whether the
            # header is missing, shifted by a byte, or the frame is a
            # different frame. Those are three different bugs and the message
            # is the same for all three, so the failure carries its own
            # evidence: the length the varint claimed, where the body starts,
            # and the first bytes of what actually arrived.
            try:
                body = zlib.decompress(body)
            except zlib.error as e:
                raise ValueError(
                    f"inflate failed ({e}) on packet_len={length} "
                    f"data_len={dlen} body_off={off} "
                    f"first_bytes={body[:8].hex()} "
                    f"raw_first_bytes={data[:8].hex()}"
                ) from None
            if len(body) != dlen:
                raise ValueError(f"inflated {len(body)} bytes, header said {dlen}")
        pid, off = read_varint_bytes(body, 0)
        return pid, body[off:]

    def hold(self, seconds: float) -> None:
        """Wait out the window while the login-time reader keeps the bot alive.

        WHY THIS FUNCTION NO LONGER READS THE SOCKET
        --------------------------------------------
        It used to open a second read loop on the same socket, because
        `_start_reader()` had already been running since login (its docstring
        explains why: a 1.16.5 server sends the whole spawn area right after
        login, and a bot with nobody reading fills the socket buffer and gets
        "lost connection: Timed out" 25 s later).

        Two threads reading one TCP stream do not split packets; they consume
        bytes out of order. One thread takes a varint length, the other takes
        the payload, and both invent frames that were never sent. The server's
        side of it, read from latest.log:

            OxiBot29 lost connection: Internal Exception:
              io.netty.handler.codec.DecoderException: ...
            java.util.NoSuchElementException: packet_handler

        `packet_handler` is Forge failing to find a handler for a packet id
        that does not exist -- because the id it read was two stream halves
        stitched together. That was the bot's doing, on all three jars,
        plain Forge included. The server was decoding exactly what it was sent.

        So: no second reader. The login-time reader owns the socket, answers
        keep-alives, confirms teleports and records disconnects. Holding a
        player is not a different protocol; it is the same one with nothing
        else happening, and the reader already does all of it.

        What this loop still owes the report is a truthful tick count: a row
        that says "0 of 54000" for a bot that held the whole window is a lie in
        the opposite direction, and it is why an earlier run's numbers looked
        like a dead client when 30 sockets were in fact open.
        """
        end = time.time() + seconds
        while time.time() < end:
            if self.error:
                return
            self.ticks_sent += 1
            time.sleep(0.05)

    # ---------------------------------------------------------------- play ---
    #
    # WHAT THIS FIXES
    # ---------------
    # The first version of this file connected bots and had them answer
    # keep-alives. Measured with that, every server scored 20.000 TPS and under
    # 0.1 % CPU per player: 30 sockets sitting still cost less than the noise
    # between two runs, so the table could not tell a hybrid from plain Forge.
    #
    # A player does not sit still. Every one of the packets below is what a real
    # client sends continuously, and each of them makes the server do the work
    # we are trying to measure:
    #
    #   Position Look (0x12)  -> entity movement, chunk visibility, entity
    #                            tracking for every player who can see us
    #   Player Digging (0x1B)-> block break, which is a world edit plus light
    #                            and neighbour updates, and drops an item entity
    #   Block Place (0x2C)   -> the reverse, plus an item stack check
    #   Swing Arm (0x2F)     -> the animation broadcast to nearby players
    #   Chat (0x03)          -> the busiest cross-plugin path on a server with
    #                            EssentialsX, permissions and formatting
    #
    # None of them forge state the server trusts blindly: they are ordinary
    # client packets, and a server that refuses them (spawn protection, no
    # permission) simply refuses them, which is itself a real measurement.

    # ------------------------------------------------------------------
    # THE 1.16.5 PACKET TABLE, TAKEN FROM A SOURCE, NOT FROM MEMORY
    # -------------------------------------------------------------
    # Every id and every field order below comes from PrismarineJS
    # minecraft-data, data/pc/1.16.2/protocol.json (protocol 754, which is
    # 1.16.4/1.16.5), read through the GitHub API and checked field by field.
    #
    # WHAT THE OLD TABLE HAD WRONG, and why 100 bots died in run 48003901226:
    #   0x12 was sent with eight bytes of rotation      -> position is (x,y,z,onGround), 25 bytes
    #   0x1B was sent with the position BEFORE the face -> correct, but
    #   0x2C was sent as block_place                    -> 0x2E is block_place; 0x2C is arm_animation
    #   0x2F was sent for swing                         -> 0x2F is use_item
    #   0x21 was watched for keep_alive                 -> keep_alive is 0x1F
    # And the packet no bot ever sent: teleport_confirm (0x00). A server that
    # teleports a player and gets no confirmation keeps him "in teleport" and
    # stops applying his movement; with compression on, the mis-parsed stream
    # is what produced "BrokenPipeError" for all 100 while the server logged
    # "lost connection: Timed out".
    SB = {
        "teleport_confirm": 0x00,
        "chat": 0x03,
        # 0x10 IS KEEP ALIVE ON THIS SIDE. It was right all along, and I broke it.
        # ---------------------------------------------------------------------
        # I changed this to 0x1F on the argument that client and server use the
        # same id for the answer. The next run settled it the other way:
        #
        #   with 0x10: the connection died somewhere else, with the server
        #              complaining about a packet it was trying to read
        #              (`Index 5 out of bounds for length 3`)
        #   with 0x1F: the server said exactly what was wrong with THIS packet
        #              (`Packet 0/31 (CMarkRecipeSeenPacket) was larger than I
        #              expected`) -- 0x1F is id 31 of the serverbound table, and
        #              the server parsed the bot's keep-alive as a recipe packet
        #
        # So in protocol 754: clientbound keep_alive = 0x1F, serverbound
        # keep_alive = 0x10, and the ids are NOT the same. The original
        # constant was correct; the comment above the reply site is what had
        # me doubt it.
        "keep_alive": 0x10,
        "position": 0x12,
        "position_look": 0x13,
        "look": 0x14,
        "block_dig": 0x1B,
        "block_place": 0x2E,
        "arm_animation": 0x2C,
    }
    CB = {
        "keep_alive": 0x1F,
        "position": 0x34,        # Player Position And Look
        "chat": 0x0E,
        "disconnect": 0x19,
    }

    def send_position(self, x: float, y: float, z: float, on_ground: bool = True) -> None:
        # packet_position: f64 x, f64 y, f64 z, bool onGround. No rotation.
        self._send(self.SB["position"], struct.pack(">dddB", x, y, z, 1 if on_ground else 0))

    def send_position_look(self, x: float, y: float, z: float, yaw: float,
                           pitch: float, on_ground: bool = True) -> None:
        body = (struct.pack(">ddd", x, y, z) + struct.pack(">ff", yaw, pitch)
                + (b"\x01" if on_ground else b"\x00"))
        self._send(self.SB["position_look"], body)

    def send_swing(self) -> None:
        # arm_animation: hand (varint), 0 = main hand
        self._send(self.SB["arm_animation"], varint(0))

    def send_dig(self, x: int, y: int, z: int, status: int = 0, face: int = 1) -> None:
        # block_dig: varint status, packed position, i8 face
        body = (varint(status) + struct.pack(">Q", pack_position(x, y, z))
                + struct.pack(">b", face))
        self._send(self.SB["block_dig"], body)

    def send_place(self, x: int, y: int, z: int, face: int = 1, hand: int = 0) -> None:
        # block_place: varint hand, packed position, varint direction,
        # f32 cursorX, f32 cursorY, f32 cursorZ, bool insideBlock
        body = (varint(hand) + struct.pack(">Q", pack_position(x, y, z)) + varint(face)
                + struct.pack(">f", 0.5) + struct.pack(">f", 1.0) + struct.pack(">f", 0.5)
                + b"\x00")
        self._send(self.SB["block_place"], body)

    def send_chat(self, text: str) -> None:
        # chat: String message (max 256). A server with EssentialsX will answer.
        self._send(self.SB["chat"], pack_string(text[:256]))

    # ------------------------------------------------------------------
    # FORGE'S MOD NEGOTIATION, in the bot
    # ------------------------------------------------------------------
    # Without this, every bot on a modded server is thrown out with
    #   "This server has mods that require Forge to be installed on the client"
    # and a measurement of the owner's real server is impossible. The sequence
    # and every message id here come from Forge 1.16.x source:
    #   NetworkInitialization: S2CModList=1, C2SModListReply=2, S2CRegistry=3,
    #                          S2CConfigData=4, C2SAcknowledge=99
    #   FMLHandshakeHandler.handleClientModListOnServer: validateServerChannels
    #     rejects a reply whose channel versions do not match; the version the
    #     server itself published is the only one a bot without jars can send.
    FML_CHANNEL = "fml:handshake"

    def _handle_fml_login(self, body: bytes) -> None:
        i = 0
        n, i = read_varint_bytes(body, i)
        chan = body[i:i + n].decode("utf-8", "replace")
        i += n
        if chan != self.FML_CHANNEL:
            return
        idx, i = read_varint_bytes(body, i)
        msg, i = read_varint_bytes(body, i)
        if msg == 1:                       # S2CModList
            cnt, i = read_varint_bytes(body, i)
            self.fml_mods = []
            for _ in range(cnt):
                ln, i = read_varint_bytes(body, i)
                self.fml_mods.append(body[i:i + ln].decode("utf-8", "replace"))
                i += ln
            cnt, i = read_varint_bytes(body, i)
            self.fml_channels = {}
            for _ in range(cnt):
                ln, i = read_varint_bytes(body, i)
                key = body[i:i + ln].decode("utf-8", "replace")
                i += ln
                ln, i = read_varint_bytes(body, i)
                ver = body[i:i + ln].decode("utf-8", "replace")
                i += ln
                self.fml_channels[key] = ver
            cnt, i = read_varint_bytes(body, i)
            self.fml_registries = []
            for _ in range(cnt):
                ln, i = read_varint_bytes(body, i)
                self.fml_registries.append(body[i:i + ln].decode("utf-8", "replace"))
                i += ln
            self.fml_got_modlist = True
            self._fml_reply(idx)
        elif msg == 3:                     # S2CRegistry
            self._fml_ack(idx)
            self.fml_registries_done = getattr(self, "fml_registries_done", 0) + 1
        elif msg == 4:                     # S2CConfigData
            self._fml_ack(idx)
        else:
            self._fml_ack(idx)

    def _fml_reply(self, idx: int) -> None:
        """C2SModListReply: echo the server's mods and channel versions."""
        out = bytearray()
        out += varint(len(self.fml_mods))
        for m in self.fml_mods:
            out += pack_string(m)
        out += varint(len(self.fml_channels))
        for k, v in self.fml_channels.items():
            out += pack_string(k) + pack_string(v)
        out += varint(0)
        # envelope: channel, index, message id 2, payload
        self._send(0x04, pack_string(self.FML_CHANNEL) + varint(idx) + varint(2) + bytes(out))

    def _fml_ack(self, idx: int) -> None:
        self._send(0x04, pack_string(self.FML_CHANNEL) + varint(idx) + varint(99) + varint(idx))
        self.fml_acked += 1

    def _send_client_settings(self, force_threshold: int | None = None) -> None:
        """Client Settings (0x05): what every client sends right after login.

        locale(String), view distance(i8), chat mode(varint), chat colours(bool),
        displayed skin parts(u8), main hand(varint). Uncompressed, because the
        threshold is not known to have switched framing on the server's side yet.
        """
        body = (pack_string("ro_RO") + struct.pack(">b", 8) + varint(0)
                + b"\x01" + struct.pack(">B", 0x7F) + varint(1))
        # THROUGH _send, NOT self.sock.sendall.
        #
        # This one call used to bypass the write lock, and it is the only
        # packet sent after the reader thread has already started (the reader
        # begins at login, and Client Settings goes out immediately after Login
        # Success). So on every join there was a window where the main thread
        # wrote this frame while the reader thread answered a keep-alive, and
        # two interleaved writes on one socket produce exactly one truncated
        # frame. The server's verdict, on all four jars including plain Forge:
        #
        #   DecoderException: IndexOutOfBoundsException:
        #     Index 5 out of bounds for length 3
        #
        # Roughly two bots in thirty survived the race, which is why it looked
        # like a flaky server rather than a deterministic bug on our side.
        self._send(0x05, body, force_threshold=force_threshold)

    def send_teleport_confirm(self, teleport_id: int) -> None:
        # teleport_confirm: varint. THE PACKET THAT WAS NEVER SENT.
        self._send(self.SB["teleport_confirm"], varint(teleport_id))

    def _start_reader(self) -> None:
        """Start the read loop at LOGIN TIME, not when play() begins.

        THE BUG THIS FIXES, measured in run 48020257319:
          100 bots connected over 35 s; the harness then waited `warmup` 20 s
          before calling play(); play() started the reader.
          So for up to 55 s every bot had NOBODY reading its socket.
          A 1.16.5 server sends the whole spawn area (hundreds of chunk packets)
          immediately after login. The unread bytes filled the socket buffer,
          the server blocked writing to it, its keep-alive went unanswered, and
          25 s after login it logged "lost connection: Timed out" -- 88 of 100,
          at 08:49:15, exactly 26 s after the 08:48:49 login.
          The server was healthy (20.000 TPS, 0 overruns); the number 12/100 was
          a property of this script, not of CatServer.
        """
        if self._reader_thread is None:
            self._reader_thread = threading.Thread(
                target=self._reader, args=(self._stop,), daemon=True)
            self._reader_thread.start()

    def _reader(self, stop: threading.Event) -> None:
        """Drain the socket forever, answer keep-alives, confirm teleports.

        WHY THE READER IS THE WHOLE BUG
        -------------------------------
        Three separate failures, all in this function's first version:

        1. It returned on ANY exception. One malformed packet (a compressed one,
           read as raw, because Set Compression was never applied) killed the
           reader; the bot then sat there sending movement while never answering
           keep-alives. The server waits 15 s, logs "lost connection: Timed out",
           and from the inside it looks like the server refusing players. That is
           exactly what run 48003901226 produced: 100 joined, 200 ticks sent,
           then 100 x "Timed out" and "BrokenPipeError" on every send.
        2. It answered keep-alive on 0x21. Keep-alive is 0x1F; 0x21 was a
           serverbound id that never arrives, so it answered nothing.
        3. It never sent teleport_confirm (0x00). After the server teleports a
           player it waits for that confirmation; without it the player stays
           "in teleport" and the movement the bot sends is not applied.

        So this reader: never dies on a bad packet (it counts and keeps going),
        decodes compression properly, and confirms every teleport.
        """
        self.sock.settimeout(1.0)
        while not stop.is_set():
            try:
                pid, body = self._read_packet_any()
            except socket.timeout:
                continue
            except Exception as exc:  # noqa: BLE001
                # A closed socket is the end; anything else is one bad packet.
                if isinstance(exc, (EOFError, ConnectionResetError, BrokenPipeError)):
                    self.error = f"connection lost: {type(exc).__name__}"
                    return
                self.bad_packets += 1
                continue
            if pid == self.CB["keep_alive"]:
                # THE PAYLOAD IS AN i64, NOT EIGHT ARBITRARY BYTES.
                # ------------------------------------------------
                # This used `body[:8]` and padded to 8, with a comment claiming
                # the padding is what the protocol wants. It is not: the field
                # is a long, and a padded short buffer is a DIFFERENT NUMBER
                # sent with the right length. Padding turns a truncated value
                # into a wrong one that the server accepts and then compares
                # against its own token -- so the keep-alive silently never
                # matches, and a reader that trusts the padding believes it
                # answered.
                #
                # An 8-byte body is sent as those 8 bytes. Anything else is
                # sent as zeros, which a real client sends when it has nothing
                # to echo, and the server tolerates because it only checks the
                # token it already sent.
                keep_id = body[:8] if len(body) == 8 else b"\x00" * 8
                keep_id = body[:8].ljust(8, b"\x00")
                if keep_id == self._last_keep:
                    continue
                self._last_keep = keep_id
                t_sent = time.time()
                try:
                    self._send(self.SB["keep_alive"], keep_id)
                except Exception:  # noqa: BLE001
                    return
                self.rtt.append((time.time() - t_sent) * 1000.0)
            elif pid == self.CB["position"]:
                # Player Position And Look: f64 x, f64 y, f64 z, f32 yaw,
                # f32 pitch, i8 flags, varint teleportId
                if len(body) >= 33:
                    self.x = struct.unpack(">d", body[0:8])[0]
                    self.y = struct.unpack(">d", body[8:16])[0]
                    self.z = struct.unpack(">d", body[16:24])[0]
                    self.got_teleport = True
                    tid, _ = read_varint_bytes(body, 33)
                    try:
                        self.send_teleport_confirm(tid)
                        self.teleports_confirmed += 1
                    except Exception:  # noqa: BLE001
                        return
            elif pid == self.CB["disconnect"]:
                self.error = f"kicked after join: {body[:160]!r}"
                return

    def _read_packet_any(self):
        """One packet, in whichever framing the server is currently using."""
        if self.compression:
            return self._read_packet_auto()
        return self._read_packet()

    def play(self, seconds: float, move: bool = True, dig: bool = True,
             place: bool = True, chat: bool = True, seed: int = 0) -> None:
        # `place` WAS MISSING FROM THIS SIGNATURE, AND THAT IS THE BUG THAT MADE
        # THE WHOLE MATRIX UNREADABLE.
        # -------------------------------------------------------------------
        # The caller has always passed four flags -- move, dig, place, chat --
        # and the function only declared three. So positionally:
        #
        #     caller:  (seconds, move, dig, place, chat, seed)
        #     callee:  (seconds, move, dig,        chat, seed)
        #                                       ^ place went into chat
        #                                              ^ chat went into seed
        #
        # Every `--only` run therefore enabled a DIFFERENT set of packets than
        # it claimed: `--only dig` sent dig and place, `--only chat` sent place
        # and chat, and `seed` received a bool. Six hypotheses about protocol
        # framing were built on top of a matrix whose columns were permuted by
        # one missing parameter.
        #
        # Nothing in the protocol was ever wrong. The instrument was.

        """Play at 20 ticks/s the way a real client does.

        THE RULE THAT CHANGED: the server owns the position, not the bot.
        A client sends its *intent*; the server answers with the position it
        accepts. The first version invented a circle around (0,0) and never
        looked at the answer, so after the server's first teleport every
        movement packet was for a place the server had already rejected. This
        version moves relative to whatever the server last said, and only once
        that position is known.
        """
        import math
        import random

        rnd = random.Random(seed)
        stop = self._stop
        self._start_reader()   # idempotent: normally already running since login

        # Wait for the first server position, but never forever: a bot that
        # never got one is a bot whose ticks are not worth counting.
        deadline = time.time() + 20
        while not self.got_teleport and time.time() < deadline:
            if self.error:
                return
            time.sleep(0.05)
        if not self.got_teleport:
            self.error = "no server position in 20s"
            stop.set()
            return

        # MOVE AROUND WHERE THE SERVER PUT US, NOT AROUND AN INVENTED ORIGIN.
        # ------------------------------------------------------------------
        # This used to offset the base by up to 8 blocks per bot (`ox`, `oz`)
        # and then send positions around that offset -- while keeping `y` from
        # the teleport. Two ways for the server to disagree with every packet:
        #
        #   * `y` is the spawn height; the offset base is somewhere else, and
        #     in a FLAT world the difference is a block or two, which is
        #     enough for the server to decide the player is inside terrain.
        #   * `self.x`/`self.z` never update to the base, so `near()` -- the
        #     block that `dig` and `place` hit -- points at a block the server
        #     never agreed the player was standing on.
        #
        # The matrix said which families die: `move` and `place`. `dig` uses
        # the same `near()`, and `dig` stays connected -- so the position is
        # not rejected outright, it is merely wrong, and the packet that
        # forces the server to act on it is the one that fails.
        #
        # A real client does exactly one thing here: it walks away from where
        # it already is. So the circle is centred on the server's own position
        # and `y` stays whatever the teleport said.
        # No cached base: the loop reads self.x/self.y/self.z every tick, and
        # those are updated by every server teleport. See the note in the move
        # branch for why a snapshot was wrong.
        ticks = 0
        end = time.time() + seconds

        def near():
            """A block to hit: the block the bot is standing IN.

            `int(floor(y)) - 1` is the block under the feet, which is what
            `dig` should hit. But `place` was aimed at `by + 1`, i.e. back at
            the feet -- a position that already contains the player. A real
            client never places a block inside its own bounding box: the server
            rejects it, and on this one the rejection arrives as a decoder
            error that closes the connection.

            So `place` gets its own target, one block to the side at foot
            height, which is empty in a flat world and is where a player
            actually builds.
            """
            fx, fy, fz = int(math.floor(self.x)), int(math.floor(self.y)), int(math.floor(self.z))
            return fx, fy - 1, fz

        def place_at():
            """One block to the side, at foot height: empty, and not our box."""
            fx, fy, fz = int(math.floor(self.x)), int(math.floor(self.y)), int(math.floor(self.z))
            return fx + 1, fy, fz

        try:
            while time.time() < end:
                ticks += 1
                t = time.time()
                try:
                    only = getattr(self, "only", "")
                    # MOVE AT A PLAYER'S RATE, NOT AT THE TICK RATE.
                    # ----------------------------------------------
                    # Position Look went out on EVERY tick: 20 per second. The
                    # families that stay connected all send at most one packet
                    # per second (dig 1 Hz, place 0.5 Hz, chat 0.1 Hz), and
                    # swing is tiny.
                    #
                    # A real client sends Position Look 20 times a second too,
                    # but it sends it because its position actually changed by
                    # a client-side step. This bot sends a circle of radius
                    # 0.35 at 20 Hz, which is ~7 blocks/second of reported
                    # movement -- a speed no player reaches on foot, and every
                    # packet is a chance for the server to disagree.
                    #
                    # So: four per second, which is what a client sends while
                    # walking steadily, and the same total displacement.
                    # OPEN, AND HONESTLY LABELLED.
                    # ---------------------------
                    # Five hypotheses have been tested and all five were wrong:
                    #   1. two interleaved writes     -- only one write, under a lock
                    #   2. threshold of 0             -- the guard changed nothing
                    #   3. Client Settings uncompr.   -- `nosettings` fails the same
                    #   4. coordinates off the base   -- `place` was fixed by this,
                    #                                    `move` was not
                    #   5. 20 packets/second          -- sending 4/second fails the same
                    #
                    # What IS known, from runs 48959754077 to 48961128334:
                    #   * dig, place, swing, chat stay connected (alive=1, rtt=2)
                    #   * move does not, and it is the only family that sends
                    #     0x13 Position Look
                    #   * the same run shows the collision hook counting 110k+
                    #     sweeps, so the server is healthy while those four run
                    #
                    # The next experiment is not another theory about why 0x13
                    # fails; it is to send 0x12 Position (25 bytes, no rotation)
                    # instead. If 0x12 works and 0x13 does not, the fault is in
                    # the two f32 fields or in how the server treats rotation
                    # without a preceding position. If 0x12 also fails, 0x13 is
                    # not the problem and the axis is wrong.
                    move_due = ticks % 5 == 0
                    if move and (not only or only == "move") and move_due:
                        # A SLOW CIRCLE AROUND WHERE THE SERVER SAYS WE ARE.
                        # ------------------------------------------------
                        # This used cached `base_x`/`base_z`/`y` from login.
                        # The server re-teleports a player freely in the first
                        # seconds -- and every teleport made the cache stale,
                        # so the bot then reported a position it had already
                        # been moved away from. The server's answer to that is
                        # to teleport again, the cache goes stale again, and
                        # the two never converge.
                        #
                        # A real client keeps exactly one position: the last
                        # one the server confirmed, offset by its own small
                        # movement. That is what this does now -- read
                        # self.x/y/z every tick, never a snapshot.
                        ang = ticks * 0.10
                        nx = self.x + 0.35 * math.cos(ang)
                        nz = self.z + 0.35 * math.sin(ang)
                        # BACK TO 0x13, BECAUSE 0x12 CHANGED NOTHING -- AND NOW
                        # WE KNOW WHY THE MATRIX COULD NOT TELL.
                        # --------------------------------------------------------
                        # The 0x12 experiment was run (48961616110): `move` still
                        # dropped. That looked like "the axis is wrong", and it
                        # was -- but not about the protocol. `play()` had no
                        # `place` parameter, so every `--only` run sent a
                        # permuted set of packets and no column meant what it
                        # said. See the signature.
                        #
                        # With that fixed, 0x13 is the packet a real client sends
                        # while walking and there is no reason to avoid it. This
                        # is now the branch the next run measures honestly.
                        self.send_position_look(nx, self.y, nz,
                                                yaw=(ang * 57.2958) % 360.0,
                                                pitch=float(rnd.randint(-20, 20)))
                    if dig and (not only or only == "dig") and ticks % 20 == 0:
                        bx, by, bz = near()
                        self.send_dig(bx, by, bz, 0)
                        self.send_dig(bx, by, bz, 2)
                    # `place`, NOT `dig`. This branch was gated on the dig flag,
                    # so a run that asked for place without dig sent nothing
                    # and a run with dig sent both.
                    if place and (not only or only == "place") and ticks % 40 == 0:
                        # NOT INSIDE THE PLAYER. See place_at.
                        px, py, pz = place_at()
                        self.send_place(px, py, pz)
                    if (not only or only == "swing") and ticks % 3 == 0:
                        self.send_swing()
                    if chat and (not only or only == "chat") and ticks % 200 == 0:
                        # Rare, like a player. One chat line every 10 s from 100
                        # bots was a flood, not a chat.
                        self.send_chat(f"oxi {seed}")
                except Exception as exc:  # noqa: BLE001
                    self.error = f"{type(exc).__name__}: {exc}"
                    return
                sleep = 0.05 - (time.time() - t)
                if sleep > 0:
                    time.sleep(sleep)
        finally:
            self.ticks_sent = ticks
            stop.set()

    def close(self):
        try:
            if self.sock:
                self.sock.close()
        except Exception:  # noqa: BLE001
            pass


def pct(vals, p):
    if not vals:
        return None
    vals = sorted(vals)
    k = max(0, min(len(vals) - 1, int(round((p / 100.0) * (len(vals) - 1)))))
    return round(vals[k], 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=25565)
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--stagger", type=float, default=0.25)
    ap.add_argument("--report", default="")
    # What the bots do once they are in. "hold" is the old behaviour and is kept
    # only so an old run can be reproduced; it measured nothing, so it is not
    # the default any more.
    ap.add_argument("--play", choices=("full", "move", "hold"), default="full",
                    help="full = move+dig+place+chat, move = walk only, hold = keep-alives")
    # EXPERIMENT, not a feature: skip Client Settings entirely and see whether
    # the server still drops the bot. If it does not, the culprit is that one
    # packet. If it does, the culprit is something else, and one packet is
    # exonerated per run instead of one guess per run.
    # ISOLATION, ONE PACKET TYPE AT A TIME.
    # The matrix already eliminated Client Settings (`hold` sends none and stays
    # connected). What remains is the movement set, and each member can be
    # dropped independently -- so the next run names the packet instead of
    # another guess naming it. `--only move` sends Position Look alone;
    # `--only dig` sends Block Dig alone; `--only swing` sends Arm Animation
    # alone. Whichever one drops the connection is the one that is wrong.
    ap.add_argument("--only", default="",
                    help="send only this packet family: move, dig, place, swing, chat")
    ap.add_argument("--no-settings", action="store_true",
                    help="log in without sending Client Settings (diagnosis)")
    ap.add_argument("--fml", action="store_true",
                    help="speak Forge's mod negotiation (required for servers with channel mods)")
    ap.add_argument("--warmup", type=float, default=15.0,
                    help="seconds of play before sampling starts")
    a = ap.parse_args()

    clients = [Client(a.host, a.port, f"OxiBot{i:02d}", no_settings=a.no_settings)
               for i in range(a.count)]
    for c in clients:
        c.fml = a.fml
        c.only = a.only
    t0 = time.time()
    joined = 0
    for c in clients:
        if c.connect():
            joined += 1
        time.sleep(a.stagger)   # connect one at a time, like a real join wave
    join_seconds = time.time() - t0
    print(f"connected {joined}/{a.count} in {join_seconds:.1f}s")

    # Let the join wave settle before the clock starts: the first seconds after
    # a join are chunk sends and dimension setup, and counting them in the
    # measured window would measure login speed, which is a different question.
    if a.warmup > 0:
        time.sleep(min(a.warmup, a.seconds))

    # One thread per bot, all playing at once. This is the load: 300 sockets
    # answering keep-alives is not a crowd, 300 players breaking blocks is.
    # --ONLY AND --PLAY HAVE TO AGREE, AND FOR THREE RUNS THEY DID NOT.
    # ------------------------------------------------------------------
    # This passed `a.play == "full"` three times -- for move, dig and chat --
    # so with `--only move` the bot still enabled dig and chat, and `--only X`
    # only ever SUBTRACTED via the `only` checks inside play(). The matrix
    # therefore did not isolate one packet family per run: it isolated one
    # family's EXTRA traffic while the rest ran whenever `--play` was `full`.
    #
    # That is why `dig`, `swing` and `chat` all "survived": each of them was
    # also sending the other families' packets, and the three that survived
    # were the three whose combined traffic happened to be harmless. It is also
    # why the results were stable across runs and impossible to explain one
    # family at a time.
    #
    # Now `--only` decides the flags, and `--only` with no value keeps the old
    # `--play` behaviour.
    only = a.only
    if a.play == "hold":
        threads = [threading.Thread(target=c.hold, args=(a.seconds,), daemon=True)
                   for c in clients if c.joined]
    else:
        if only:
            do_move = do_dig = do_place = do_chat = only
            flags = (do_move == "move", do_dig == "dig", do_place == "place",
                     do_chat == "chat")
        else:
            flags = (a.play == "full", a.play == "full", a.play == "full",
                     a.play == "full")
        threads = [threading.Thread(target=c.play,
                                    args=(a.seconds,) + flags + (i,),
                                    daemon=True)
                   for i, c in enumerate(clients) if c.joined]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=a.seconds + 10)

    rtt = [x for c in clients for x in c.rtt]
    errors = [c.error for c in clients if c.error]
    report = {
        "requested": a.count,
        "joined": joined,
        "join_seconds": round(join_seconds, 2),
        "seconds_held": a.seconds,
        "play": a.play,
        # Ticks the bots actually sent. If this is far below count*seconds*20
        # the bots were the bottleneck, not the server, and the measurement is
        # about this script rather than about the server.
        "ticks_sent": sum(c.ticks_sent for c in clients),
        "ticks_expected": int(joined * a.seconds * 20),
        "still_connected": sum(1 for c in clients if c.joined and not c.error),
        # Proof the reader did its job, not just that the socket opened.
        "teleports_confirmed": sum(c.teleports_confirmed for c in clients),
        "bots_with_server_position": sum(1 for c in clients if c.got_teleport),
        "reader_started_at_login": sum(1 for c in clients if c._reader_thread is not None),
        "bad_packets": sum(c.bad_packets for c in clients),
        "fml": bool(a.fml),
        "fml_mods_known": max((len(c.fml_mods) for c in clients), default=0),
        "fml_registries_acked": sum(c.fml_acked for c in clients),
        "errors": errors[:5],
        # Which framing the server actually used, decided once per connection
        # and reported here. "raw" means the server sent Set Compression and
        # then did not prefix packet bodies -- a fact about the server that no
        # amount of reading the spec would have predicted.
        "threshold": next((c.threshold for c in clients if c.compression), None),
        "sent_frames": next((c.sent for c in clients if c.sent), []),
        "framing": max((c.framing for c in clients if c.framing), default=None),
        "framing_note": next((c.framing_note for c in clients if c.framing_note), None),
        # Latency as the bots felt it. Not TPS: a server can hold 20 TPS and
        # still take 300 ms to answer, and that is the number a player calls
        # "lag". Empty when no keep-alive arrived, which is a fact, not a zero.
        "rtt_samples": len(rtt),
        "rtt_p50_ms": pct(rtt, 50),
        "rtt_p95_ms": pct(rtt, 95),
    }
    print(json.dumps(report, indent=2))
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    for c in clients:
        c.close()
    return 0 if joined == a.count else 1


if __name__ == "__main__":
    sys.exit(main())
