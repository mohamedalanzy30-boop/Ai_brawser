// Orientation: a video with a red top half and a blue bottom half must come out the same way up on every render path
// (current frame shader path, neural 4x path with the real ONNX Runtime Web bundle and the stand-in model).
const { run, check, newPage, engine, nnReady, nnShown, canvasVideo, px } = require('./lib')
run('orient: top red, bottom blue on every path', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><video id=v style="width:640px;height:360px"></video></body>', { viewport: { width: 800, height: 500 } })
  await page.goto('https://test.local/')
  await page.evaluate(canvasVideo, { id: 'v', split: true })
  await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
  await engine(page, null, true)
  const probe = () => page.evaluate(() => {
    const c = document.querySelector('canvas[style*="fixed"]'); if (!c || c.style.display !== 'block') return null
    const t = document.createElement('canvas'); t.width = c.width; t.height = c.height; const x = t.getContext('2d'); x.drawImage(c, 0, 0)
    return { top: Array.from(x.getImageData(c.width / 2, 20, 1, 1).data).slice(0, 3), bottom: Array.from(x.getImageData(c.width / 2, c.height - 20, 1, 1).data).slice(0, 3) }
  })
  for (const [name, c] of [['current frame', { neural: false, tone: false }], ['neural SR', { neural: true, tone: false }]]) {
    await page.evaluate(c => window.__minEnhanceSet(Object.assign({ enabled: true, target: 1080 }, c)), c)
    if (c.neural) await nnReady(page)
    await page.waitForTimeout(1500)
    const p = await probe(); console.log('  ' + name.padEnd(14), JSON.stringify(p))
    check(!!p && px.red(p.top) && px.blue(p.bottom), name + ': top red, bottom blue (not flipped)')
    if (c.neural) {
      const [a, b] = await nnShown(page)
      check(b - a >= 5, 'the neural path is used (' + (b - a) + ' neural frames in 1 s)')
      const glError = await page.evaluate(() => window.__minEnhance.state.videos.get(document.getElementById('v')).R.gl.getError())
      check(glError === 0, 'no WebGL error (' + glError + ')')
    }
  }
})
