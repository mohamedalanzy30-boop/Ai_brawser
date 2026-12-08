// A video from another site without CORS headers (very common: the page on www.site, the file on a CDN) can never be read:
// the GPU upload throws. It must be left to the page at once and remembered: before, it was attached again on every page
// change (each scan), with a new WebGL context and a black overlay over the film for a few frames each time.
// The page's readable video keeps the neural model meanwhile (one unreadable video never switches it off for the page).
const { run, check, newPage, engine, chooseVideo, ortStub, noGuard, countGl, fixture, overlay } = require('./lib')
run('cross-site: a video without CORS is left alone (no context churn, no black flashes), the model stays on', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><video id=x src="https://other.local/red.webm" loop style="width:400px;height:225px;display:block"></video><video id=v src="/media/lime.webm" loop style="width:400px;height:225px;display:block"></video></body>', { viewport: { width: 800, height: 600 } })
  await page.route('https://other.local/red.webm', r => r.fulfill({ contentType: 'video/webm', body: fixture('red.webm') })) // no CORS header
  await page.addInitScript(ortStub, { delay: 0 }); await page.addInitScript(noGuard); await page.addInitScript(countGl)
  await page.addInitScript(() => { // every frame: is an overlay shown over the cross-site video? (a black box: nothing was drawn)
    window.__flash = 0
    const look = () => {
      const x = document.getElementById('x')
      if (x) {
        const r = x.getBoundingClientRect()
        for (const c of document.querySelectorAll('canvas[style*="fixed"]')) { if (c.style.display === 'block' && Math.abs(parseFloat(c.style.top) - r.top) < 2) window.__flash++ }
      }
      requestAnimationFrame(look)
    }
    requestAnimationFrame(look)
  })
  await page.goto('https://test.local/')
  await page.waitForFunction(() => ['x', 'v'].every(id => document.getElementById(id).readyState >= 2))
  await engine(page, { enabled: true, neural: true, tone: false, images: false, target: 1080 })
  await page.evaluate(chooseVideo, 'x'); await page.evaluate(chooseVideo, 'v') // both play with sound: both chosen
  await page.waitForTimeout(2500)
  const a = await page.evaluate(() => { const s = window.__minEnhance.state; const st = s.videos.get(document.getElementById('v')); return { nn: s.stats.nn, runs: window.__runs, nnShown: !!(st && st.nnId), crossSiteAttached: s.videos.has(document.getElementById('x')) } })
  check(/^ready:/.test(a.nn) && a.runs > 0 && a.nnShown, 'the readable video keeps the neural model', a)
  const gl0 = await page.evaluate(() => window.__gl.length); const flash0 = await page.evaluate(() => window.__flash)
  for (let i = 0; i < 4; i++) { await page.evaluate(() => document.body.appendChild(document.createElement('div'))); await page.waitForTimeout(700) } // page changes: a scan each
  const b = await page.evaluate(() => ({ gl: window.__gl.length, flash: window.__flash, crossSiteAttached: window.__minEnhance.state.videos.has(document.getElementById('x')), playing: !document.getElementById('x').paused }))
  const x = await page.evaluate(overlay, 'x')
  check(b.gl === gl0 && !b.crossSiteAttached, 'page changes: the cross-site video is not picked up again (no new WebGL context)', { newContexts: b.gl - gl0, attached: b.crossSiteAttached })
  check(b.flash === flash0 && flash0 === 0, 'no overlay ever shown over the cross-site video (it was a black box)', { framesWithOverlay: b.flash })
  check(b.playing && x.opacity !== '0', 'the cross-site video plays and is visible as the page shows it', { playing: b.playing, opacity: x.opacity })
})
