# Lithium and Phosphor on Forge 1.16.5 — what exists, and what we are choosing

The owner asked for a 2-hour time-box on remapping Lithium and Phosphor to Forge,
with a named fallback. This is the answer, checked against the repositories
rather than remembered.

## What exists

| Project | License | 1.16.5? | Loader | State |
|---|---|---|---|---|
| `CaffeineMC/lithium-fabric` @ `1.16.x/stable` | LGPL-3.0 | **yes** (`minecraft_version=1.16.5`, `mod_version=0.6.6`) | Fabric | alive |
| `CaffeineMC/phosphor-fabric` | LGPL-3.0 | **yes** (1.16.5 line) | Fabric | archived 2024-01-28 |
| `Asek3/Radium` | LGPL-3.0 | **no** — branches are `main`, `1.19/dev` only | Forge | archived 2022-09-09 |
| `Stonebound/lithium-forge` | LGPL-3.0 | **no** — `minecraft_version=1.15.2` | Forge | dead 2020-04-19 |
| `Lucastra169/Canary` | LGPL-3.0 | **no** — `minecraft_version=1.19.2` | Forge | 2022-12-11 |
| `Reforged-Hub/Radon` (Phosphor→Forge) | LGPL-3.0 | **partial** — branch `1.16.x/dev`, tags stop at `mc1.16.2` | Forge | `1.16.x/dev`, 1.18.x also |

So the premise "use Radium, it is the Forge port" does not hold for 1.16.5: Radium's
oldest branch is 1.19. The only Forge-side 1.16 sources are Radon (a *light engine*,
not Lithium) and a 1.16.2 tag of it.

## The choice

**Do not remap Lithium's mixins.** Remapping Fabric→Forge means, per mixin:
replacing every Yarn-named class and field with its SRG name, swapping Fabric's
`@Inject`-into-Minecraft hooks for Forge's, and re-doing the same for every
access-widener. Lithium 1.16.x has on the order of a hundred of them. That is not
a two-hour job, and a half-remapped Lithium crashes at a random tick and takes the
measurement with it.

**Compile against Forge with the same patches instead — and prove it before it
counts.** The plan, in order, with a stop at each step:

1. **Read the patch set, not the code.** Lithium ships its changes as patch files
   against the decompiled sources. Count them, group them by target class
   (`Chunk`, `Entity`, `Block`, collision, `ServerLevel` ticking, …), and mark
   which ones are *version-specific* to 1.16.5 (vanilla code layout) and which are
   loader-specific (Fabric API calls). Only the second group needs work for Forge,
   and it is the smaller one.
2. **One patch, end to end, with a Forge build.** Take the cheapest
   highest-yield patch (collision shape cache or chunk-light bookkeeping), port it
   into our Forge mod as a Mixin against SRG names, and boot. If Forge loads our
   mixin and the server ticks, the mechanism works and the rest is repetition. If
   it does not, the answer is known in a day, not a month.
3. **Measure that one patch** against stock, same world, same bots, and only then
   decide how many of the rest to take. A patch that is not measured does not go
   in — the rule for everything else in this repo applies here too.

**Phosphor is the separate, easier case.** Its Forge descendant Radon already
compiles against Forge for 1.16.x, so the light engine can be tested as a Forge
mod first, before any of it is merged into our jar. That is a legitimate
comparison row: *stock* vs *Phosphor/Radon as a mod* vs *merged into our jar*.

## What is recorded, whatever the outcome

- The patch count and the group sizes, in `docs/TOOLS.md`.
- Which patch was ported first and why.
- The boot log of the Forge build with our mixin loaded.
- The MSPT numbers at 100 bots for stock vs that one patch, or the reason it could
  not be measured.

A first patch that boots and moves the number is worth more than a complete port
that nobody has run.
