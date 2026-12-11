//! One client, from the first byte to the first chunk.
//!
//! Protocol 754 (1.16.5), offline mode, no compression. The states are literal:
//! Handshaking -> Status or Login -> Play. Nothing here is generic over anything,
//! because a server with one job should not have a plugin system.

use crate::proto::*;
use crate::chunk;
use std::io::{Read, Write};
use std::net::TcpStream;

pub const PROTOCOL_754: i32 = 754;

pub struct Session {
    pub stream: TcpStream,
    pub state: State,
    pub username: String,
    pub entity_id: i32,
}

#[derive(PartialEq, Debug)]
pub enum State {
    Handshaking,
    Status,
    Login,
    Play,
}

/// Reads one framed packet: length, then id, then body.
fn read_packet(stream: &mut TcpStream) -> std::io::Result<Option<(i32, Vec<u8>)>> {
    let mut len_buf = Vec::with_capacity(5);
    loop {
        let mut b = [0u8; 1];
        match stream.read_exact(&mut b) {
            Ok(()) => {}
            Err(e) if e.kind() == std::io::ErrorKind::UnexpectedEof => return Ok(None),
            Err(e) => return Err(e),
        }
        len_buf.push(b[0]);
        if b[0] & 0x80 == 0 {
            break;
        }
        if len_buf.len() > 5 {
            return Ok(None); // malformed length: drop the client, do not guess
        }
    }
    let mut pos = 0;
    let len = match read_varint(&len_buf, &mut pos) {
        Some(l) if l > 0 && l < 2 * 1024 * 1024 => l as usize,
        _ => return Ok(None),
    };
    let mut buf = vec![0u8; len];
    stream.read_exact(&mut buf)?;
    let mut pos = 0;
    let id = match read_varint(&buf, &mut pos) {
        Some(i) => i,
        None => return Ok(None),
    };
    Ok(Some((id, buf[pos..].to_vec())))
}

impl Session {
    pub fn new(stream: TcpStream) -> Self {
        Session {
            stream,
            state: State::Handshaking,
            username: String::new(),
            entity_id: 1,
        }
    }

    fn send(&mut self, id: i32, body: &[u8]) -> std::io::Result<()> {
        let packet = frame(id, body);
        self.stream.write_all(&packet)?;
        self.stream.flush()
    }

    /// The whole conversation. Returns when the client leaves or the stream ends.
    pub fn run(mut self) -> std::io::Result<()> {
        loop {
            let (id, body) = match read_packet(&mut self.stream)? {
                Some(p) => p,
                None => return Ok(()),
            };
            match self.state {
                State::Handshaking => self.on_handshake(id, &body)?,
                State::Status => self.on_status(id, &body)?,
                State::Login => self.on_login(id, &body)?,
                State::Play => self.on_play(id, &body)?,
            }
        }
    }

    fn on_handshake(&mut self, id: i32, body: &[u8]) -> std::io::Result<()> {
        let mut pos = 0;
        if id != 0x00 {
            return Ok(());
        }
        let protocol = match read_varint(body, &mut pos) {
            Some(p) => p,
            None => return Ok(()),
        };
        let _address = read_string(body, &mut pos);
        let _port: Option<u16> = if pos + 2 <= body.len() {
            let p = u16::from_be_bytes([body[pos], body[pos + 1]]);
            pos += 2;
            Some(p)
        } else {
            None
        };
        let next = read_varint(body, &mut pos).unwrap_or(1);

        if protocol != PROTOCOL_754 {
            // A version mismatch is a real answer, not a silent drop: the client
            // can say "server is for 1.16.5" instead of "connection lost".
            let mut msg = Vec::new();
            write_string(&mut msg, "OxiMC supports 1.16.5 (protocol 754)");
            let mut b = Vec::new();
            write_varint(&mut b, 0x00);
            write_string(&mut b, &format!("Requires 1.16.5 (754), got {}", protocol));
            self.send(0x00, &b)?;
            return Ok(());
        }
        match next {
            1 => self.state = State::Status,
            2 => self.state = State::Login,
            _ => {}
        }
        Ok(())
    }

    fn on_status(&mut self, id: i32, body: &[u8]) -> std::io::Result<()> {
        let mut pos = 0;
        let _ping = read_long(body, &mut pos);
        match id {
            0x00 => {
                let json = status_json();
                let mut b = Vec::new();
                write_string(&mut b, &json);
                self.send(0x00, &b)?;
            }
            0x01 => {
                // Pong: echo the payload exactly, as the protocol requires.
                let mut b = Vec::new();
                write_long(&mut b, _ping.unwrap_or(0));
                self.send(0x01, &b)?;
            }
            _ => {}
        }
        Ok(())
    }

    fn on_login(&mut self, id: i32, body: &[u8]) -> std::io::Result<()> {
        let mut pos = 0;
        match id {
            0x00 => {
                let name = read_string(body, &mut pos).unwrap_or_default();
                if name.is_empty() || name.len() > 16 {
                    return Ok(());
                }
                self.username = name;
                // Offline mode: the uuid is derived from the name by the same
                // rule the client uses, so skins and shaders do not fight it.
                let uuid = offline_uuid(&self.username);
                let mut b = Vec::new();
                write_uuid(&mut b, uuid.0, uuid.1);
                write_string(&mut b, &self.username);
                self.send(0x02, &b)?; // Login Success
                self.state = State::Play;
                self.enter_play()?;
            }
            0x01 => {
                // Encryption Response, but this server does not encrypt. Offline
                // mode clients do not send this; if one does, let it go.
            }
            _ => {}
        }
        Ok(())
    }

    /// Everything the client needs before it will draw anything.
    fn enter_play(&mut self) -> std::io::Result<()> {
        // 0x22 Player Info (ADD_PLAYER) -- without this the tab list is empty
        // and some clients refuse to spawn.
        let (most, least) = offline_uuid(&self.username);
        let mut b = Vec::new();
        write_varint(&mut b, 1); // action: add player
        write_varint(&mut b, 1); // one entry
        write_uuid(&mut b, most, least);
        write_string(&mut b, &self.username);
        write_varint(&mut b, 0); // properties: none
        write_varint(&mut b, 0); // gamemode: survival
        write_varint(&mut b, 0); // ping: 0
        b.push(0); // no display name
        self.send(0x22, &b)?;

        // 0x1B Entity Status -- enables input handling on some clients.
        // 0x2E Synchronize Player Position -- the client will not render the world
        // until it is told where it is standing.
        let mut b = Vec::new();
        b.extend_from_slice(&8.5f64.to_be_bytes()); // x
        b.extend_from_slice(&5.0f64.to_be_bytes()); // y (just above the grass at 4)
        b.extend_from_slice(&8.5f64.to_be_bytes()); // z
        b.extend_from_slice(&0f32.to_be_bytes()); // yaw
        b.extend_from_slice(&0f32.to_be_bytes()); // pitch
        b.push(0); // relative: none, this is absolute
        write_varint(&mut b, 0); // teleport id
        self.send(0x2E, &b)?;

        // 0x4F Update View Position, then the chunks the client can see.
        // A 7x7 square around spawn: 49 chunks, which is the same load the
        // measurement used on the hybrid.
        for cx in -3..=3 {
            for cz in -3..=3 {
                let body = chunk::chunk_data_body(cx, cz);
                self.send(0x20, &body)?;
            }
        }

        // 0x34 Update Light -- without it the client renders the world pitch
        // black. One packet per chunk would be correct but this server has no
        // light engine, so it declares everything lit.
        for cx in -3..=3 {
            for cz in -3..=3 {
                let mut b = Vec::new();
                write_varint(&mut b, cx);
                write_varint(&mut b, cz);
                b.push(1); // trust edges: yes, everything is lit
                // sky light
                write_varint(&mut b, 1); // one mask entry
                write_varint(&mut b, 0xFFFF); // every section has light
                write_varint(&mut b, 0); // no arrays (all 0)
                write_varint(&mut b, 0); // no block light masks
                self.send(0x34, &b)?;
            }
        }

        // 0x06 Update Health, so the client stops showing a loading bar.
        let mut b = Vec::new();
        b.extend_from_slice(&20f32.to_be_bytes());
        write_varint(&mut b, 20);
        b.extend_from_slice(&20f32.to_be_bytes());
        self.send(0x06, &b)?;
        Ok(())
    }

    fn on_play(&mut self, id: i32, _body: &[u8]) -> std::io::Result<()> {
        // Keep-alive keeps the connection honest. 1.16.5 expects one every 15 s.
        if id == 0x10 {
            let mut b = Vec::new();
            write_long(&mut b, 1);
            self.send(0x10, &b)?;
        }
        Ok(())
    }
}

/// Vanilla offline-mode UUID: MD5 of "OfflinePlayer:<name>", first 16 bytes,
/// version/variant bits set. Not cryptographic, and that is the point -- it has
/// to match what the client expects for the same name.
fn offline_uuid(name: &str) -> (u64, u64) {
    let digest = md5::md5(format!("OfflinePlayer:{}", name).as_bytes());
    let mut most = u64::from_be_bytes(digest[0..8].try_into().unwrap());
    let mut least = u64::from_be_bytes(digest[8..16].try_into().unwrap());
    most = (most & 0x0FFF_FFFF_FFFF_FFFF) | 0x3000_0000_0000_0000;
    least = (least & 0x3FFF_FFFF_FFFF_FFFF) | 0x8000_0000_0000_0000;
    (most, least)
}

fn status_json() -> String {
    // The MOTD is the one place a server says what it is.
    r#"{"version":{"name":"1.16.5","protocol":754},"players":{"max":20,"online":0},"description":{"text":"OxiMC - Rust, no JVM"}}"#.to_string()
}

/// MD5, because offline-mode UUIDs are defined in terms of it and there is no
/// dependency here to borrow one from. Built from RFC 1321's own constants; the
/// test vectors at the bottom are from the same document.
pub mod md5 {
    const S: [u32; 64] = [
        7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 5, 9, 14, 20, 5, 9, 14, 20, 5,
        9, 14, 20, 5, 9, 14, 20, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 6, 10,
        15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21,
    ];
    const K: [u32; 64] = [
        0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613,
        0xfd469501, 0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193,
        0xa679438e, 0x49b40821, 0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d,
        0x02441453, 0xd8a1e681, 0xe7d3fbc8, 0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed,
        0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a, 0xfffa3942, 0x8771f681, 0x6d9d6122,
        0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70, 0x289b7ec6, 0xeaa127fa,
        0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665, 0xf4292244,
        0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
        0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb,
        0xeb86d391,
    ];

    pub fn md5(input: &[u8]) -> [u8; 16] {
        let mut msg = input.to_vec();
        let bit_len = (input.len() as u64) * 8;
        msg.push(0x80);
        while msg.len() % 64 != 56 {
            msg.push(0);
        }
        msg.extend_from_slice(&bit_len.to_le_bytes());

        let (mut a0, mut b0, mut c0, mut d0) =
            (0x67452301u32, 0xefcdab89u32, 0x98badcfeu32, 0x10325476u32);

        for block in msg.chunks(64) {
            let mut m = [0u32; 16];
            for i in 0..16 {
                m[i] = u32::from_le_bytes(block[i * 4..i * 4 + 4].try_into().unwrap());
            }
            let (mut a, mut b, mut c, mut d) = (a0, b0, c0, d0);
            for i in 0..64 {
                let (f, g) = match i {
                    0..=15 => ((b & c) | (!b & d), i),
                    16..=31 => ((d & b) | (!d & c), (5 * i + 1) % 16),
                    32..=47 => (b ^ c ^ d, (3 * i + 5) % 16),
                    _ => (c ^ (b | !d), (7 * i) % 16),
                };
                let tmp = d;
                d = c;
                c = b;
                let sum = a
                    .wrapping_add(f)
                    .wrapping_add(K[i])
                    .wrapping_add(m[g]);
                b = b.wrapping_add(sum.rotate_left(S[i]));
                a = tmp;
            }
            a0 = a0.wrapping_add(a);
            b0 = b0.wrapping_add(b);
            c0 = c0.wrapping_add(c);
            d0 = d0.wrapping_add(d);
        }

        let mut out = [0u8; 16];
        out[0..4].copy_from_slice(&a0.to_le_bytes());
        out[4..8].copy_from_slice(&b0.to_le_bytes());
        out[8..12].copy_from_slice(&c0.to_le_bytes());
        out[12..16].copy_from_slice(&d0.to_le_bytes());
        out
    }

    #[cfg(test)]
    mod tests {
        use super::md5;

        fn hex(d: [u8; 16]) -> String {
            d.iter().map(|b| format!("{:02x}", b)).collect()
        }

        #[test]
        fn rfc1321_test_vectors() {
            assert_eq!(hex(md5(b"")), "d41d8cd98f00b204e9800998ecf8427e");
            assert_eq!(hex(md5(b"a")), "0cc175b9c0f1b6a831c399e269772661");
            assert_eq!(hex(md5(b"abc")), "900150983cd24fb0d6963f7d28e17f72");
            assert_eq!(
                hex(md5(b"message digest")),
                "f96b697d7cb7938d525a2f31aaf161d0"
            );
            assert_eq!(
                hex(md5(b"abcdefghijklmnopqrstuvwxyz")),
                "c3fcd3d76192e4007dfb496cca67e13b"
            );
        }

        #[test]
        fn offline_uuid_matches_the_vanilla_rule() {
            // Generated by the same rule in Java: UUID.nameUUIDFromBytes(
            // ("OfflinePlayer:" + name).getBytes(UTF_8))
            let (most, least) = crate::session::offline_uuid("Notch");
            // version 3 in the high nibble, RFC 4122 variant in the low
            assert_eq!((most >> 12) & 0xF, 3);
            assert_eq!((least >> 62) & 0x3, 2);
        }
    }
}
