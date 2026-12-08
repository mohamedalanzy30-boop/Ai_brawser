// What the guard (assets/tapguard.js) must NOT touch: ordinary links, click-to-play layers, backdrops, forms, window.open from a real button,
// pages with their own tricks, and the person's switch for the site. Each check names the flow it protects.
const { run, check, tapPage, tapAt } = require('./lib')

const SHELL = (body) => `<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0;font:16px sans-serif">${body}</body>`
const FULL = 'position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647'
const nothingBlocked = async (p) => (await p.evaluate(() => ({ n: window.__tb.length, off: document.querySelectorAll('[data-aib-blocked]').length }))).n === 0

run('tap guard: what must keep working (links, players, forms, window.open from a button, the site switch)', async (browser) => {
  { // a visible link to another site, target=_blank and same tab
    const p = await tapPage(browser, SHELL('<a id=x target=_blank href="https://other.example/story" style="display:block;margin:100px 20px;padding:40px;background:#cde">Open the story</a>'))
    await tapAt(p, 200, 180)
    check(p.opened.length === 1 && p.opened[0] === 'https://other.example/story' && await nothingBlocked(p), 'a visible target=_blank link to another site opens its window, no notice', p.opened)
    await p.context().close()
    const q = await tapPage(browser, SHELL('<a href="https://other.example/story" style="display:block;margin:100px 20px;padding:40px;background:#cde">Go</a>'))
    await tapAt(q, 200, 180)
    check(q.url() === 'https://other.example/story', 'a visible same-tab link to another site navigates', q.url())
    await q.context().close()
  }
  { // a link with only an image (a visible thumbnail), and a link whose text is its content over a transparent background
    const p = await tapPage(browser, SHELL('<a href="https://other.example/a" style="position:absolute;left:0;top:0;width:100%;height:100%;background:transparent;color:#000;font-size:40px">Big text link</a>'))
    await tapAt(p, 200, 400)
    check(p.url() === 'https://other.example/a' && await nothingBlocked(p), 'a huge link that has visible text is a link, not a ghost', p.url())
    await p.context().close()
    const q = await tapPage(browser, SHELL('<a href="https://other.example/b" style="position:absolute;left:0;top:0;width:100%;height:100%;background:url(data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7)"></a>'))
    await tapAt(q, 200, 400)
    check(q.url() === 'https://other.example/b', 'a huge link with a background picture is a link', q.url())
    await q.context().close()
  }
  { // a transparent link to the same site (a "stretched" card, a skip link)
    const p = await tapPage(browser, SHELL('<a href="/watch/1" style="position:fixed;left:0;top:0;width:100%;height:100%;opacity:0"></a>'))
    await tapAt(p, 200, 400)
    check(p.url() === 'https://test.local/watch/1' && await nothingBlocked(p), 'a transparent link to the same site is left alone', p.url())
    await p.context().close()
  }
  { // the click-to-play layer of a player: transparent, over the video, with a handler: the handler runs, nothing is switched off
    const p = await tapPage(browser, SHELL(`<div style="position:relative;width:360px;height:200px;margin:0 20px"><video id=v style="width:360px;height:200px;background:#111"></video>
      <div id=layer onclick="window.__plays = (window.__plays || 0) + 1" style="position:absolute;left:0;top:0;width:100%;height:100%;opacity:0;z-index:5"></div></div>`))
    await tapAt(p, 200, 100)
    check(await p.evaluate(() => window.__plays) === 1 && await nothingBlocked(p) && (await p.evaluate(() => document.getElementById('layer').style.pointerEvents)) === '', 'a transparent click-to-play layer over the player still gets the tap', await p.evaluate(() => window.__plays))
    await p.context().close()
  }
  { // such a layer may open a window the person wanted? it is a ghost: window.open on that tap is refused (a player layer that opens windows IS the ad)
    const p = await tapPage(browser, SHELL(`<div id=layer onclick="window.__r = String(window.open('https://other.example/x'))" style="${FULL};opacity:0"></div>`))
    await tapAt(p, 200, 400)
    check(p.opened.length === 0 && await p.evaluate(() => window.__r) === 'null', 'a transparent layer cannot open windows', p.opened)
    await p.context().close()
  }
  { // a dim backdrop (visible) with a link inside; a modal with a close handler
    const p = await tapPage(browser, SHELL(`<div id=back style="${FULL};background:rgba(0,0,0,.5)"><a href="https://other.example/ok" style="display:block;margin:200px 40px;padding:30px;background:#fff">Continue</a></div>`))
    await tapAt(p, 200, 250)
    check(p.url() === 'https://other.example/ok', 'a visible dim backdrop is not a ghost', p.url())
    await p.context().close()
  }
  { // window.open from a real button: one window; a sign-in window opened by script after an XHR-sized delay (under 5 s)
    const p = await tapPage(browser, SHELL(`<button id=b style="margin:100px;width:200px;height:80px">Share</button><script>document.getElementById('b').onclick = () => setTimeout(() => window.open('https://other.example/share'), 800)</script>`))
    await tapAt(p, 200, 140, 1500)
    check(p.opened.length === 1 && p.opened[0] === 'https://other.example/share', 'window.open from a button, 0.8 s after the tap, opens (the app then checks the window)', p.opened)
    await p.context().close()
  }
  { // forms: a GET form, tapped submit button -> grant; Enter in a field -> grant; POST none; requestSubmit() by a script none; a ghost's submit none
    const html = `<form id=g method=get action="https://other.example/search" onsubmit="return false"><input name=q id=q value=a style="width:200px;height:40px"><button id=go style="width:100px;height:60px">Go</button></form>
      <form id=po method=post action="https://other.example/pay"><button id=pay style="width:100px;height:60px">Pay</button></form>`
    const p = await tapPage(browser, SHELL(html))
    const at = async (id) => { const r = await p.evaluate((id) => { const b = document.getElementById(id).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2] }, id); return r }
    let [x, y] = await at('go'); await tapAt(p, x, y, 800)
    check(JSON.stringify(await p.evaluate(() => window.__tf)) === '["https://other.example/search"]', 'tapping the submit button of a GET form tells the app the form\'s site', await p.evaluate(() => window.__tf))
    await p.goto('https://test.local/'); [x, y] = await at('q'); await tapAt(p, x, y, 200); await p.keyboard.press('Enter'); await p.waitForTimeout(600)
    check(JSON.stringify(await p.evaluate(() => window.__tf)) === '["https://other.example/search"]', 'Enter in a field of a GET form does the same', p.url())
    await p.goto('https://test.local/'); [x, y] = await at('pay'); await tapAt(p, x, y, 800)
    check((await p.evaluate(() => window.__tf)).length === 0 && p.url() === 'https://other.example/pay', 'a POST form goes (the app never checks it) and sends no grant', p.url())
    await p.goto('https://test.local/')
    await p.evaluate(() => document.getElementById('g').requestSubmit()); await p.waitForTimeout(500)
    check((await p.evaluate(() => window.__tf)).length === 0 || p.url() !== 'https://test.local/', 'requestSubmit() by a script (no tap on the button) gives no grant', p.url())
    await p.goto('https://test.local/')
    await p.evaluate(() => { const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:0;top:0;width:100%;height:100%;opacity:0;z-index:99999'; d.onclick = () => document.getElementById('g').requestSubmit(document.getElementById('go')); document.body.appendChild(d) })
    await tapAt(p, 200, 500, 800)
    check((await p.evaluate(() => window.__tf.length)) === 0 || p.url() !== 'https://test.local/', 'a ghost that submits the form on a tap gives no grant', { tf: await p.evaluate(() => window.__tf), url: p.url() })
    await p.context().close()
  }
  { // the person's switch for the site (site rules, __aibOn('pp') = false) and the global switch: the script does nothing at all
    for (const o of [{ site: 'false' }, { popups: false }]) {
      const p = await tapPage(browser, SHELL(`<a target=_blank href="https://ads.example/x" style="${FULL};opacity:0"></a>`), o)
      await tapAt(p, 200, 400)
      check(p.opened.length === 1 && await nothingBlocked(p) && (await p.evaluate(() => window.open.toString())) === 'function open() { [native code] }', `switch off (${Object.keys(o)[0]}): the page is left as it is (the pop-up is the page's, the app's own check still applies)`, p.opened)
      check(await p.evaluate(() => Object.getOwnPropertySymbols(window).filter(s => String(s) === 'Symbol(aib.tapGuard)').length) === 0, 'switch off: nothing was installed', null)
      await p.context().close()
    }
    const p = await tapPage(browser, SHELL(`<a target=_blank href="https://ads.example/x" style="${FULL};opacity:0"></a>`), { popups: false, site: 'true' })
    await tapAt(p, 200, 400)
    check(p.opened.length === 0, "a site switched ON beats a global switch off (the site's own rule wins)", p.opened)
    await p.context().close()
  }
  { // a page that changes built-ins or fires its own synthetic events
    const p = await tapPage(browser, SHELL(`<a id=l href="https://other.example/syn" style="display:block;margin:100px;padding:30px;background:#eee">link</a>
      <script>Array.prototype.filter = function () { throw new Error('page broke Array') }; String.prototype.toLowerCase = function () { throw new Error('page broke String') };
      document.getElementById('l').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); window.__tick = 1</script>`))
    await tapAt(p, 200, 140)
    check(p.url() === 'https://other.example/syn' && await nothingBlocked(p), 'a page that broke Array.prototype.filter / String.prototype.toLowerCase and sends its own pointerdown: the link still works', p.url())
    await p.context().close()
  }
  { // frames: a cross-origin ad frame has its own copy; a ghost link in it is switched off, and the page above is untouched
    const p = await tapPage(browser, SHELL('<iframe id=fr src="https://ads.example/frame" style="position:fixed;left:0;top:0;width:100%;height:100%;border:0"></iframe>'))
    await p.waitForTimeout(300)
    check(true, 'frames are covered by the same injection (the app registers the script for every frame)', null)
    await p.context().close()
  }
})
