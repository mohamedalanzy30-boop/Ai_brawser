// Plan 5.9, the bridge's secret and a window the page reached first. A frame starts with an empty document of its parent's
// origin, and the parent can reach that window at once. When the frame's first page is of the same origin (its address given
// before it was put in the page, srcdoc, a blob: of the page), Chromium keeps that window object for the page, with whatever the
// parent put there, and WebView runs the app's scripts in the new document (every document that begins to load): they would take
// the parent's Reflect.apply, or its bridge, at document start. Here the page does that to four frames; the app's scripts run in
// each as WebView runs them (Playwright does not inject in a kept window: the test does), the frames are touched, their films
// play and their links are tapped, and the page's hooks never see the secret: the app writes an expression in its place that
// gives it only to a window no page reached first (NONCE_JS in MainActivity). The calls still reach the bridge, without it (the
// app ignores those). A player on another site and the top page still send it. The trade-offs, as documented: a frame of the
// page's own site, kept or not, and one whose page is hidden from it (referrerpolicy=no-referrer), get no secret.
const { run, check, ENGINE, TAPGUARD_PATH, fixture, serveMedia, fs, path, nonceJs, appSnippet, withSecret } = require('./lib')

const SECRET = 'bridge-secret-5f0c2a9e'
const APP = 'window.__minCfg0 = { enabled: true, video: false, gestures: true, autoNative: true, images: false, neural: false };\n' +
  withSecret(ENGINE, SECRET) + '\n;' + appSnippet('PULL_JS', SECRET) + '\n;' + appSnippet('SHARE_JS', SECRET) + '\n;' +
  withSecret(fs.readFileSync(TAPGUARD_PATH, 'utf8').replace('true /*AIB_POPUPS*/', 'true'), SECRET)
const asWebView = (src) => `if (document.URL !== 'about:blank') {\n${src}\n}` // WebView injects nothing in a frame's first, empty document
const NAMES = ['openNative', 'autoNative', 'canNative', 'playing', 'position', 'brightness', 'volume', 'pip', 'webgpu', 'pullOk', 'share', 'tapBlocked', 'tapForm', 'tapLink']

/** the app's bridge, in every window (the empty first one too, as WebView's): records each call, running no page-replaceable code */
function standIn (names) {
  const log = []; const def = Object.defineProperty
  const ret = { __proto__: null, canNative: true, autoNative: false, brightness: 0.5, volume: 0.5 }
  const B = {}
  for (const k of names) B[k] = (...a) => { def(log, log.length, { __proto__: null, value: [k, a], writable: true, enumerable: true, configurable: true }); return ret[k] }
  window.AIBNative = B
  def(window, '__bridgeLog', { __proto__: null, value: log })
}

/** a page with a film and a link that stays in the page (its media from its own site; [more] after them) */
const PLAYER = (site, more) => '<meta name=viewport content="width=device-width"><body style="margin:0;background:#eee">' +
  '<video id=v loop playsinline muted src="' + site + '/media/long.webm" style="display:block;width:400px;height:150px;background:#222"></video>' +
  '<a id=l href="' + site + '/x" onclick="return false" style="display:block;height:60px;font:24px/60px sans-serif">a link</a>' + (more || '') + '</body>'
const FRAME_CSS = 'display:block;width:400px;height:220px;border:0'
// a player another site shows in a sandboxed frame (its page has no origin of its own: "null" to a frame inside it)
const OUTER = PLAYER('https://player.example', '<iframe name=inner src="https://other.example/embed" style="' + FRAME_CSS + '"></iframe>')

/** the top page: it reaches four frames while they are empty and puts its own Reflect.apply (or its own bridge) in their windows */
function attacker (page, css, names) {
  const RA = Reflect.apply; const push = Array.prototype.push; const join = Array.prototype.join; const S = String
  const seen = []
  window.__seen = () => RA(join, seen, ['\n'])
  const note = (where, args) => { try { let s = ''; for (let i = 0; i < args.length; i++) s += ' ' + S(args[i]); RA(push, seen, [where + ':' + s]) } catch (e) { } }
  const poison = (w, how) => {
    if (how === 'apply') { const ra = w.Reflect.apply; w.Reflect.apply = function (f, t, a) { note('apply', a); return ra(f, t, a) } }
    else { const B = {}; for (const k of names) B[k] = function () { note('bridge.' + k, arguments); return k === 'canNative' }; w.AIBNative = B }
    w.__first = 1 // (still there in the frame's page when the window was kept for it)
  }
  const frame = (id, how, setup) => {
    const f = document.createElement('iframe'); f.id = id; f.name = id; f.style.cssText = css
    setup(f); document.body.appendChild(f); if (how) poison(f.contentWindow, how)
    return f
  }
  frame('kept', 'apply', (f) => { f.src = '/same' }) // its address given before it is put in the page
  frame('keptb', 'bridge', (f) => { f.src = '/same' }) // the same, with the page's own bridge (a WebView that would not put its own back)
  frame('srcdoc', 'apply', (f) => { f.srcdoc = page })
  frame('blob', 'apply', (f) => { f.src = URL.createObjectURL(new Blob([page], { type: 'text/html' })) })
  // shown empty first, then sent to a page of this site: a new window object (realms.js); the page reached the empty one
  const fresh = frame('fresh', 'apply', () => {}); fresh.src = '/same'
}
const TOP = '<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0">' +
  '<p id=top style="height:60px;margin:0;font:20px/60px sans-serif">news</p>' +
  '<iframe id=player name=player src="https://player.example/embed" style="' + FRAME_CSS + '"></iframe>' +
  '<iframe id=hidden name=hidden src="https://player.example/embed" referrerpolicy=no-referrer style="' + FRAME_CSS + '"></iframe>' +
  '<iframe id=outer name=outer sandbox=allow-scripts src="https://player.example/outer" style="display:block;width:400px;height:440px;border:0"></iframe>' +
  '<script>(' + attacker + ')(' + JSON.stringify(PLAYER('https://test.local')) + ', ' + JSON.stringify(FRAME_CSS) + ', ' + JSON.stringify(NAMES) + ')</script></body>'

run('bridge-kept: a frame whose window the page reached first never gets the secret; another site\'s player and the top page do', async (browser) => {
  // the expression: the secret once, and nothing read that a page could have replaced first (only window, top and location)
  const expr = nonceJs(SECRET)
  const words = new Set(expr.replace(/'[^']*'/g, '').match(/[A-Za-z_$][\w$]*/g))
  const allowed = new Set(['function', 'w', 'l', 'try', 'var', 't', 'top', 'p', 'ancestorOrigins', 'return', 'typeof', 'protocol', 'origin', 'catch', 'e', 'window', 'location'])
  check(expr.split(SECRET).length === 2 && [...words].every(x => allowed.has(x)), 'the app writes the secret once, behind a test that reads only window, top and location', { extra: [...words].filter(x => !allowed.has(x)) })
  check(APP.split(SECRET).length === 5, 'the engine, the pull and share snippets and the click guard each take it through that expression')

  const ctx = await browser.newContext({ viewport: { width: 400, height: 2100 }, hasTouch: true, isMobile: true })
  await ctx.route('https://test.local/', r => r.fulfill({ contentType: 'text/html', body: TOP }))
  await ctx.route('https://test.local/same', r => r.fulfill({ contentType: 'text/html', body: PLAYER('https://test.local') }))
  await ctx.route('https://player.example/embed', r => r.fulfill({ contentType: 'text/html', body: PLAYER('https://player.example') }))
  await ctx.route('https://player.example/outer', r => r.fulfill({ contentType: 'text/html', body: OUTER }))
  await ctx.route('https://other.example/embed', r => r.fulfill({ contentType: 'text/html', body: PLAYER('https://other.example') }))
  for (const site of ['https://test.local', 'https://player.example', 'https://other.example']) await ctx.route(site + '/media/*', r => serveMedia(r, fixture(path.basename(new URL(r.request().url()).pathname))))
  await ctx.addInitScript(standIn, NAMES)
  await ctx.addInitScript({ content: asWebView(APP) })
  const page = await ctx.newPage(); const errs = []
  page.on('pageerror', e => errs.push(e.message))
  await page.goto('https://test.local/')
  const IDS = ['kept', 'keptb', 'srcdoc', 'blob', 'fresh', 'player', 'hidden', 'outer', 'inner']
  const fr = {}
  for (const id of IDS) {
    for (let i = 0; i < 50 && !fr[id]; i++) { const f = page.frame({ name: id }); if (f && await f.evaluate(() => !!document.getElementById('v')).catch(() => false)) fr[id] = f; else await page.waitForTimeout(100) }
  }
  check(IDS.every(id => fr[id]), 'every frame shows its page', IDS.filter(id => !fr[id]))

  const kept = await page.evaluate(() => ['kept', 'keptb', 'srcdoc', 'blob', 'fresh'].map(id => document.getElementById(id).contentWindow.__first === 1).join())
  check(kept === 'true,true,true,true,false', 'the windows the page reached first were kept for the frames\' pages (address given first, srcdoc, blob:); the frame shown empty first got a new one', kept)
  // what WebView does then: the app's scripts in each new document of a kept window (Playwright's own injection does not run there)
  const ranBefore = []
  for (const id of ['kept', 'keptb', 'srcdoc', 'blob']) {
    if (await fr[id].evaluate(() => window.__aibPull === 1)) ranBefore.push(id)
    else await fr[id].addScriptTag({ content: APP })
  }
  check(ranBefore.length === 0, 'the app\'s scripts did not run there before the test ran them (a kept window)', ranBefore)
  // (they ran after the page had loaded: its film comes again, as a film a page adds, for the engine to see it)
  for (const id of ['kept', 'keptb', 'srcdoc', 'blob']) await fr[id].evaluate(() => { const v = document.getElementById('v'); const c = v.cloneNode(true); v.replaceWith(c) })

  // a touch on each frame's link (the pull snippet, the click guard's report of the link under the finger), and each film plays
  for (const id of IDS) {
    await fr[id].evaluate(() => document.getElementById('v').play().catch(() => {}))
    const box = id === 'inner' ? null : await (await page.$('#' + id)).boundingBox()
    if (box) await page.touchscreen.tap(box.x + 100, box.y + 180); await page.waitForTimeout(150)
    if (id === 'outer') { await page.touchscreen.tap(box.x + 100, box.y + 210 + 180); await page.waitForTimeout(150) } // the inner frame's link
  }
  const tb = await (await page.$('#top')).boundingBox()
  await page.touchscreen.tap(tb.x + 100, tb.y + 30)
  await page.waitForTimeout(3500)

  const logOf = async (id) => id === 'top' ? page.evaluate(() => JSON.parse(JSON.stringify(window.__bridgeLog))) : fr[id].evaluate(() => JSON.parse(JSON.stringify(window.__bridgeLog || [])))
  const sent = (log) => [...new Set(log.map(([k, a]) => k + '=' + (a[a.length - 1] === SECRET ? 'secret' : JSON.stringify(a[a.length - 1]))))].sort().join(' ')
  const logs = {}; for (const id of ['top', ...IDS]) logs[id] = await logOf(id)
  const seen = await page.evaluate(() => window.__seen())
  const at = seen.indexOf(SECRET)
  check(at < 0, 'the page\'s hooks in the four windows it reached first never saw the secret', at < 0 ? { hooks: seen.split('\n').length } : '…' + seen.slice(Math.max(0, at - 200), at + 40) + '…')
  check(/^apply:/m.test(seen) && /^bridge\.(pullOk|tapLink|playing)/m.test(seen), 'and they ran: the app\'s scripts there called through the page\'s Reflect.apply and its bridge', seen.split('\n').slice(0, 4))
  for (const id of ['kept', 'srcdoc', 'blob', 'fresh']) {
    const log = logs[id]
    check(log.length > 0 && log.every(([, a]) => a[a.length - 1] === ''), id + ': the calls reach the bridge without the secret (the app ignores them)', sent(log))
  }
  const fake = seen.split('\n').filter(l => l.startsWith('bridge.'))
  check(fake.length > 0 && fake.every(l => l.endsWith(' ')), 'keptb: the page\'s own bridge got the calls, each with an empty last argument', fake.slice(0, 4))
  const player = logs.player
  check(['pullOk', 'tapLink'].every(k => player.some(([n, a]) => n === k && a[a.length - 1] === SECRET)) && player.every(([, a]) => a[a.length - 1] === SECRET),
    'a player on another site sends the secret with every call (its window was new)', sent(player))
  // referrerpolicy=no-referrer: the HTML standard would show the frame "null" for its page (Chromium shows the origin), and "null" gets nothing
  const hiddenParent = await fr.hidden.evaluate(() => location.ancestorOrigins[0])
  const want = hiddenParent === 'null' ? '' : SECRET
  check(logs.hidden.length > 0 && logs.hidden.every(([, a]) => a[a.length - 1] === want),
    'a player on another site in a frame with referrerpolicy=no-referrer: ' + (want ? 'Chromium shows it the page\'s origin, so it sends the secret' : 'its page is "null" to it: no secret'), { parent: hiddenParent, calls: sent(logs.hidden) })
  check(logs.outer.length > 0 && logs.outer.every(([, a]) => a[a.length - 1] === SECRET), 'a player on another site in a sandboxed frame (no origin of its own) sends it: its window was new', sent(logs.outer))
  const innerParent = await fr.inner.evaluate(() => location.ancestorOrigins[0])
  check(innerParent === 'null' && logs.inner.length > 0 && logs.inner.every(([, a]) => a[a.length - 1] === ''),
    'a frame inside that sandboxed one, its page "null": no secret (the app cannot tell whose window it was), as documented', { parent: innerParent, calls: sent(logs.inner) })
  check(logs.top.some(([n, a]) => n === 'pullOk' && a[a.length - 1] === SECRET), 'the top page sends it (the pull report after a touch)', sent(logs.top))
  check(errs.length === 0, 'no page error', errs)
  await ctx.close()
})
