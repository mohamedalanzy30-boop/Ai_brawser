// The overlay must follow its video when the page scrolls, also when the video gets no new frames: paused after playing, or
// playing but stalled (buffering, a stream that stopped). The frame loop waited for the next video frame, which never came:
// the overlay stayed where it was (over other content) while the page scrolled the hidden video away.
const { run, check, newPage, engine, chooseVideo, canvasVideo } = require('./lib')
const pos = (id) => { const v = document.getElementById(id); const st = window.__minEnhance.state.videos.get(v); const c = st && st.canvas; return { overlayTop: c ? parseFloat(c.style.top) : null, display: c ? c.style.display : null, videoTop: v.getBoundingClientRect().top } }
run('scroll: the overlay follows a paused or stalled video', async (browser) => {
  {
    const page = await newPage(browser, '<body style="margin:0;height:3000px"><video id=v src="/media/small.webm" style="width:640px;height:360px;display:block;margin-top:50px"></video></body>')
    await page.goto('https://test.local/')
    await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
    await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 1080 })
    await page.evaluate(chooseVideo, 'v'); await page.waitForTimeout(800)
    await page.evaluate(() => document.getElementById('v').pause()); await page.waitForTimeout(600)
    await page.evaluate(() => window.scrollTo(0, 200)); await page.waitForTimeout(800)
    const a = await page.evaluate(pos, 'v')
    check(a.display === 'block' && a.overlayTop === a.videoTop, 'paused after playing, then scrolled: the overlay follows the video', a)
    await page.close()
  }
  {
    const page = await newPage(browser, '<body style="margin:0;height:3000px"><video id=v style="width:640px;height:360px;display:block;margin-top:50px"></video></body>')
    await page.goto('https://test.local/')
    await page.evaluate(canvasVideo, { id: 'v', still: true }) // one frame, then nothing: a stalled stream that still "plays"
    await page.waitForFunction(() => document.getElementById('v').readyState >= 2)
    await engine(page, { enabled: true, neural: false, tone: false, images: false, target: 1080 })
    await page.waitForTimeout(1000)
    const a = await page.evaluate(pos, 'v')
    await page.evaluate(() => window.scrollTo(0, 200)); await page.waitForTimeout(800)
    const b = await page.evaluate(pos, 'v')
    const paused = await page.evaluate(() => document.getElementById('v').paused)
    check(!paused && a.display === 'block' && b.overlayTop === b.videoTop && b.videoTop === a.videoTop - 200, 'playing but stalled (no new frames), then scrolled: the overlay follows the video', { before: a, after: b, paused })
    await page.close()
  }
})
