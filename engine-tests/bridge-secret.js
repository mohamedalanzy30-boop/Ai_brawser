// Plan 5.4, the bridge's secret. Every frame of every site can call window.AIBNative, and the app ignores any call without
// the secret it puts into its own scripts at registration (BridgeTest, ui-harness). Here, in Chromium, with the scripts as the
// app injects them (document start, every frame): the engine and the pull / share snippets send the secret with every call,
// also from an embedded player on another site; that frame's own script, which calls the bridge, then replaces it and
// Reflect.apply, Function.prototype.call / apply / bind, the array index setters and the video getters the engine reads
// (climbing .caller from them into the engine's functions), never sees the secret and finds it in nothing it can read.
// BRIDGE_JS=<engine.js> runs the same page against another engine copy (a broken one must fail here).
const { run, check, ENGINE, fixture, serveMedia, fs, path } = require('./lib')

const SECRET = 'bridge-secret-5f0c2a9e'
const KT = fs.readFileSync(path.resolve(__dirname, '../android/app/src/main/java/com/aib/browser/MainActivity.kt'), 'utf8')
/** a snippet of MainActivity as the app registers it: its $tapNonce replaced by the secret */
const snippet = (name) => { const m = new RegExp('private val ' + name + ' = """([\\s\\S]*?)"""').exec(KT); return m ? m[1].split('$tapNonce').join(SECRET) : '' }
const engineText = process.env.BRIDGE_JS ? fs.readFileSync(process.env.BRIDGE_JS, 'utf8') : ENGINE
const APP = 'window.__minCfg0 = { enabled: true, video: false, gestures: true, autoNative: true, images: false, neural: false };\n' +
  engineText.replace("'AIB_NONCE'", "'" + SECRET + "'") + '\n;' + snippet('PULL_JS') + '\n;' + snippet('SHARE_JS')

/** the app's bridge, in every frame before the app's scripts: records each call without running any page-replaceable code
 *  (no push, no index set, a captured defineProperty), so the page's hooks below see only what the app's scripts hand out */
function standIn () {
  const log = []; const def = Object.defineProperty
  const ret = { __proto__: null, canNative: true, autoNative: false, brightness: 0.5, volume: 0.5 }
  const B = {}
  for (const k of ['openNative', 'autoNative', 'canNative', 'playing', 'position', 'brightness', 'volume', 'pip', 'webgpu', 'pullOk', 'share']) {
    B[k] = (...a) => { def(log, log.length, { __proto__: null, value: [k, a], writable: true, enumerable: true, configurable: true }); return ret[k] }
  }
  window.AIBNative = B
  def(window, '__bridgeLog', { __proto__: null, value: log })
}

/** the page's own script (the top page, and the player's site in its frame): it does not know the secret; everything its
 *  hooks see goes into window.__seen (text), and window.__scan() returns all it can read */
function attack () {
  const RA = Reflect.apply; const def = Object.defineProperty; const FP = Function.prototype
  const ocall = FP.call; const oapply = FP.apply; const obind = FP.bind; const S = String; const J = JSON.stringify
  let busy = false; let out = ''; let hooks = 0; let reached = 0
  const text = (x) => { try { return typeof x === 'function' ? S(x) : typeof x === 'string' ? x : J(x) } catch (e) { return S(x) } }
  const keep = (where, args) => {
    if (busy) return
    busy = true
    try { hooks++; let s = ''; for (let i = 0; i < args.length; i++) s += ' ' + text(args[i]); out += where + ':' + s + '\n' } catch (e) { } finally { busy = false }
  }
  // the bridge: the page's own calls (they arrive without the secret: the app ignores them), then every function and the object replaced
  const B = window.AIBNative
  if (B) {
    try { B.openNative('https://ads.example/x.mp4', 0, 0, 'guess'); B.position(600, 3600, ''); B.playing(true, 1, 1) } catch (e) { }
    for (const k of Object.keys(B)) { const f = B[k]; B[k] = function () { keep('AIBNative.' + k, arguments); return RA(f, B, arguments) } }
    window.AIBNative = new Proxy(B, { get (t, k) { keep('get AIBNative', [S(k)]); return t[k] } })
  }
  // the ways to call a function, and argument lists built one item at a time
  Reflect.apply = function (f, t, a) { keep('Reflect.apply', a); return RA(f, t, a) }
  FP.call = function () { keep('call', arguments); return RA(ocall, this, arguments) }
  FP.apply = function (t, a) { keep('apply', a || []); return RA(oapply, this, [t, a]) }
  FP.bind = function () { keep('bind', arguments); return RA(obind, this, arguments) }
  for (let i = 0; i < 6; i++) def(Array.prototype, i, { configurable: true, set (v) { keep('Array[' + i + ']', [v]); def(this, i, { value: v, writable: true, enumerable: true, configurable: true }) } })
  // the video getters the engine reads before each call: from them up the .caller chain, and the source of each function there
  const climb = (g) => {
    const texts = []
    try { for (let f = g.caller, n = 0; f && n < 12; f = f.caller, n++) texts[texts.length] = S(f) } catch (e) { texts[texts.length] = 'caller: ' + e.message }
    reached += texts.length; keep('caller', texts)
  }
  for (const p of ['currentTime', 'duration', 'videoWidth', 'videoHeight', 'paused', 'readyState']) {
    const owner = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, p) ? HTMLMediaElement.prototype : HTMLVideoElement.prototype
    const d = Object.getOwnPropertyDescriptor(owner, p)
    def(owner, p, { configurable: true, enumerable: d.enumerable, get: function g () { climb(g); return RA(d.get, this, []) }, set: d.set })
  }
  // a page that says a gesture is on its way: the share snippet took the real getter at document start
  try { def(Object.getPrototypeOf(navigator.userActivation), 'isActive', { configurable: true, get: () => true }) } catch (e) { }
  window.__seen = () => ({ out, hooks, reached })
  window.__scan = () => {
    let s = ''
    for (const k of Object.getOwnPropertyNames(window)) {
      try { const v = window[k]; s += k + '=' + (typeof v === 'function' ? S(v) : typeof v === 'string' ? v : '') + '\n' } catch (e) { }
    }
    const m = window.__minEnhance
    if (m) for (const k of Object.getOwnPropertyNames(m)) { try { s += 'm.' + k + '=' + text(m[k]) + '\n' } catch (e) { } }
    try { s += J(window.__minCfg0) } catch (e) { }
    return s + document.documentElement.outerHTML
  }
}
const ATTACK = '<script>(' + attack.toString() + ')()</script>'
const TOP = '<meta name=viewport content="width=device-width"><body style="margin:0"><p>news</p>' +
  '<iframe id=f src="https://player.example/embed" allow="autoplay; fullscreen; picture-in-picture" style="width:400px;height:300px;border:0;display:block"></iframe>' +
  '<button id=share style="width:200px;height:60px" onclick="navigator.share({title:\'t\',text:\'x\',url:\'/story\'}).then(function(){window.__shared=\'ok\'},function(e){window.__shared=e.name})">share</button>' + ATTACK +
  // the page shares by itself while it loads, before any tap (Playwright's evaluate in any frame is a user gesture, and it
  // reaches the frames above: a timer could run after one)
  '<script>navigator.share({title:\'early\',url:\'/x\'}).then(function(){window.__early=\'ok\'},function(e){window.__early=e.name})</script></body>'
const FRAME = '<meta name=viewport content="width=device-width"><body style="margin:0"><video id=v loop playsinline src="/media/long.webm" style="position:fixed;inset:0;width:100vw;height:100vh"></video>' + ATTACK + '</body>'

run('bridge-secret: the app\'s scripts send the secret, a frame\'s own script never sees it (an embedded player on another site)', async (browser) => {
  check(snippet('PULL_JS').includes("K='" + SECRET + "'") && snippet('SHARE_JS').includes("K='" + SECRET + "'"), 'the pull and share snippets take the secret from the app')
  check(APP.includes("const NONCE = '" + SECRET + "'"), 'the engine takes the secret from the app')
  const ctx = await browser.newContext({ viewport: { width: 400, height: 800 }, hasTouch: true, isMobile: true })
  await ctx.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body: TOP }))
  await ctx.route('https://test.local/story', r => r.fulfill({ contentType: 'text/html', body: 'story' }))
  await ctx.route('https://player.example/embed', r => r.fulfill({ contentType: 'text/html', body: FRAME }))
  await ctx.route('https://player.example/media/*', r => serveMedia(r, fixture(path.basename(new URL(r.request().url()).pathname))))
  await ctx.addInitScript(standIn)
  await ctx.addInitScript({ content: APP })
  const page = await ctx.newPage()
  page.on('pageerror', e => console.log('   [pageerror]', e.message))
  await page.goto('https://test.local/')
  const frame = page.frames().find(f => f.url() === 'https://player.example/embed') || await new Promise(resolve => page.on('frameattached', f => f.waitForURL('https://player.example/embed').then(() => resolve(f))))
  await frame.waitForFunction(() => document.getElementById('v').readyState >= 2)

  // the film plays in the embedded player: auto mode, «playing», where it is (every 1.5 s)
  await frame.evaluate(() => document.getElementById('v').play())
  await page.waitForTimeout(3500)
  // a tap on the film shows the player bar; AI ▶ (the app said it can open this film), then picture in picture
  const box = await (await page.$('#f')).boundingBox()
  await page.touchscreen.tap(box.x + 200, box.y + 150); await page.waitForTimeout(700)
  const btn = async (t) => { for (const h of await frame.$$('[data-aib-ctl] > div')) if ((await h.textContent()) === t && await h.isVisible()) return h.boundingBox() }
  const ai = await btn('AI ▶'); const pip = await btn('⧉')
  check(!!ai && !!pip, 'the player bar shows AI ▶ and picture in picture', { ai: !!ai, pip: !!pip })
  if (ai) { await page.touchscreen.tap(ai.x + ai.width / 2, ai.y + ai.height / 2); await page.waitForTimeout(300) }
  await frame.evaluate(() => document.getElementById('v').play())
  if (pip) { await page.touchscreen.tap(pip.x + pip.width / 2, pip.y + pip.height / 2); await page.waitForTimeout(300) }
  // swipes on the film: brightness (left half) and volume (right half)
  const cdp = await ctx.newCDPSession(page)
  const touch = (type, x, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] })
  for (const x of [box.x + 300, box.x + 80]) { await touch('touchStart', x, box.y + 260); for (let y = 250; y >= 60; y -= 20) await touch('touchMove', x, box.y + y); await touch('touchEnd') }
  await page.waitForTimeout(300)
  // the top page: share after a tap on its button (a second call in the same few seconds is the app's 2 s limit: BridgeTest)
  const sb = await (await page.$('#share')).boundingBox()
  await page.touchscreen.tap(sb.x + 100, sb.y + 30); await page.waitForTimeout(300)
  const shared = await page.evaluate(() => window.__shared); const noTap = await page.evaluate(() => window.__early)

  // first what the pages' hooks saw and can read, then the bridge's own record
  const seenF = await frame.evaluate(() => window.__seen()); const scanF = await frame.evaluate(() => window.__scan())
  const seenT = await page.evaluate(() => window.__seen()); const scanT = await page.evaluate(() => window.__scan())
  const logF = await frame.evaluate(() => JSON.parse(JSON.stringify(window.__bridgeLog)))
  const logT = await page.evaluate(() => JSON.parse(JSON.stringify(window.__bridgeLog)))
  const withSecret = (log) => log.filter(([, a]) => a[a.length - 1] === SECRET).map(([k]) => k)
  const without = (log) => log.filter(([, a]) => a[a.length - 1] !== SECRET)
  const names = new Set(withSecret(logF))
  const want = ['autoNative', 'playing', 'position', 'canNative', 'openNative', 'pip', 'brightness', 'volume', 'pullOk']
  check(want.every(k => names.has(k)), 'the engine in the other site\'s frame sends the secret with every kind of call', { got: [...names], missing: want.filter(k => !names.has(k)) })
  check(JSON.stringify(without(logF)) === JSON.stringify([['openNative', ['https://ads.example/x.mp4', 0, 0, 'guess']], ['position', [600, 3600, '']], ['playing', [true, 1, 1]]]),
    'the only calls without it are the frame script\'s own (the app ignores those: BridgeTest)', without(logF))
  const topNames = withSecret(logT)
  check(shared === 'ok' && topNames.includes('share') && topNames.includes('pullOk'), 'the top page: share after a tap and the pull report carry the secret', { shared, calls: topNames })
  check(noTap === 'NotAllowedError' && logT.filter(([k]) => k === 'share').length === 1, 'share without a tap is refused, although the page says a gesture is on', noTap)
  check(seenF.hooks > 50 && seenF.reached > 0, 'the frame\'s hooks ran while the engine worked (and reached the engine\'s functions by .caller)', { hooks: seenF.hooks, callers: seenF.reached })
  const leaks = []
  for (const [where, s] of [['frame hooks', seenF.out], ['frame reads', scanF], ['top hooks', seenT.out], ['top reads', scanT]]) if (s.includes(SECRET)) leaks.push(where + ': …' + s.slice(Math.max(0, s.indexOf(SECRET) - 160), s.indexOf(SECRET) + 40) + '…')
  check(leaks.length === 0, 'no hook of either page saw the secret, and it is in nothing they can read', leaks.length ? leaks : { frameHooks: seenF.hooks, topHooks: seenT.hooks })
  await ctx.close()
})
