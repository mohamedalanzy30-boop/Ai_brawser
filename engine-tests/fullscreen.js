// Fullscreen: only the fullscreen element is on screen.
//  - the <video> element itself in fullscreen (a site's or the native controls' fullscreen): children of a <video> are never
//    drawn, so the overlay cannot show there; the film was hidden under it = a black screen. The page shows its own video.
//  - a player box in fullscreen: its film is enhanced; the overlay of a video OUTSIDE that box (moved into the fullscreen
//    element with the others) was drawn over the film.
// Screenshots: out/fullscreen-video.png, out/fullscreen-box.png
const { run, check, newPage, engine, chooseVideo, overlay, px, OUT, path } = require('./lib')
run('fullscreen: native video fullscreen and videos outside the fullscreen box are not overlaid', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><div id=box style="width:420px"><video id=v src="/media/red.webm" loop style="width:400px;height:225px;display:block"></video></div>' +
    '<video id=o src="/media/lime.webm" loop style="width:400px;height:225px;display:block"></video><button id=fs1>video</button><button id=fs2>box</button></body>', { viewport: { width: 800, height: 600 } })
  await page.goto('https://test.local/')
  await page.waitForFunction(() => ['v', 'o'].every(id => document.getElementById(id).readyState >= 2))
  await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 1080, sharpness: 0, denoise: 0 })
  await page.evaluate(chooseVideo, 'v'); await page.evaluate(chooseVideo, 'o')
  await page.evaluate(() => { document.getElementById('fs1').onclick = () => document.getElementById('v').requestFullscreen(); document.getElementById('fs2').onclick = () => document.getElementById('box').requestFullscreen() })
  await page.waitForTimeout(800)
  const centre = async (file) => { // what is on the screen in the middle of the film
    const png = await page.screenshot({ path: path.join(OUT, file) })
    return page.evaluate(async (b64) => {
      const r = document.getElementById('v').getBoundingClientRect()
      const i = new Image(); i.src = 'data:image/png;base64,' + b64; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0)
      return Array.from(x.getImageData(r.left + r.width / 2, r.top + r.height / 2, 1, 1).data).slice(0, 3)
    }, png.toString('base64'))
  }
  await page.click('#fs1'); await page.waitForTimeout(1200)
  const a = await centre('fullscreen-video.png'); const av = await page.evaluate(overlay, 'v')
  check(await page.evaluate(() => document.fullscreenElement && document.fullscreenElement.id) === 'v' && px.red(a) && av.opacity !== '0', 'the <video> itself in fullscreen: the film is on screen (not black)', { centre: a, videoOpacity: av.opacity })
  await page.evaluate(() => document.exitFullscreen()); await page.waitForTimeout(800)
  await page.click('#fs2'); await page.waitForTimeout(1200)
  const b = await centre('fullscreen-box.png'); const bv = await page.evaluate(overlay, 'v'); const bo = await page.evaluate(overlay, 'o')
  check(px.red(b) && bv.display === 'block', 'player box in fullscreen: its film is enhanced and on screen', { centre: b, overlay: bv.display })
  check(bo.display !== 'block', 'player box in fullscreen: the overlay of a video outside it is hidden', { outsideOverlay: bo.display })
  await page.evaluate(() => document.exitFullscreen()); await page.waitForTimeout(800)
  const c = await page.evaluate(overlay, 'o')
  check(c.display === 'block', 'fullscreen left: the other video is enhanced again', { overlay: c.display })
})
