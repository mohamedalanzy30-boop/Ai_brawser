// window.open under the guard (assets/tapguard.js): no user activation = null, the second call for one tap = null, windows that are not new
// windows (_self, _top, a frame's name) pass, and the wrapper looks like the real thing (name, length, toString, prototype).
// TAPGUARD_JS=<empty file> = the app before the guard: the checks named "blocked" must then fail.
const { run, check, tapPage, tapAt, tapScript } = require('./lib')

const AD = 'https://ads.example/click?id=7'
const PAGE = (body) => `<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0"><button id=b style="position:fixed;left:50px;top:300px;width:300px;height:100px">play</button>${body}</body>`

run('tap guard: window.open needs a tap, once; same-window targets pass; the wrapper looks native', async (browser) => {
  { // no tap at all (a timer, a message, an ad script on load): in the app WebView refuses it too; here the page gets null in every frame
    const p = await tapPage(browser, PAGE(`<script>setTimeout(() => { const w = window.open('${AD}'); window.__r = w === null ? 'null' : typeof w }, 200)</script>`))
    await p.waitForTimeout(800)
    check(await p.evaluate(() => window.__r) === 'null' && p.opened.length === 0, 'window.open without a user activation: blocked, returns null', { r: await p.evaluate(() => window.__r), opened: p.opened })
    await p.context().close()
  }
  { // an activation that has run out (a tap, then 6 s)
    const p = await tapPage(browser, PAGE(`<script>document.getElementById('b').addEventListener('click', () => setTimeout(() => { window.__r = String(window.open('${AD}')) }, 6500))</script>`))
    await tapAt(p, 200, 350, 7600)
    check(p.opened.length === 0 && (await p.evaluate(() => window.__r)) === 'null', 'window.open 6.5 s after the tap (activation over): blocked', { opened: p.opened })
    await p.context().close()
  }
  { // one tap, one window: the first opens, the second (and third) do not
    const p = await tapPage(browser, PAGE(`<script>document.getElementById('b').addEventListener('click', () => { window.__r = [window.open('${AD}?1'), window.open('${AD}?2'), window.open('${AD}?3')].map(w => w === null ? 'null' : 'win') })</script>`))
    await tapAt(p, 200, 350)
    check(p.opened.length === 1 && p.opened[0].endsWith('?1'), 'one tap, three window.open: only the first opens', p.opened)
    check(JSON.stringify(await p.evaluate(() => window.__r)) === '["win","null","null"]', 'the later calls return null', await p.evaluate(() => window.__r))
    // a new tap gives one more
    await tapAt(p, 200, 350)
    check(p.opened.length === 2, 'the next tap opens one again', p.opened)
    await p.context().close()
  }
  { // two handlers for one tap (capture on document + the button's own): still one window
    const p = await tapPage(browser, PAGE(`<script>document.addEventListener('click', () => window.open('${AD}?cap'), true); document.getElementById('b').addEventListener('click', () => window.open('${AD}?own'))</script>`))
    await tapAt(p, 200, 350)
    check(p.opened.length === 1, 'a capture listener and the button both open: one window', p.opened)
    await p.context().close()
  }
  { // targets that are not new windows
    const p = await tapPage(browser, PAGE(`<script>document.getElementById('b').addEventListener('click', () => window.open('https://other.example/next', '_self'))</script>`))
    await tapAt(p, 200, 350)
    check(p.url() === 'https://other.example/next' && p.opened.length === 0, "window.open(url, '_self') navigates this window (a navigation, not a pop-up: the app's check applies)", { url: p.url() })
    await p.context().close()
    const q = await tapPage(browser, PAGE('<iframe name=fr src="about:blank" style="width:10px;height:10px"></iframe>'))
    const moved = await q.evaluate(async () => { const w = window.open('https://other.example/in-frame', 'fr'); return w ? 'win' : 'null' }); await q.waitForTimeout(300)
    check(moved === 'win' && q.opened.length === 0, 'window.open(url, "fr") into an existing frame passes', { moved })
    // (no tap: _self / _top / a frame name never needed one)
    await q.context().close()
  }
  { // looks like the real function
    const p = await tapPage(browser, PAGE(''))
    const o = await p.evaluate(() => ({ name: window.open.name, length: window.open.length, str: window.open.toString(), fstr: Function.prototype.toString.call(window.open),
      tsStr: Function.prototype.toString.toString(), type: typeof window.open, proto: Object.getPrototypeOf(window.open) === Function.prototype, same: window.open === window.open,
      desc: (({ writable, enumerable, configurable }) => ({ writable, enumerable, configurable }))(Object.getOwnPropertyDescriptor(window, 'open')),
      clickStr: HTMLElement.prototype.click.toString(), submitStr: HTMLFormElement.prototype.submit.toString(), plain: (function () { return 1 }).toString() }))
    check(o.name === 'open' && o.length === 0 && o.type === 'function' && o.proto && o.same, 'name, length, type, prototype and identity of window.open', o)
    check(o.str === 'function open() { [native code] }' && o.fstr === o.str, 'window.open.toString() says native code, with its name', o.str)
    check(o.tsStr === 'function toString() { [native code] }' && o.plain === 'function () { return 1 }', 'toString of toString is native, and page functions still print their source', { ts: o.tsStr, plain: o.plain })
    check(o.clickStr === 'function click() { [native code] }' && o.submitStr === 'function submit() { [native code] }', 'click() and submit() look native too', o)
    check(o.desc.writable && o.desc.enumerable && o.desc.configurable, 'the property keeps its descriptor', o.desc)
    // the page can still replace it (some sites do), and the guard marks itself once
    const again = await p.evaluate(() => { const real = window.open; window.open = function () { return 'mine' }; const r = window.open(); window.open = real; return [r, Object.getOwnPropertySymbols(window).filter(s => String(s) === 'Symbol(aib.tapGuard)').length] })
    check(again[0] === 'mine' && again[1] === 1, 'a page replacing window.open still can; one idempotence mark', again)
    await p.context().close()
  }
  { // injected twice (document-start + a fallback): the second copy returns at once, nothing is wrapped twice
    const p = await tapPage(browser, PAGE(`<script>document.getElementById('b').addEventListener('click', () => { window.__r = [window.open('${AD}?1') === null, window.open('${AD}?2') === null] })</script>`))
    await p.evaluate((src) => { (0, eval)(src) }, tapScript())
    await tapAt(p, 200, 350)
    check(p.opened.length === 1 && JSON.stringify(await p.evaluate(() => window.__r)) === '[false,true]', 'a second injection changes nothing', { opened: p.opened })
    await p.context().close()
  }
})
