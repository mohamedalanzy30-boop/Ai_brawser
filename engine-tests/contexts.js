// WebGL contexts are scarce (~16 per page; beyond that the browser kills the oldest one, maybe the page's own player's).
// Regression checks:
//  - a page full of images (most from another site without CORS) takes one context: all images share it, and it is given
//    back when the image queue is done; a lazy loader's new picture is not replaced by the old copy
//  - the film playing on the page takes none: films are enhanced in the native player only (the page's own video path is gone)
//  - a renderer that fails half-built frees its context, and the next image gets a fresh one
const { run, check, newPage, engine, canvasVideo, countGl, makePng } = require('./lib')
run('contexts: images share one WebGL context and give it back; the film takes none', async (browser) => {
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
  await page.evaluate(canvasVideo, { id: 'v', color: '#48c' }) // the film, playing with sound: the engine chooses it
  await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
  await engine(page, { enabled: true, images: true, target: 1080 })
  await page.waitForTimeout(8000) // 35 images through the queue (one every 120 ms when enhanced)
  const a = await page.evaluate(() => {
    const v = document.getElementById('v'); const l = document.getElementById('lazy')
    return {
      created: window.__gl.length, live: window.__liveGl(), chosen: !!v.__aibChosen, opacity: v.style.opacity,
      overlays: document.querySelectorAll('canvas[style*="fixed"]').length,
      ownUpscaled: Array.from(document.querySelectorAll('img[src^="blob:"]')).filter(i => i.id !== 'lazy').length,
      lazy: l.src.replace(location.origin, '') + ' ' + l.naturalWidth
    }
  })
  check(a.created === 1, 'one WebGL context made, shared by the images (made ' + a.created + ')')
  check(a.chosen && a.overlays === 0 && a.opacity === '', 'the film is chosen, but nothing is drawn over it and its opacity is the page\'s own', a)
  check(a.ownUpscaled === 4, 'the 4 same-site images were enhanced, the 30 from another site skipped', a.ownUpscaled)
  check(a.lazy === '/img/real.png 400', 'an image given a new picture while its copy was encoded keeps the new picture', a.lazy)
  check(a.live === 0, 'image queue done: the images\' context is given back (live contexts ' + a.live + ')')
  await page.close()

  // a renderer that fails half-built (here: the driver rejects the first shader) frees its context; that image is left as it
  // is, and the next image gets a fresh renderer
  const p2 = await newPage(browser, '<body style="margin:0"><img id=a src="/img/a.png" style="width:300px;height:180px"><img id=b src="/img/b.png" style="width:300px;height:180px"></body>')
  await p2.route(/https:\/\/test\.local\/img\/.*\.png$/, r => r.fulfill({ contentType: 'image/png', body: small }))
  await p2.addInitScript(countGl)
  await p2.addInitScript(() => {
    let fails = 1; const gsp = WebGL2RenderingContext.prototype.getShaderParameter
    WebGL2RenderingContext.prototype.getShaderParameter = function (s, p) { if (fails > 0 && p === this.COMPILE_STATUS) { fails--; return false } return gsp.call(this, s, p) }
  })
  await p2.goto('https://test.local/')
  await p2.waitForFunction(() => Array.from(document.images).every(i => i.complete && i.naturalWidth > 0))
  await engine(p2, { enabled: true, images: true, target: 1080 })
  await p2.waitForTimeout(1500)
  const f = await p2.evaluate(() => ({ made: window.__gl.length, live: window.__liveGl(), a: document.getElementById('a').src.startsWith('blob:'), b: document.getElementById('b').src.startsWith('blob:') }))
  check(f.made === 2 && f.live === 0, 'failed renderer: its context is freed, and the second one is given back when the queue is done (made ' + f.made + ', live ' + f.live + ', want 2 / 0)')
  check(!f.a && f.b, 'failed renderer: only that image is left as it is, the next one is enhanced', f)
  await p2.close()
})
