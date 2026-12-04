/*
 * A Java test runner for this environment.
 *
 * There is no JDK here. There is no `javac`. What there IS, is OpenJDK 25's
 * javac compiled to WebAssembly (@live-codes/java-wasm), which runs in a Web
 * Worker. Node has no Worker, so this file supplies one on top of `vm`: the
 * bundle only uses postMessage/onmessage and fetches its own assets, all of
 * which can be provided without a browser.
 *
 * That is a real compilation, by the real javac, of the real source — not a
 * syntax check. It is what turned this project from "the Java is plausible" to
 * "the Java is compiled and the assertions ran".
 *
 * Limits, stated so nobody over-reads it:
 *   - The runtime class library is TeaVM's subset (API level 21-ish), not a
 *     full JDK. Code that compiles here uses java.util and java.lang only.
 *   - No Clojure, no Bukkit, no Forge on the classpath. Those are the layers
 *     this runner cannot reach, and they are listed as BLOCKED elsewhere.
 *   - Single-threaded, one main class.
 *
 * Usage: node javatest.cjs <source-file> [mainClass]
 */
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const PKG = '/tmp/lcj/package/dist/';
const realFetch = globalThis.fetch;

function fetchShim(url, opts) {
  const u = String(url);
  let p = u.startsWith('file://') ? new URL(u).pathname : u;
  if (p.startsWith('/')) {
    try {
      return Promise.resolve(new Response(fs.readFileSync(p), {
        status: 200,
        headers: { 'content-type': 'application/wasm' },
      }));
    } catch (e) {
      return Promise.resolve(new Response('missing', { status: 404 }));
    }
  }
  return realFetch(url, opts);
}

class NodeWorker {
  constructor(url) {
    this.onmessage = null;
    const ctx = {
      self: null, console, fetch: fetchShim, Response, URL, WebAssembly,
      crypto, TextEncoder, TextDecoder, setTimeout, clearTimeout, Promise,
      performance,
      postMessage: (m) => setImmediate(() => { if (this.onmessage) this.onmessage({ data: m }); }),
    };
    ctx.self = ctx;
    ctx.globalThis = ctx;
    this._ctx = ctx;
    vm.createContext(ctx);
    const src = fs.readFileSync(PKG + 'worker-java.js', 'utf8');
    vm.runInContext(src, ctx, { filename: 'worker-java.js' });
  }
  postMessage(m) { this._ctx.onmessage({ data: m }); }
  addEventListener() {}
  terminate() {}
}

async function main() {
  const file = process.argv[2];
  if (!file) {
    console.error('usage: node javatest.cjs <source-file>');
    process.exit(2);
  }
  const source = fs.readFileSync(file, 'utf8');

  globalThis.Worker = NodeWorker;
  globalThis.document = { currentScript: null };
  globalThis.window = globalThis;
  globalThis.fetch = fetchShim;

  vm.runInThisContext(fs.readFileSync(PKG + 'java-wasm.iife.js', 'utf8'),
    { filename: 'java-wasm.iife.js' });

  const rt = await globalThis.JavaWasm.createRuntime({
    baseUrl: 'file://' + PKG,
    teavmBaseUrl: 'file://' + PKG + 'teavm/',
  });

  const mainClass = process.argv[3] || 'Main';
  const r = await rt.run(source, { mainClass });
  const out = r.output || r.stdout || '';
  process.stdout.write(out);
  if (!out.endsWith('\n')) console.log();
  console.log(`--- compiled in ${r.compileMs.toFixed(0)} ms, ran in ${r.runMs} ms, exit ${r.exitCode}`);
  if (r.error) {
    console.error(String(r.error).slice(0, 2000));
  }
  process.exit(r.ok ? 0 : 1);
}

main().catch((e) => {
  console.error('runner failed:', String(e).slice(0, 1000));
  process.exit(2);
});
