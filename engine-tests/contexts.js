// WebGL contexts are scarce (~16 per page; beyond that the browser kills the oldest one, which was the video's: a white or
// black box instead of the film). Regression checks:
//  - a page full of images (most from another site without CORS) never takes the video's context: all images share one
//    context, which is given back when the image queue is done; a lazy loader's new picture is not replaced by the old copy
//  - a video that is not enhanced (here: its source is already sharp enough) gives its context back after 8 s
//  - a lost video context gives the page its video back at once, and enhancement returns on a fresh context
//  - a renderer that fails half-built frees its context, and only that video waits
const { run, check, newPage, engine, canvasVideo, countGl, makePng, overlay } = require('./lib')
run('contexts: images vs the video context, idle and lost contexts', async (browser) => {
  const small = await makePng(browser, { w: 100, h: 60, color: '#c84' }); const real = await makePng(browser, { w: 400, h: 240, color: '#36c' })
  const own = Array.from({ length: 4 }, (_, i) => `<img src="/img/s${i}.png" style="width:300px;height:180px">`).join('')
  const foreign = Array.from({ length: 30 }, (_, i) => `<img src="https://cdn.other.local/i${i}.png" style="width:300px;height:180px">`).join('')
  const page = await newPage(browser, `<body style="margin:0"><video id=v style="width:640px;height:360px;display:block"></video><div><img id=lazy src="/img/placeholder.png" style="width:300px;height:180px">${own}${foreign}</div></body>`, { viewport: { width: 800, height: 900 } })
  await page.route(/https:\/\/(test\.local\/img|cdn\.other\.local)\/.*\.png$/, r => r.fulfill({ contentType: 'image/png', body: r.request().url().endsWith('/real.png') ? real : small })) // no CORS headers
  await page.addInitScript(countGl)
  await page.addInitScript(() => { // a lazy loader swaps #lazy to its real picture while the first enhanced copy is being encoded
    const toBlob = HTMLCanvasElement.prototype.toBlob
    HTMLCanvasElement.prototype.toBlob = function (cb, ...a) { return toBlob.call(this, (b) => { const l = document.getElementById('lazy'); if (l && !l.dataset.swapped) { l.dataset.swapped = '1'; l.src = '/img/real.png' } cb(b) }, ...a) }
  })
  await page.goto('https://test.local/')
  await page.evaluate(canvasVideo, { id: 'v', color: '#48c' })
  await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
  await engine(page, { enabled: true, neural: false, images: true, target: 1080 })
  await page.waitForTimeout(8000) // 35 images through the queue (one every 120 ms when enhanced)
  const a = await page.evaluate(() => {
    const v = document.getElementById('v'); const st = window.__minEnhance.state.videos.get(v); const l = document.getElementById('lazy')
    return { created: window.__gl.length, live: window.__liveGl(), videoCtx: !!(st && st.R && !st.R.gl.isContextLost()), ownUpscaled: Array.from(document.querySelectorAll('img[src^="blob:"]')).filter(i => i.id !== 'lazy').length, lazy: l.src.replace(location.origin, '') + ' ' + l.naturalWidth }
  })
  const o = await page.evaluate(overlay, 'v')
  check(a.created <= 2 && a.videoCtx, 'at most 2 WebGL contexts made (video + one shared by the images); the video\'s is alive', a)
  check(o.display === 'block' && o.opacity === '0' && o.px && o.px[2] > 150 && o.px[0] < 120, 'the video is enhanced: the overlay draws its picture', o)
  check(a.ownUpscaled === 4, 'the 4 same-site images were enhanced, the 30 from another site skipped', a.ownUpscaled)
  check(a.lazy === '/img/real.png 400', 'an image given a new picture while its copy was encoded keeps the new picture', a.lazy)
  check(a.live === 1, 'image queue done: the images\' context is given back (live contexts ' + a.live + ', want 1 = the video)')

  // not enhanced for 8 s (the source is as sharp as wanted): the video gives its context back, and takes one again when needed
  await page.evaluate(() => window.__minEnhanceSet({ target: 80 }))
  await page.waitForTimeout(9500)
  const d = await page.evaluate(() => { const v = document.getElementById('v'); const st = window.__minEnhance.state.videos.get(v); return { attached: !!st, held: !!(st && st.R && !st.R.gl.isContextLost()), opacity: v.style.opacity } })
  check(d.attached && !d.held && d.opacity !== '0', 'not enhanced for 8 s: the video keeps no WebGL context, the page shows it', d)
  await page.evaluate(() => window.__minEnhanceSet({ target: 1080 }))
  await page.waitForTimeout(800)
  const e = await page.evaluate(overlay, 'v')
  check(e.display === 'block' && e.opacity === '0', 'enhanced again when the target rises', e)

  // a lost context (driver reset, too many contexts): the page's own video at once, enhancement back on a fresh context
  await page.evaluate(() => window.__minEnhance.state.videos.get(document.getElementById('v')).R.gl.getExtension('WEBGL_lose_context').loseContext())
  await page.waitForTimeout(300)
  const b = await page.evaluate(() => { const v = document.getElementById('v'); return { opacity: v.style.opacity, overlays: Array.from(document.querySelectorAll('canvas[style*="fixed"]')).filter(c => c.style.display === 'block').length } })
  check(b.opacity !== '0' && b.overlays === 0, 'context lost: the dead overlay is gone and the page video is visible at once', b)
  await page.waitForTimeout(2000)
  const c = await page.evaluate(overlay, 'v')
  check(c.attached && c.display === 'block' && c.opacity === '0' && c.px && c.px[2] > 150, 'enhancement is back on a fresh context', c)
  await page.close()

  // a renderer that fails half-built (here: the driver rejects the first shader) frees its context, and only that video
  // waits (tried again later): it no longer switched enhancement off for every video of the page
  const p2 = await newPage(browser, '<body style="margin:0"><video id=a style="width:400px;height:225px;display:block"></video><video id=b style="width:400px;height:225px;display:block"></video></body>')
  await p2.addInitScript(countGl)
  await p2.addInitScript(() => {
    let fails = 1; const gsp = WebGL2RenderingContext.prototype.getShaderParameter
    WebGL2RenderingContext.prototype.getShaderParameter = function (s, p) { if (fails > 0 && p === this.COMPILE_STATUS) { fails--; return false } return gsp.call(this, s, p) }
  })
  await p2.goto('https://test.local/')
  await engine(p2, { enabled: true, neural: false, images: false, target: 1080 })
  await p2.evaluate(canvasVideo, { id: 'a', color: '#48c' }); await p2.waitForTimeout(600) // its renderer fails
  await p2.evaluate(canvasVideo, { id: 'b', color: '#48c' }); await p2.waitForTimeout(800)
  const f = await p2.evaluate(() => ({ made: window.__gl.length, live: window.__liveGl() }))
  const fb = await p2.evaluate(overlay, 'b'); const fa = await p2.evaluate(overlay, 'a')
  check(f.made === 2 && f.live === 1, 'failed renderer: its context is freed (made ' + f.made + ', live ' + f.live + ', want 2 / 1)')
  check(fb.display === 'block' && fa.display !== 'block' && fa.opacity !== '0', 'failed renderer: only that video waits (shown as the page shows it), the next video is enhanced', { a: fa.display, aOpacity: fa.opacity, b: fb.display })
  await p2.close()
})
