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

module.exports = { chromium, fs, path, ENGINE, ENGINE_PATH, FRAMEBRIDGE, ORT_DIR, ortJs, OUT, GL_ARGS, fixture, check, run, serveMedia, newPage, routeAssets, engine, nnReady, nnShown, canvasVideo, chooseVideo, ortStub, noGuard, overlay, countGl, makePng, px }
