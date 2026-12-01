// Muted autoplay previews (thumbnails) must not wake the AI: no overlay, no "playing" report, no native hand-off.
// The video the user taps (or one that plays with sound) is enhanced as before.
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path')
const ENGINE = path.resolve(__dirname, '../android/app/src/main/assets/engine.js')
;(async () => {
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] })
  const page = await browser.newPage({ viewport: { width: 411, height: 855 }, hasTouch: true, isMobile: true })
  await page.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body:
    '<body style="margin:0"><video id=p1 muted loop autoplay src="/long.webm" style="width:240px;height:135px"></video>' +
    '<video id=p2 muted loop autoplay src="/t.webm" style="width:411px;height:231px"></video>' +
    '<video id=main muted src="/t.webm" style="width:411px;height:231px"></video>' +
    '<video id=snd src="/t.webm" style="width:411px;height:231px"></video></body>' }))
  for (const f of ['t.webm', 'long.webm']) await page.route('https://test.local/' + f, r => r.fulfill({ contentType: 'video/webm', body: fs.readFileSync('/tmp/claude-0/' + f) }))
  await page.addInitScript(() => { window.__calls = []; window.__playing = []; window.AIBNative = { playing (p, w, h) { window.__playing.push(p) }, autoNative: (s) => { window.__calls.push(s.split('/').pop()); return true }, openNative () {}, canNative: () => true } })
  await page.goto('https://test.local/')
  await page.addScriptTag({ content: fs.readFileSync(ENGINE, 'utf8') })
  await page.waitForTimeout(3500) // previews play; the "playing" reporter runs every 1.5 s
  const chosen = () => page.evaluate(() => ['p1', 'p2', 'main', 'snd'].filter(id => document.getElementById(id).__aibChosen).join(','))
  const before = { chosen: await chosen(), attached: await page.evaluate(() => window.__minEnhance.state.videos.size), playingReports: await page.evaluate(() => window.__playing.filter(Boolean).length), handoff: await page.evaluate(() => window.__calls.length), previewsPlaying: await page.evaluate(() => !document.getElementById('p1').paused && !document.getElementById('p2').paused) }
  console.log('previews only:', JSON.stringify(before))
  // the user taps the main player, whose own script starts it muted
  await page.evaluate(() => document.getElementById('main').addEventListener('click', e => e.target.play()))
  await page.tap('#main'); await page.waitForTimeout(400)
  const afterTap = await chosen()
  await page.evaluate(() => document.getElementById('snd').play()); await page.waitForTimeout(1800)
  const after = { chosen: await chosen(), attached: await page.evaluate(() => window.__minEnhance.state.videos.size), playingReported: await page.evaluate(() => window.__playing.includes(true)) }
  console.log('after tap:', afterTap, ' after sound video:', JSON.stringify(after))
  // removing a chosen player frees its WebGL context
  await page.evaluate(() => document.getElementById('main').remove()); await page.waitForTimeout(1500)
  const freed = await page.evaluate(() => window.__minEnhance.state.videos.size); console.log('after removing main, attached =', freed)
  const ok = before.chosen === '' && before.attached === 0 && before.playingReports === 0 && before.handoff === 0 && before.previewsPlaying && afterTap === 'main' && after.chosen === 'main,snd' && after.attached === 2 && after.playingReported && freed === 1
  console.log(ok ? 'PASS' : 'FAIL'); await browser.close(); process.exit(ok ? 0 : 1)
})()
