// Player inside an iframe: a config change made AFTER load in the top frame (as the app does) must still reach the iframe.
const { run, check, ENGINE } = require('./lib')
run('iframe: config set in the top frame reaches the player iframe', async (browser) => {
  const page = await browser.newPage({ viewport: { width: 800, height: 500 } })
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  // the player plays with sound, so the engine in the iframe counts it as the chosen video
  const inner = '<body style="margin:0"><video id=v style="width:640px;height:360px"></video><script>const c=document.createElement("canvas");c.width=160;c.height=90;const x=c.getContext("2d");setInterval(()=>{x.fillStyle="#345";x.fillRect(0,0,160,90)},33);v.srcObject=c.captureStream(30);v.play()</script>'
  await page.route('https://player.local/', r => r.fulfill({ contentType: 'text/html', body: inner }))
  await page.route('https://site.local/', r => r.fulfill({ contentType: 'text/html', body: '<body style="margin:0"><iframe src="https://player.local/" style="width:660px;height:380px;border:0"></iframe>' }))
  await page.addInitScript('window.__minCfg0 = {enabled:false, neural:false}; ' + ENGINE) // document-start injection in every frame, enhancement off
  await page.goto('https://site.local/'); await page.waitForTimeout(2000)
  const frame = page.frames().find(f => f.url().includes('player.local'))
  const overlay = () => frame.evaluate(() => { const c = document.querySelector('canvas[style*="fixed"]'); return !!c && c.style.display === 'block' })
  const before = await overlay()
  check(!before, 'enhancement off: no overlay in the iframe')
  await page.evaluate(() => window.__minEnhanceSet({ enabled: true, neural: false, target: 1080 })) // top frame only, like the app
  await page.waitForTimeout(2000)
  check(await overlay(), 'switched on from the top frame: the iframe video is enhanced')
})
