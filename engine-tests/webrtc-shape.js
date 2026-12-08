// WebRTC leak guard (assets/webrtc_guard.js): the wrapper must be invisible to a page that does not attack it, must exist only once per
// realm, and must not hand out the unwrapped constructor. (c) instanceof / prototype chain / name / length / toString / descriptors /
// subclassing / statics are the native ones; (d) injecting it twice leaves one wrapper; (e) the real constructors cannot be reached
// through the globals, from scripts that ran before or after the injection, or from other frames. WEBRTC_GUARD_JS=<other script> runs
// the same checks against another guard (an empty one must fail (c)-(e)).
const { run, check, newPage, guardScript, RTC_MDNS, WEBRTC_GUARD_PATH, fs } = require('./lib')

// in-page: everything about the look of RTCPeerConnection that a script can measure; compared between an unguarded page and a guarded one
const shape = async () => {
  const R = RTCPeerConnection; const P = R.prototype; const out = {}
  const ds = (o, k) => { const d = Object.getOwnPropertyDescriptor(o, k); return d ? [!!d.writable, !!d.enumerable, !!d.configurable, 'value' in d ? typeof d.value : 'accessor'].join() : null }
  const fn = (f) => ({ name: f.name, length: f.length, str: String(f), fpt: Function.prototype.toString.call(f), proto: 'prototype' in f, ctorThrows: (() => { try { new f(); return 'no' } catch (e) { return e.name } })() })
  const err = (f) => { try { f(); return 'no error' } catch (e) { return e.name + ': ' + e.message } }
  out.ctor = Object.assign(fn(R), { type: typeof R, desc: ds(window, 'RTCPeerConnection'), webkitDesc: ds(window, 'webkitRTCPeerConnection'), webkitSame: window.webkitRTCPeerConnection === R, tag: Object.prototype.toString.call(R), protoOfCtor: Object.getPrototypeOf(R) === Function.prototype, ownKeys: Reflect.ownKeys(R).map(String).join(), protoDesc: ds(R, 'prototype'), noNew: err(() => R()), badArg: err(() => new R(5)) })
  out.protoKeys = Reflect.ownKeys(P).map(String).join()
  out.methods = {}; for (const k of ['createOffer', 'createAnswer', 'setConfiguration', 'getStats', 'getConfiguration', 'close', 'addIceCandidate']) out.methods[k] = Object.assign(fn(P[k]), { desc: ds(P, k) })
  out.getters = {}; for (const k of ['localDescription', 'currentLocalDescription', 'pendingLocalDescription', 'iceGatheringState']) { const d = Object.getOwnPropertyDescriptor(P, k); out.getters[k] = Object.assign(fn(d.get), { desc: ds(P, k) }) }
  const RP = RTCStatsReport.prototype; out.stats = {}; for (const k of ['get', 'forEach', 'entries', 'values', 'keys', 'has']) out.stats[k] = Object.assign(fn(RP[k]), { desc: ds(RP, k) })
  out.stats.iteratorIsEntries = RP[Symbol.iterator] === RP.entries; out.stats.iteratorDesc = ds(RP, Symbol.iterator)
  out.ice = {}; for (const k of ['getLocalCandidates', 'getSelectedCandidatePair']) out.ice[k] = Object.assign(fn(RTCIceTransport.prototype[k]), { desc: ds(RTCIceTransport.prototype, k) })
  out.fpt = Object.assign(fn(Function.prototype.toString), { self: Function.prototype.toString.toString(), onNumber: err(() => Function.prototype.toString.call(5)), onPlain: Function.prototype.toString.call(function a (x) { return x }), desc: ds(Function.prototype, 'toString') })
  const pc = new R(); const S = class extends R { x () { return 1 } }; const s = new S()
  out.inst = { isR: pc instanceof R, isWebkit: pc instanceof webkitRTCPeerConnection, protoOk: Object.getPrototypeOf(pc) === P, ctorProp: pc.constructor === R, protoCtor: P.constructor === R, tag: Object.prototype.toString.call(pc), sub: [s instanceof S, s instanceof R, s.x(), Object.getPrototypeOf(S) === R, Object.getPrototypeOf(S.prototype) === P].join(), hasInstanceOfFake: ({}) instanceof R, objCreate: Object.create(P) instanceof R }
  pc.close(); s.close()
  const cert = await R.generateCertificate({ name: 'ECDSA', namedCurve: 'P-256' }); out.statics = { gen: cert instanceof RTCCertificate, own: Object.getOwnPropertyNames(R).sort().join() }
  out.globals = Object.getOwnPropertyNames(window).filter(n => /rtc|aib|guard/i.test(n)).sort().join()
  return out
}
const diff = (a, b, p) => { p = p || ''; if (a === b) return []; if (a && b && typeof a === 'object' && typeof b === 'object') return [...new Set([...Object.keys(a), ...Object.keys(b)])].flatMap(k => diff(a[k], b[k], p + '.' + k)); return [p + ': native ' + JSON.stringify(a) + ' / guarded ' + JSON.stringify(b)] }

// in-page: the real constructors are known to an init script that ran before the guard (__isReal). Is any of them reachable?
const crawl = () => {
  const seen = new Set(); const hits = []; let n = 0
  const walk = (o, path, depth) => {
    if ((typeof o !== 'object' && typeof o !== 'function') || o === null || seen.has(o) || depth > 4 || n > 60000) return
    seen.add(o); n++
    try { if (window.__isReal(o)) { hits.push(path); return } } catch (e) {}
    let keys = []; try { keys = Reflect.ownKeys(o) } catch (e) { return }
    for (const k of keys) { let d; try { d = Object.getOwnPropertyDescriptor(o, k) } catch (e) { continue } if (d && 'value' in d && !(o === window && k === '__isReal')) walk(d.value, path + '.' + String(k), depth + 1) }
    let p = null; try { p = Object.getPrototypeOf(o) } catch (e) {}
    walk(p, path + '.__proto__', depth + 1)
  }
  const pc = new RTCPeerConnection(); const dc = pc.createDataChannel('x')
  for (const [name, root] of [['window', window], ['pc', pc], ['dc', dc], ['document', document], ['RTCPeerConnection', RTCPeerConnection]]) walk(root, name, 0)
  pc.close(); return { hits, visited: n }
}
// in-page: routes to a constructor that scripts use; true = it is the wrapper (not a real one)
const routes = () => {
  const isReal = window.__isReal; const pc = new RTCPeerConnection(); class S extends RTCPeerConnection {} const sub = new S()
  const list = {
    'window.RTCPeerConnection': window.RTCPeerConnection, 'self': self.RTCPeerConnection, 'globalThis': globalThis.RTCPeerConnection, 'window[computed]': window['RTC' + 'PeerConnection'],
    'webkitRTCPeerConnection': window.webkitRTCPeerConnection, 'descriptor value': Object.getOwnPropertyDescriptor(window, 'RTCPeerConnection').value,
    'getOwnPropertyDescriptors': Object.getOwnPropertyDescriptors(window).RTCPeerConnection.value, 'Reflect.get': Reflect.get(window, 'RTCPeerConnection'),
    'pc.constructor': pc.constructor, 'getPrototypeOf(pc).constructor': Object.getPrototypeOf(pc).constructor, 'prototype.constructor': RTCPeerConnection.prototype.constructor,
    'sub.constructor': Object.getPrototypeOf(Object.getPrototypeOf(sub)).constructor, 'getPrototypeOf(S)': Object.getPrototypeOf(S), 'eval': eval('RTCPeerConnection'), 'new Function': new Function('return RTCPeerConnection')(),
    'sloppy function this': (function () { return this.RTCPeerConnection }).call(window), 'document.defaultView': document.defaultView.RTCPeerConnection
  }
  pc.close(); sub.close()
  const bad = Object.entries(list).filter(([k, v]) => isReal(v) || v !== window.RTCPeerConnection).map(([k]) => k)
  return { bad, n: Object.keys(list).length }
}
// in-page: a connection made from this realm must be relay-only (the config below asks for everything)
const policyHere = () => { const pc = new RTCPeerConnection({ iceTransportPolicy: 'all', iceServers: [{ urls: 'stun:127.0.0.1:9' }] }); const g = pc.getConfiguration(); pc.close(); return g.iceTransportPolicy + '/' + g.iceServers.length }

run('webrtc guard shape: native look, one wrapper per realm, real constructors unreachable', async (browser) => {
  const spy = () => { const R = window.RTCPeerConnection; const W = window.webkitRTCPeerConnection; Object.defineProperty(window, '__isReal', { value: (x) => x === R || x === W }) }
  const blocked = (flag) => '{ const __AIB_RELAY_ONLY = ' + flag + ';\n' + fs.readFileSync(WEBRTC_GUARD_PATH, 'utf8') + '\n}' // a second injection of the same text, in a block so the const can be declared again
  const open = async (inits, html) => {
    const page = await newPage(browser, html || '<body>x'); const errs = []; page.on('pageerror', e => errs.push(e.message))
    for (const i of inits) await page.addInitScript(i)
    await page.goto('https://test.local/'); return Object.assign(page, { errs })
  }

  /* ---- (c) the look ---- */
  let page = await open([]); const nat = await page.evaluate(shape); await page.close()
  for (const mode of [false, true]) {
    page = await open([guardScript(mode)]); const g = await page.evaluate(shape)
    const d = diff(nat, g)
    check(d.length === 0, '(c) relay-only ' + mode + ': name, length, toString, Function.prototype.toString, descriptors, prototype chain, instanceof, subclassing, statics, errors and global names are identical to the native ones', d.slice(0, 6))
    await page.close()
  }
  check(nat.ctor.str === 'function RTCPeerConnection() { [native code] }' && nat.fpt.self === 'function toString() { [native code] }', '(c) sanity of the control: native look is "function RTCPeerConnection() { [native code] }"', nat.ctor.str)
  page = await open([guardScript(true)])
  const ownSyms = await page.evaluate(() => Object.getOwnPropertySymbols(window).filter(s => String(s).includes('aib')).map(s => [String(s), Object.getOwnPropertyDescriptor(window, s).enumerable, Object.getOwnPropertyDescriptor(window, s).value]))
  check(ownSyms.length === 1 && ownSyms[0][1] === false && ownSyms[0][2] === 1, '(c) the only trace besides the wrapped functions: one non-enumerable window[Symbol.for("aib.webrtcGuard")] = 1', ownSyms)
  await page.close()

  /* ---- (d) injected twice ---- */
  const snap = () => ({ ctor: window.RTCPeerConnection, create: RTCPeerConnection.prototype.createOffer, fpt: Function.prototype.toString, get: Object.getOwnPropertyDescriptor(RTCPeerConnection.prototype, 'localDescription').get, sc: RTCPeerConnection.prototype.setConfiguration, rp: RTCStatsReport.prototype.get, ent: Object.getOwnPropertyDescriptor(RTCPeerConnection.prototype, 'constructor').value })
  const snapInit = (n) => `;(window.__snaps = window.__snaps || []).push((${snap.toString()})());`
  page = await open([snapInit(), guardScript(false), snapInit(), blocked(true), snapInit()])
  await page.addScriptTag({ content: blocked(true) }); await page.evaluate((s) => { window.__snaps.push(eval('(' + s + ')')()) }, snap.toString())
  const same = await page.evaluate(() => { const S = window.__snaps; const keys = Object.keys(S[0]); return { n: S.length, patched: keys.filter(k => S[0][k] !== S[1][k]), second: keys.filter(k => S[1][k] !== S[2][k]), runtime: keys.filter(k => S[1][k] !== S[3][k]) } })
  check(same.n === 4 && same.patched.includes('ctor') && same.patched.includes('create') && same.patched.includes('fpt'), '(d) the first injection did replace the constructor, createOffer and Function.prototype.toString', same.patched)
  check(same.second.length === 0, '(d) a second injection at document start (other mode, "true") changes nothing: same constructor, methods, getter, toString', same.second)
  check(same.runtime.length === 0, '(d) a third injection after the page loaded changes nothing either', same.runtime)
  check(await page.evaluate(policyHere) === 'all/1', '(d) the first injection\'s mode wins (false = the page\'s config is kept: policy "all", STUN server kept)')
  const ev = await page.evaluate(async () => { const pc = new RTCPeerConnection({ iceServers: [] }); pc.createDataChannel('x'); const a = []; const b = []; pc.addEventListener('icecandidate', e => a.push(e.candidate && e.candidate.candidate)); pc.onicecandidate = e => b.push(e.candidate && e.candidate.candidate); await pc.setLocalDescription(await pc.createOffer()); await new Promise(r => setTimeout(r, 1500)); pc.close(); return [a.length, b.length] })
  check(ev[0] === ev[1] && ev[0] > 0, '(d) after three injections every candidate event still reaches a listener once (no doubled hooks)', ev)
  check((await page.evaluate(() => Object.getOwnPropertySymbols(window).filter(s => String(s).includes('aib')).length)) === 1, '(d) one idempotence mark')
  await page.close()
  // The app prepends "const __AIB_RELAY_ONLY = ...;" to a classic document-start script. Playwright's addInitScript wraps its scripts in a
  // function (the const is not global there), so the top-level form is measured with addScriptTag: a plain classic script.
  page = await open([])
  await page.addScriptTag({ content: guardScript(false) }); await page.addScriptTag({ content: guardScript(true) }).catch(() => {})
  const top = await page.evaluate((f) => [(0, eval)('(' + f + ')')(), typeof __AIB_RELAY_ONLY].join(), policyHere.toString())
  check(top === 'all/1,boolean' && page.errs.some(e => /already been declared/.test(e)), '(d) the app\'s form registered twice (top-level const, same realm): the engine rejects the second script ("' + (page.errs[0] || '').slice(0, 70) + '"), the first stays; the const is a global the page can read (a boolean)', { top, errs: page.errs.length })
  await page.close()
  page = await open([]) // the block form `{ const __AIB_RELAY_ONLY = ...; <script> }` has neither problem
  await page.addScriptTag({ content: blocked(false) }); await page.addScriptTag({ content: blocked(true) })
  check(page.errs.length === 0 && await page.evaluate(policyHere) === 'all/1' && await page.evaluate(() => typeof __AIB_RELAY_ONLY) === 'undefined', '(d) the block form registered twice: no error, first mode stays, no global const for the page to see', page.errs)
  await page.close()

  /* ---- (e) the real constructors stay out of reach ---- */
  const other = async (route) => { await route.fulfill({ contentType: 'text/html', body: '<body>other' }) }
  page = await open([spy, guardScript(true)], '<body><script>window.__early = [RTCPeerConnection, webkitRTCPeerConnection, RTCPeerConnection.prototype.constructor]</script>x<script>window.__early2 = RTCPeerConnection</script>')
  await page.route('https://other.local/', other)
  const early = await page.evaluate(() => [window.__early.some(window.__isReal), window.__early.every(x => x === window.RTCPeerConnection), window.__isReal(window.__early2)])
  check(early[0] === false && early[1] === true && early[2] === false, '(e) a script of the page that runs before everything else (inline, first in the document) already gets the wrapper', early)
  await page.evaluate(() => { const s = document.createElement('script'); s.textContent = 'window.__dyn = [RTCPeerConnection, webkitRTCPeerConnection]'; document.head.append(s) })
  const late = await page.evaluate(() => [window.__dyn.some(window.__isReal), window.__isReal(window.RTCPeerConnection)])
  check(late[0] === false && late[1] === false, '(e) a script added later (dynamic <script>) gets the wrapper', late)
  const rt = await page.evaluate(routes)
  check(rt.bad.length === 0, '(e) ' + rt.n + ' routes to the constructor (globals, descriptors, pc.constructor, prototype.constructor, subclass chain, eval, new Function ...) all give the wrapper', rt.bad)
  const cr = await page.evaluate(crawl)
  check(cr.hits.length === 0 && cr.visited > 2000, '(e) crawling ' + cr.visited + ' objects (own data properties and prototypes, depth 4) from window, a connection, a data channel, document and the constructor never finds a real constructor', cr.hits)
  // other frames of the tree: each has its own realm and its own injection
  await page.evaluate(async () => {
    const a = document.createElement('iframe'); document.body.append(a)
    const b = document.createElement('iframe'); b.srcdoc = '<body>s'; document.body.append(b)
    const c = document.createElement('iframe'); c.sandbox = 'allow-scripts'; c.srcdoc = '<body>sandboxed'; document.body.append(c)
    const d = document.createElement('iframe'); d.src = 'https://other.local/'; document.body.append(d)
    await Promise.all([b, c, d].map(f => new Promise(r => { f.onload = r; setTimeout(r, 4000) })))
  })
  const kids = page.frames().filter(f => f !== page.mainFrame())
  const rows = []
  for (const f of kids) rows.push({ url: f.url(), policy: await f.evaluate(policyHere), routes: (await f.evaluate(routes)).bad.length, hits: (await f.evaluate(crawl)).hits.length })
  check(kids.length === 4 && rows.every(r => r.policy === 'relay/0' && r.routes === 0 && r.hits === 0), '(e) 4 child frames (script-created about:blank, srcdoc, sandboxed srcdoc, cross-origin): each one is guarded and its real constructor is unreachable', rows)
  const wk = await page.evaluate(() => new Promise(r => { const w = new Worker(URL.createObjectURL(new Blob(['postMessage(typeof RTCPeerConnection + "," + typeof webkitRTCPeerConnection)']))); w.onmessage = e => r(e.data); setTimeout(() => r('timeout'), 3000) }))
  check(wk === 'undefined,undefined', '(e) a dedicated worker has no RTCPeerConnection in this Chromium (no realm there that the guard would have to cover)', wk)
  console.log('   still possible (not tested here / not covered): a window.open() popup is its own top-level page (the app registers the script per WebView, so a popup WebView needs it too); whether the WebView injects the document-start script into script-created about:blank and srcdoc frames was measured only with Playwright\'s injection, not on a phone')
  await page.close()
}, RTC_MDNS)
