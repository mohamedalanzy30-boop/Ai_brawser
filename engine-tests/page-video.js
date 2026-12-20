// Films are enhanced in the native player only (NPU/GPU): the engine never draws over a page's video. The film is chosen (AI
// player button, auto hand-off), the site's video stays as the site shows it, and no WebGL context is taken for it, also
// when an old app's config still says video:true (the page's own video path, and that switch, are gone).
const { run, check, newPage, engine, chooseVideo, countGl } = require('./lib')
run('the page video is left alone', async (browser) => {
  const page = await newPage(browser, '<body style="margin:0"><video id=v src="/media/red.webm" loop style="width:400px;height:225px;display:block"></video></body>')
  await page.addInitScript(countGl)
  await page.goto('https://test.local/')
  await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
  const look = () => page.evaluate(() => ({ chosen: !!document.getElementById('v').__aibChosen, opacity: document.getElementById('v').style.opacity, canvases: document.querySelectorAll('canvas').length, gl: window.__gl.length }))
  await engine(page, { enabled: true, images: false, target: 1080 })
  await page.evaluate(chooseVideo, 'v')
  await page.waitForTimeout(1000)
  const a = await look()
  check(a.chosen, 'the film is chosen (AI player button / auto hand-off keep working)', a)
  check(a.opacity === '' && a.canvases === 0 && a.gl === 0, 'nothing is drawn over it, its opacity is the page\'s own, no WebGL context', a)
  await page.evaluate(() => window.__minEnhanceSet({ video: true, neural: true, tone: true })) // an old app's settings
  await page.waitForTimeout(1000)
  const b = await look()
  check(b.opacity === '' && b.canvases === 0 && b.gl === 0, 'video:true from an old app changes nothing', b)
  await page.close()
})
