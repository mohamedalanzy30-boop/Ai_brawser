// Film position for "continue watching" / session restore: reported to the app while the chosen film plays in the site's
// player; a muted preview is never reported.
const { run, check, newPage, engine, canvasVideo } = require('./lib')
run('position: the playing film\'s position reaches the app', async (browser) => {
  const page = await newPage(browser, '<body><video id=v style="width:400px;height:225px"></video><video id=p style="width:400px;height:225px"></video></body>')
  await page.addInitScript(() => { window.__pos = []; window.AIBNative = { playing () {}, position: (t, d) => window.__pos.push([Math.round(t), Math.round(d)]) } })
  await page.goto('https://test.local/')
  await engine(page)
  await page.evaluate(() => { for (const id of ['v', 'p']) { const v = document.getElementById(id); Object.defineProperty(v, 'duration', { configurable: true, get: () => 3600 }); Object.defineProperty(v, 'currentTime', { configurable: true, get: () => (id === 'v' ? 1234 : 99), set () {} }) } })
  await page.evaluate(canvasVideo, { id: 'p', sound: false }) // a muted preview of a long film
  await page.waitForTimeout(1800)
  const a = await page.evaluate(() => window.__pos.slice())
  check(a.length === 0, 'a muted preview is not reported', a)
  await page.evaluate(canvasVideo, 'v') // the film, playing with sound
  await page.waitForTimeout(1800)
  const b = await page.evaluate(() => window.__pos.slice())
  check(b.length > 0 && b.every(p => p[0] === 1234 && p[1] === 3600), 'the film\'s position is reported while it plays', b)
})
