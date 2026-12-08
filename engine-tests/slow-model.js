// A model too slow for live video (100 ms a frame at 30 fps). On WebGPU it is not given up for good after one slow run (the
// first runs include the backend warm-up: before, one slow first frame kept the live neural path off for the whole page):
// tried again after 5 s, then twice as long after each slow try (5 s, 10 s, 20 s ... up to 60 s). On the wasm backend it is
// never tried again while playing: wasm runs on the page's main thread, every try froze the film.
const { run, check, newPage, engine, canvasVideo, ortStub, noGuard } = require('./lib')
run('slow-model: slow model re-checked with back-off on WebGPU, never on wasm', async (browser) => {
  const page = async (gpu, firstDelay, delay, fps) => {
    const p = await newPage(browser, '<body style="margin:0"><video id=v style="width:640px;height:360px;display:block"></video></body>', { viewport: { width: 800, height: 500 } })
    await p.addInitScript(ortStub, { delay: delay == null ? 100 : delay, firstDelay, gpu }); await p.addInitScript(noGuard)
    await p.goto('https://test.local/')
    await p.evaluate(canvasVideo, { id: 'v', fps: fps || 30 }) // plays with sound: the chosen video
    await p.waitForFunction(() => document.getElementById('v').videoWidth > 0)
    await engine(p, { enabled: true, neural: true, tone: false, images: false, target: 1080 })
    return p
  }
  const g = await page(true)
  await g.waitForTimeout(20000)
  const n = await g.evaluate(() => ({ nn: window.__minEnhance.state.stats.nn, at: window.__runAt }))
  const gaps = n.at.slice(1).map((t, i) => Math.round((t - n.at[i]) / 100) / 10)
  check(n.nn === 'ready:webgpu' && n.at.length === 3 && gaps[0] >= 4.9 && gaps[0] < 9 && gaps[1] >= 9.9 && gaps[1] < 15,
    'WebGPU: first run, re-checked after 5 s, then 10 s later (not every frame, not every 5 s, not never)', { backend: n.nn, runs: n.at.length, gapsSeconds: gaps })
  await g.close()
  // only the first run was slow (WebGPU warm-up: shaders compiled on the first frame): the re-check after 5 s finds the model
  // fast, and the film gets the neural picture live from then on
  const u = await page(true, 300, 0, 10) // 10 fps: 100 ms a frame, so the stand-in is surely fast enough after the warm-up
  await u.waitForTimeout(8000)
  const k = await u.evaluate(() => { const st = window.__minEnhance.state.videos.get(document.getElementById('v')); return { runs: window.__runs, ms: Math.round(window.__minEnhance.state.nn.ms), nnShown: !!(st && st.nnId) } })
  check(k.runs > 10 && k.nnShown, 'WebGPU warm-up: slow first run, then live neural frames after the 5 s re-check', k)
  await u.close()
  const w = await page(false)
  await w.waitForTimeout(9000)
  const m = await w.evaluate(() => ({ nn: window.__minEnhance.state.stats.nn, runs: window.__runs }))
  check(m.nn === 'ready:wasm' && m.runs === 1, 'wasm (main thread): measured once, never re-checked while playing', m)
  await w.close()
})
