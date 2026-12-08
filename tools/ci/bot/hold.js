// Join N bots, hold them, report who is still there.
//
// The one rule: this file never decides whether the SERVER is good.
// It reports what happened to the bots, and the verdict is computed
// from the counters. Fifteen consecutive failures on plain Forge
// taught that a bot bug and a server limit look identical from here.
const mineflayer = require('mineflayer')
const [host, port, count, seconds, label] = process.argv.slice(2)
const N = parseInt(count, 10)
const HOLD = parseInt(seconds, 10) * 1000

const bots = []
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
      username: 'OxiBot' + String(i).padStart(2, '0'),
      auth: 'offline',
      version: '1.16.5',
      hideErrors: true,
    })
    bots.push(bot)
    const t0 = Date.now()
    bot.once('spawn', () => {
      joined++
      finish('joined in ' + ((Date.now() - t0) / 1000).toFixed(1) + 's')
    })
    bot.on('error', (e) => {
      if (!done) finish('error: ' + (e.message || e))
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
  const results = []
  for (let i = 0; i < N; i++) {
    results.push(await spawnOne(i))
    await new Promise(r => setTimeout(r, 250))  // stagger, like players
  }
  const joinedN = results.filter(r => r.startsWith('joined')).length

  // Hold. Keep-alive is mineflayer's job; ours is only to notice.
  holding = true
  const end = Date.now() + HOLD
  while (Date.now() < end) {
    await new Promise(r => setTimeout(r, 500))
    for (const b of bots) if (b.player && b.player.ping) rttSamples.push(b.player.ping)
  }

  holding = false          // the window is closed; quits below are cleanup
  const droppedDuringHold = bots.filter(b => b.endedEarly).length
  const alive = bots.length - droppedDuringHold
  const out = {
    label, requested: N, joined: joinedN, still_connected: alive,
    hold_seconds: seconds,
              dropped_during_hold: droppedDuringHold,
    join_ms: results.slice(0, 5),
    rtt_median_ms: rttSamples.length
      ? rttSamples.sort((a, b) => a - b)[Math.floor(rttSamples.length / 2)]
      : null,
    errors: errors.slice(0, 8),
  }
  console.log('HOLD_JSON ' + JSON.stringify(out))

  // THE VERDICT NAMES WHO FAILED.
  let verdict
  if (joinedN < N) verdict = 'SERVER-REFUSED ' + (N - joinedN) + ' of ' + N
  // HELD means: everyone who joined was still here when the window closed.
  // Quitting afterwards is this script cleaning up after itself, not a server
  // failure -- and the old order let it be read as one, on every single run.
  else if (droppedDuringHold > 0) verdict = 'BOTS-DROPPED ' + droppedDuringHold + ' during the hold'
  else verdict = 'HELD all ' + alive + ' for ' + seconds + 's'
  console.log('VERDICT ' + label + ': ' + verdict)
  for (const b of bots) { try { b.quit() } catch (e) {} }
  process.exit(0)
})()
