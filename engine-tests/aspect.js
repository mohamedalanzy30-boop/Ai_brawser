// Aspect: a 16:9 video inside a 411x319 element must not be stretched: the overlay covers the real picture, per object-fit.
const { run, check, newPage, engine, canvasVideo } = require('./lib')
run('aspect: overlay = the real picture rectangle (contain / cover / fill)', async (browser) => {
  for (const fit of ['contain', 'cover', 'fill']) {
    const page = await newPage(browser, `<body style="margin:0"><video id=v style="width:411px;height:319px;object-fit:${fit}"></video></body>`, { viewport: { width: 800, height: 700 } })
    await page.goto('https://test.local/')
    await page.evaluate(canvasVideo, 'v')
    await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
    await engine(page, { enabled: true, neural: false, target: 1080 })
    await page.waitForFunction(() => { const c = document.querySelector('canvas[style*="fixed"]'); return c && c.style.display === 'block' }, null, { timeout: 5000 }).catch(() => {})
    const r = await page.evaluate(() => { const c = document.querySelector('canvas[style*="fixed"]'); const s = c ? c.style : {}; return { display: s.display, left: parseFloat(s.left), top: parseFloat(s.top), w: parseFloat(s.width), h: parseFloat(s.height), clip: s.clipPath } })
    const ratio = r.w / r.h; const near = (a, b) => Math.abs(a - b) < 0.6
    if (fit === 'contain') check(r.display === 'block' && near(r.w, 411) && near(r.h, 411 * 9 / 16) && near(r.top, (319 - 411 * 9 / 16) / 2) && !r.clip, 'contain: 411 x 231 picture centred in the element', r)
    if (fit === 'cover') check(r.display === 'block' && near(r.h, 319) && near(r.w, 319 * 16 / 9) && near(r.left, (411 - 319 * 16 / 9) / 2) && /^inset\(/.test(r.clip), 'cover: 567 x 319 picture clipped to the element', r)
    if (fit === 'fill') check(r.display === 'block' && near(r.w, 411) && near(r.h, 319) && Math.abs(ratio - 411 / 319) < 0.01, 'fill: the whole element', r)
    await page.close()
  }
})
