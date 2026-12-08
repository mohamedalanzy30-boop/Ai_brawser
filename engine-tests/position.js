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
  // the end of the film: the app forgets it (continue watching must not reopen at the credits); the reports above stop before the end
  await page.evaluate(() => { window.__pos = []; for (const id of ['p', 'v']) document.getElementById(id).dispatchEvent(new Event('ended')) })
  const c = await page.evaluate(() => window.__pos.slice())
  check(c.length === 1 && c[0][0] === 3600 && c[0][1] === 3600, 'the film\'s end is reported as position = duration; the muted preview\'s is not', c)
  // a short clip (under 2 min) that ends is not a film: nothing reported
  await page.evaluate(() => { window.__pos = []; const v = document.getElementById('v'); Object.defineProperty(v, 'duration', { configurable: true, get: () => 30 }); v.dispatchEvent(new Event('ended')) })
  const d = await page.evaluate(() => window.__pos.slice())
  check(d.length === 0, 'a 30 s clip\'s end is not reported', d)
})
