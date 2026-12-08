// The page's video is hidden (opacity 0) while the overlay shows it; the site's own opacity must survive that:
//  - a site that keeps its video at opacity 0 until it plays, then fades it in to 1: when the overlay goes away the film must
//    be visible with the site's value (an old value saved at the start left it invisible, with no overlay)
//  - while the video is NOT enhanced, the site's own opacity changes (fades) are left alone (they were undone on every frame)
const { run, check, newPage, engine, chooseVideo, overlay } = require('./lib')
run('opacity: the site\'s own video opacity is respected', async (browser) => {
  {
    const page = await newPage(browser, '<body style="margin:0"><video id=v src="/media/red.webm" loop style="width:400px;height:225px;display:block;opacity:0"></video></body>')
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
    await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 1080 })
    await page.evaluate(() => { const v = document.getElementById('v'); v.addEventListener('playing', () => { v.style.opacity = '1' }) }) // the site's fade-in
    await page.evaluate(chooseVideo, 'v')
    await page.waitForTimeout(1000)
    const a = await page.evaluate(overlay, 'v')
    check(a.display === 'block' && a.opacity === '0', 'enhanced: the overlay shows the film, the page video is hidden under it', a)
    await page.evaluate(() => window.__minEnhanceSet({ target: 80 })) // the source is now as sharp as wanted: no overlay
    await page.waitForTimeout(800)
    const b = await page.evaluate(overlay, 'v')
    check(b.display !== 'block' && b.opacity === '1', 'overlay gone: the page video is visible with the site\'s own opacity (1)', b)
    await page.close()
  }
  {
    const page = await newPage(browser, '<body style="margin:0"><video id=v src="/media/red.webm" loop style="width:400px;height:225px;display:block"></video></body>')
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
    await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 80 }) // chosen but not enhanced
    await page.evaluate(chooseVideo, 'v')
    await page.waitForTimeout(600)
    await page.evaluate(() => { document.getElementById('v').style.opacity = '0.5' }) // the site fades its video
    await page.waitForTimeout(800)
    const c = await page.evaluate(overlay, 'v')
    check(c.attached && c.display !== 'block' && c.opacity === '0.5', 'not enhanced: the site\'s own opacity change is left alone', c)
    await page.close()
  }
})
