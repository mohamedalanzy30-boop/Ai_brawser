// Player inside an iframe: a config change made AFTER load in the top frame (as the app does) must still reach the iframe.
// Here the engine is off at first; switched on from the top frame, the iframe's own image is enhanced.
const { run, check, ENGINE, makePng } = require('./lib')
run('iframe: config set in the top frame reaches the player iframe', async (browser) => {
  const png = await makePng(browser, { w: 100, h: 60, color: '#c84' })
  const page = await browser.newPage({ viewport: { width: 800, height: 500 } })
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  // the player plays with sound, so the engine in the iframe counts it as the chosen video; its poster-like image is of its own site
  const inner = '<body style="margin:0"><video id=v style="width:640px;height:200px"></video><img id=i src="/pic.png" style="width:300px;height:180px"><script>const c=document.createElement("canvas");c.width=160;c.height=90;const x=c.getContext("2d");setInterval(()=>{x.fillStyle="#345";x.fillRect(0,0,160,90)},33);v.srcObject=c.captureStream(30);v.play()</script>'
  await page.route('https://player.local/', r => r.fulfill({ contentType: 'text/html', body: inner }))
  await page.route('https://player.local/pic.png', r => r.fulfill({ contentType: 'image/png', body: png }))
  await page.route('https://site.local/', r => r.fulfill({ contentType: 'text/html', body: '<body style="margin:0"><iframe src="https://player.local/" style="width:660px;height:420px;border:0"></iframe>' }))
  await page.addInitScript('window.__minCfg0 = {enabled:false}; ' + ENGINE) // document-start injection in every frame, enhancement off
  await page.goto('https://site.local/'); await page.waitForTimeout(2000)
  const frame = page.frames().find(f => f.url().includes('player.local'))
  const state = () => frame.evaluate(() => ({ enabled: window.__minEnhance.cfg.enabled, target: window.__minEnhance.cfg.target, upscaled: document.getElementById('i').src.startsWith('blob:') }))
  const before = await state()
  check(!before.enabled && !before.upscaled, 'enhancement off: the iframe\'s image is left as it is', before)
  await page.evaluate(() => window.__minEnhanceSet({ enabled: true, target: 1080 })) // top frame only, like the app
  await page.waitForTimeout(2000)
  const after = await state()
  check(after.enabled && after.target === 1080 && after.upscaled, 'switched on from the top frame: the iframe has the new settings and its image is enhanced', after)
})
