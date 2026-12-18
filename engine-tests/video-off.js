// The browser app sends video:false (films are enhanced by the native player): the page then leaves every video alone
// (no overlay canvas, the site's video stays visible), keeps choosing the film for the AI player button, and switching video
// back on at run time attaches again.
const { run, check, newPage, engine, chooseVideo, overlay } = require('./lib')
run('video:false leaves the page video alone', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><video id=v src="/media/red.webm" loop style="width:400px;height:225px;display:block"></video></body>')
  await page.goto('https://test.local/')
  await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
  await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 1080, video: false })
  await page.evaluate(chooseVideo, 'v')
  await page.waitForTimeout(1000)
  const a = await page.evaluate(overlay, 'v')
  check(a.display !== 'block' && a.opacity !== '0', 'video:false: no overlay, the page video is visible', a)
  check(await page.evaluate(() => !!document.getElementById('v').__aibChosen), 'the film is still chosen (AI player button / auto handoff keep working)')
  await page.evaluate(() => window.__minEnhanceSet({ video: true }))
  await page.waitForTimeout(1000)
  const b = await page.evaluate(overlay, 'v')
  check(b.display === 'block' && b.opacity === '0', 'video:true again: the overlay shows the film', b)
  await page.evaluate(() => window.__minEnhanceSet({ video: false }))
  await page.waitForTimeout(600)
  const c = await page.evaluate(overlay, 'v')
  check(c.display !== 'block' && c.opacity !== '0', 'video:false again: the page video is shown again', c)
  await page.close()
})
