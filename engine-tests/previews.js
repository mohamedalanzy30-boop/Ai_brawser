// Muted autoplay previews (thumbnails) must not wake the AI: no overlay, no "playing" report, no native hand-off.
// The video the user taps (or one that plays with sound) is enhanced as before; a removed player frees its context.
const { run, check, newPage, engine } = require('./lib')
run('previews: only the video the user chooses wakes the AI', async (browser) => {
  const page = await newPage(browser,
    '<body style="margin:0"><video id=p1 muted loop autoplay src="/media/long.webm" style="width:240px;height:135px"></video>' +
    '<video id=p2 muted loop autoplay src="/media/small.webm" style="width:411px;height:231px"></video>' +
    '<video id=main muted src="/media/small.webm" style="width:411px;height:231px"></video>' +
    '<video id=snd src="/media/small.webm" style="width:411px;height:231px"></video></body>',
  { viewport: { width: 411, height: 855 }, hasTouch: true, isMobile: true })
  await page.addInitScript(() => { window.__calls = []; window.__playing = []; window.AIBNative = { playing (p, w, h) { window.__playing.push(p) }, autoNative: (s) => { window.__calls.push(s.split('/').pop()); return true }, openNative () {}, canNative: () => true } })
  await page.goto('https://test.local/')
  await engine(page)
  await page.waitForTimeout(3500) // previews play; the "playing" reporter runs every 1.5 s
  const chosen = () => page.evaluate(() => ['p1', 'p2', 'main', 'snd'].filter(id => document.getElementById(id).__aibChosen).join(','))
  const before = { chosen: await chosen(), attached: await page.evaluate(() => window.__minEnhance.state.videos.size), playingReports: await page.evaluate(() => window.__playing.filter(Boolean).length), handoff: await page.evaluate(() => window.__calls.length), previewsPlaying: await page.evaluate(() => !document.getElementById('p1').paused && !document.getElementById('p2').paused) }
  check(before.chosen === '' && before.attached === 0 && before.playingReports === 0 && before.handoff === 0 && before.previewsPlaying, 'muted previews play, but nothing is chosen, enhanced, reported or handed over', before)
  // the user taps the main player, whose own script starts it muted
  await page.evaluate(() => document.getElementById('main').addEventListener('click', e => e.target.play()))
  await page.tap('#main'); await page.waitForTimeout(400)
  const afterTap = await chosen()
  check(afterTap === 'main', 'a muted video started right after a tap is chosen', afterTap)
  await page.evaluate(() => document.getElementById('snd').play()); await page.waitForTimeout(1800)
  const after = { chosen: await chosen(), attached: await page.evaluate(() => window.__minEnhance.state.videos.size), playingReported: await page.evaluate(() => window.__playing.includes(true)) }
  check(after.chosen === 'main,snd' && after.attached === 2 && after.playingReported, 'a video playing with sound is chosen too; both enhanced, playing reported', after)
  await page.evaluate(() => document.getElementById('main').remove()); await page.waitForTimeout(1500)
  const freed = await page.evaluate(() => window.__minEnhance.state.videos.size)
  check(freed === 1, 'removing a chosen player frees it (attached ' + freed + ')')
})
