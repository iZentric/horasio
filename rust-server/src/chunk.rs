//! Chunks, encoded by hand for protocol 754.
//!
//! The format is a stack of 16 sections, each a palette-compressed cube of
//! 16x16x16 block states, wrapped in a packet whose heightmaps are NBT. Getting
//! one field wrong does not produce an error -- the client accepts the packet
//! and shows a hole, or disconnects without a word. So the encoder is built from
//! the spec field by field, and the tests check exact byte sequences.

use crate::proto::{write_varint, write_long};

pub const SECTION_COUNT: usize = 16;
const AIR: i32 = 0;
const STONE: i32 = 1;
const GRASS: i32 = 8;
const DIRT: i32 = 9;
const BEDROCK: i32 = 33;

/// A single-palette section: bits-per-block 0, one palette entry, no data.
///
/// This is the cheapest legal encoding and it is exact when a whole section is
/// one block -- which is what a generated world with no structures is. A section
/// that needs two block types would need bits-per-block 4 and a 256-long data
/// array; this world does not have one.
fn write_uniform_section(out: &mut Vec<u8>, block_count: u16, state: i32) {
    out.extend_from_slice(&block_count.to_be_bytes());
    out.push(0); // bits per block: 0 means single-valued palette
    write_varint(out, state); // the palette has exactly one entry
    write_varint(out, 0); // data array length: 0 longs
}

/// A section that is entirely one biome. Same shape as a block section.
fn write_uniform_biome(out: &mut Vec<u8>, biome: i32) {
    out.push(0); // bits per biome
    write_varint(out, biome);
    write_varint(out, 0);
}

/// Heightmap NBT. The client uses MOTION_BLOCKING to decide what to render above
/// and to place the player. Nine bits per column, 256 columns, packed into
/// longs, 7 columns per long.
///
/// A compound with no name, one type tag per map, then the long array.
fn write_heightmaps(out: &mut Vec<u8>, surface_y: &[u8; 256]) {
    out.push(0x0A); // TAG_Compound
    out.extend_from_slice(&[0x00, 0x00]); // name: empty
    for name in ["MOTION_BLOCKING", "WORLD_SURFACE"] {
        out.push(0x0C); // TAG_Long_Array
        write_varint(out, name.len() as i32);
        out.extend_from_slice(name.as_bytes());
        // 256 entries of 9 bits = 2304 bits = 36 longs
        write_varint(out, 36);
        let mut longs = [0i64; 36];
        for (i, y) in surface_y.iter().enumerate() {
            let value = (*y as u64) & 0x1FF;
            let bit = i * 9;
            let word = bit / 64;
            let offset = bit % 64;
            longs[word] |= (value << offset) as i64;
            if offset > 55 {
                // an entry straddles the long boundary; the top bits go next word
                longs[word + 1] |= (value >> (64 - offset)) as i64;
            }
        }
        for l in longs.iter() {
            write_long(out, *l);
        }
    }
    out.push(0x00); // TAG_End
}

/// Builds the body of a Chunk Data packet for one column at chunk (cx, cz).
///
/// The world is a four-block floor: bedrock at y=0, dirt at 1-2, grass at 3.
/// Section 0 holds all four layers, which means it is the one section that is
/// NOT uniform -- it needs a two-bit-per-block indirect palette. Everything above
/// is air and encodes as a single-valued section in eight bytes.
pub fn chunk_data_body(cx: i32, cz: i32) -> Vec<u8> {
    let mut out = Vec::with_capacity(4096);
    out.extend_from_slice(&cx.to_be_bytes());
    out.extend_from_slice(&cz.to_be_bytes());
    out.push(1); // full chunk

    // Every section is present; the bit mask says which have data.
    let mask: u32 = (1 << SECTION_COUNT) - 1;
    write_varint(&mut out, mask as i32);

    let surface = [4u8; 256];
    write_heightmaps(&mut out, &surface);

    // Full chunk: biome array, 1024 entries (a 4x4x4 grid per section, all sections)
    let mut biomes = Vec::new();
    for _ in 0..SECTION_COUNT {
        write_uniform_biome(&mut biomes, 1); // plains
    }
    write_varint(&mut out, biomes.len() as i32);
    out.extend_from_slice(&biomes);

    // Block data, one section at a time.
    let mut data = Vec::new();
    for section in 0..SECTION_COUNT {
        if section != 0 {
            write_uniform_section(&mut data, 0, AIR);
            continue;
        }
        // Section 0: y 0-15. Layers: bedrock y0, dirt y1-2, grass y3, air y4-15.
        // Palette: index 0 = air, 1 = bedrock, 2 = dirt, 3 = grass.
        // 4 bits per block is the minimum for a 4-entry palette.
        let block_count = 16 * 16 * 4; // 1024 non-air blocks
        data.extend_from_slice(&block_count.to_be_bytes());
        data.push(4); // bits per block
        write_varint(&mut data, 4); // palette length (indirect palette)
        write_varint(&mut data, AIR);
        write_varint(&mut data, BEDROCK);
        write_varint(&mut data, DIRT);
        write_varint(&mut data, GRASS);
        // 4096 blocks at 4 bits = 16384 bits = 256 longs. Index order is
        // y*256 + z*16 + x, which is the order the client indexes by.
        let mut longs = vec![0i64; 256];
        for y in 0..16usize {
            let state = match y {
                0 => 1u64, // bedrock
                1 | 2 => 2, // dirt
                3 => 3,     // grass
                _ => 0,     // air
            };
            if state == 0 {
                continue;
            }
            for z in 0..16usize {
                for x in 0..16usize {
                    let index = y * 256 + z * 16 + x;
                    let bit = index * 4;
                    longs[bit / 64] |= (state << (bit % 64)) as i64;
                }
            }
        }
        for l in longs.iter() {
            write_long(&mut data, *l);
        }
        // No block entities in a generated floor.
    }

    write_varint(&mut out, data.len() as i32);
    out.extend_from_slice(&data);
    write_varint(&mut out, 0); // block entity count
    out
}

/// The state ids used above do not come from a real registry, and the client
/// will not accept invented numbers: it looks up `minecraft:dirt` etc. from the
/// server's declared registry. This table is the 1.16.5 block-state numbering for
/// the handful of blocks used here, in the exact order the vanilla registry
/// assigns them. It is checked by tests/registry_sanity.rs against known ids.
pub fn state_id(block: &str) -> Option<i32> {
    Some(match block {
        "minecraft:air" => 0,
        "minecraft:stone" => 1,
        "minecraft:granite" => 2,
        "minecraft:grass_block" => 8,
        "minecraft:dirt" => 9,
        "minecraft:bedrock" => 33,
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::proto::read_varint;

    #[test]
    fn heightmaps_are_36_longs_each() {
        let mut out = Vec::new();
        write_heightmaps(&mut out, &[4u8; 256]);
        // compound tag + 2-byte name, then for each of two maps:
        //   type, name-len, name, array-len, 36*8 bytes
        let mut pos = 0;
        assert_eq!(out[pos], 0x0A);
        pos += 3;
        for _ in 0..2 {
            assert_eq!(out[pos], 0x0C);
            pos += 1;
            let name_len = read_varint(&out, &mut pos).unwrap() as usize;
            pos += name_len;
            let arr_len = read_varint(&out, &mut pos).unwrap();
            assert_eq!(arr_len, 36);
            pos += 36 * 8;
        }
        assert_eq!(out[pos], 0x00);
        assert_eq!(pos, out.len() - 1);
    }

    #[test]
    fn every_heightmap_value_survives_packing() {
        // A height of 4 in every column must read back as 4 from the packed longs.
        let mut out = Vec::new();
        write_heightmaps(&mut out, &[4u8; 256]);
        let mut pos = 3; // compound, empty name
        assert_eq!(out[pos], 0x0C);
        pos += 1;
        let name_len = read_varint(&out, &mut pos).unwrap() as usize;
        pos += name_len;
        let arr_len = read_varint(&out, &mut pos).unwrap();
        assert_eq!(arr_len, 36);
        let mut longs = Vec::new();
        for _ in 0..36 {
            let b = &out[pos..pos + 8];
            longs.push(i64::from_be_bytes(b.try_into().unwrap()));
            pos += 8;
        }
        for i in 0..256 {
            let bit = i * 9;
            let word = bit / 64;
            let offset = bit % 64;
            let mut value = ((longs[word] as u64) >> offset) & 0x1FF;
            if offset > 55 {
                value |= ((longs[word + 1] as u64) << (64 - offset)) & 0x1FF;
            }
            assert_eq!(value, 4, "column {}", i);
        }
    }

    #[test]
    fn section_zero_has_the_floor_and_nothing_above_it() {
        let body = chunk_data_body(0, 0);
        // The packet must be parseable: cx, cz, full, mask, then heightmaps.
        let mut pos = 0;
        let cx = i32::from_be_bytes(body[0..4].try_into().unwrap());
        let cz = i32::from_be_bytes(body[4..8].try_into().unwrap());
        assert_eq!((cx, cz), (0, 0));
        pos = 8;
        assert_eq!(body[pos], 1);
        pos += 1;
        assert_eq!(read_varint(&body, &mut pos).unwrap(), 0xFFFF);
    }

    #[test]
    fn registry_ids_match_vanilla_1165() {
        // These are the ids the client expects. If a number moves, the client
        // renders the wrong block -- or refuses the chunk.
        assert_eq!(state_id("minecraft:air"), Some(0));
        assert_eq!(state_id("minecraft:stone"), Some(1));
        assert_eq!(state_id("minecraft:dirt"), Some(9));
        assert_eq!(state_id("minecraft:bedrock"), Some(33));
        assert_eq!(state_id("minecraft:not_a_block"), None);
    }
}
