// Paused videos and the neural model (ONNX Runtime stand-in, see lib.ortStub: its picture is the inverted average colour):
//  - a paused video runs the model once for its frame (again after a seek), not over and over on the same frame
//  - the shown result is on the GPU and its Float32 copy is released
//  - two paused videos: each overlay shows its OWN neural picture (one shared result was lost by the first video as soon
//    as the second ran the model), and the model then rests
//  - a paused <video> given another clip while the model works on the old one never shows the old clip's result
const { run, check, newPage, engine, chooseVideo, ortStub, noGuard, overlay, px } = require('./lib')
run('paused-nn: the model runs once per paused frame; each paused video keeps its own result', async (browser) => {
  {
    const page = await newPage(browser, '<body style="margin:0"><video id=v src="/media/small.webm" style="width:640px;height:360px"></video></body>', { viewport: { width: 800, height: 700 } })
    await page.addInitScript(ortStub, { delay: 30 }); await page.addInitScript(noGuard)
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
    await engine(page, { enabled: true, neural: true, tone: false, images: false, target: 1080 })
    await page.evaluate(chooseVideo, { id: 'v', pause: true }) // played with sound (so it is the chosen video), then paused
    const runs = () => page.evaluate(() => window.__runs)
    await page.waitForTimeout(1500)
    const a = await runs(); await page.waitForTimeout(4000); const b = await runs()
    check(a >= 1 && b - a === 0, 'paused: the model ran for the paused frame, then not again in 4 s', { runs: a, next4s: b - a })
    check(await page.evaluate(() => { const n = window.__minEnhance.state.nn; const st = window.__minEnhance.state.videos.get(document.getElementById('v')); return !!n.last && st.nnId === n.last.id && n.last.planes === null }), 'the result is shown and its Float32 planes were released after the GPU upload')
    await page.evaluate(() => document.getElementById('v').play()); await page.waitForTimeout(1500)
    await page.evaluate(() => { const v = document.getElementById('v'); v.pause(); v.currentTime = 3 }); await page.waitForTimeout(1000)
    const c = await runs(); await page.waitForTimeout(4000); const d = await runs()
    const at3 = await page.evaluate(() => { const n = window.__minEnhance.state.nn; return !!(n && n.last && Math.abs(n.last.mediaTime - 3) < 0.05) })
    check(d - c === 0 && at3, 'paused after a seek: the seeked frame ran once, then no more runs', { next4s: d - c, resultAt3s: at3 })
    await page.evaluate(() => { document.getElementById('v').currentTime = 5 }); await page.waitForTimeout(1200)
    const e = await runs(); await page.waitForTimeout(2000); const f = await runs()
    check(e - d === 1 && f - e === 0, 'a new seek while paused: one more run, then idle', { afterSeek: e - d, next2s: f - e })
    await page.close()
  }
  {
    const page = await newPage(browser, '<body style="margin:0"><video id=a src="/media/red.webm" style="width:400px;height:225px;display:block"></video><video id=b src="/media/lime.webm" style="width:400px;height:225px;display:block"></video></body>', { viewport: { width: 800, height: 700 } })
    await page.addInitScript(ortStub, { delay: 0 }); await page.addInitScript(noGuard)
    await page.goto('https://test.local/')
    await page.waitForFunction(() => ['a', 'b'].every(id => document.getElementById(id).readyState >= 2))
    await engine(page, { enabled: true, neural: true, tone: false, images: false, target: 1080, sharpness: 0, denoise: 0 })
    await page.evaluate(chooseVideo, { id: 'a', pause: true, at: 0 })
    await page.evaluate(chooseVideo, { id: 'b', pause: true, at: 0 })
    await page.waitForTimeout(2500)
    const a = await page.evaluate(overlay, 'a'); const b = await page.evaluate(overlay, 'b'); const runs0 = await page.evaluate(() => window.__runs)
    check(px.cyan(a.px) && px.magenta(b.px), 'two paused videos: each overlay shows its own neural picture (red -> cyan, lime -> magenta)', { a: a.px, b: b.px })
    await page.waitForTimeout(3000)
    const runs1 = await page.evaluate(() => window.__runs)
    check(runs1 === runs0, 'two paused videos: the model then rests', { runsIn3s: runs1 - runs0 })
    await page.close()
  }
  {
    // the site gives the paused <video> another clip while the model still works on the old one (slow model: 1.5 s a run);
    // the user plays the new clip and pauses it at the same time. The old clip's result must never be shown on the new one.
    const page = await newPage(browser, '<body style="margin:0"><video id=a src="/media/red.webm" style="width:400px;height:225px;display:block"></video></body>', { viewport: { width: 800, height: 700 } })
    await page.addInitScript(ortStub, { delay: 1500 }); await page.addInitScript(noGuard)
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('a').readyState >= 2)
    await engine(page, { enabled: true, neural: true, tone: false, images: false, target: 1080, sharpness: 0, denoise: 0 })
    await page.evaluate(chooseVideo, { id: 'a', pause: true, at: 0 })
    await page.waitForFunction(() => window.__minEnhance.state.nn && window.__minEnhance.state.nn.ms > 0 && !window.__minEnhance.state.nn.busy, null, { timeout: 15000 })
    await page.waitForTimeout(1800)
    const a = await page.evaluate(overlay, 'a')
    check(px.cyan(a.px), 'paused red clip: its neural picture is shown (cyan)', a.px)
    const seen = await page.evaluate(async () => {
      const v = document.getElementById('a'); v.currentTime = 1 // a new paused frame: a model run of the red clip starts
      await new Promise(r => setTimeout(r, 400))
      const colours = []; const t = setInterval(() => { const st = window.__minEnhance.state.videos.get(v); const c = st && st.canvas; if (!c || c.style.display !== 'block') return colours.push('none'); const k = document.createElement('canvas'); k.width = c.width; k.height = c.height; const x = k.getContext('2d'); x.drawImage(c, 0, 0); colours.push(Array.from(x.getImageData(c.width / 2 | 0, c.height / 2 | 0, 1, 1).data).slice(0, 3).join(',')) }, 100)
      v.src = '/media/lime.webm' // the site swaps the clip while that run is in flight
      await new Promise(r => v.addEventListener('loadeddata', r, { once: true }))
      v.muted = false; await v.play().catch(() => {}); await new Promise(r => setTimeout(r, 200)); v.pause(); v.currentTime = 1 // the user plays it, pauses at the same time
      await new Promise(r => setTimeout(r, 4500))
      clearInterval(t); return colours
    })
    const rgb = seen.filter(s => s !== 'none').map(s => s.split(',').map(Number))
    if (process.env.VERBOSE) console.log('   samples', seen.join(' '), await page.evaluate(() => JSON.stringify(window.__runAt)))
    const stale = rgb.filter(p => px.cyan(p)).length
    check(stale === 0, 'new clip: the old clip\'s neural picture is never shown on it', { staleSamples: stale, samples: seen.length })
    check(rgb.length > 0 && px.magenta(rgb[rgb.length - 1]), 'new clip: its own neural picture in the end (magenta)', rgb[rgb.length - 1])
    await page.close()
  }
})
