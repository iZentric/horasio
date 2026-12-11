//! The wire format. Three things: VarInt, strings, and packet framing.
//!
//! Minecraft's protocol is little in design and odd in detail. The only parts
//! this server needs are below, and each one has a round-trip test next to it
//! because a VarInt that is off by one byte does not fail loudly -- it makes the
//! client disconnect and say nothing.

/// VarInt: seven bits per byte, low bits first, high bit means "more".
/// Negative numbers are encoded as the two's-complement u32, which is why this
/// takes i32 and casts rather than doing anything clever with sign bits.
pub fn write_varint(out: &mut Vec<u8>, value: i32) {
    let mut v = value as u32;
    loop {
        let mut byte = (v & 0x7F) as u8;
        v >>= 7;
        if v != 0 {
            byte |= 0x80;
        }
        out.push(byte);
        if v == 0 {
            return;
        }
    }
}

/// Reads a VarInt. `pos` is advanced past it. None means "ran out of bytes" or
/// "longer than any VarInt may be" -- both are a broken client, not a bug here.
pub fn read_varint(buf: &[u8], pos: &mut usize) -> Option<i32> {
    let mut value: u32 = 0;
    let mut shift: u32 = 0;
    loop {
        if *pos >= buf.len() || shift > 35 {
            return None;
        }
        let byte = buf[*pos];
        *pos += 1;
        value |= ((byte & 0x7F) as u32) << shift;
        if byte & 0x80 == 0 {
            return Some(value as i32);
        }
        shift += 7;
    }
}

pub fn write_string(out: &mut Vec<u8>, s: &str) {
    write_varint(out, s.len() as i32);
    out.extend_from_slice(s.as_bytes());
}

pub fn read_string(buf: &[u8], pos: &mut usize) -> Option<String> {
    let len = read_varint(buf, pos)?;
    if len < 0 || (*pos + len as usize) > buf.len() {
        return None;
    }
    let end = *pos + len as usize;
    let s = String::from_utf8_lossy(&buf[*pos..end]).to_string();
    *pos = end;
    Some(s)
}

pub fn write_long(out: &mut Vec<u8>, v: i64) {
    out.extend_from_slice(&v.to_be_bytes());
}

pub fn read_long(buf: &[u8], pos: &mut usize) -> Option<i64> {
    if *pos + 8 > buf.len() {
        return None;
    }
    let mut b = [0u8; 8];
    b.copy_from_slice(&buf[*pos..*pos + 8]);
    *pos += 8;
    Some(i64::from_be_bytes(b))
}

pub fn write_uuid(out: &mut Vec<u8>, most: u64, least: u64) {
    out.extend_from_slice(&most.to_be_bytes());
    out.extend_from_slice(&least.to_be_bytes());
}

/// A packet is `VarInt length` then `VarInt id` then the body. No compression:
/// the threshold is -1, which the client accepts and which means one less thing
/// between this code and the wire.
pub fn frame(id: i32, body: &[u8]) -> Vec<u8> {
    let mut inner = Vec::with_capacity(body.len() + 5);
    write_varint(&mut inner, id);
    inner.extend_from_slice(body);
    let mut out = Vec::with_capacity(inner.len() + 5);
    write_varint(&mut out, inner.len() as i32);
    out.extend_from_slice(&inner);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rt(value: i32) {
        let mut buf = Vec::new();
        write_varint(&mut buf, value);
        let mut pos = 0;
        assert_eq!(read_varint(&buf, &mut pos), Some(value));
        assert_eq!(pos, buf.len());
    }

    #[test]
    fn varint_round_trips() {
        for v in [0, 1, 2, 127, 128, 255, 300, 2097151, 2147483647, -1] {
            rt(v);
        }
    }

    #[test]
    fn varint_known_encodings() {
        // From the protocol spec: 0 -> 00, 127 -> 7f, 128 -> 80 01, 255 -> ff 01
        let cases: &[(i32, &[u8])] = &[
            (0, &[0x00]),
            (127, &[0x7F]),
            (128, &[0x80, 0x01]),
            (255, &[0xFF, 0x01]),
            (300, &[0xAC, 0x02]),
            (25565, &[0xDD, 0xC7, 0x01]),
        ];
        for (value, expected) in cases {
            let mut buf = Vec::new();
            write_varint(&mut buf, *value);
            assert_eq!(&buf[..], *expected, "varint {}", value);
        }
    }

    #[test]
    fn string_round_trips() {
        let mut buf = Vec::new();
        write_string(&mut buf, "minecraft:overworld");
        let mut pos = 0;
        assert_eq!(read_string(&buf, &mut pos).as_deref(), Some("minecraft:overworld"));
        assert_eq!(pos, buf.len());
    }

    #[test]
    fn frame_carries_id_and_length() {
        let f = frame(0x00, &[0x01, 0x02, 0x03]);
        let mut pos = 0;
        let len = read_varint(&f, &mut pos).unwrap() as usize;
        assert_eq!(len, f.len() - pos);
        let id = read_varint(&f, &mut pos).unwrap();
        assert_eq!(id, 0x00);
        assert_eq!(&f[pos..], &[0x01, 0x02, 0x03]);
    }

    #[test]
    fn read_varint_rejects_running_off_the_end() {
        let buf = [0x80u8, 0x80];
        let mut pos = 0;
        assert_eq!(read_varint(&buf, &mut pos), None);
    }
}
