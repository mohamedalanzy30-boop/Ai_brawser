// A long video (>= 10 min) that starts playing is handed to the native player once; a short one is not.
// (the videos play with sound: muted autoplay previews are ignored by design, see previews.js)
const { run, check, newPage, engine } = require('./lib')
run('autonative: a 10-minute film goes to the native player once, a short clip stays', async (browser) => {
  const page = await newPage(browser, '<body><video id=s src="/media/small.webm" style="width:400px;height:225px"></video><video id=l src="/media/long.webm" style="width:400px;height:225px"></video></body>')
  await page.addInitScript(() => { window.__calls = []; window.AIBNative = { playing () {}, autoNative: (s, t) => { window.__calls.push(s.split('/').pop()); return true }, openNative () {} } })
  await page.goto('https://test.local/')
  await engine(page)
  await page.waitForFunction(() => document.getElementById('l').readyState >= 1 && document.getElementById('s').readyState >= 1)
  await page.evaluate(async () => { await document.getElementById('s').play(); await document.getElementById('l').play() })
  await page.waitForTimeout(600)
  const first = await page.evaluate(() => ({ calls: window.__calls.slice(), longPaused: document.getElementById('l').paused, shortPaused: document.getElementById('s').paused }))
  await page.evaluate(async () => { await document.getElementById('l').play() }) // second play: must not hand over again
  await page.waitForTimeout(400)
  const calls = await page.evaluate(() => window.__calls)
  check(JSON.stringify(first.calls) === '["long.webm"]', 'only the long film is handed to the native player', first.calls)
  check(first.longPaused && !first.shortPaused, 'the handed-over film pauses in the page, the short clip keeps playing', first)
  check(calls.length === 1, 'playing the film again does not hand it over a second time', calls)
})
