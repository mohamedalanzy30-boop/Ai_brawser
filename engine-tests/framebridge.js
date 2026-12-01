// Frame bridge (phase 3 step A): framebridge.js captures frames of the playing video at 640x360 and posts them as ArrayBuffers
// to window.AIBFrameBridge. Here a fake native side (shim) answers like FrameBridgeProbe.kt. Self-contained: makes its own clips
// with ffmpeg in the OS temp folder. Numbers printed are DESKTOP CHROMIUM (headless, software GL), NOT the phone.
// run: node engine-tests/framebridge.js
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path'); const os = require('os'); const { execFileSync } = require('child_process')
const FB = fs.readFileSync(path.resolve(__dirname, '../android/app/src/main/assets/framebridge.js'), 'utf8')
const dir = path.join(os.tmpdir(), 'aib-framebridge'); fs.mkdirSync(dir, { recursive: true })
function clip (name, w, h) {
  const f = path.join(dir, name)
  if (!fs.existsSync(f)) execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', `testsrc2=size=${w}x${h}:rate=24:duration=12`, '-c:v', 'libvpx', '-b:v', '1M', '-pix_fmt', 'yuv420p', f])
  return fs.readFileSync(f)
}
const C360 = clip('clip360.webm', 640, 360); const C720 = clip('clip720.webm', 1280, 720)

// fake native side: same protocol as FrameBridgeProbe.kt; its clock is the page clock + 1000 ms (checks the handshake maths)
const SHIM = () => {
  const L = window.__fbShim = { frames: [], done: null, error: null, samples: null }
  const epoch = () => performance.timeOrigin + performance.now()
  const port = { onmessage: null }
  const reply = (o) => setTimeout(() => port.onmessage && port.onmessage({ data: JSON.stringify(o) }), 0)
  port.postMessage = (m) => {
    const recv = epoch() + 1000
    if (m instanceof ArrayBuffer) {
      const h = new Float64Array(m, 0, 12); const c0 = performance.now(); const copy = structuredClone(m); const copyMs = performance.now() - c0 // what the cross-process copy costs at least
      L.frames.push({ id: h[2], w: h[3], h: h[4], fmt: h[5], bytes: m.byteLength - 96, captureMs: h[7] - h[6], transferMs: recv - 1000 - h[8], copyMs, mt: h[9], after: h[11], k: h[1], px: Array.from(new Uint8Array(copy, 96 + (180 * 640 + 320) * 4, 4)) })
      reply({ t: 'r', id: h[2] }); setTimeout(() => reply({ t: 'd', id: h[2] }), 5) // 5 ms "neural + display"
      return
    }
    const o = JSON.parse(m)
    if (o.t === 'hello') reply({ t: 'hello', ab: true })
    else if (o.t === 'claim') { L.claim = o; reply({ t: 'accept', k: 42 }) } else if (o.t === 'sync') reply({ t: 'sync', i: o.i, tn: recv })
    else if (o.t === 'syncres') { L.samples = o.s; setTimeout(() => reply({ t: 'go' }), 50) } else if (o.t === 'done') L.done = o
    else if (o.t === 'error') L.error = o
  }
  window.AIBFrameBridge = port
}

const stat = (a) => { if (!a.length) return 'n/a'; const t = a.slice().sort((x, y) => x - y); const avg = t.reduce((x, y) => x + y, 0) / t.length; return `avg ${avg.toFixed(2)} ms, worst ${t[t.length - 1].toFixed(2)} ms, 95% under ${t[Math.min(t.length - 1, Math.floor(t.length * 0.95))].toFixed(2)} ms` }
let failures = 0
const check = (ok, what) => { console.log((ok ? '  ok   ' : '  FAIL ') + what); if (!ok) failures++ }

async function run (browser, { name, video, mode, crossOrigin, chosenSmall, frames = 60 }) {
  const page = await browser.newPage({ viewport: { width: 900, height: 600 } })
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  const src = crossOrigin ? 'https://other.local/clip.webm' : '/clip.webm'
  const body = chosenSmall
    ? `<video id=a autoplay muted loop src="${src}" style="width:320px;height:180px"></video><video id=b autoplay muted loop src="${src}" style="width:640px;height:360px"></video><script>a.__aibChosen = true</script>`
    : `<video id=b autoplay muted loop src="${src}" style="width:640px;height:360px"></video>`
  await page.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body: '<body style="margin:0">' + body }))
  await page.route(/clip\.webm$/, r => r.fulfill({ contentType: 'video/webm', body: video })) // no CORS headers: other.local is tainted
  await page.addInitScript(SHIM)
  await page.addInitScript(`window.__aibFbCfg = { frames: ${frames}, mode: '${mode}', waitMs: 15000 };\n` + FB) // document start, like the app
  await page.goto('https://test.local/')
  await page.waitForFunction(() => window.__fbShim.done || window.__fbShim.error, null, { timeout: 60000 })
  const r = await page.evaluate(() => ({ shim: window.__fbShim, state: window.__aibFb.state, method: window.__aibFb.method }))
  await page.close()
  console.log(`\n[${name}] state=${r.state} method=${r.method || '-'}`)
  return r
}

;(async () => {
  console.log('DESKTOP CHROMIUM headless (' + chromium.executablePath().split('/').slice(-3, -2) + '), software rendering. These numbers are NOT phone numbers.')
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  console.log('browser version', browser.version())
  for (const [name, video, mode, w0] of [['360p videoframe', C360, 'auto', 640], ['360p canvas', C360, 'canvas', 640], ['720p videoframe (resized)', C720, 'videoframe', 1280], ['720p canvas (resized)', C720, 'canvas', 1280]]) {
    const r = await run(browser, { name, video, mode })
    const fr = r.shim.frames; const d = r.shim.done
    check(!!d && !r.shim.error, 'finished without error ' + (r.shim.error ? JSON.stringify(r.shim.error) : ''))
    check(r.shim.claim && r.shim.claim.w === w0, `claimed the ${w0}px video`)
    check(r.shim.samples && r.shim.samples.length >= 10, 'clock handshake samples: ' + (r.shim.samples || []).length)
    if (r.shim.samples) { const s = r.shim.samples.slice().sort((a, b) => (a[2] - a[0]) - (b[2] - b[0]))[0]; const off = s[1] - (s[0] + s[2]) / 2; check(Math.abs(off - 1000) < 2, `clock offset ${off.toFixed(2)} ms (true 1000), rtt ${(s[2] - s[0]).toFixed(2)} ms`) }
    check(fr.length === 60, 'frames received: ' + fr.length)
    check(fr.every(f => f.w === 640 && f.h === 360 && f.fmt === 1 && f.bytes === 640 * 360 * 4 && f.k === 42), 'every frame 640x360 RGBA, 921600 bytes, session token')
    check(fr.every((f, i) => i === 0 || f.mt >= fr[i - 1].mt), 'mediaTime never goes back: ' + fr[0].mt.toFixed(3) + ' .. ' + fr[fr.length - 1].mt.toFixed(3))
    check(fr.every(f => f.px[3] === 255 && f.px.some(x => x > 0)), 'pixels are real picture (centre pixel ' + fr[30].px.join(',') + ')')
    if (d) {
      const lags = d.frames.map(x => x[3]).filter(x => x != null)
      check(lags.length >= 50, `A/V lag measured for ${lags.length} frames`)
      check(Math.abs(d.fps - 24) < 1, 'fps from rVFC mediaTime: ' + d.fps.toFixed(2))
      console.log('  capture  : ' + stat(fr.map(f => f.captureMs)))
      console.log('  postMessage -> shim (in-process, not the WebView bridge): ' + stat(fr.map(f => f.transferMs)))
      console.log('  structuredClone 921600 B (lower bound of a cross-process copy): ' + stat(fr.map(f => f.copyMs)))
      console.log('  capture started after frame presented: ' + stat(fr.filter(f => f.after >= 0).map(f => f.after)))
      console.log('  picture behind audio at "displayed" ack (shim display = 5 ms): ' + stat(lags.map(x => x * d.fps)).replace(/ms/g, 'frames'))
      console.log('  skipped (2 in flight): ' + d.skipped + ', notes: ' + JSON.stringify(d.notes))
    }
  }
  for (const mode of ['videoframe', 'canvas']) {
    const r = await run(browser, { name: 'cross-origin ' + mode, video: C360, mode, crossOrigin: true })
    check(r.shim.error && r.shim.error.code === 'notreadable' && r.shim.frames.length === 0, 'cross-origin video without CORS -> "notreadable", no frame sent: ' + JSON.stringify(r.shim.error))
  }
  const r = await run(browser, { name: 'engine-chosen video wins over a bigger one', video: C360, mode: 'auto', chosenSmall: true, frames: 15 })
  check(r.shim.claim && r.shim.claim.chosen === true, 'claimed the video engine.js chose (smaller one): ' + JSON.stringify(r.shim.claim))
  await browser.close()
  console.log(failures ? `\n${failures} FAILED` : '\nall checks passed')
  process.exit(failures ? 1 : 0)
})()
