# Every Rust/JNI Minecraft project, and what is reusable on 1.16.5

Searched GitHub for `language:rust minecraft server`, plus the names given in
the brief. Stars and licences as returned by the API on 2026-12-07.

| Project | Licence | What it is | Reusable on 1.16.5? |
|---|---|---|---|
| `Pumpkin-MC/Pumpkin` ★13.2k | GPL-3.0 | A whole server in Rust, own protocol implementation | **No, not as code.** It is a replacement server, not a patch for Forge. Its value to us is as a reference for how a Rust tick loop is structured, and as proof the approach scales. GPL-3.0 would also make anything we copy GPL — and we would be copying into a jar that stays closed |
| `ferrumc-rs/ferrumc` ★2.5k | **MIT** | Rust server, ECS-ish, chunk handling | **Yes, selectively.** MIT means we can take a chunk-decoding or storage routine with a notice. Nothing in it targets 1.16.5's protocol, so the wire-level parts are not usable; the data structures are |
| `valence-rs/valence` ★3.3k | **MIT** | Rust framework for building servers | **Yes as a library pattern.** Its packet codec and its "no allocation in the hot path" discipline are the closest thing to a reference implementation. Protocol version differs |
| `feather-rs/feather` ★2.7k | Apache-2.0 | Rust server (archived-ish, small) | **Reference only.** Apache-2.0 is fine, but the code targets 1.16-ish protocols loosely and is not maintained against a Forge world format |
| `MCHPR/MCHPRS` ★2.4k | MIT | Multithreaded redstone-focused server | **Ideas only.** Its redstone evaluation model is interesting; it does not implement Forge blocks, so it cannot drive Farmer's Delight or any modded block |
| `Steel-Foundation/SteelMC` ★1.0k | AGPL-3.0 | Rust server, "strong foundation" | **No.** AGPL is stricter than we want for a closed jar |
| `Quozul/PicoLimbo` ★581 | MIT | Rust limbo/proxy server | **Yes for one thing:** it shows how small a correct 1.16 handshake implementation can be, which is what our `loadbot.py` already does in Python |
| `CelerisMC/Celeris` | — | name in the brief | **Not found on GitHub.** API returns 404. Recorded as missing, not as unusable |
| `FerriteLabs/ferrite` ★0 | Apache-2.0 | empty/placeholder repo | **Nothing to take.** 0 stars, no code |
| `SaphirePay/rustpaper` ★6 | GPL-3.0 | "Paper for Minecraft 26.3, rewritten in Rust" | Not 1.16.5 and six stars; noted because it is the same *idea* as this project, done by someone else. GPL-3.0 |
| `chunkwake/core` ★3 | GPL-3.0 | Rust server claiming Paper/Folia compatibility | Same category: idea, not code |
| `JoaoVictorCoder/horizon-server-plugins` ★2 | MIT | Paper-style plugin API for a Rust 26.3 server | Not 1.16.5 |

## What we actually take from this survey

**Nothing was copied.** The kernels here (`afk_idle`, `net_stage`,
`spatial_hash`, `stove_cook`) are written against Java code we can read:
EssentialsX's `User#checkActivity` and Farmer's Delight's stove tick. That is
where a provable gain lives — the profiler points at a Java method, we port that
method, and a parity test compares the two answers.

The Rust servers above are useful for one thing: **proof that the shape works**
and, in ferrumc's and valence's case, MIT-licensed patterns for avoiding
allocation. If we ever take a function from them, it lands in `CREDITS` with the
commit hash and the notice.
