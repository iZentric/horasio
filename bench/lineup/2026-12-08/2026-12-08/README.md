# Owner pack — run of 2026-12-08

The first time this project booted the owner's *real* server instead of an empty
world. Everything here is produced by `.github/workflows/owner-pack.yml`; nothing
is typed by hand.

## What the server did

| fact | value | where |
|---|---|---|
| boot to `Done` | 38–40 s (four runs: 34.5, 35.6, 38.1, 39.4) | `boot.log` |
| Forge | 36.2.39, MC 1.16.5 (CatServer ships its own) | `boot.log` |
| mods loaded | 11/11 markers present, 0 missing | `facts.json` |
| Forge warnings | 2 | `facts.json` |
| voice chat | bound UDP 24454, warned: offline mode is unencrypted | `boot.log` |
| EssentialsX | 2.20.1, offered update to 2.22.0 | `boot.log` |

The nine server mods are named in `tools/ci/owner_pack.py`. The pack's manifest
calls rubidium and oculus `server: required`; they are rendering mods and stay off.

## The one error in the log, and whose it is

```
Couldn't load block tag farmersdelight:mushroom_colony_growable_on as it is
missing following references: supplementaries:planter_rich
```

Supplementaries references Farmer's Delight, which is not in the owner's pack.
One line, harmless, and it is the pack's, not ours.

## The client question, answered the hard way

Four runs, four instrument bugs, all found because two numbers disagreed:

1. mineflayer was disconnected — the reader thread and `loadbot.py` were not the
   problem here at all;
2. the facts parser reported 0 mods for a server that had nine (it looked for a
   table Forge 1.16.5 does not print);
3. `\0FML\0` was appended outside the packet body, so both probes were vanilla;
4. the 1.16.5 login packet ids were swapped: `0x00` is Disconnect, `0x02` is
   Login Success. Every verdict before the fix was inverted.

After the fix, the same server, same run, one variable:

| handshake | server log | probe |
|---|---|---|
| no marker (what mineflayer sends) | `Disconnect VANILLA connection attempt: This server has mods that require Forge…` | `disconnect-message-seen`, with that exact text |
| `host\0FML\0` | **no rejection line at all** | `modded-silence`, then an undecoded login packet `0x19` and a 20 s timeout |

That is the proof: the marker is what Forge keys on, and with it the server
accepts the connection and waits — for a mod registry that a probe without mods
cannot send.

**Open, and not claimed:** packet `0x19` is not one of the 1.16.5 login ids
(`0x00`–`0x04`). It is either a mis-framed read after an earlier packet or a
Forge-specific extension. Until it is decoded, this file claims exactly two
things — the rejection exists without the marker, and it does not exist with it
— and nothing about completing a modded login.

## What this means for the bots

No headless bot can join a Forge server with channel mods: mineflayer has no FML
support, azalea has none either, and `bangbang93/minecraft-proxy` forwards the
marker without the registry. Bots remain usable on plain Forge and on hybrids
with no channel mods, which is where the 100/200/300 measurements live.

A real client login is the owner's step, and it needs a display.
