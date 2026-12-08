// Image enhancement:
//  - see-through images (logos, icons, cut-out photos) are left as they are: the enhanced copy is opaque, their transparent
//    parts came out black
//  - opaque images of the same site are still enhanced
//  - an image given another picture while its enhanced copy is encoded (a lazy loader) shows the new picture, never the
//    copy of the old one; the new picture is enhanced on a later scan
const { run, check, newPage, engine, makePng } = require('./lib')
run('images: transparent images left alone, opaque ones enhanced, no stale copy after a swap', async (browser) => {
  const logo = await makePng(browser, { hole: true }); const photo = await makePng(browser, {}); const blue = await makePng(browser, { color: '#36c' })
  {
    const page = await newPage(browser, '<body style="margin:0;background:#fff"><img id=l src="/img/logo.png" style="width:300px;height:180px;display:block"><img id=p src="/img/photo.png" style="width:300px;height:180px;display:block"></body>', { viewport: { width: 800, height: 900 } })
    await page.route('https://test.local/img/*.png', r => r.fulfill({ contentType: 'image/png', body: r.request().url().includes('logo') ? logo : photo }))
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('l').complete && document.getElementById('p').complete)
    await engine(page, { enabled: true, neural: false, images: true, target: 1080 })
    await page.waitForTimeout(2000)
    const r = await page.evaluate(async () => {
      const read = async (i, x, y) => { await i.decode().catch(() => {}); const c = document.createElement('canvas'); c.width = i.naturalWidth; c.height = i.naturalHeight; const g = c.getContext('2d'); g.drawImage(i, 0, 0); return Array.from(g.getImageData(x * c.width | 0, y * c.height | 0, 1, 1).data) }
      const l = document.getElementById('l'); const p = document.getElementById('p')
      return { logoEnhanced: !!l.dataset.minEnhanced, logoMiddle: await read(l, 0.5, 0.5), photoEnhanced: !!p.dataset.minEnhanced }
    })
    check(!r.logoEnhanced && r.logoMiddle[3] === 0, 'see-through image: left as it is (its hole stays transparent, not black)', r)
    check(r.photoEnhanced, 'opaque image of the same site: enhanced', r)
    await page.close()
  }
  {
    const page = await newPage(browser, '<body style="margin:0"><img id=i src="/img/placeholder.png" style="width:300px;height:180px;display:block"></body>', { viewport: { width: 800, height: 900 } })
    await page.addInitScript(() => { // the site swaps the picture (orange placeholder -> blue real one) while the enhanced copy is encoded
      const tb = HTMLCanvasElement.prototype.toBlob
      HTMLCanvasElement.prototype.toBlob = function (cb, ...a) { const i = document.getElementById('i'); if (i && !window.__swapped) { window.__swapped = true; i.src = '/img/real.png' } return tb.call(this, cb, ...a) }
    })
    await page.route('https://test.local/img/*.png', r => r.fulfill({ contentType: 'image/png', body: r.request().url().includes('real') ? blue : photo }))
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('i').complete)
    await engine(page, { enabled: true, neural: false, images: true, target: 1080 })
    await page.waitForTimeout(1500)
    await page.evaluate(() => document.body.appendChild(document.createElement('div'))) // a page change: the next scan
    await page.waitForTimeout(1500)
    const s = await page.evaluate(async () => {
      const i = document.getElementById('i'); await i.decode().catch(() => {})
      const c = document.createElement('canvas'); c.width = i.naturalWidth; c.height = i.naturalHeight; const x = c.getContext('2d'); x.drawImage(i, 0, 0)
      return { swapped: !!window.__swapped, src: i.src.slice(0, 30), px: Array.from(x.getImageData(c.width / 2 | 0, c.height / 2 | 0, 1, 1).data).slice(0, 3) }
    })
    check(s.swapped && s.px[2] > 150 && s.px[0] < 100, 'picture swapped during encoding: the new picture is shown, not the copy of the old one', s)
    check(s.src.startsWith('blob:'), '... and the new picture is enhanced on a later scan', s.src)
    await page.close()
  }
})
