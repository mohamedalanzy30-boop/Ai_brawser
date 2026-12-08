// Fullscreen button (cfg.gestures on): shown after a touch over the chosen video; a press puts the player box in fullscreen.
// Screenshot: out/fs.png
const { run, check, newPage, engine, canvasVideo, OUT, path } = require('./lib')
run('fs: fullscreen button', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><div id=box style="width:640px;height:360px"><video id=v style="width:640px;height:360px"></video></div></body>', { viewport: { width: 800, height: 500 } })
  await page.addInitScript(() => { window.__minCfg0 = { gestures: true } })
  await page.goto('https://test.local/')
  await page.evaluate(canvasVideo, { id: 'v', color: '#345' })
  await page.waitForFunction(() => document.getElementById('v').videoWidth > 0)
  await engine(page, { enabled: true, neural: false })
  await page.mouse.move(300, 200); await page.mouse.click(300, 200); await page.waitForTimeout(900)
  const info = () => page.evaluate(() => { const b = document.querySelector('[data-aib-fs]'); return b ? { display: b.style.display, text: b.textContent, fs: document.fullscreenElement && document.fullscreenElement.id } : null })
  const a = await info()
  check(!!a && a.display === 'block' && a.text === '⛶' && !a.fs, 'after a touch: the fullscreen button is shown', a)
  await page.click('[data-aib-fs]'); await page.waitForTimeout(800)
  const b = await info()
  check(!!b && b.fs === 'box' && b.text === '✕', 'after a press: the player box is in fullscreen, the button now exits', b)
  await page.screenshot({ path: path.join(OUT, 'fs.png') })
})
