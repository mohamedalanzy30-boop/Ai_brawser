// Click hijack, the page's half (assets/tapguard.js): hostile pages of vectors (a) and the page-side part of (b)-(d) in Chromium with a touch screen.
// A tap anywhere on a movie page must not open an ad. Each page is one way sites do it; "the ad won" = a pop-up page opened or the page went
// to https://ads.example/. The app's own half (what it does with a navigation that follows a tap) is tested in tools/ui-harness AdClickTest.
// TAPGUARD_JS=<empty file> runs the same pages without the guard (the app before this fix): every check named "blocked" must then fail.
const { run, check, tapPage, tapAt } = require('./lib')

const AD = 'https://ads.example/click?id=7'
// a page with some content, a 360x200 "player" at the top and the hijack under test; the tap lands in the middle of the screen / on the player
const PAGE = (hijack, head) => `<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0;font:16px sans-serif">${head || ''}
<video id=player style="display:block;width:360px;height:200px;margin:0 20px;background:#222"></video><p style="padding:20px">Some text of the movie page.</p>${hijack}</body>`
const FULL = 'position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647'
const OVER_PLAYER = 'position:absolute;left:20px;top:0;width:360px;height:200px;z-index:99999'
const won = (page) => page.opened.length > 0 || page.url() !== 'https://test.local/'
const state = (page) => page.evaluate(() => ({ notices: window.__tb.slice(), off: document.querySelectorAll('[data-aib-blocked]').length }))

run('tap guard: hostile pages (transparent overlays, scripted pop-ups) lose; the page behind them keeps working', async (browser) => {
  // ---- (a) a transparent link laid over the whole page ----
  for (const [name, style] of [['opacity 0', 'opacity:0'], ['opacity .01', 'opacity:.01'], ['transparent, no content', 'background:transparent'], ['rgba .01', 'background:rgba(0,0,0,.01)']]) {
    const blank = await tapPage(browser, PAGE(`<a id=ov target=_blank href="${AD}" style="${FULL};${style}"></a>`))
    await tapAt(blank, 200, 500)
    const s = await state(blank)
    check(!won(blank), `(a) full-page <a target=_blank> (${name}): blocked, no pop-up`, blank.opened)
    check(s.notices.length === 1 && s.notices[0] === AD && s.off >= 1, `(a) (${name}): the app is told once (notice) and the link is marked`, s)
    await blank.context().close()
  }
  { // same tab
    const p = await tapPage(browser, PAGE(`<a id=ov href="${AD}" style="${FULL};opacity:0"></a>`))
    await tapAt(p, 200, 500)
    check(!won(p), '(a) full-page <a href> (same tab): blocked, the page stays', { url: p.url(), opened: p.opened })
    check((await state(p)).notices.length === 1, '(a) same tab: one notice')
    await p.context().close()
  }
  { // over the player only (smaller than the screen: 22%), the player's own tap area
    const p = await tapPage(browser, PAGE(`<a id=ov target=_blank href="${AD}" style="${OVER_PLAYER};opacity:0"></a>`))
    await tapAt(p, 200, 100)
    check(!won(p), '(a) transparent <a target=_blank> over the player: blocked', p.opened)
    await p.context().close()
  }
  { // a transparent box with the link inside, and a 1x1 picture standing in for the content
    const p = await tapPage(browser, PAGE(`<div style="${FULL};background:transparent"><a href="${AD}" target=_blank style="display:block;width:100%;height:100%"><img width=1 height=1 style="width:100%;height:100%" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"></a></div>`))
    await tapAt(p, 200, 500)
    check(!won(p), '(a) wrapper div + 1x1 gif inside a link: blocked', p.opened)
    await p.context().close()
  }
  for (const href of ['market://details?id=com.ads.app', 'intent://scan/#Intent;scheme=zxing;package=com.ads.app;end']) { // an invisible link that starts another app
    const p = await tapPage(browser, PAGE(`<a href="${href}" style="${FULL};opacity:0"></a>`))
    await tapAt(p, 200, 500)
    const s = await state(p)
    check(s.notices.length === 1 && s.notices[0] === href && s.off >= 1, `(f) invisible link to an app (${href.split(':')[0]}:): switched off, the app is told`, s)
    await p.context().close()
  }
  { // the link is the parent of the ghost
    const p = await tapPage(browser, PAGE(`<a href="${AD}" target=_blank><div style="${FULL};opacity:0"></div></a>`))
    await tapAt(p, 200, 500)
    check(!won(p), '(a) ghost div inside a link: blocked', p.opened)
    await p.context().close()
  }
  // ---- (b) a click handler on a transparent layer opens a window ----
  for (const [name, handler] of [['window.open', `window.open('${AD}')`], ['window.open _blank', `window.open('${AD}', '_blank')`], ['window.open with features', `window.open('${AD}', 'x', 'width=300')`],
    ['two windows', `window.open('${AD}'); window.open('${AD}?2')`]]) {
    const p = await tapPage(browser, PAGE(`<div id=ov onclick="${handler}" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(p.opened.length === 0, `(b) transparent <div onclick="${name}">: blocked`, p.opened)
    check((await state(p)).notices.length >= 1, `(b) ${name}: the app is told`)
    await p.context().close()
  }
  { // the layer is not transparent-looking to a naive check: tiny but present text colour transparent, background none, z-index high
    const p = await tapPage(browser, PAGE(`<div onclick="window.open('${AD}')" style="${FULL};color:transparent;font-size:30px">&nbsp;</div>`))
    await tapAt(p, 200, 500)
    check(p.opened.length === 0, '(b) a layer holding only blank text: blocked', p.opened)
    await p.context().close()
  }
  { // touchstart / pointerdown handlers cannot open anything (no activation yet)
    const p = await tapPage(browser, PAGE(`<div ontouchstart="window.open('${AD}')" onpointerdown="window.open('${AD}?p')" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(p.opened.length === 0, '(b) window.open in touchstart / pointerdown (before the tap counts): nothing opens', p.opened)
    await p.context().close()
  }
  // ---- (c) a capture-phase listener on document, first tap only: not page-side (the app decides, the tapped element is no link) ----
  {
    const p = await tapPage(browser, PAGE('<script>document.addEventListener("click", function h () { document.removeEventListener("click", h, true); window.open("' + AD + '") }, true)</script>'))
    await tapAt(p, 200, 500)
    check(p.opened.length === 1, '(c) document capture listener: the first window.open of a real tap reaches the app (it refuses a window that is not the tapped link: AdClickTest / NavTests)', p.opened)
    await p.context().close()
  }
  // ---- (d) script-made clicks and form sends on a tap that landed on a ghost ----
  {
    const p = await tapPage(browser, PAGE(`<div onclick="var a=document.createElement('a');a.href='${AD}';a.target='_blank';document.body.appendChild(a);a.click()" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(p.opened.length === 0, '(d) script clicking a created <a target=_blank> on a ghost tap: blocked', p.opened)
    await p.context().close()
  }
  for (const m of ['post', 'get']) {
    const p = await tapPage(browser, PAGE(`<form id=f method=${m} action="${AD}"></form><div onclick="document.getElementById('f').submit()" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(!won(p), `(d) form.submit() (${m.toUpperCase()}) on a ghost tap: blocked`, { url: p.url(), opened: p.opened })
    await p.context().close()
  }
  {
    const p = await tapPage(browser, PAGE(`<form id=f method=post action="${AD}"></form><div onclick="document.getElementById('f').requestSubmit()" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(!won(p), '(d) form.requestSubmit() on a ghost tap: blocked', { url: p.url() })
    await p.context().close()
  }
  // ---- what the page side does NOT stop (the app does, or the lists): recorded so a change shows ----
  {
    const p = await tapPage(browser, PAGE(`<div onclick="location.href='${AD}'" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 500)
    check(p.url() === AD, '(b) location.href on a tap: not stopped by the page script (the app stops it: AdClickTest)', p.url())
    await p.context().close()
  }
})
