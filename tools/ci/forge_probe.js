#!/usr/bin/env node
// A 1.16.5 client that speaks just enough Forge to reach the server's own
// "your mods do not match" check.
//
// WHY THIS EXISTS, AND WHAT IT IS NOT
// -----------------------------------
// mineflayer cannot join a Forge server that has mods. The check failed on
// 2026-12-08 exactly there: the server logged
//   Channels [roadstuff:*, selene:network, supplementaries:network]
//   rejected vanilla connections
// and disconnected the bot. That message is Forge/Minecraft 1.16.5's
// `NetworkFilters`, and it fires because the handshake arrived without the
// `\0FML\0` marker (and without the mod registry that Forge expects on the
// login channel). Neither mineflayer nor azalea sends it -- checked, not
// assumed: node-minecraft-protocol has no FML support and azalea's tree has no
// FML anywhere.
//
// This script sends the handshake marker and reads back what the server says.
// It is NOT a bot and it is NOT a substitute for a real client: it cannot
// complete modded login, because that needs the mod registry (block/item ids
// per mod) that only a real Forge client has. What it CAN prove is the next
// link in the chain: the server accepts a Forge handshake, stops calling us
// vanilla, and answers on the mod channel.
//
// A binary cannot be honest about what it does not do, so this one prints its
// own limit in the report.
//
// WHAT "no-answer" MEANS, MEASURED ON 2026-12-08
// ----------------------------------------------
// Run 48015106854: this probe sent the marker, the server did NOT print
// "rejected vanilla connections" (that line only exists for a marker-less
// handshake), and no login result came back within 45 s. That is the expected
// shape of a Forge 1.16.5 server waiting for a mod-list exchange that this probe
// cannot perform. So: no-answer + no rejection = the marker was accepted and the
// server is waiting for mods. Do not read it as a timeout of the network.
const net = require('net');

// --no-fml sends the SAME handshake without the marker. That is exactly what
// mineflayer sends, so running both probes against the same server in the same
// run is a controlled experiment: one variable, two outcomes. Without it the
// report says "nothing happened", which could mean anything.
const args = process.argv.slice(2).filter((a) => a !== '--no-fml');
const NO_FML = process.argv.includes('--no-fml');
const [host, portArg, user] = args;
const port = Number(portArg || 25565);
const out = { host, port, user, sent_fml: !NO_FML, steps: [] };

function varint(n) {
  const b = [];
  while (true) {
    if ((n & ~0x7f) === 0) { b.push(n); return Buffer.from(b); }
    b.push((n & 0x7f) | 0x80);
    n >>>= 7;
  }
}
function packet(id, payload) {
  const body = Buffer.concat([varint(id), payload]);
  return Buffer.concat([varint(body.length), body]);
}
function str(s) {
  const b = Buffer.from(s, 'utf8');
  return Buffer.concat([varint(b.length), b]);
}

const sock = net.connect(port, host);
let buf = Buffer.alloc(0);
let state = 'handshake';
const deadline = setTimeout(() => {
  out.steps.push({ step: 'timeout', note: 'no verdict in 20s' });
  finish(2);
}, 20000);

function finish(code) {
  clearTimeout(deadline);
  out.verdict = code === 0 ? 'login-accepted'
    : code === 1 ? 'disconnect-message-seen'
    : NO_FML ? 'vanilla-silence' : 'modded-silence';
  out.limit = 'this probe has no mod registry, so it cannot finish a modded login; '
            + 'the next step needs a real Forge client';
  console.log(JSON.stringify(out, null, 2));
  try { sock.destroy(); } catch (e) {}
  process.exit(0);
}

sock.setNoDelay(true);
sock.on('connect', () => {
  out.steps.push({ step: 'tcp', note: 'connected' });
  // protocol 754 = 1.16.5.
  //
  // THE BUG THIS REPLACED, AND WHY IT MATTERED: the first version appended
  // \0FML\0 AFTER the next-state varint, i.e. outside the packet body. The
  // receiver ignores trailing bytes, so the marker was never read and BOTH
  // probes were vanilla. The control still looked correct because mineflayer's
  // own connection got rejected -- the rejection belonged to mineflayer, not to
  // the probe. A control is only a control if the thing being controlled is
  // what actually changes.
  //
  // Correct shape, from the 1.16.5 handshake: protocol, address, port (unsigned
  // short, big endian), next state, and the extra address data as the FINAL
  // field of the body.
  const address = NO_FML ? host : host + '\0FML\0';
  const hs = Buffer.concat([
    varint(754),
    str(address),
    Buffer.from([0x63, 0xdd]), // 25565, big endian
    varint(2),                 // next state: login
  ]);
  sock.write(packet(0x00, hs));
  out.steps.push({ step: 'handshake',
    note: NO_FML ? 'host = "' + host + '" with NO marker (this is mineflayer)'
                 : 'host = "' + host + '\\0FML\\0" with the marker' });
  sock.write(packet(0x00, str(user)));
  out.steps.push({ step: 'login_start', note: 'username ' + user });
  state = 'login';
});

sock.on('data', (d) => {
  buf = Buffer.concat([buf, d]);
  while (buf.length) {
    // read a varint length prefix
    let len = 0, shift = 0, i = 0, ok = false;
    for (; i < buf.length && i < 5; i++) {
      const b = buf[i];
      len |= (b & 0x7f) << shift; shift += 7;
      if ((b & 0x80) === 0) { ok = true; i++; break; }
    }
    if (!ok || buf.length < i + len) return;
    const body = buf.subarray(i, i + len);
    buf = buf.subarray(i + len);
    const id = body[0];
    if (state === 'login') {
      // 1.16.5 CLIENTBOUND LOGIN packet ids. The first version of this file had
      // these two swapped, and every verdict it printed was inverted: a
      // rejection was reported as "login accepted". Checked in the protocol
      // table rather than reasoned about:
      //   0x00 Disconnect (chat component)   <- a rejection
      //   0x01 Encryption Request
      //   0x02 Login Success                 <- the server said yes
      //   0x03 Set Compression (no body verdict; keep reading)
      //   0x04 Login Plugin Request
      switch (id) {
        case 0x00: {
          let sl = 0, ss = 0, j = 1;
          for (; j < body.length && j < 6; j++) { const b = body[j]; sl |= (b & 0x7f) << ss; ss += 7; if ((b & 0x80) === 0) { j++; break; } }
          out.steps.push({ step: 'disconnect', note: body.subarray(j, j + sl).toString('utf8').slice(0, 400) });
          return finish(1);
        }
        case 0x02:
          out.steps.push({ step: 'login', note: 'Login Success -- the server accepted this handshake' });
          return finish(0);
        case 0x01:
          out.steps.push({ step: 'encryption_request', note: 'server wants encryption; probe stops here' });
          return finish(1);
        case 0x03:
          out.steps.push({ step: 'compression', note: 'Set Compression; still waiting for the login verdict' });
          break;
        default:
          out.steps.push({ step: 'other', note: 'login packet 0x' + id.toString(16) });
      }
    }
  }
});
sock.on('error', (e) => { out.steps.push({ step: 'error', note: String(e).slice(0, 200) }); finish(2); });
