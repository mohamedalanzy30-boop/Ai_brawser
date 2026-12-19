// Shared helpers of the engine tests. Everything they need is in this folder: npm packages (npm ci), fixtures/ (committed,
// made by make_fixtures.js); screenshots and other outputs go to out/ (not tracked). Each test exits non-zero on a failure.
// ENGINE_JS=<file> runs a test against another copy of engine.js (e.g. an older one, to see a regression test catch it).
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path')

const ASSETS = path.resolve(__dirname, '../android/app/src/main/assets')
const ENGINE_PATH = process.env.ENGINE_JS ? path.resolve(process.env.ENGINE_JS) : path.join(ASSETS, 'engine.js')
const ENGINE = fs.readFileSync(ENGINE_PATH, 'utf8')
const FRAMEBRIDGE = fs.readFileSync(path.join(ASSETS, 'framebridge.js'), 'utf8')
const ORT_DIR = path.join(__dirname, 'node_modules/onnxruntime-web/dist') // npm ci (same version as the app's build)
// the bundle the app injects (MainActivity: ort/ort.webgpu.min.js + engine.js); without WebGPU here its wasm backend runs (cfg.nnCpu)
const ortJs = () => fs.readFileSync(path.join(ORT_DIR, 'ort.webgpu.min.js'), 'utf8')
const OUT = path.join(__dirname, 'out'); fs.mkdirSync(OUT, { recursive: true })
// software WebGL (SwiftShader) so the overlay really draws in headless Chromium; videos may start without a tap
const GL_ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required']
const fixture = (name) => fs.readFileSync(path.join(__dirname, 'fixtures', name))

let failures = 0
/** check(ok, what, detail?): prints one line; a false check makes the test fail at the end */
function check (ok, msg, detail) {
  console.log((ok ? '  ok   ' : '  FAIL ') + msg + (detail !== undefined ? '  ' + (typeof detail === 'string' ? detail : JSON.stringify(detail)) : ''))
  if (!ok) failures++
}
/** run(title, async (browser) => ..., launchArgs?): one browser per test file; exits 1 on a failed check or an exception */
function run (title, fn, launchArgs) {
  console.log(title + (process.env.ENGINE_JS ? '  [engine: ' + ENGINE_PATH + ']' : ''))
  ;(async () => {
    const browser = await chromium.launch({ args: launchArgs || GL_ARGS })
    try { await fn(browser) } finally { await browser.close() }
  })().then(() => { if (failures) console.log('  ' + failures + ' check(s) failed'); process.exit(failures ? 1 : 0) },
    (e) => { console.log('  FAIL crashed: ' + (e && e.stack || e)); process.exit(1) })
}

/** route handler body for a media file, with Range support (seekable like a real site's file) */
function serveMedia (route, body, type) {
  const m = /bytes=(\d+)-(\d*)/.exec(route.request().headers().range || '')
  const headers = { 'content-type': type || 'video/webm', 'accept-ranges': 'bytes' }
  if (!m) return route.fulfill({ body, headers })
  const a = +m[1]; const b = m[2] ? Math.min(+m[2], body.length - 1) : body.length - 1
  return route.fulfill({ status: 206, body: body.subarray(a, b + 1), headers: Object.assign(headers, { 'content-range': `bytes ${a}-${b}/${body.length}` }) })
}
/** page with this html at https://test.local/ ; media files under /media/<fixture>; the app's asset host (routeAssets).
 *  VERBOSE=1 prints the engine's log lines. */
async function newPage (browser, html, opts) {
  const page = await browser.newPage(Object.assign({ viewport: { width: 800, height: 600 } }, opts))
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  if (process.env.VERBOSE) page.on('console', m => { if (m.text().includes('[AIB]')) console.log('   ', m.text().slice(0, 200)) })
  await page.route('https://test.local/media/*', r => serveMedia(r, fixture(path.basename(new URL(r.request().url()).pathname))))
  await page.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body: html }))
  await routeAssets(page)
  return page
}
/** the app's asset host: ONNX Runtime Web from node_modules, the fake 4x model for every model path */
async function routeAssets (page) {
  const model = fixture('fake_x4.onnx')
  await page.route('https://appassets.min.local/**', route => {
    const q = new URL(route.request().url()).pathname; const headers = { 'access-control-allow-origin': '*' }
    if (q.startsWith('/model/')) return route.fulfill({ body: model, headers: Object.assign(headers, { 'content-type': 'application/octet-stream' }) })
    const f = q.startsWith('/ort/') ? path.join(ORT_DIR, path.basename(q)) : null
    if (!f || !fs.existsSync(f)) return route.fulfill({ status: 404 })
    route.fulfill({ body: fs.readFileSync(f), headers: Object.assign(headers, { 'content-type': f.endsWith('.wasm') ? 'application/wasm' : 'text/javascript' }) })
  })
}
/** injects the engine (and before it ONNX Runtime with the wasm backend allowed: no WebGPU in headless Chromium), then sets cfg */
async function engine (page, c, withOrt) {
  if (withOrt) { await page.addScriptTag({ content: ortJs() }); await page.evaluate(() => { window.__minCfg0 = Object.assign(window.__minCfg0 || {}, { nnCpu: true }) }) }
  await page.addScriptTag({ content: ENGINE })
  if (c) await page.evaluate((c) => window.__minEnhanceSet(c), c)
}
/** waits for the neural model, then lets the performance guard forget the start-up work (loading ort + the model is a long
 *  task in a software-GL browser, which would make the guard pause neural upscaling for 20 s) */
async function nnReady (page) {
  await page.waitForFunction(() => /^(ready|error)/.test(window.__minEnhance.state.stats.nn), null, { timeout: 30000 })
  await page.waitForTimeout(3500) // older than the guard's 3 s window
  await page.evaluate(() => window.__minEnhanceSet({ neural: true })) // as the app does: resets the guard
}
/** neural results shown on a video's renderer during one second: [id before, id after] (ids grow per result) */
async function nnShown (page, sel) {
  const id = () => page.evaluate((sel) => { const st = window.__minEnhance.state.videos.get(document.querySelector(sel)); return (st && st.nnId) || 0 }, sel || 'video')
  const a = await id(); await page.waitForTimeout(1000); return [a, await id()]
}

/* ---- in-page helpers (pass to page.evaluate / addInitScript) ---- */
/** a <video> fed by a canvas stream (no file). One argument: id or { id, w, h, split (red top / blue bottom), color, still
 *  (draw once: the stream then sends no new frames, like a stalled video), sound (unmuted: the engine chooses it), play, fps } */
function canvasVideo (a) {
  const o = Object.assign({ w: 160, h: 90, split: false, color: '#48c', still: false, sound: true, play: true, fps: 30 }, typeof a === 'string' ? { id: a } : a)
  const v = document.getElementById(o.id); const c = document.createElement('canvas'); c.width = o.w; c.height = o.h
  const x = c.getContext('2d'); let t = 0
  const draw = () => {
    t++
    if (o.split) { x.fillStyle = '#f00'; x.fillRect(0, 0, o.w, o.h / 2); x.fillStyle = '#00f'; x.fillRect(0, o.h / 2, o.w, o.h / 2) } else { x.fillStyle = o.color; x.fillRect(0, 0, o.w, o.h) }
    x.fillStyle = '#0f0'; x.fillRect(t % (o.w - 4), 0, 4, 4) // something moves, so the stream keeps sending frames
  }
  draw(); if (!o.still) window['__draw_' + o.id] = setInterval(draw, 1000 / o.fps)
  v.muted = !o.sound; v.srcObject = c.captureStream(o.fps)
  return o.play ? v.play().catch(() => {}) : null
}
/** plays a <video> with sound (the engine then counts it as the video the user chose), optionally pauses it again */
async function chooseVideo (a) {
  const o = typeof a === 'string' ? { id: a } : a
  const v = document.getElementById(o.id); v.muted = false; v.volume = 1
  await v.play().catch(() => {})
  await new Promise(r => setTimeout(r, 200))
  if (o.pause) { v.pause(); if (o.at != null) v.currentTime = o.at }
}
/** ONNX Runtime stand-in (init script): its "model" fills the 4x output with the INVERTED average colour of the input, so the
 *  overlay shows whether the neural picture is on screen and of which frame (red video -> cyan). Counts runs in
 *  window.__runs / __runAt. Argument: { delay } ms per run ({ firstDelay } for the first one: a warm-up), { gpu: true } = a
 *  WebGPU adapter (backend 'webgpu', not 'wasm'). */
function ortStub (a) {
  const o = Object.assign({ delay: 0, firstDelay: null, gpu: false }, a)
  window.__runs = 0; window.__runAt = []
  if (o.gpu) Object.defineProperty(navigator, 'gpu', { configurable: true, value: { requestAdapter: async () => ({}) } })
  else window.__minCfg0 = Object.assign(window.__minCfg0 || {}, { nnCpu: true })
  window.ort = {
    env: { wasm: {} },
    Tensor: function (type, data, dims) { this.type = type; this.data = data; this.dims = dims },
    InferenceSession: {
      create: async () => ({
        inputNames: ['x'],
        outputNames: ['y'],
        run: async (f) => {
          window.__runs++; window.__runAt.push(Math.round(performance.now()))
          const h = f.x.dims[2]; const w = f.x.dims[3]; const n = w * h; const N = 16 * n; const out = new Float32Array(3 * N)
          for (let c = 0; c < 3; c++) { let s = 0; for (let i = 0; i < n; i++) s += f.x.data[c * n + i]; out.fill(1 - s / n, c * N, (c + 1) * N) }
          const ms = window.__runs === 1 && o.firstDelay != null ? o.firstDelay : o.delay
          if (ms) await new Promise(r => setTimeout(r, ms))
          return { y: { data: out } }
        }
      })
    }
  }
}
/** the performance guard pauses the model for 20 s when the page is busy; on a loaded test machine it can do that at any
 *  time, so a check that is not about the guard switches its long-task watcher off (init script) */
function noGuard () {
  const PO = window.PerformanceObserver
  window.PerformanceObserver = function (cb) { const o = new PO(cb); return { observe (x) { if (!(x && x.entryTypes && x.entryTypes.includes('longtask'))) o.observe(x) }, disconnect () { o.disconnect() } } }
}
/** in-page: the overlay of a video: { attached, display, top, px (centre pixel of what it draws), opacity (the page video's) } */
function overlay (id) {
  const v = document.getElementById(id); const st = window.__minEnhance.state.videos.get(v); const c = st && st.canvas
  let px = null
  if (c && c.style.display === 'block') { const t = document.createElement('canvas'); t.width = c.width; t.height = c.height; const x = t.getContext('2d'); x.drawImage(c, 0, 0); px = Array.from(x.getImageData(c.width / 2 | 0, c.height / 2 | 0, 1, 1).data).slice(0, 3) }
  return { attached: !!st, display: c ? c.style.display : null, top: c ? parseFloat(c.style.top) : null, px, opacity: v.style.opacity, nnId: st ? st.nnId : null }
}
/** init script: counts the page's WebGL contexts; window.__liveGl() = how many are not lost (released) */
function countGl () {
  window.__gl = []; const g = HTMLCanvasElement.prototype.getContext
  HTMLCanvasElement.prototype.getContext = function (t, o) { const c = g.call(this, t, o); if (c && /webgl/.test(t) && !window.__gl.includes(c)) window.__gl.push(c); return c }
  window.__liveGl = () => window.__gl.filter(c => !c.isContextLost()).length
}
/** a PNG made by the browser: { w, h, color, hole (a see-through middle) } -> Buffer */
async function makePng (browser, o) {
  const p = await browser.newPage()
  const b64 = await p.evaluate((o) => {
    const c = document.createElement('canvas'); c.width = o.w || 100; c.height = o.h || 60; const x = c.getContext('2d')
    x.fillStyle = o.color || '#c84'; x.fillRect(0, 0, c.width, c.height)
    if (o.hole) x.clearRect(c.width / 4, c.height / 4, c.width / 2, c.height / 2)
    return c.toDataURL('image/png').split(',')[1]
  }, o)
  await p.close()
  return Buffer.from(b64, 'base64')
}
const px = {
  red: p => !!p && p[0] > 150 && p[1] < 100 && p[2] < 100,
  lime: p => !!p && p[1] > 150 && p[0] < 100 && p[2] < 100,
  cyan: p => !!p && p[0] < 100 && p[1] > 150 && p[2] > 150, // red inverted by ortStub
  magenta: p => !!p && p[0] > 150 && p[1] < 100 && p[2] > 150, // lime inverted by ortStub
  blue: p => !!p && p[2] > 150 && p[0] < 100 && p[1] < 100
}

/* ---- WebRTC leak guard (assets/webrtc_guard.js): helpers of engine-tests/webrtc-*.js. No internet: STUN/TURN are sockets on 127.0.0.1 ---- */
// WEBRTC_GUARD_JS=<file> runs the tests against another script (e.g. an empty one: every guarded check must then fail)
const WEBRTC_GUARD_PATH = process.env.WEBRTC_GUARD_JS ? path.resolve(process.env.WEBRTC_GUARD_JS) : path.join(ASSETS, 'webrtc_guard.js')
/** the guard as the app injects it: "const __AIB_RELAY_ONLY = <relayOnly>;" in front (relayOnly undefined: that line is left out) */
const guardScript = (relayOnly) => (relayOnly === undefined ? '' : 'const __AIB_RELAY_ONLY = ' + relayOnly + ';\n') + fs.readFileSync(WEBRTC_GUARD_PATH, 'utf8')
/** Chromium flags: host candidates carry the raw address (without them Chromium hides it as <uuid>.local: the guard has nothing to do) */
const RTC_RAW = ['--allow-loopback-in-peer-connection', '--disable-features=WebRtcHideLocalIpsWithMdns']
/** Chromium default: host candidates are "<uuid>.local" (mDNS) */
const RTC_MDNS = ['--allow-loopback-in-peer-connection']
/** UDP socket on 127.0.0.1 that counts what it receives; reflex = { ip, port } makes it a STUN server (binding success with that
 *  XOR-MAPPED-ADDRESS, so a srflx candidate with a known address shows up). -> { port, seen: [{from, stun}], close() } */
function udpSink (reflex) {
  const dgram = require('dgram'); const s = dgram.createSocket('udp4'); const seen = []
  s.on('message', (m, ri) => {
    const stun = m.length >= 20 && m.readUInt32BE(4) === 0x2112a442
    seen.push({ from: ri.address + ':' + ri.port, stun })
    if (!reflex || !stun || m.readUInt16BE(0) !== 0x0001) return
    const attr = Buffer.alloc(12); attr.writeUInt16BE(0x0020, 0); attr.writeUInt16BE(8, 2); attr[5] = 1; attr.writeUInt16BE(reflex.port ^ 0x2112, 6)
    reflex.ip.split('.').forEach((b, i) => { attr[8 + i] = +b ^ [0x21, 0x12, 0xa4, 0x42][i] })
    const h = Buffer.alloc(20); h.writeUInt16BE(0x0101, 0); h.writeUInt16BE(12, 2); h.writeUInt32BE(0x2112a442, 4); m.copy(h, 8, 8, 20)
    s.send(Buffer.concat([h, attr]), ri.port, ri.address)
  })
  return new Promise(resolve => s.bind(0, '127.0.0.1', () => resolve({ port: s.address().port, seen, close: () => s.close() })))
}
/** TCP listener on 127.0.0.1 that counts connections and bytes (a TURN server over TCP that never answers) -> { port, conns, bytes, close() } */
function tcpSink () {
  const net = require('net'); const o = { conns: 0, bytes: 0 }; const socks = new Set()
  const srv = net.createServer(c => { o.conns++; socks.add(c); c.on('data', d => { o.bytes += d.length }); c.on('error', () => {}); c.on('close', () => socks.delete(c)) })
  return new Promise(resolve => srv.listen(0, '127.0.0.1', () => resolve(Object.assign(o, { port: srv.address().port, close: () => { socks.forEach(c => c.destroy()); srv.close() } }))))
}
/** a TURN server over TCP on 127.0.0.1 that really allocates (long-term credentials: 401 with realm + nonce, then success with
 *  XOR-RELAYED-ADDRESS = relay { ip, port } and a valid MESSAGE-INTEGRITY), so Chromium produces a "typ relay" candidate. No data is relayed.
 *  Credentials: user / pass. -> { port, allocations, close() } */
function turnServer (relay) {
  const net = require('net'); const crypto = require('crypto'); const o = { allocations: 0 }; const socks = new Set(); const realm = 'aib.test'; const nonce = 'n0nce1234567890'
  const attr = (type, val) => { const h = Buffer.alloc(4); h.writeUInt16BE(type, 0); h.writeUInt16BE(val.length, 2); return Buffer.concat([h, val, Buffer.alloc((4 - val.length % 4) % 4)]) }
  const xaddr = (ip, port) => { const b = Buffer.alloc(8); b[1] = 1; b.writeUInt16BE(port ^ 0x2112, 2); ip.split('.').forEach((x, i) => { b[4 + i] = +x ^ [0x21, 0x12, 0xa4, 0x42][i] }); return b }
  const msg = (type, tid, attrs, key) => {
    let body = Buffer.concat(attrs); const head = (len) => { const h = Buffer.alloc(20); h.writeUInt16BE(type, 0); h.writeUInt16BE(len, 2); h.writeUInt32BE(0x2112a442, 4); tid.copy(h, 8); return h }
    if (key) { const mi = crypto.createHmac('sha1', key).update(Buffer.concat([head(body.length + 24), body])).digest(); body = Buffer.concat([body, attr(0x0008, mi)]) }
    return Buffer.concat([head(body.length), body])
  }
  const handle = (s, m) => {
    const type = m.readUInt16BE(0); const tid = m.subarray(8, 20)
    if (type !== 0x0003) return // only Allocate is answered
    let hasAuth = false; for (let p = 20; p + 4 <= m.length;) { const t = m.readUInt16BE(p); const l = m.readUInt16BE(p + 2); if (t === 0x0008) hasAuth = true; p += 4 + l + (4 - l % 4) % 4 }
    if (!hasAuth) { const err = Buffer.concat([Buffer.from([0, 0, 4, 1]), Buffer.from('Unauthorized')]); return s.write(msg(0x0113, tid, [attr(0x0009, err), attr(0x0014, Buffer.from(realm)), attr(0x0015, Buffer.from(nonce))])) }
    o.allocations++; const life = Buffer.alloc(4); life.writeUInt32BE(600, 0)
    s.write(msg(0x0103, tid, [attr(0x0016, xaddr(relay.ip, relay.port)), attr(0x0020, xaddr('127.0.0.1', 50000)), attr(0x000d, life)], crypto.createHash('md5').update('user:' + realm + ':pass').digest()))
  }
  const srv = require('net').createServer(s => {
    socks.add(s); let buf = Buffer.alloc(0); s.on('error', () => {}); s.on('close', () => socks.delete(s))
    s.on('data', d => { buf = Buffer.concat([buf, d]); while (buf.length >= 20 && buf.length >= 20 + buf.readUInt16BE(2)) { const n = 20 + buf.readUInt16BE(2); handle(s, buf.subarray(0, n)); buf = buf.subarray(n) } })
  })
  return new Promise(resolve => srv.listen(0, '127.0.0.1', () => resolve(Object.assign(o, { port: srv.address().port, close: () => { socks.forEach(c => c.destroy()); srv.close() } }))))
}
/** raw (non-wildcard) IP literals that candidate lines / SDP text carry: address, raddr, c= and a=rtcp lines (the o= line is no
 *  address of the user: Chromium always writes 127.0.0.1 there). Independent of the guard's own parser on purpose. */
function ipsIn (text) {
  const out = new Set(); const isIp = x => !!x && (/^\d{1,3}(\.\d{1,3}){3}$/.test(x) || (x.includes(':') && /^[0-9a-f:.]+$/i.test(x)))
  const add = x => { if (isIp(x) && x !== '0.0.0.0' && !/^[0:]+$/.test(x)) out.add(x) }
  for (const line of String(text).split(/\r?\n/)) {
    let m
    if ((m = /^(?:a=)?candidate:(.*)$/.exec(line))) { const t = m[1].split(' '); add(t[4]); const i = t.indexOf('raddr'); if (i >= 0) add(t[i + 1]) } else if ((m = /^c=IN IP[46] (\S+)/.exec(line))) add(m[1])
    else if ((m = /^a=rtcp:\d+ IN IP[46] (\S+)/.exec(line))) add(m[1])
  }
  return [...out]
}
/** is this one value (stats address, ip, relatedAddress ...) a raw, non-wildcard IP literal? */
const rawIp = (x) => typeof x === 'string' && ipsIn('c=IN IP4 ' + x).length > 0
/** in-page (page.evaluate): one connection with a data channel, then everything a script can read about its candidates. o = { cfg
 *  (RTCConfiguration), wait (ms, default 6000), keep (do not close) }. The listeners are of three kinds on purpose: onicecandidate,
 *  addEventListener, and addEventListener with capture (registered after the constructor returned: it must still run after the guard's) */
async function rtcProbe (o) {
  const out = { prop: [], listener: [], capture: [], errors: [] }
  const pc = new RTCPeerConnection(o.cfg); const str = e => e.candidate ? e.candidate.candidate : null
  pc.onicecandidate = e => out.prop.push(str(e)); pc.addEventListener('icecandidate', e => out.listener.push(str(e))); pc.addEventListener('icecandidate', e => out.capture.push(str(e)), true)
  pc.onicecandidateerror = e => out.errors.push({ address: e.address, port: e.port, hostCandidate: e.hostCandidate, url: e.url, errorCode: e.errorCode })
  pc.addTransceiver('audio'); pc.createDataChannel('x')
  const offer = await pc.createOffer(); out.offer = offer.sdp
  await pc.setLocalDescription(offer)
  await new Promise(r => { const t = setTimeout(r, o.wait || 6000); pc.addEventListener('icegatheringstatechange', () => { if (pc.iceGatheringState === 'complete') { clearTimeout(t); r() } }); if (pc.iceGatheringState === 'complete') { clearTimeout(t); r() } })
  out.gathering = pc.iceGatheringState; out.local = pc.localDescription && pc.localDescription.sdp
  out.current = pc.currentLocalDescription && pc.currentLocalDescription.sdp; out.pending = pc.pendingLocalDescription && pc.pendingLocalDescription.sdp
  out.reoffer = (await pc.createOffer()).sdp
  out.stats = []; (await pc.getStats()).forEach(v => { if (v.type === 'local-candidate') out.stats.push(Object.assign({}, v)) })
  out.senderStats = []; (await pc.getSenders()[0].getStats()).forEach(v => { if (v.type === 'local-candidate') out.senderStats.push(Object.assign({}, v)) })
  const it = pc.sctp && pc.sctp.transport.iceTransport; out.iceLocal = it ? it.getLocalCandidates().map(c => c.candidate) : null
  out.config = pc.getConfiguration()
  if (!o.keep) pc.close()
  return out
}

/* ---- the bridge's secret (plan 5.4, 5.9): MainActivity's snippets as the app registers them ---- */
const MAIN_KT = path.resolve(__dirname, '../android/app/src/main/java/com/aib/browser/MainActivity.kt')
/** a raw-string val of MainActivity (its text between the triple quotes, Kotlin templates left in) */
function ktVal (name) {
  const m = new RegExp('private val ' + name + ' = """([\\s\\S]*?)"""').exec(fs.readFileSync(MAIN_KT, 'utf8'))
  if (!m) throw new Error('MainActivity.kt has no private val ' + name + ' = """..."""')
  return m[1]
}
/** what the app writes where its scripts take the secret (NONCE_JS): an expression that gives it only to a window no page reached first */
const nonceJs = (secret) => ktVal('NONCE_JS').split('$tapNonce').join(secret)
/** a snippet of MainActivity (PULL_JS, SHARE_JS) with the secret's expression in place, as registered */
const appSnippet = (name, secret) => ktVal(name).split('${NONCE_JS}').join(nonceJs(secret))
/** one of the app's scripts (engine.js, tapguard.js) with the expression in place of its one 'AIB_NONCE' */
const withSecret = (src, secret) => src.replace("'AIB_NONCE'", () => nonceJs(secret))

/* ---- click-hijack guard (assets/tapguard.js): helpers of engine-tests/tapguard-*.js ---- */
// TAPGUARD_JS=<file> runs the tests against another script (an empty file = the app before the guard: every hostile page must then win)
const TAPGUARD_PATH = process.env.TAPGUARD_JS ? path.resolve(process.env.TAPGUARD_JS) : path.join(ASSETS, 'tapguard.js')
const TAP_NONCE = 'test-secret-7f3a91'
/** the guard as the app injects it: its markers replaced by the global pop-up setting and the app's secret; `site` = the site's own switch (the app's __aibOn('pp', ...)) */
const tapScript = (popups = true, site) => (site === undefined ? '' : 'window.__aibOn = function (k, g) { return k === "pp" ? ' + site + ' : g };\n') +
  withSecret(fs.readFileSync(TAPGUARD_PATH, 'utf8').replace('true /*AIB_POPUPS*/', String(popups)), TAP_NONCE)
/** stand-in for the app's bridge in every frame: what the page's guard said, only when it came with the secret (window.__tb notices, __tf form grants, __tl links under the finger, __bad calls without it) */
function tapBridge (nonce) {
  window.__tb = []; window.__tf = []; window.__tl = []; window.__bad = []
  var rec = function (list) { return function (u, n) { (n === nonce ? list : window.__bad).push(u) } }
  window.AIBNative = { tapBlocked: rec(window.__tb), tapForm: rec(window.__tf), tapLink: rec(window.__tl) }
}
/** a page on https://test.local/ with a touch screen (like the phone), the guard injected as the app does (every frame, document start);
 *  every address of https://ads.example/** answers (a pop-up or a navigation there shows in page.context() pages / page.url()) */
async function tapPage (browser, html, o) {
  o = Object.assign({ popups: true, site: undefined, viewport: { width: 400, height: 800 } }, o)
  const ctx = await browser.newContext({ viewport: o.viewport, hasTouch: true })
  const page = await ctx.newPage(); page.opened = []
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  if (process.env.VERBOSE) page.on('console', m => { if (m.text().includes('[AIB]')) console.log('   ', m.text().slice(0, 200)) })
  ctx.on('page', p => page.opened.push(p.url()))
  await ctx.route('https://ads.example/**', r => r.fulfill({ contentType: 'text/html', body: '<title>an ad</title>ad' }))
  await ctx.route('https://other.example/**', r => r.fulfill({ contentType: 'text/html', body: '<title>another site</title>other' }))
  await ctx.route('https://test.local/**', r => r.fulfill({ contentType: 'text/html', body: r.request().url() === 'https://test.local/' ? html : '<title>same site</title>same' }))
  await page.addInitScript(tapBridge, TAP_NONCE)
  await page.addInitScript({ content: tapScript(o.popups, o.site) })
  await page.goto('https://test.local/')
  return page
}
/** a tap with the finger at (x, y), then a moment for popups and navigations to show */
async function tapAt (page, x, y, wait) { await page.touchscreen.tap(x, y); await page.waitForTimeout(wait || 500) }

module.exports = { MAIN_KT, ktVal, nonceJs, appSnippet, withSecret, TAPGUARD_PATH, TAP_NONCE, tapScript, tapBridge, tapPage, tapAt, chromium, fs, path, ENGINE, ENGINE_PATH, FRAMEBRIDGE, ORT_DIR, ortJs, OUT, GL_ARGS, fixture, check, run, serveMedia, newPage, routeAssets, engine, nnReady, nnShown, canvasVideo, chooseVideo, ortStub, noGuard, overlay, countGl, makePng, px, WEBRTC_GUARD_PATH, guardScript, RTC_RAW, RTC_MDNS, udpSink, tcpSink, turnServer, ipsIn, rawIp, rtcProbe }
