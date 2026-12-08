// Page neural path with the real ONNX Runtime Web bundle of the app (wasm backend: no WebGPU here) and the stand-in 4x model:
// results reach the GPU, the large Float32 output is not kept once uploaded, and disabling frees everything.
const { run, check, newPage, engine, nnReady, nnShown, canvasVideo } = require('./lib')
run('nnpath: neural 4x results reach the video renderer', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><video id=v style="width:640px;height:360px"></video>', { viewport: { width: 800, height: 500 } })
  const errors = []; page.on('pageerror', e => errors.push(e.message))
  await page.goto('https://test.local/')
  await page.evaluate(canvasVideo, { id: 'v', split: true })
  await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
  await engine(page, { enabled: true, neural: true, tone: false, target: 1080 }, true)
  await nnReady(page)
  await page.waitForTimeout(1500)
  const state = () => page.evaluate(() => {
    const n = window.__minEnhance.state.nn; const st = window.__minEnhance.state.videos.get(document.getElementById('v'))
    return { stats: window.__minEnhance.state.stats, ms: n && Math.round(n.ms), id: n && n.last && n.last.id, nnId: st && st.nnId, w: n && n.last && n.last.w, h: n && n.last && n.last.h, planes: n && n.last && (n.last.planes ? n.last.planes.constructor.name : null) }
  })
  const r = await state(); console.log('  playing:', JSON.stringify(r))
  check(r.stats.nn === 'ready:wasm', 'model loaded on the wasm backend (' + r.stats.nn + ')')
  // Live neural frames are shown only while the model keeps up with the video (the engine's rule: model ms < 0.6 of a frame).
  // A slow CI runner (wasm: the stand-in model took 55-63 ms there) can never meet it, so the live check runs only where the
  // measured speed allows it; the paused-frame checks below have no speed gate and always run.
  const live = r.ms > 0 && r.ms < 0.6 * 1000 / Math.max(r.stats.fps, 1)
  if (!live) console.log('  skipped: live neural frames (this machine: model ' + r.ms + ' ms at ' + r.stats.fps + ' fps is too slow for a live rate)')
  else {
    let [a, b] = await nnShown(page)
    for (let i = 0; i < 7 && b - a < 5; i++) [a, b] = await nnShown(page)
    check(b - a >= 5, 'playing: neural frames keep reaching the video renderer (' + (b - a) + ' in 1 s)')
  }
  await page.evaluate(() => document.getElementById('v').pause()); await page.waitForTimeout(1500)
  const p = await state(); console.log('  paused: ', JSON.stringify(p))
  check(p.w === 640 && p.h === 360, 'the neural result is 4x the 160x90 source')
  check(p.nnId === p.id && p.planes === null, 'paused: the shown neural frame is on the GPU and its Float32 planes are released')
  check(errors.length === 0, 'no page errors', errors)
  await page.evaluate(() => window.__minEnhanceSet({ enabled: false }))
  check(await page.evaluate(() => window.__minEnhance.state.nn.last === null && window.__minEnhance.state.videos.size === 0), 'disabling frees the video and its neural result')
})
