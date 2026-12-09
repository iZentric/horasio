# Credits

Everything below is either code we run, code we link against, or a reference we
read. The rule: if the licence requires a notice, it is here; if it requires the
source to stay open, that is written in `docs/HIBRIZI-1.16.5.md` before we ship.

## Code we ship in `oxihybrid-core`

| What | Source | Licence | What we took |
|---|---|---|---|
| Everything in `native/kernels/` | written here | MIT | — |
| `ro/oxihybrid/core/**` | written here | Apache-2.0 | — |

## APIs we compile against or load beside (not redistributed)

| What | Source | Licence | How it is used |
|---|---|---|---|
| Arclight 1.16.5 | `IzzelAliz/Arclight`, release `1.16/1.0.25` | **GPL-3.0** | we run the jar; the mod loads into it through Forge. No Arclight file is modified or shipped by us |
| CatServer 1.16.5 | `Luohuayu/CatServer`, `1d8d6313` | **LGPL-3.0** | same: run, not modified, not shipped |
| MinecraftForge 1.16.5-36.2.34 | `MinecraftForge/MinecraftForge` | LGPL-2.1 | the `@Mod` annotation we compile against. The jar is downloaded by the build script, never committed |
| EssentialsX 2.20.1 | `EssentialsX/Essentials` | **GPL-3.0** | we compile our bridge against its jar to prove the interface matches; we do not ship their code. Our patch is a diff against their public source |
| Farmer's Delight | `vectorwing/FarmersDelight` | MIT | same: patch, not redistribution |
| spark | `lucko/spark` | **GPL-3.0** | a profiling tool we download and run in CI. Not shipped, not linked |
| Minecraft server jar | Mojang | proprietary | never committed; downloaded from Mojang's own URL by a script in the repo |

## Reference reading (no code taken)

`ferrumc-rs/ferrumc` (MIT), `valence-rs/valence` (MIT), `Pumpkin-MC/Pumpkin`
(GPL-3.0), `MCHPR/MCHPRS` (MIT), `feather-rs/feather` (Apache-2.0),
`Quozul/PicoLimbo` (MIT). Survey and per-project reasoning in
`docs/RUST-MINECRAFT.md`.

`JuliusBrussee/caveman` (Apache-2.0) — the writing rules in `AGENTS.md` were
adapted from it. The rules are text; its `compress` skill was not used, because
it uploads file contents to a model provider.
