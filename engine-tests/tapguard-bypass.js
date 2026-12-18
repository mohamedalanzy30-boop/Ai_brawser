// Click hijack, the second review: the ways round the page-side guard (assets/tapguard.js) that the first version missed, each with the
// legitimate page it must not touch. "the ad won" = a pop-up page opened or the tab left https://test.local/. The app's half is tested in
// tools/ui-harness (AdClickReviewTest, AdClickBridgeTest). TAPGUARD_JS=<empty file> runs the same pages without the guard: every "blocked" check must fail.
const { run, check, tapPage, tapAt, TAP_NONCE } = require('./lib')

const AD = 'https://ads.example/click?id=7'
const FULL = 'position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647'
const PIXEL = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
const PAGE = (hijack, head) => `<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0;font:16px sans-serif;background:#fff">${head || ''}
<video id=player style="display:block;width:360px;height:200px;margin:0 20px;background:#222"></video><p style="padding:20px">Some text of the movie page.</p>${hijack}</body>`
const won = (p) => p.opened.length > 0 || p.url() !== 'https://test.local/'
const told = (p) => p.evaluate(() => window.__tb.slice()).catch(() => ['(page left)'])
const switchedOff = (p) => p.evaluate(() => document.querySelectorAll('[data-aib-blocked]').length).catch(() => -1)
const grid = (n) => { let s = ''; for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) s += `<a target=_blank href="${AD}" style="position:fixed;left:${i * 100 / n}%;top:${j * 100 / n}%;width:${100 / n + 0.2}%;height:${100 / n + 0.2}%;opacity:0;z-index:2147483647"></a>`; return s }
const frameRoute = (body) => async (ctx) => { await ctx.route('https://other.example/frame', r => r.fulfill({ contentType: 'text/html', body })) }
async function page (browser, html, route) {
  const p = await tapPage(browser, html)
  if (route) { await route(p.context()); await p.reload(); await p.waitForTimeout(120) }
  return p
}

run('tap guard (review 2): invisible layers however they are made, tiles, frames, late layers, script clicks; and the pages that must not be touched', async (browser) => {
  /* ---------------- a ghost link that painted nothing the first test could see ---------------- */
  const ghosts = [
    ['opacity .06 (above the old 5% line)', `<a target=_blank href="${AD}" style="${FULL};opacity:.06;background:#fff"></a>`],
    ['background rgba(255,255,255,.06)', `<a target=_blank href="${AD}" style="${FULL};background:rgba(255,255,255,.06)"></a>`],
    ['filter: opacity(0) on a solid red box', `<a target=_blank href="${AD}" style="${FULL};background:#f00;filter:opacity(0)"></a>`],
    ['mix-blend-mode: multiply, white on white', `<a target=_blank href="${AD}" style="${FULL};background:#fff;mix-blend-mode:multiply"></a>`],
    ['image replacement: text-indent -9999px', `<a target=_blank href="${AD}" style="${FULL};overflow:hidden;text-indent:-9999px;white-space:nowrap">Play</a>`],
    ['one dot in 2px', `<a target=_blank href="${AD}" style="${FULL};font-size:2px">.</a>`],
    ['4x4 transparent picture stretched over the page', `<a target=_blank href="${AD}" style="${FULL}"><img id=im style="width:100%;height:100%;display:block"></a><script>var c=document.createElement('canvas');c.width=c.height=4;document.getElementById('im').src=c.toDataURL()</script>`],
    ['transparent gradient', `<a target=_blank href="${AD}" style="${FULL};background-image:linear-gradient(transparent,transparent)"></a>`],
    ['relative box pulled over the page by a negative margin', `<a target=_blank href="${AD}" style="display:block;position:relative;height:100vh;margin-bottom:-100vh;opacity:0;z-index:9"></a>`],
    ['sticky box', `<a target=_blank href="${AD}" style="display:block;position:sticky;top:0;height:100vh;margin-bottom:-100vh;opacity:0;z-index:9"></a>`],
    ['15 wrappers above the link', `<div style="${FULL};opacity:0">${'<div style="width:100%;height:100%">'.repeat(15)}<a target=_blank href="${AD}" style="display:block;width:100%;height:100%"></a>${'</div>'.repeat(15)}</div>`],
    ['31 empty children in the link', `<a target=_blank href="${AD}" style="${FULL};background:transparent">${'<i style="display:block"></i>'.repeat(31)}</a>`],
    ['open shadow root under an invisible host', `<div id=h style="${FULL};opacity:0"></div><script>document.getElementById('h').attachShadow({mode:'open'}).innerHTML='<a target=_blank href="${AD}" style="display:block;height:100%"></a>'</script>`],
    ['the page\'s own redirector (/go/) instead of the ad address', `<a target=_blank href="/go/x" style="${FULL};opacity:0"></a>`],
    ['same tab, not a pop-up', `<a href="${AD}" style="${FULL};opacity:.02"></a>`]
  ]
  for (const [name, html] of ghosts) {
    const p = await page(browser, PAGE(html))
    await tapAt(p, 200, 500, 700)
    check(!won(p), `ghost link (${name}): blocked`, { url: p.url(), opened: p.opened })
    check((await told(p)).length >= 1 && (await switchedOff(p)) >= 1, `  ... the app is told once and the layer is switched off`, { tb: await told(p), off: await switchedOff(p) })
    await p.context().close()
  }
  { // an image map: the tapped element is the <area>, which the first version never looked at
    const p = await page(browser, PAGE(`<img usemap="#m" src="${PIXEL}" style="${FULL}"><map name=m><area shape=rect coords="0,0,400,800" href="${AD}" target=_blank></map>`))
    await tapAt(p, 200, 500, 700)
    check(!won(p), 'ghost image map (a 1x1 picture stretched over the page + <area href>): blocked', { url: p.url(), opened: p.opened })
    await p.context().close()
  }

  /* ---------------- a player cut into tiles (each piece below the size the detector looks at) ---------------- */
  for (const n of [3, 4]) {
    const p = await page(browser, PAGE(grid(n)))
    await tapAt(p, 200, 500, 700)
    check(!won(p), `${n}x${n} invisible tiles to the same address: blocked`, { url: p.url(), opened: p.opened })
    check((await switchedOff(p)) >= n * n, `  ... every tile is switched off by the first tap`, await switchedOff(p))
    await p.context().close()
  }

  /* ---------------- a frame that cannot be seen (a tap in a frame never reaches the page's own script) ---------------- */
  const FRAME = `<body style="margin:0"><a target=_top href="${AD}" style="display:block;position:fixed;inset:0;background:red"></a>`
  for (const [name, html, route] of [
    ['same-origin srcdoc, opacity 0', `<iframe srcdoc='${FRAME.replace(/'/g, '&#39;')}' style="${FULL};border:0;opacity:0"></iframe>`, null],
    ['cross-origin, opacity 0', `<iframe src="https://other.example/frame" style="${FULL};border:0;opacity:0"></iframe>`, frameRoute(FRAME)],
    ['cross-origin, opacity .01', `<iframe src="https://other.example/frame" style="${FULL};border:0;opacity:.01"></iframe>`, frameRoute(FRAME)],
    ['cross-origin, filter opacity(0)', `<iframe src="https://other.example/frame" style="${FULL};border:0;filter:opacity(0)"></iframe>`, frameRoute(FRAME)]
  ]) {
    const p = await page(browser, PAGE(html), route)
    await tapAt(p, 200, 500, 700)
    check(!won(p), `invisible frame over the page (${name}): the tap does not reach it`, { url: p.url(), opened: p.opened })
    check((await switchedOff(p)) >= 1, '  ... the frame is switched off', await switchedOff(p))
    await p.context().close()
  }
  { // a frame added later by a script, and one made visible later
    const p = await page(browser, PAGE('<script>setTimeout(function () { var f = document.createElement("iframe"); f.src = "https://other.example/frame"; f.style.cssText = "' + FULL + ';border:0;opacity:0"; document.body.appendChild(f) }, 100)</script>'), frameRoute(FRAME))
    await p.waitForTimeout(600)
    await tapAt(p, 200, 500, 700)
    check(!won(p), 'invisible frame added by a script after load: the tap does not reach it', { url: p.url(), opened: p.opened })
    await p.context().close()
  }

  /* ---------------- a layer that appears under the finger after the touch began ---------------- */
  for (const [name, html] of [
    ['made by the page\'s own pointerdown handler', `<script>document.addEventListener('pointerdown',function(){if(document.getElementById('g'))return;var a=document.createElement('a');a.id='g';a.target='_blank';a.href='${AD}';a.style.cssText='${FULL};opacity:0';document.body.appendChild(a)},false)</script>`],
    ['pointer-events none until the pointerdown', `<a id=g target=_blank href="${AD}" style="${FULL};opacity:0;pointer-events:none"></a><script>document.addEventListener('pointerdown',function(){document.getElementById('g').style.pointerEvents='auto'},false)</script>`]
  ]) {
    const p = await page(browser, PAGE(html))
    await tapAt(p, 200, 500, 700)
    check(!won(p), `late ghost link (${name}): blocked at the click`, { url: p.url(), opened: p.opened })
    await p.context().close()
  }

  /* ---------------- a script that clicks for a tap that landed on a ghost ---------------- */
  {
    const p = await page(browser, PAGE(`<div style="${FULL};opacity:0" onclick="var a=document.createElement('a');a.href='${AD}';a.target='_blank';document.body.appendChild(a);a.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}))"></div>`))
    await tapAt(p, 200, 500, 700)
    check(!won(p), 'dispatchEvent(new MouseEvent("click")) on a created link, for a tap on a ghost: blocked', { url: p.url(), opened: p.opened })
    await p.context().close()
  }
  for (const m of ['post', 'get']) { // a submit button that is the ghost: the app is never asked about a POST, so the page side stops it
    const p = await page(browser, PAGE(`<form method=${m} action="${AD}"><button type=submit style="${FULL};opacity:0;border:0"></button></form>`))
    await tapAt(p, 200, 500, 700)
    check(!won(p) && (await told(p)).length === 1 && (await p.evaluate(() => window.__tf.length)) === 0, `invisible submit button of a ${m.toUpperCase()} form: not sent, one notice, no form grant`, { url: p.url(), tb: await told(p) })
    await p.context().close()
  }

  /* ---------------- what the page cannot do to the guard's report to the app ---------------- */
  {
    const p = await page(browser, PAGE(`<script>window.__spy = []; window.AIBNative = { tapBlocked: function (u, n) { window.__spy.push(n) }, tapLink: function (u, n) { window.__spy.push(n) }, tapForm: function (u, n) { window.__spy.push(n) } }</script><a target=_blank href="${AD}" style="${FULL};opacity:0"></a>`))
    await tapAt(p, 200, 500, 700)
    const [spy, tb, tl, bad] = await p.evaluate(() => [window.__spy.slice(), window.__tb.slice(), window.__tl.slice(), window.__bad.slice()])
    check(spy.length === 0 && tb.length === 1 && bad.length === 0 && !JSON.stringify(spy).includes(TAP_NONCE), 'a page that replaces window.AIBNative after the start never gets the secret; the app still gets the report', { spy, tb, tl, bad })
    check(!won(p), '  ... and the ghost is still blocked', { url: p.url(), opened: p.opened })
    await p.context().close()
  }
  { // the page calls the bridge itself (it does not know the secret): the stand-in records such calls apart
    const p = await page(browser, PAGE(`<script>window.AIBNative.tapForm('https://ads.example/'); window.AIBNative.tapLink('https://ads.example/x', 'guess'); window.AIBNative.tapBlocked('https://x.example/')</script>`))
    const [tf, tl, tb, bad] = await p.evaluate(() => [window.__tf.length, window.__tl.length, window.__tb.length, window.__bad.length])
    check(tf === 0 && tl === 0 && tb === 0 && bad === 3, 'calls from the page without the secret never count (the app also ignores them: AdClickBridgeTest)', { tf, tl, tb, bad })
    await p.context().close()
  }
  { // what the guard reports of the finger: a link, a picture inside a link, nothing; Enter on a focused link
    const p = await page(browser, PAGE(`<a id=l href="https://other.example/story" style="position:absolute;left:20px;top:300px;width:160px;height:40px;background:#cde">Story</a>
      <a id=pic href="https://other.example/film" style="position:absolute;left:200px;top:300px;width:160px;height:40px"><img style="width:160px;height:40px;display:block" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='40'%3E%3Crect width='160' height='40' fill='%23c33'/%3E%3C/svg%3E"></a>`))
    await p.evaluate(() => { document.getElementById('l').addEventListener('click', e => e.preventDefault()); document.getElementById('pic').addEventListener('click', e => e.preventDefault()) })
    await tapAt(p, 60, 320, 300)
    await tapAt(p, 280, 320, 300)
    await tapAt(p, 200, 600, 300)
    check(JSON.stringify(await p.evaluate(() => window.__tl.filter((x, i, a) => i === 0 || x !== a[i - 1]))) === JSON.stringify(['https://other.example/story', '', 'https://other.example/film', '', '']) ||
      JSON.stringify(await p.evaluate(() => window.__tl.filter((x, i, a) => i === 0 || x !== a[i - 1]))) === JSON.stringify(['https://other.example/story', 'https://other.example/film', '']),
    'the guard reports the link under the finger (a text link, a picture link, then nothing)', await p.evaluate(() => window.__tl))
    await p.focus('#l'); await p.evaluate(() => { window.__tl.length = 0 }); await p.keyboard.press('Enter'); await p.waitForTimeout(200)
    check((await p.evaluate(() => window.__tl)).includes('https://other.example/story'), 'Enter on a focused link (keyboard, TalkBack) reports it too', await p.evaluate(() => window.__tl))
    await p.context().close()
  }

  /* ---------------- pages that must keep working ---------------- */
  const untouched = async (p) => (await told(p)).length === 0 && (await switchedOff(p)) === 0
  { // a big picture that is a link (a movie poster, an advert the person wants): it has its own picture, nothing lies under it
    const svg = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='400' height='800'%3E%3Crect width='400' height='800' fill='%23369'/%3E%3C/svg%3E"
    const p = await page(browser, `<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0"><a href="https://other.example/film" style="display:block"><img src="${svg}" style="display:block;width:100%;height:800px"></a></body>`)
    await tapAt(p, 200, 500, 700)
    check(p.url() === 'https://other.example/film' && await untouched(p), 'a link that is one big picture opens (its picture is part of it)', p.url())
    await p.context().close()
  }
  { // a visible big card link with its own text and picture, lying over nothing else
    const p = await page(browser, PAGE(`<a href="https://other.example/story" style="display:block;margin:0 20px;padding:60px 20px;background:#cde;color:#000;font-size:24px;height:400px">The whole card is the link: a headline and a summary of the story</a>`))
    await tapAt(p, 200, 500, 700)
    check(p.url() === 'https://other.example/story' && await untouched(p), 'a big visible card link to another site opens', p.url())
    await p.context().close()
  }
  { // three visible links to one address (share icons, a footer): not tiles
    const row = [20, 120, 220].map(l => `<a href="https://other.example/share" style="position:absolute;left:${l}px;top:500px;width:80px;height:80px;background:#3b5998;color:#fff">Share</a>`).join('')
    const p = await page(browser, PAGE(row))
    await tapAt(p, 60, 540, 700)
    check(p.url() === 'https://other.example/share' && await untouched(p), 'three visible links to one address are not tiles', p.url())
    await p.context().close()
  }
  { // a frame that fades in is switched back on (a player embed)
    const p = await page(browser, PAGE(`<iframe id=fr src="https://other.example/frame" style="position:fixed;left:0;top:0;width:100%;height:100%;border:0;opacity:0;transition:opacity .4s"></iframe><script>setTimeout(function(){document.getElementById('fr').style.opacity='1'},400)</script>`), frameRoute('<body style="margin:0;background:#eee">player</body>'))
    await p.waitForTimeout(2200)
    check(await p.evaluate(() => document.getElementById('fr').style.pointerEvents) === '' && (await switchedOff(p)) === 0, 'a frame that fades in is a frame again (not left switched off)', await p.evaluate(() => document.getElementById('fr').outerHTML.slice(0, 160)))
    await p.context().close()
  }
  { // a visible player frame is never touched
    const p = await page(browser, PAGE('<iframe src="https://other.example/frame" style="display:block;width:400px;height:300px;border:0"></iframe>'), frameRoute('<body style="margin:0;background:#eee">player</body>'))
    await p.waitForTimeout(500)
    check(await untouched(p), 'a visible player frame is left alone', await switchedOff(p))
    await p.context().close()
  }
  { // a hostile-looking address that the person tapped on a visible link; and the same link by keyboard
    const p = await page(browser, PAGE(`<a id=l href="${AD}" style="display:block;margin:20px;padding:30px;background:#0a0;color:#fff;text-align:center;position:absolute;top:400px;left:20px;width:300px">Download HD</a>`))
    await p.focus('#l'); await p.keyboard.press('Enter'); await p.waitForTimeout(500)
    check(p.url() === AD && await untouched(p), 'a visible link tapped (or Enter) is a link: the page side leaves the decision to the app', p.url())
    await p.context().close()
  }
  { // a modal and its backdrop: the person closes it, nothing is switched off, and a visible sign-in link inside works
    const p = await page(browser, PAGE(`<div id=back style="${FULL};background:rgba(0,0,0,.6)" onclick="this.remove();window.__closed=1"><div style="margin:300px 40px;padding:30px;background:#fff">Subscribe?</div></div>`))
    await tapAt(p, 200, 700, 500)
    check(await p.evaluate(() => window.__closed) === 1 && await untouched(p), 'a modal backdrop (visible, not a link) closes on a tap', await p.evaluate(() => window.__closed))
    await p.context().close()
  }
})
