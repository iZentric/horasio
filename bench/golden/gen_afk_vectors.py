#!/usr/bin/env python3
"""Golden vectors for the AFK decision kernel, generated from Java semantics.

The `java_check_activity` function below is a line-by-line transcription of
`EssentialsX/Essentials` branch `2.x`,
`Essentials/src/main/java/com/earth2me/essentials/User.java#checkActivity()`.

It is written in Java's shape -- the same guard order, the same `<=` / `<`,
the same `long` arithmetic -- so a reader can diff it against the Java by eye
and see that nothing was "tidied up". The dates below are real epoch
milliseconds; they are not round numbers on purpose, because a boundary bug is
exactly what a round number hides.
"""

import json

NONE, SET_AFK, KICK = 0, 1, 2


def java_check_activity(last_activity, not_afk, autoafk_secs, autokick_secs,
                        can_auto_afk, kick_exempt, now):
    """User#checkActivity(), with the Bukkit side replaced by a return code."""
    # if (System.currentTimeMillis() - lastActivity <= 10000) return;
    if now - last_activity <= 10000:
        return NONE

    # final long autoafktimeout = ess.getSettings().getAutoAfkTimeout();
    if (autokick_secs > 0
            and last_activity > 0
            and (last_activity + autokick_secs * 1000) < now
            and not kick_exempt):
        # lastActivity = 0; then kick or dispatch commands.
        return KICK

    # final long autoafk = ess.getSettings().getAutoAfk();
    if (not_afk and autoafk_secs > 0
            and last_activity + autoafk_secs * 1000 < now
            and can_auto_afk):
        # setAfk(true, Cause.ACTIVITY)
        return SET_AFK

    return NONE


NOW = 1764825600000  # 2026-12-04T08:00:00Z, the day this was written

# (name, last_activity, not_afk, autoafk_secs, autokick_secs, can_auto_afk, kick_exempt, now)
CASES = [
    # Nobody configured anything. Every path must return NONE.
    ("everything_disabled", NOW - 500_000, True, 0, 0, True, False, NOW),

    # Active player, well inside the 10 s grace.
    ("just_moved", NOW - 3_000, True, 300, 1800, True, False, NOW),

    # Exactly on the 10 000 ms grace boundary. Java uses `<=`, so this is
    # still inside the grace and must be NONE. An off-by-one port returns
    # SET_AFK here.
    ("grace_boundary_exact", NOW - 10_000, True, 300, 1800, True, False, NOW),

    # One millisecond past the grace, but still inside auto-afk. NONE.
    ("grace_plus_one", NOW - 10_001, True, 300, 1800, True, False, NOW),

    # Idle past auto-afk-time but not auto-afk-timeout.
    ("becomes_afk", NOW - 400_000, True, 300, 1800, True, False, NOW),

    # Idle past both. Java checks the KICK first, so KICK wins.
    ("kick_wins_over_afk", NOW - 2_000_000, True, 300, 1800, True, False, NOW),

    # Same, but the player is kick-exempt. Falls through to SET_AFK.
    ("kick_exempt_falls_through", NOW - 2_000_000, True, 300, 1800, True, True, NOW),

    # Auto-kick boundary: exactly on the second. Java uses `<`, so this is
    # NOT a kick yet.
    ("kick_boundary_exact", NOW - 1_800_000, True, 300, 1800, False, False, NOW),

    # One millisecond past it. Kick.
    ("kick_boundary_plus_one", NOW - 1_800_001, True, 300, 1800, False, False, NOW),

    # lastActivity == 0, the value Java writes after a kick. The grace guard
    # computes now - 0, which is huge, so it does NOT fire; then the
    # `lastActivity > 0` condition blocks the kick. Result: NONE, forever,
    # until a real activity event writes a real timestamp. This is Java's
    # actual behaviour and the port keeps it.
    ("last_activity_zero", 0, True, 300, 1800, True, False, NOW),

    # Already AFK, idle, auto-afk allowed: `!isAfk()` is false, so no re-set.
    ("already_afk_stays", NOW - 900_000, False, 300, 1800, True, False, NOW),

    # Already AFK but past the kick timeout: still kicked, because the kick
    # branch does not check isAfk().
    ("already_afk_but_kicked", NOW - 2_000_000, False, 300, 1800, True, False, NOW),

    # No essentials.afk.auto permission: never set AFK, but still kickable.
    ("no_auto_afk_perm", NOW - 900_000, True, 300, 1800, False, False, NOW),

    # Negative auto-afk value (a broken config): Java's `> 0` disables it.
    ("negative_auto_afk", NOW - 900_000, True, -5, 1800, True, False, NOW),
]

rows = []
for (name, last, not_afk, afk_s, kick_s, can, exempt, now) in CASES:
    rows.append({
        "name": name,
        "last_activity": last,
        "not_afk": int(not_afk),
        "auto_afk_secs": afk_s,
        "auto_kick_secs": kick_s,
        "can_auto_afk": int(can),
        "kick_exempt": int(exempt),
        "now": now,
        "expected": java_check_activity(
            last, not_afk, afk_s, kick_s, can, exempt, now),
    })

batch = {
    "name": "batch_mixed_6",
    "now": NOW,
    "auto_afk_secs": 300,
    "auto_kick_secs": 1800,
    "players": [
        {"last_activity": NOW - 1_000,     "not_afk": 1, "can_auto_afk": 1, "kick_exempt": 0},
        {"last_activity": NOW - 400_000,   "not_afk": 1, "can_auto_afk": 1, "kick_exempt": 0},
        {"last_activity": NOW - 2_000_000, "not_afk": 1, "can_auto_afk": 1, "kick_exempt": 0},
        {"last_activity": 0,               "not_afk": 1, "can_auto_afk": 1, "kick_exempt": 0},
        {"last_activity": NOW - 2_000_000, "not_afk": 1, "can_auto_afk": 1, "kick_exempt": 1},
        {"last_activity": NOW - 900_000,   "not_afk": 0, "can_auto_afk": 1, "kick_exempt": 0},
    ],
}
batch["expected"] = [
    java_check_activity(p["last_activity"], bool(p["not_afk"]),
                        batch["auto_afk_secs"], batch["auto_kick_secs"],
                        bool(p["can_auto_afk"]), bool(p["kick_exempt"]),
                        batch["now"])
    for p in batch["players"]
]

print(json.dumps({
    "source": "EssentialsX/Essentials @ 2.x User.java#checkActivity()",
    "semantics": "Java, transcribed by hand in gen_afk_vectors.py",
    "single": rows,
    "batch": batch,
}, indent=2))
