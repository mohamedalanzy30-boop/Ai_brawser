// Windows the app's injection does not reach (plan 1.5). WebView runs its document-start scripts only in a document that begins to load,
// so the first, empty document of a frame or pop-up (about:blank) gets neither guard from it (seen on the CI emulator), and a page can
// also use the functions of another window of its origin. Both guards cover every window of their origin themselves: the block at the end
// of webrtc_guard.js and tapguard.js (the same text in both, checked here). The injection below skips about:blank as WebView does; every
// way a page can reach such a window is tried; the same pages with a piece of the block taken out (the controls) must show the gap.
const { run, check, fs, guardScript, tapScript, tapBridge, TAP_NONCE, tapAt, WEBRTC_GUARD_PATH, TAPGUARD_PATH } = require('./lib')

const AD = 'https://ads.example/click?id=7'
const GOOD = 'tap=yes rtc=yes policy=relay' // both guards there, the WebRTC one acting (relay only, as with a proxy)
const BARE = 'tap=no rtc=no policy=all'
const START = '  /* ---- windows the injection does not reach.'
const END = '  /* ---- end of the block that is the same in both guards ---- */'
const blockOf = (src) => { const i = src.indexOf(START); const j = src.indexOf(END); return i >= 0 && j > i ? src.slice(i, j + END.length) : null }
const asWebView = (src) => `if (document.URL !== 'about:blank') {\n${src}\n}` // no injection in a document that never begins to load
// pieces taken out for the controls (each must be found, or the control would prove nothing)
const CUT = {
  cover: [['\n  coverWindows(W, MARK, install, natives)\n', '\n'], ['\n  coverWindows(W, MARK, cover, natives)\n', '\n']], // the whole block
  rehook: [['else if (wmGet(hooks, r)) hook(r, true)', '']], // listeners back after document.open()
  preopen: [['apply(openNow, this, [])', 'void 0']], // a write to a loaded document opens it here first
  relisten: [['finally { if (self === DOC) listen() }', 'finally { }']], // the tap guard's listeners back after document.open() / write
  gate: [['function frameish (x) { // could putting x in a document make a frame? (looking at it runs nothing of the page)\n', 'function frameish (x) { return false\n']] // never look after a call
}
function cut (src, cuts) {
  let hit = 0
  for (const [from, to] of cuts) if (src.includes(from)) { src = src.split(from).join(to); hit++ }
  return { src, hit }
}

/** a page on https://test.local/ with a touch screen; both guards injected as WebView does (every document that begins to load) */
async function realmPage (browser, html, without) {
  const ctx = await browser.newContext({ viewport: { width: 400, height: 800 }, hasTouch: true })
  const page = await ctx.newPage(); page.opened = []; page.errs = []
  page.on('pageerror', e => page.errs.push(e.message))
  ctx.on('page', p => page.opened.push(p.url()))
  await ctx.route('https://ads.example/**', r => r.fulfill({ contentType: 'text/html', body: '<title>an ad</title>ad' }))
  await ctx.route('https://test.local/hang', () => {}) // never answers: that frame keeps its first, empty document
  await ctx.route('https://test.local/same', r => r.fulfill({ contentType: 'text/html', body: '<p>same site</p>' }))
  await ctx.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body: html }))
  let rtc = guardScript(true); let tap = tapScript()
  if (without) {
    const a = cut(rtc, CUT[without]); const b = cut(tap, CUT[without])
    if (a.hit + b.hit < (without === 'relisten' ? 1 : 2)) throw new Error('control "' + without + '": the piece to take out was not found')
    rtc = a.src; tap = b.src
  }
  await page.addInitScript(tapBridge, TAP_NONCE) // (the app's bridge is in every window, about:blank too)
  await page.addInitScript({ content: asWebView(rtc) })
  await page.addInitScript({ content: asWebView(tap) })
  await page.goto('https://test.local/', { waitUntil: 'domcontentloaded' })
  return page
}
const done = async (page) => { await page.context().close() }

// what the page sees of a window: each guard's mark, and the WebRTC policy a new connection gets there (natives taken first: the
// tamper page changes the built-ins after this script)
const PROBE = `<script>
(function () {
  var hasOwn = Function.prototype.call.bind(Object.prototype.hasOwnProperty); var apply = Reflect.apply
  var TAP = Symbol.for('aib.tapGuard'); var RTC = Symbol.for('aib.webrtcGuard')
  var lenGet = Object.getOwnPropertyDescriptor(window, 'length').get
  window.len = function () { return apply(lenGet, window, []) }
  window.probe = function (w) {
    if (!w) return 'none'
    var s = ''
    try { s += 'tap=' + (hasOwn(w, TAP) ? 'yes' : 'no') } catch (e) { s += 'tap=err' }
    try { s += ' rtc=' + (hasOwn(w, RTC) ? 'yes' : 'no') } catch (e) { s += ' rtc=err' }
    try { var pc = new w.RTCPeerConnection({ iceServers: [] }); s += ' policy=' + pc.getConfiguration().iceTransportPolicy; pc.close() } catch (e) { s += ' policy=err:' + e.name }
    return s
  }
})()
</script>`
const PAGE = (body) => `<!doctype html><meta name=viewport content="width=device-width">${PROBE}<body style="margin:0">${body}</body>`

// every way to a window of this origin; out[name] = what probe() saw
const WAYS = PAGE(`
<iframe></iframe><script>window.__p = { 'parser, empty frame': probe(frames[0]) }</script>
<iframe src="/hang"></iframe><script>window.__p['parser, address still loading'] = probe(frames[1])</script>
<script>
window.ways = async function () {
  var out = window.__p; var B = document.body
  function mk () { return document.createElement('iframe') }
  function last () { return frames[len() - 1] }
  function loaded (f) { return new Promise(function (ok) { f.addEventListener('load', ok, { once: true }) }) }
  var f = mk(); B.appendChild(f); out['contentWindow at once'] = probe(f.contentWindow)
  var f2 = mk(); B.appendChild(f2); out['frames[i] at once'] = probe(last())
  var f3 = mk(); f3.name = 'named1'; B.appendChild(f3); out['window[name]'] = probe(window.named1)
  var f4 = mk(); f4.src = '/hang'; B.appendChild(f4); out['address still loading'] = probe(last())
  var d = document.createElement('div'); B.appendChild(d); d.innerHTML = '<iframe></iframe>'; out['innerHTML'] = probe(last())
  B.insertAdjacentHTML('beforeend', '<iframe></iframe>'); out['insertAdjacentHTML'] = probe(last())
  var d2 = document.createElement('div'); B.appendChild(d2); var rg = document.createRange(); rg.selectNodeContents(d2); rg.insertNode(mk()); out['Range insertNode'] = probe(last())
  B.append(mk()); out['append'] = probe(last())
  var d3 = document.createElement('div'); B.appendChild(d3); d3.outerHTML = '<iframe></iframe>'; out['outerHTML'] = probe(last())
  var fr = document.createDocumentFragment(); fr.appendChild(mk()); B.appendChild(fr); out['a fragment'] = probe(last())
  // the guards look for new windows only after a call that may make a frame; these frames are still loading (no load event to see
  // them by), so only that look finds them. (gated: the control "gate" turns the look off, and they must show the gap)
  function hanging () { var h = mk(); h.src = '/hang'; return h }
  var fr2 = document.createDocumentFragment(); fr2.appendChild(hanging()); B.appendChild(fr2); out['gated: a fragment (looked at before it empties)'] = probe(last())
  var holder = document.createElement('div'); holder.appendChild(hanging()); B.appendChild(holder); out['gated: a node holding a frame'] = probe(last())
  var d4 = document.createElement('div'); B.appendChild(d4); d4.innerHTML = { toString: function () { return '<iframe src="/hang"></iframe>' } }; out['gated: markup from an object'] = probe(last())
  B.insertAdjacentHTML('beforeend', '<IFRAME SRC="/hang"></IFRAME>'); out['gated: markup in capitals'] = probe(last())
  var parsed = new DOMParser().parseFromString('<div><iframe src="/hang"></iframe></div>', 'text/html'); B.appendChild(document.adoptNode(parsed.body.firstChild)); out['gated: a node from DOMParser'] = probe(last())
  customElements.define('x-maker', class extends HTMLElement { connectedCallback () { this.appendChild(hanging()) } })
  B.appendChild(document.createElement('x-maker')); out['gated: a custom element that makes one'] = probe(last())
  var fb = mk(); B.appendChild(fb); var fd = fb.contentDocument; var nb = fd.createElement('body'); var fh = fd.createElement('iframe'); fh.src = '/hang'; nb.appendChild(fh)
  fd.body = nb; out['gated: document.body replaced (in an empty frame)'] = probe(fb.contentWindow[0])
  var g = f.contentDocument.createElement('iframe'); f.contentDocument.body.appendChild(g); out['a frame in an empty frame'] = probe(f.contentWindow[0])
  f2.contentDocument.write('<iframe></iframe><script>parent.__w = parent.probe(frames[0])<\\/script>')
  out['write to an empty frame, read by its own script'] = window.__w; out['write to an empty frame'] = probe(f2.contentWindow[0])
  var host = document.createElement('div'); B.appendChild(host); var sf = mk(); host.attachShadow({ mode: 'closed' }).appendChild(sf); out['in a closed shadow root'] = probe(sf.contentWindow)
  var fa = mk(); B.appendChild(fa); var la = loaded(fa); fa.src = 'about:blank'; await la; out['navigated to about:blank'] = probe(fa.contentWindow)
  var fj = mk(); fj.src = 'javascript:"<p>js</p>"'; var lj = loaded(fj); B.appendChild(fj); await lj; out['javascript: address'] = probe(fj.contentWindow)
  var fs = mk(); fs.srcdoc = '<p>srcdoc</p>'; var ls = loaded(fs); B.appendChild(fs); await ls; out['srcdoc (injected)'] = probe(fs.contentWindow)
  var url = URL.createObjectURL(new Blob(['<p>blob</p>'], { type: 'text/html' }))
  var fb = mk(); fb.src = url; var lb = loaded(fb); B.appendChild(fb); await lb; out['blob (injected)'] = probe(fb.contentWindow)
  var fsame = mk(); fsame.src = '/same'; var lsame = loaded(fsame); B.appendChild(fsame); await lsame; out['same site (injected)'] = probe(fsame.contentWindow)
  var hf = mk(); hf.src = '/hang'; fsame.contentWindow.Node.prototype.appendChild.call(B, hf); out["another window's appendChild, address still loading"] = probe(last())
  var deep = fsame.contentDocument.createElement('iframe'); fsame.contentDocument.body.appendChild(deep); out['an empty frame in a same-site frame'] = probe(fsame.contentWindow[0])
  await new Promise(function (ok) { setTimeout(ok, 300) })
  out['an empty frame, later'] = probe(f.contentWindow)
  window.__f = f; window.__f2 = f2
  return out
}
var marks = function (o) { return Object.getOwnPropertySymbols(o).map(String).filter(function (s) { return s.indexOf('aib') >= 0 }).sort().join() }
var loads = function (f) { return new Promise(function (ok) { f.addEventListener('load', ok, { once: true }) }) }
// a page of this site in a frame the block covered while it was empty. (kept: a property put on the empty window is still there, so the
// window object was kept for the page; the handle f.contentWindow is the same object either way)
window.reuse = async function () {
  var r = {}
  // shown empty, then sent to the page: a new window object (the empty document was a finished one); the injection runs there
  var f = document.createElement('iframe'); document.body.appendChild(f); f.contentWindow.__first = 1; r.before = probe(f.contentWindow)
  var l = loads(f); f.src = '/same'; await l
  r.fresh = { kept: f.contentWindow.__first === 1, after: probe(f.contentWindow), winMarks: marks(f.contentWindow), docMarks: marks(f.contentDocument) }
  // given its address before it is put in the page: the block covers the empty first window at once, and that window object is kept
  // for the page. Chromium's DevTools injection (Playwright) does not run again there; WebView injects per document (the test runs it then)
  var g = document.createElement('iframe'); g.name = 'kept'; g.src = '/same'; var l2 = loads(g); document.body.appendChild(g)
  g.contentWindow.__first = 1; await l2; window.__g = g
  r.kept = { kept: g.contentWindow.__first === 1, after: probe(g.contentWindow), winMarks: marks(g.contentWindow), docMarks: marks(g.contentDocument) }
  return r
}
window.keptAfter = function () { // the kept window once the injection ran in its document as well
  var w = window.__g.contentWindow; var T = w.Function.prototype.toString
  return { after: probe(w), winMarks: marks(w), docMarks: marks(w.document),
    looks: [T.call(w.open), T.call(w.HTMLElement.prototype.click), T.call(w.Node.prototype.appendChild), T.call(T), T.call(w.RTCPeerConnection)].join(' | ') }
}
window.looks = function () {
  var f = window.__f.contentWindow; var T = Function.prototype.toString; var r = {}
  r.ctor = T.call(f.RTCPeerConnection); r.open = T.call(f.open); r.click = T.call(f.HTMLElement.prototype.click)
  r.cw = T.call(Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype, 'contentWindow').get)
  r.append = T.call(Node.prototype.appendChild); r.inner = T.call(Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML').set)
  r.write = T.call(Document.prototype.write); r.childTs = f.Function.prototype.toString.call(f.Function.prototype.toString)
  r.childAppend = f.Function.prototype.toString.call(f.Node.prototype.appendChild); r.mine = T.call(function mine () { return 1 })
  r.shape = [Node.prototype.appendChild.name, Node.prototype.appendChild.length, f.Node.prototype.insertBefore.length, Document.prototype.write.length].join()
  var d = Object.getOwnPropertyDescriptor(Node.prototype, 'appendChild'); r.desc = [d.writable, d.enumerable, d.configurable].join()
  var g = Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype, 'contentWindow'); r.gdesc = [typeof g.set, g.enumerable, g.configurable].join()
  r.syms = Object.getOwnPropertySymbols(f).map(String).sort().join()
  r.enumerable = Object.getOwnPropertySymbols(f).filter(function (s) { return Object.getOwnPropertyDescriptor(f, s).enumerable }).length
  return r
}
window.behaves = function () {
  var B = document.body; var r = {}; var x = document.createElement('iframe')
  r.returns = B.appendChild(x) === x && x.contentWindow === frames[len() - 1]
  try { B.insertBefore(document.createElement('iframe'), document.createElement('p')); r.throws = 'no' } catch (e) { r.throws = e.name + '/' + (e instanceof DOMException) }
  var y = document.createElement('iframe'); B.appendChild(y); r.after = probe(y.contentWindow)
  var dv = document.createElement('div'); dv.innerHTML = '<b>x</b>'; r.inner = dv.innerHTML
  r.written = window.__f2.contentDocument.body.innerHTML.indexOf('<iframe') >= 0
  return r
}
</script>`)

// the page changes its built-ins first: no function or getter of the page may run while the guards cover a new window
const TAMPER = PAGE(`<script>
(function () {
  window.__hits = 0; var RA = Reflect.apply; var dp = Object.defineProperty; var gd = Object.getOwnPropertyDescriptor
  function count (o, n) {
    var d = gd(o, n); if (!d || typeof d.value !== 'function') return; var f = d.value
    dp(o, n, { value: function () { window.__hits++; return RA(f, this, arguments) }, writable: true, configurable: true })
  }
  var fns = [[Function.prototype, 'call', 'apply', 'bind', 'toString'], [Array.prototype, 'push', 'pop', 'forEach', 'map', 'indexOf', 'slice', 'splice', 'concat', 'join', 'includes', Symbol.iterator],
    [Reflect, 'apply', 'construct'], [Object, 'getOwnPropertyDescriptor', 'defineProperty', 'create', 'keys', 'getPrototypeOf'], [WeakMap.prototype, 'get', 'set', 'has'],
    [WeakSet.prototype, 'has', 'add'], [Map.prototype, 'get', 'set'], [EventTarget.prototype, 'addEventListener', 'removeEventListener'],
    [MutationObserver.prototype, 'observe', 'disconnect'], [String.prototype, 'indexOf', 'slice', 'toLowerCase'], [Symbol, 'for'],
    [RegExp.prototype, 'exec', 'test', Symbol.match], [Element.prototype, 'querySelector'], [DocumentFragment.prototype, 'querySelector']]
  for (var i = 0; i < fns.length; i++) for (var j = 1; j < fns[i].length; j++) count(fns[i][0], fns[i][j])
  var RP = Proxy; window.Proxy = new RP(RP, { construct: function (t, a, n) { window.__hits++; return Reflect.construct(t, a, n) } })
  dp(window, 'length', { value: 0, writable: true, configurable: true })
  for (var k = 0; k < 4; k++) dp(Array.prototype, k, { get: function () { window.__hits++ }, set: function () { window.__hits++ }, configurable: true })
  var keys = ['get', 'set', 'value', 'writable', 'enumerable', 'configurable', 'once', 'passive', 'capture', 'signal', 'childList', 'subtree']
  for (var m = 0; m < keys.length; m++) dp(Object.prototype, keys[m], { get: function () { window.__hits++ }, configurable: true })
})()
</script>
<script>
window.measured = function () {
  var out = {}; var B = document.body; var mk = function () { return document.createElement('iframe') }; var n = 0
  window.__hits = 0; var f = mk(); B.appendChild(f); var w = f.contentWindow; out['contentWindow'] = window.__hits + ' ' + probe(w); n++
  window.__hits = 0; var f2 = mk(); B.appendChild(f2); var w2 = frames[n]; out['frames[i] (window.length changed by the page)'] = window.__hits + ' ' + probe(w2); n++
  window.__hits = 0; var g = w.document.createElement('iframe'); w.document.body.appendChild(g); var wg = w[0]; out['a frame in an empty frame'] = window.__hits + ' ' + probe(wg)
  window.__hits = 0; f2.contentDocument.write('<iframe></iframe>'); var ww = w2[0]; out['write to an empty frame'] = window.__hits + ' ' + probe(ww)
  window.__hits = 0; var d = document.createElement('div'); B.appendChild(d); d.innerHTML = '<iframe></iframe>'; var wi = frames[n]; out['innerHTML'] = window.__hits + ' ' + probe(wi)
  return JSON.stringify(out) // (a string: the test's own reading must not go through the page's changed built-ins)
}
</script>`)

// tap guard: a tap lands on an invisible link to another site (a ghost); then the page tries the other windows of its origin
const GHOST = (more, noGhost) => PAGE(`<video id=player style="display:block;width:360px;height:200px;margin:0 20px;background:#222"></video><p style="padding:20px">Some text.</p>
${noGhost ? '' : `<a id=ghost target=_blank href="${AD}" style="position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647;opacity:0"></a>`}
<a id=ad2 target=_blank href="${AD}&script" style="display:none">x</a><iframe id=e style="display:none"></iframe><iframe id=s src="/same" style="display:none"></iframe>${more || ''}`)
const tapState = (page) => page.evaluate(() => ({ notices: window.__tb.slice(), r: window.__r }))

run('windows the injection does not reach: empty frames, pop-ups, other windows of the origin (both guards)', async (browser) => {
  const rtcSrc = fs.readFileSync(WEBRTC_GUARD_PATH, 'utf8'); const tapSrc = fs.readFileSync(TAPGUARD_PATH, 'utf8')
  const b1 = blockOf(rtcSrc); const b2 = blockOf(tapSrc)
  check(!!b1 && b1 === b2, 'the block is the same text in webrtc_guard.js and tapguard.js', b1 && b2 ? b1.length + ' / ' + b2.length + ' chars' : 'block not found')

  /* ---- every way to a window ---- */
  for (const without of [null, 'cover', 'gate']) {
    const p = await realmPage(browser, WAYS, without)
    const out = await p.evaluate(() => window.ways())
    const injected = (k) => / \(injected\)$/.test(k)
    if (!without) {
      for (const [k, v] of Object.entries(out)) check(v === GOOD, 'reached ' + k + ': ' + v)
      const looks = await p.evaluate(() => window.looks())
      check(looks.ctor === 'function RTCPeerConnection() { [native code] }' && looks.open === 'function open() { [native code] }' && looks.click === 'function click() { [native code] }',
        'in an empty frame: the wrapped RTCPeerConnection, open and click look native', looks)
      check(looks.cw === 'function get contentWindow() { [native code] }' && looks.append === 'function appendChild() { [native code] }' && looks.inner === 'function set innerHTML() { [native code] }' &&
        looks.write === 'function write() { [native code] }' && looks.childTs === 'function toString() { [native code] }' && looks.childAppend === 'function appendChild() { [native code] }',
        'the block\'s wrappers look native (this window\'s and the frame\'s toString)', looks)
      check(looks.mine === 'function mine () { return 1 }' && looks.shape === 'appendChild,1,2,0' && looks.desc === 'true,true,true' && looks.gdesc === 'undefined,true,true',
        'names, lengths and descriptors as they were; the page\'s own functions still print their source', looks)
      check(looks.syms === 'Symbol(aib.tapGuard),Symbol(aib.webrtcGuard)' && looks.enumerable === 0, 'the only trace in a covered window: one non-enumerable mark per guard', looks)
      const be = await p.evaluate(() => window.behaves())
      check(be.returns && be.throws === 'NotFoundError/true' && be.after === GOOD && be.inner === '<b>x</b>' && be.written, 'the wrapped calls return and throw as before, and a call that threw does not stop the next one', be)
      const MARKS = 'Symbol(aib.tapGuard),Symbol(aib.webrtcGuard)'
      const re = await p.evaluate(() => window.reuse())
      check(re.before === GOOD && !re.fresh.kept && re.fresh.after === GOOD && re.fresh.winMarks === MARKS && re.fresh.docMarks === MARKS,
        'an empty frame covered, then sent to a page of this site (a new window object): its own copies run, one mark each on window and document', re.fresh)
      check(re.kept.kept && re.kept.after === GOOD && re.kept.winMarks === MARKS,
        'a frame given its address before it is put in the page: the empty window, covered at once, is kept for the page and keeps both guards', re.kept)
      // what WebView does next (it injects in every document that begins to load): both guards run in that document of the kept window
      const kf = p.frame({ name: 'kept' })
      for (const src of [guardScript(true), tapScript()]) await kf.addScriptTag({ content: asWebView(src) })
      const ka = await p.evaluate(() => window.keptAfter())
      check(ka.after === GOOD && ka.winMarks === MARKS && ka.docMarks === MARKS, 'then the injection in its document: it runs, still one mark each on the window, one on the document', ka)
      check(ka.looks === 'function open() { [native code] } | function click() { [native code] } | function appendChild() { [native code] } | function toString() { [native code] } | function RTCPeerConnection() { [native code] }',
        'the window\'s functions, wrapped by the block and then by its own copies, look native', ka.looks)
      check(p.errs.length === 0, 'no page error', p.errs)
    } else if (without === 'gate') {
      const gated = Object.keys(out).filter(k => /^gated: /.test(k))
      check(gated.length === 7 && gated.every(k => out[k] === BARE), 'control, no look after a call that may make a frame: the gated ways are open again', gated.map(k => k + ': ' + out[k]))
    } else {
      const bare = Object.entries(out).filter(([k, v]) => !injected(k) && v === BARE).map(([k]) => k)
      const all = Object.keys(out).filter(k => !injected(k))
      check(bare.length === all.length, `control, the block taken out: ${bare.length} of ${all.length} ways reach a window with neither guard (WebRTC unguarded)`, all.filter(k => !bare.includes(k)).map(k => k + ': ' + out[k]))
      check(Object.keys(out).filter(injected).every(k => out[k] === GOOD), 'control: srcdoc, blob and same-site frames still have the injected copies')
    }
    await done(p)
  }

  /* ---- a write that opens a loaded document again, and document.open(): the listeners come back before the markup is parsed ---- */
  const REOPEN = PAGE(`<script>
  window.addEventListener('load', function () { setTimeout(function () {
    var f = document.createElement('iframe'); document.body.appendChild(f)
    f.contentDocument.write('<iframe></iframe><script>parent.__a = parent.probe(frames[0])<\\/script>')
    var g = document.createElement('iframe'); document.body.appendChild(g); var gd = g.contentDocument
    gd.open(); gd.write('<iframe></iframe><script>parent.__b = parent.probe(frames[0])<\\/script>'); gd.close()
    document.write('<body><iframe></iframe><script>window.__c = probe(frames[0])<\\/script></body>')
    window.__done = 1
  }, 50) })
  </script>`)
  const keys = { __a: 'write to a loaded empty frame (it is opened again)', __b: 'document.open() then write, in an empty frame', __c: 'write to this page after it loaded (it is opened again)' }
  for (const without of [null, 'rehook', 'preopen']) {
    const p = await realmPage(browser, REOPEN, without)
    await p.waitForFunction(() => window.__done === 1, null, { timeout: 5000 })
    const got = await p.evaluate(() => ({ __a: window.__a, __b: window.__b, __c: window.__c }))
    if (!without) for (const k of Object.keys(keys)) check(got[k] === GOOD, keys[k] + ', the frame read by a script of the same write: ' + got[k])
    else if (without === 'rehook') check(got.__b !== GOOD, 'control, no listeners back after document.open(): open again (the open before a write needs them too)', got)
    else check(got.__a !== GOOD && got.__c !== GOOD && got.__b === GOOD, 'control, no open before a write to a loaded document: those cases are open again', got)
    await done(p)
  }

  /* ---- pop-ups (a tap: the tap guard lets one window.open through per tap) ---- */
  const POP = PAGE(`<button id=b style="position:fixed;left:0;top:0;width:100%;height:120px">open</button><script>
  document.getElementById('b').addEventListener('click', function () {
    var w = window.open('', '_blank'); var out = window.__pop = {}; out['pop-up'] = probe(w)
    var pf = w.document.createElement('iframe'); w.document.body.appendChild(pf); out['a frame in a pop-up'] = probe(w[0])
    var pg = document.createElement('iframe'); pg.name = 'x'; w.document.body.appendChild(pg); out['a frame put in the pop-up by this page'] = probe(w[1])
    setTimeout(function () { out['pop-up, later'] = probe(w) }, 300)
  })
  </script>`)
  for (const without of [null, 'cover']) {
    const p = await realmPage(browser, POP, without)
    await tapAt(p, 200, 60, 800)
    const out = await p.evaluate(() => window.__pop)
    if (!out) check(false, 'the pop-up opened', p.opened)
    else if (!without) for (const [k, v] of Object.entries(out)) check(v === GOOD, 'reached ' + k + ': ' + v)
    else check(Object.values(out).every(v => v === BARE), 'control, the block taken out: the pop-up and its frames have neither guard', out)
    await done(p)
  }

  /* ---- a page that changed its built-ins: the guards run none of them while they cover a window ---- */
  {
    const p = await realmPage(browser, TAMPER)
    const out = JSON.parse(await p.evaluate('window.measured()'))
    for (const [k, v] of Object.entries(out)) check(v === '0 ' + GOOD, 'tampered built-ins (Function.prototype call/apply/bind, Array, Reflect, Object, WeakMap/Set, listeners, MutationObserver, RegExp, querySelector, Proxy, window.length, getters on Object.prototype and Array indexes): ' + k + ' covered, no page function ran: ' + v)
    await done(p)
  }

  /* ---- tap guard: the other windows of the origin, for a tap on a ghost ---- */
  // (a link of this page clicked by another window's click() fires its click event here: this document's own listener stops it, with or without the block;
  //  so the click() cases click a link of the other window's document, where no listener of this guard is)
  const linkIn = (d) => `var d = ${d}; var a = d.createElement('a'); a.href = '${AD}&script'; a.target = '_blank'; d.body.appendChild(a)`
  const MORE = {
    'an empty frame\'s click()': `document.addEventListener('click', function () { ${linkIn('e.contentDocument')}; e.contentWindow.HTMLElement.prototype.click.call(a) }, true)`,
    'a same-site frame\'s click()': `document.addEventListener('click', function () { ${linkIn('s.contentDocument')}; s.contentWindow.HTMLElement.prototype.click.call(a) }, true)`,
    'an empty frame\'s window.open()': `document.addEventListener('click', function () { window.__r = String(e.contentWindow.open('${AD}&script')) }, true)`,
    'an empty frame\'s form.submit()': `</script><form id=fm action="${AD}&script" target=_blank method=post></form><script>document.addEventListener('click', function () { e.contentWindow.HTMLFormElement.prototype.submit.call(document.getElementById('fm')) }, true)`
  }
  for (const [name, js] of Object.entries(MORE)) {
    for (const without of [null, 'cover']) {
      const p = await realmPage(browser, GHOST(`<script>var e = document.getElementById('e'); var s = document.getElementById('s'); ${js}</script>`), without)
      await p.waitForFunction(() => { try { return document.getElementById('s').contentDocument.readyState === 'complete' } catch (x) { return false } }, null, { timeout: 5000 })
      await tapAt(p, 200, 500, 800)
      const st = await tapState(p)
      const scripted = p.opened.filter(u => u.includes('&script'))
      // (window.open: the frame's own activation is asked first; whether a tap on the page counts for it is the engine's business)
      const told = st.notices.includes(AD + '&script') || (/open/.test(name) && st.r === 'null')
      if (!without) check(p.opened.length === 0 && told, `a tap on a ghost, then ${name} on a link / form: blocked` + (/open/.test(name) ? '' : ', the app told'), { opened: p.opened, notices: st.notices, r: st.r })
      else check(scripted.length === 1, `control, the block taken out: ${name} gets through`, p.opened)
      await done(p)
    }
  }
  { // no tap at all: an empty frame's window.open()
    for (const without of [null, 'cover']) {
      const p = await realmPage(browser, GHOST(`<script>setTimeout(function () { window.__r = String(document.getElementById('e').contentWindow.open('${AD}&notap')) }, 200)</script>`), without)
      await p.waitForTimeout(800)
      const r = await p.evaluate(() => window.__r)
      if (!without) check(r === 'null' && p.opened.length === 0, 'an empty frame\'s window.open() without a tap: null, nothing opens', { r, opened: p.opened })
      else check(p.opened.length === 1, 'control: it opens', p.opened)
      await done(p)
    }
  }
  { // the ghost link itself made by another window of the origin: it is not an instance of this window's Element (instanceof missed it)
    const p = await realmPage(browser, GHOST(`<script>var a = document.getElementById('e').contentDocument.createElement('a'); a.href = '${AD}&foreign'; a.target = '_blank';
      a.setAttribute('style', 'position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647;opacity:0'); document.body.appendChild(a)</script>`, true))
    await tapAt(p, 200, 500, 800)
    const st = await tapState(p)
    check(p.opened.length === 0 && st.notices.includes(AD + '&foreign'), 'a ghost link made by an empty frame\'s document: found and blocked like one of this page', { opened: p.opened, notices: st.notices })
    await done(p)
  }
  { // document.open() / a write after load replace the page: the tap guard's listeners must come back
    const REPLACED = (how) => PAGE(`<script>window.addEventListener('load', function () { setTimeout(function () {
      var html = '<video style="display:block;width:360px;height:200px;margin:0 20px;background:#222"></video><a target=_blank href="${AD}&reopened" style="position:fixed;left:0;top:0;width:100%;height:100%;z-index:2147483647;opacity:0"></a>'
      ${how}; window.__done = 1 }, 50) })</script>`)
    for (const [name, how] of [['document.open() + write', 'document.open(); document.write(html); document.close()'], ['a write after load', 'document.write(html); document.close()']]) {
      for (const without of [null, 'relisten']) {
        const p = await realmPage(browser, REPLACED(how), without)
        await p.waitForFunction(() => window.__done === 1, null, { timeout: 5000 })
        await tapAt(p, 200, 500, 800)
        const won = p.opened.some(u => u.includes('&reopened'))
        if (!without) check(!won, `the page replaced by ${name}, then a tap on a ghost: blocked`, p.opened)
        else check(won, `control, listeners not put back: the ghost wins after ${name}`, p.opened)
        await done(p)
      }
    }
  }
})
