// Join N bots, hold them, report who is still there.
//
// The one rule: this file never decides whether the SERVER is good.
// It reports what happened to the bots, and the verdict is computed
// from the counters. Fifteen consecutive failures on plain Forge
// taught that a bot bug and a server limit look identical from here.
const mineflayer = require('mineflayer')

// A SHARD PREFIX, BECAUSE THE SERVER REJECTS DUPLICATE NAMES.
//
// With the population split across processes, every shard numbered its bots
// from zero -- so "OxiBot01" existed four times, and an offline-mode server
// kicks the duplicates. The run that first shipped this reported "ceruți 400,
// intrați 94": the ladder had been handed to each of four processes in full,
// and most of what did connect was refused for a name that was already taken.
// Both were client bugs wearing a server's clothes.
const SHARD = process.env.BOT_SHARD || ''
const nameOf = (i) => 'OxiBot' + (SHARD ? SHARD : '') + String(i).padStart(2, '0')

// FORGE HANDSHAKE, BECAUSE A MODDED SERVER REFUSES A VANILLA CLIENT.
//
// CatServer booted with nine mods and then answered every bot with
// "This server has mods that require Forge to be installed on the client".
// That is not a capacity limit and it is not a bug in the server: Forge 1.13+
// refuses clients that cannot complete the FML network handshake, and
// mineflayer alone speaks vanilla. Arclight's maintainer says the same thing
// in issue 1567 -- 1.12 could take a vanilla client, 1.13+ cannot.
//
// minecraft-protocol-forge is the standard answer (BSD-3, PrismarineJS, 66
// stars, forgeHandshake3.js plus fml3.json for the Forge 1.16-1.20 protocol).
// autoVersionForge reads the server's ping: response.forgeData.d means FML3,
// which is 1.16.5, and it presents the server's own mod list back to it so the
// mod set matches without this file knowing a single mod name.
//
// WHY version:false AND NOT version:'1.16.5'
// -------------------------------------------
// forgeHandshake3 does its work by setting client.tagHost = '\0FML3\0' and
// registering the fml:loginwrapper channel, and node-minecraft-protocol folds
// tagHost into the handshake packet inside setProtocol. With the version passed
// explicitly, setProtocol has already run before this file gets control, so the
// tag is set too late and the server sees a vanilla client -- which is exactly
// what happened: the handler was installed, the channel was registered, and all
// hundred bots still got "requires Forge to be installed on the client".
//
// version:false makes node-minecraft-protocol ping first and run its
// autoVersionHooks, which is the documented path: the hook sees
// response.forgeData.d, installs FML3, and THEN setProtocol runs and picks up
// tagHost. The version is still detected -- just detected in the right order.
//
// Optional on purpose. A plain Paper or vanilla server has no forgeData, the
// hook returns without installing anything, and the holder behaves exactly as
// it did before -- a server that does not need this must not be measured
// through it.
let autoVersionForge = null
try {
  autoVersionForge = require('minecraft-protocol-forge').autoVersionForge
} catch (e) {
  // Reported once, below, rather than per bot: a hundred identical warnings
  // would drown the receipt.
}
const [host, port, count, seconds, label, rampArg] = process.argv.slice(2)
const N = parseInt(count, 10)
const HOLD = parseInt(seconds, 10) * 1000
// A ramp is the only way this script can answer "how many does it hold".
// One population produces one point, and a point that every server passes
// separates nothing: Paper, Forge and CatServer all held 30/30, and all three
// printed 20.000 TPS, because 30 idle players is not a load. A ramp walks up
// until something breaks and reports the rung where it did.
const RAMP = (rampArg || '').split(',').map(x => parseInt(x, 10)).filter(n => n > 0)
const LADDER = RAMP.length ? RAMP : [N]

const bots = []
let holding = false
let joined = 0
let errors = []
let rttSamples = []

function spawnOne(i) {
  return new Promise((resolve) => {
    let done = false
    const finish = (why) => {
      if (done) return
      done = true
      resolve(why)
    }
    const bot = mineflayer.createBot({
      host, port: parseInt(port, 10),
      username: nameOf(i),
      auth: 'offline',
      // false, not '1.16.5': the Forge handshake has to be installed before
      // setProtocol runs. See the note at the top of this file.
      version: false,
      hideErrors: true,
    })
    // Attached before the login packets go out: the handshake happens during
    // login, so a hook installed on 'spawn' is already too late.
    if (autoVersionForge && bot._client) {
      try {
        autoVersionForge(bot._client, {})
      } catch (e) {
        errors.push('forge handshake: ' + (e && e.message ? e.message : e))
      }
    } else if (!autoVersionForge && i === 0) {
      errors.push('minecraft-protocol-forge missing: a modded server will ' +
                  'refuse these bots and it will look like a capacity limit')
    }
    bots.push(bot)
    const t0 = Date.now()
    bot.once('spawn', () => {
      joined++
      finish('joined in ' + ((Date.now() - t0) / 1000).toFixed(1) + 's')
    })
    // WHAT VERSION DID WE ACTUALLY SPEAK, AND DID FORGE ENGAGE?
    // ------------------------------------------------------
    // version:false pings first and then picks a protocol. Nothing logged which
    // one it picked, so when the server answers 'socket closed by the server'
    // there is no way to tell a protocol mismatch from a handshake bug from a
    // server limit. Three days went into that ambiguity.
    //
    // join_ms in the receipt has room for one token per bot. This puts the
    // detected version and the FML handshake outcome into that token, once, on
    // the first bot -- not per bot, because a hundred identical lines is how a
    // receipt stops being read.
    let versionReported = false
    bot.on('login', () => {
      if (versionReported) return
      versionReported = true
      const v = (bot.version && (bot.version.minecraftVersion || bot.version)) || '?'
      const fml = autoVersionForge ? 'fml=applied' : 'fml=ABSENT'
      errors.push('version=' + v + ' ' + fml)
    })
    bot.on('error', (e) => {
      // `write EPIPE` IS NOT THE BUG, IT IS THE SOCKET CLOSING.
      // ----------------------------------------------------
      // Every failed run reported exactly this and nothing else. The socket is
      // closed by the server while the bot is still writing its login, which
      // on a Forge server means one of two things: the tagHost/version
      // handshake never ran (protocol-forge absent or too late), or Forge
      // answered and disconnected a "vanilla" peer. Both send a disconnect
      // packet first, so the reason is captured here if it arrives, and named
      // as unknown if it does not.
      const msg = String((e && e.message) || e)
      if (!done) {
        const why = /EPIPE|ECONNRESET/.test(msg)
          ? 'socket closed by the server while logging in (' + msg + ')' +
            ' -- a Forge server refusing a vanilla handshake looks exactly like this'
          : 'error: ' + msg
        finish(why)
      }
    })
    bot.on('end', (reason) => {
      if (!done && !bot.spawned) errors.push('end before spawn: ' + (reason || 'no reason given'))
    })
    bot.on('kicked', (r) => {
      const why = typeof r === 'string' ? r : JSON.stringify(r)
      errors.push('kicked: ' + why.slice(0, 120))
      finish('kicked')
    })
    bot.on('end', () => {
      if (!done) { finish('ended before spawn'); return }
      // an end after a successful spawn, while we are still
      // holding, is a real disconnect and is counted as one
      if (!holding) bot.endedEarly = true
    })
    setTimeout(() => finish('no spawn in 45s'), 45000)
  })
}

;(async () => {
  const rungs = []
  let joinedTotal = 0
  let rttSamples = []

  for (const target of LADDER) {
    // add only the difference: the bots already standing there stay standing,
    // which is what a server actually experiences as players arrive
    const need = target - bots.length
    // JOIN THEM TOGETHER, NOT ONE BY ONE.
    //
    // This used to be `await spawnOne(); await sleep(250)` in a loop, and it is
    // why every server in the 12-08 round "held" 0 to 4 of 50. Fifty bots at
    // roughly a second each, plus 250 ms of deliberate spacing, is a minute of
    // joining -- and the hold window started counting before the last bot got
    // in. The number being reported was not a server limit, it was this loop.
    //
    // Real players arrive together. They are spawned concurrently now, which is
    // both what actually happens on a server and the only way the ladder means
    // anything: a rung of 50 is 50 connections in flight, not 50 sequential
    // handshakes with a queue behind them.
    // bots.length grows inside spawnOne, so it must be read ONCE. Asking for it
    // per iteration produced 4, 6, 8 and duplicate usernames -- and a duplicate
    // name is a kick, which would have looked like a server limit all over again.
    const base = bots.length
    const results = await Promise.all(
      Array.from({ length: need }, (_, k) => spawnOne(base + k))
    )
    const gotIn = results.filter(r => r.startsWith('joined')).length
    joinedTotal += gotIn

    // Hold. Keep-alive is mineflayer's job; ours is only to notice.
    holding = true
    const end = Date.now() + HOLD
    while (Date.now() < end) {
      await new Promise(r => setTimeout(r, 500))
      for (const b of bots) if (b.player && b.player.ping) rttSamples.push(b.player.ping)
    }
    holding = false

    const here = bots.filter(b => !b.endedEarly).length
    rungs.push({
      target, joined_now: gotIn, alive: here,
      lost: bots.length - here,
      join_ms: results.slice(0, 3),
    })
    console.log('RUNG ' + label + ' target=' + target + ' alive=' + here +
                ' lost=' + (bots.length - here))
    if (here < target) {
      console.log('RUNG-STOP ' + label + ' first break at ' + target +
                  ' (' + (target - here) + ' gone)')
      break
    }
  }

  const alive = bots.filter(b => !b.endedEarly).length
  const droppedDuringHold = bots.length - alive
  const peak = rungs.length ? rungs[rungs.length - 1].alive : 0
  const broke = rungs.find(r => r.alive < r.target)
  const out = {
    label, requested: LADDER[LADDER.length - 1], joined: joinedTotal,
    still_connected: alive, peak_held: peak,
    broke_at: broke ? broke.target : null,
    rungs, hold_seconds: seconds,
    dropped_during_hold: droppedDuringHold,
    rtt_median_ms: rttSamples.length
      ? rttSamples.sort((a, b) => a - b)[Math.floor(rttSamples.length / 2)]
      : null,
    errors: errors.slice(0, 8),
  }
  console.log('HOLD_JSON ' + JSON.stringify(out))

  // THE VERDICT NAMES WHO FAILED.
  let verdict
  if (broke) verdict = 'BROKE at ' + broke.target + ' -- held ' + peak + ' of ' +
                LADDER[LADDER.length - 1]
  else if (peak < LADDER[LADDER.length - 1]) verdict = 'SERVER-REFUSED ' +
                (LADDER[LADDER.length - 1] - peak) + ' of ' + LADDER[LADDER.length - 1]
  else verdict = 'HELD all ' + alive + ' for ' + seconds + 's'
  console.log('VERDICT ' + label + ': ' + verdict)
  // THE REASON, ON ITS OWN LINES.
  // ----------------------------
  // The verdict says how many held; it never said why the rest did not, and a
  // report that reads "BROKE at 30, held 0 of 30" with no cause is a number
  // nobody can act on. Every recorded error is printed here as it was recorded,
  // one per line, so the receipt carries the refusal message the server sent.
  if (out.errors.length) {
    for (const e of out.errors) console.log('HOLD_ERR ' + String(e).slice(0, 240))
  } else {
    console.log('HOLD_ERR (none recorded -- the bots never reached the server)')
  }
  for (const b of bots) { try { b.quit() } catch (e) {} }
  process.exit(0)
})()
