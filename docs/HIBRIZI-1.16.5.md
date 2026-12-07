# Every Minecraft 1.16.5 hybrid server, with evidence

Checked 2026-12-07 against the GitHub API, one repository at a time. Each row
says whether a jar for **1.16.5** can actually be downloaded today, and how that
was checked. "No" is not an opinion about the project; it is what the API
returned.

| Project | Repo | Licence | 1.16.5 branch | Downloadable jar | Evidence |
|---|---|---|---|---|---|
| Arclight | `IzzelAliz/Arclight` | GPL-3.0 | `1.16` (frozen) | **yes** — 1.0.24 and 1.0.25 | releases `1.16/1.0.25` and `1.16/1.0.24` both carry `arclight-forge-1.16.5-1.0.X.jar`. **1.0.23 crashes** at boot: `ForgeInstaller.classpath(ForgeInstaller.java:185)` |
| CatServer | `Luohuayu/CatServer` | LGPL-3.0 | `1.16.5` | **yes** — `23.05.26-1` | asset `CatServer-1.16.5-1d8d6313-server.jar` |
| Mohist | `MohistMC/Mohist` | none declared | 1.16.5 exists in history | **no** | the only release is named `downloads` with `assets=0`. `api.github.com/repos/MohistMC/Mohist` returns 404 — the org renamed/moved; no public 1.16.5 jar |
| Tenet | `TiangongCraft/Tenet` | **GPL-3.0** | `1.16.5` **exists** | **no jar** — but source builds | branch `1.16.5` has `build.gradle`, `patches/`, `server_files/`. Build is the Forge patcher pipeline (MCP `20210115`, ForgeGradle `6.0.16+`, 3 GB heap for decompilation). Possible to build in CI; slow (decompiles Minecraft). Not in the first lineup for that reason |
| Magma (1.12.2 line) | `magmafoundation/Magma-Forge` | NOASSERTION | **`1.12.2` only** | **no 1.16.5** | branch list is `['1.12.2']`. `magmafoundation/Magma` redirects here (repo id 203033948). Releases are `vXXXXXXX-DEV` builds for 1.12.2 |
| LoliServer | `LoliServer-MC/LoliServer1.16` | **none** | name says 1.16 | **no** | repository contains exactly one file, `README.MD`. No source, no jar, no licence → cannot be used or copied |
| Mist | — | — | — | **no** | search for a Mist hybrid returns nothing on GitHub. Treated as not existing until someone produces a repo |
| **Plain Forge 36.2.34** | `MinecraftForge/MinecraftForge` | LGPL-2.1 (NOASSERTION on API) | n/a | **yes**, via the official installer | the **baseline**: every hybrid is a deviation from this. We publish the installer URL and a script, never the jar |

## What this means for the lineup

Three candidates can be measured today: **Arclight 1.0.25**, **CatServer
1d8d6313**, and **plain Forge 36.2.34** as the baseline. Two more are possible
with work: **Tenet 1.16.5** (needs a source build) and **Arclight 1.0.24**
(a second version of the same project). Everything else has no 1.16.5 jar to
measure, and the table above says which API call proves it.

## Licence consequences, written down because they bind us

- **Arclight is GPL-3.0.** Using its jar as a *server we run* is fine. Shipping
  a modified Arclight jar would make that jar GPL-3.0 with public source. Our
  mod is a separate jar that loads into it; we do not modify Arclight's files.
- **CatServer is LGPL-3.0.** Same shape: we load beside it, not into it.
- **Tenet is GPL-3.0.** If we ever build and ship a modified Tenet, it is
  GPL-3.0 and the source goes public. Noted before, not after.
- **LoliServer has no licence.** Nothing from it may be copied, and there is
  nothing to copy anyway.
- **Mojang's jar is never redistributed.** The baseline job downloads the
  official installer from `maven.minecraftforge.net` and builds the server on
  the runner. We publish the script, not the artefact.
