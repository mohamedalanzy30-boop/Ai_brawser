// WebRTC guard against a page that fights back: it changes its own built-ins (Array / String / RegExp / Object / Promise / Event ...
// prototypes, Symbol.iterator, accessors of the candidate and description classes) and hands over a config that answers differently the
// second time it is read (stateful toString / getter / iterator). The guard (assets/webrtc_guard.js) must show the same result as without
// the tampering: no STUN or UDP TURN datagram leaves, no raw local address is readable anywhere, relay candidates still arrive.
// Two kinds of check:
//   * INSTRUMENT: every method and accessor of the core prototypes is replaced, in the page, by a transparent wrapper that notes a call
//     whose CALLER is the guard (the guard script has sourceURL aib-guard.js). The guard may call nothing the page can replace: no hits.
//   * HOSTILE: the replacements lie (inject servers, swallow events, wrap the stats iterator's next) and the leak checks must still hold.
// Each check has an unguarded control, so a test that cannot see the leak fails too. WEBRTC_GUARD_JS=<other script> runs the same
// checks against another guard (the one before the rewrite fails here, which is how this file was validated).
const { run, check, newPage, guardScript, RTC_RAW, udpSink, tcpSink, turnServer, ipsIn } = require('./lib')

const SRC = '\n//# sourceURL=aib-guard.js'
const INSTRUMENT = `(() => {
  const ap = Reflect.apply, dp = Object.defineProperty, gd = Object.getOwnPropertyDescriptor, keys = Reflect.ownKeys, gpo = Object.getPrototypeOf
  const idx = Function.prototype.call.bind(String.prototype.indexOf), sl = Function.prototype.call.bind(String.prototype.slice), push = Function.prototype.call.bind(Array.prototype.push)
  const has = Function.prototype.call.bind(Object.prototype.hasOwnProperty)
  const hits = []; const seen = {}
  const note = (name) => {
    // stack: "Error", this function, the wrapper, then whoever called the wrapper (the line that must not be the guard)
    const s = new Error().stack; let p = 0; for (let i = 0; i < 3; i++) { p = idx(s, '\\n', p) + 1; if (p === 0) return }
    const e = idx(s, '\\n', p)
    if (idx(sl(s, p, e < 0 ? s.length : e), 'aib-guard.js') >= 0 && !has(seen, name)) { seen[name] = 1; push(hits, name) }
  }
  const wrap = (label, obj) => {
    if (!obj) return
    for (const k of keys(obj)) {
      const d = gd(obj, k); if (!d || !d.configurable) continue
      const name = label + '.' + (typeof k === 'symbol' ? k.toString() : k)
      try {
        if (typeof d.value === 'function' && k !== 'constructor') { const f = d.value; d.value = function () { note(name); return ap(f, this, arguments) }; dp(obj, k, d) }
        else if (d.get) { const g = d.get; d.get = function () { note(name); return ap(g, this, arguments) }; dp(obj, k, d) }
      } catch (e) {}
    }
  }
  const ip = gpo([][Symbol.iterator]())
  const targets = { 'Array.prototype': Array.prototype, Array, 'String.prototype': String.prototype, String, 'RegExp.prototype': RegExp.prototype, RegExp,
    'Object.prototype': Object.prototype, Object, 'Function.prototype': Function.prototype, 'Promise.prototype': Promise.prototype, Promise,
    'Map.prototype': Map.prototype, 'Set.prototype': Set.prototype, 'WeakMap.prototype': WeakMap.prototype, 'WeakSet.prototype': WeakSet.prototype,
    Symbol, 'Symbol.prototype': Symbol.prototype, Reflect, JSON, 'ArrayIterator.prototype': ip, 'Iterator.prototype': gpo(ip), 'Event.prototype': Event.prototype,
    'EventTarget.prototype': EventTarget.prototype, 'RTCPeerConnectionIceEvent.prototype': window.RTCPeerConnectionIceEvent && RTCPeerConnectionIceEvent.prototype,
    'RTCPeerConnectionIceErrorEvent.prototype': window.RTCPeerConnectionIceErrorEvent && RTCPeerConnectionIceErrorEvent.prototype,
    'RTCIceCandidate.prototype': window.RTCIceCandidate && RTCIceCandidate.prototype, 'RTCSessionDescription.prototype': window.RTCSessionDescription && RTCSessionDescription.prototype,
    'RTCStatsReport.prototype': window.RTCStatsReport && RTCStatsReport.prototype, 'RTCIceTransport.prototype': window.RTCIceTransport && RTCIceTransport.prototype }
  for (const n of keys(targets)) wrap(n, targets[n])
  window.__aibHits = () => hits.slice()
})()`

// in the page: one connection, then everything a script can read about it. o = { cfg | cfgExpr, reconf, pre, wait }; returns JSON text
async function flow (o) {
  if (o.pre) (0, eval)(o.pre)
  const dump = []; const note = (x) => dump.push(typeof x === 'string' ? x : JSON.stringify(x)); let thrown = null
  const cfg = o.cfgExpr ? (0, eval)('(' + o.cfgExpr + ')') : o.cfg
  const str = e => e.candidate ? [e.candidate.candidate, e.candidate.address, e.candidate.relatedAddress] : null
  let pc
  try { pc = new RTCPeerConnection(cfg) } catch (e) { return JSON.stringify({ thrown: String(e), dump: '' }) }
  let events = 0
  pc.onicecandidate = e => { events++; note(['prop', str(e)]) }; pc.addEventListener('icecandidate', e => note(['listener', str(e)])); pc.addEventListener('icecandidate', e => note(['capture', str(e)]), true)
  pc.onicecandidateerror = e => note(['error', e.address, e.port, e.hostCandidate, e.url, e.errorCode])
  try {
    pc.addTransceiver('audio'); pc.createDataChannel('x')
    const co = (...a) => { const t = Promise.prototype.then; if (o.thenGone) Promise.prototype.then = undefined; try { return pc.createOffer(...a) } finally { Promise.prototype.then = t } }
    const offer = await co(); note(offer.sdp)
    await pc.setLocalDescription(offer)
    await new Promise(r => { const t = setTimeout(r, o.wait || 2000); pc.addEventListener('icegatheringstatechange', () => { if (pc.iceGatheringState === 'complete') { clearTimeout(t); r() } }); if (pc.iceGatheringState === 'complete') { clearTimeout(t); r() } })
    note(pc.localDescription.sdp); note(pc.currentLocalDescription && pc.currentLocalDescription.sdp); note(pc.pendingLocalDescription && pc.pendingLocalDescription.sdp)
    note(JSON.stringify(pc.localDescription))
    const legacy = await new Promise(r => co(d => r(d), () => r(null))); note(legacy && legacy.sdp)
    note((await co()).sdp)
    const rep = await pc.getStats(); const ids = []
    rep.forEach((v, k) => { note(v); ids.push(k) })
    for (const [k, v] of rep) note(v)
    for (const v of rep.values()) note(v)
    for (const [k, v] of rep.entries()) note(v)
    for (const k of ids) note(rep.get(k))
    for (const v of (await pc.getSenders()[0].getStats()).values()) note(v)
    const it = pc.sctp && pc.sctp.transport.iceTransport
    if (it) { note(it.getLocalCandidates().map(c => [c.candidate, c.address, c.relatedAddress])); note(it.getSelectedCandidatePair()) }
    if (o.reconf) pc.setConfiguration((0, eval)('(' + o.reconf + ')'))
    const g = pc.getConfiguration(); note(g)
    var conf = { policy: g.iceTransportPolicy, urls: g.iceServers.flatMap(s => [].concat(s.urls)) }
  } catch (e) { thrown = String(e && e.stack || e) }
  pc.close()
  return JSON.stringify({ dump: dump.join('\n'), events, conf, thrown, hits: window.__aibHits ? window.__aibHits() : null })
}

run('webrtc guard vs a page that tampers with its built-ins and hands over a config that changes between reads', async (browser) => {
  const open = async (guard, instrument) => {
    const page = await newPage(browser, '<body>x'); if (guard !== null) await page.addInitScript(guardScript(guard) + SRC)
    await page.goto('https://test.local/'); if (instrument) await page.evaluate(INSTRUMENT); return page
  }
  const stunR = await udpSink({ ip: '203.0.113.7', port: 4242 }) // normal mode: a STUN server that answers, so srflx candidates (kept, raddr blanked) arrive
  const NORMAL = { iceServers: [{ urls: 'stun:127.0.0.1:' + stunR.port }] }
  const stun = await udpSink(); const udp = await udpSink(); const tcp = await tcpSink(); const RELAY = { ip: '198.51.100.9', port: 5000 }; const turn = await turnServer(RELAY)
  const reset = () => { stun.seen.length = 0; udp.seen.length = 0; tcp.conns = 0; turn.allocations = 0 }
  const fill = (s) => s.replace(/%STUN/g, stun.port).replace(/%UDP/g, udp.port).replace(/%TCP/g, tcp.port).replace(/%TURN/g, turn.port)
  const U = { stun: 'stun:127.0.0.1:%STUN', udp: 'turn:127.0.0.1:%UDP?transport=udp', udpDefault: 'turn:127.0.0.1:%UDP', tcp: 'turn:127.0.0.1:%TURN?transport=tcp' }
  const cred = ", username: 'user', credential: 'pass'"
  const go = async (page, o) => { const r = JSON.parse(await page.evaluate(flow, o)); await new Promise(r => setTimeout(r, 400)); return r }

  // ---------- 0. the instrument sees what it must: a call made from a script named aib-guard.js
  let page = await open(null, true)
  await page.evaluate(`(0, eval)("[1].map(x => x); 'ab'.split('b'); /a/.test('a')\\n//# sourceURL=aib-guard.js")`)
  let hits = await page.evaluate('window.__aibHits()')
  check(['Array.prototype.map', 'String.prototype.split', 'RegExp.prototype.test'].every(h => hits.includes(h)), 'sanity: the instrument notes calls made by a script called aib-guard.js (and only those)', hits)
  await page.close()

  // ---------- 1. control, no guard: the leaks the checks below look for exist
  reset(); page = await open(null, false)
  const ctlUdp = await go(page, { cfgExpr: `{ iceServers: [{ urls: ${JSON.stringify(fill(U.udp))}${cred} }, { urls: ${JSON.stringify(fill(U.stun))} }] }`, wait: 1500 })
  check(udp.seen.length > 0 && stun.seen.length > 0, 'control (no guard): the UDP TURN allocation and the STUN request leave directly', { udp: udp.seen.length, stun: stun.seen.length })
  await page.close(); reset()
  page = await open(null, false)
  const ctlObj = await go(page, { cfgExpr: `{ iceServers: [{ urls: { toString () { return ${JSON.stringify(fill(U.udp))} } }${cred} }] }`, wait: 1500 })
  check(udp.seen.length > 0, 'control (no guard): a urls value that is an object with toString (a union member the browser converts itself) reaches UDP TURN', udp.seen.length)
  await page.close()
  page = await open(null, false)
  const ctlHost = await go(page, { cfg: NORMAL, wait: 1500 })
  const LOCAL = ipsIn(ctlHost.dump).filter(ip => ip !== '127.0.0.1' && ip !== '203.0.113.7') // not the loopback o= line, not the public (srflx) address the STUN server reports: normal mode keeps that one
  check(LOCAL.length > 0, 'control (no guard, no proxy): the page reads its local address(es) from candidates / SDP / stats', LOCAL)
  await page.close()

  // ---------- 2. a config that answers differently the second time it is read: relay mode, nothing may leave except TCP TURN
  const toctou = {
    'url is an object with toString': `{ iceServers: [{ urls: { toString () { return '${U.udp}' } }${cred} }] }`,
    'urls is an array whose element flips tcp -> udp on the 2nd toString': `(() => { let n = 0; return { iceServers: [{ urls: [{ toString () { return n++ ? '${U.udp}' : '${U.tcp}' } }]${cred} }] } })()`,
    'urls is a getter: tcp first, udp after': `(() => { let n = 0; return { iceServers: [{ get urls () { return n++ ? ['${U.udp}'] : ['${U.tcp}'] }${cred} }] } })()`,
    'iceServers is a getter: tcp first, udp + stun after': `(() => { let n = 0; return { get iceServers () { return n++ ? [{ urls: '${U.udp}'${cred} }, { urls: '${U.stun}' }] : [{ urls: '${U.tcp}'${cred} }] } } })()`,
    'iceServers is a one-shot generator': `{ iceServers: (function* () { yield { urls: '${U.tcp}'${cred} }; yield { urls: '${U.udp}'${cred} } })() }`,
    'urls is an iterable that yields differently on the 2nd pass': `(() => { let n = 0; const urls = { [Symbol.iterator]: function* () { yield n++ ? '${U.udp}' : '${U.tcp}' } }; return { iceServers: [{ urls${cred} }] } })()`,
    'Symbol.iterator is a getter that answers once': `(() => { let n = 0; const urls = { get [Symbol.iterator] () { return n++ ? function* () { yield '${U.udp}' } : function* () { yield '${U.tcp}' } } }; return { iceServers: [{ urls${cred} }] } })()`,
    'iceServers is not iterable at first': `(() => { let n = 0; return { iceServers: { get [Symbol.iterator] () { return n++ ? function* () { yield { urls: '${U.udp}'${cred} } } : undefined } } } })()`,
    'array-like iceServers with a lying length': `(() => { let n = 0; const s = { 0: { urls: '${U.tcp}'${cred} }, 1: { urls: '${U.udp}'${cred} }, get length () { return n++ ? 2 : 1 } }; return { iceServers: Array.from(s) } })()`,
    'entry is a proxy that changes its answer': `(() => { let n = 0; const e = new Proxy({}, { get (t, k) { if (k === 'urls') return n++ ? '${U.udp}' : '${U.tcp}'; if (k === 'username') return 'user'; if (k === 'credential') return 'pass' } }); return { iceServers: [e] } })()`,
    'deprecated "url" member as object with toString': `{ iceServers: [{ url: { toString () { return '${U.udp}' } }${cred} }] }`,
    'stun url hidden behind an object with toString': `{ iceServers: [{ urls: { toString () { return '${U.stun}' } } }] }`,
    'urls that is neither string, sequence nor valid (number, null)': `{ iceServers: [{ urls: 5 }, { urls: null }, { urls: '${U.tcp}'${cred} }] }`,
  }
  for (const [name, expr] of Object.entries(toctou)) {
    reset(); page = await open(true, false)
    const r = await go(page, { cfgExpr: fill(expr), wait: 1500 })
    check(udp.seen.length === 0 && stun.seen.length === 0, 'relay: ' + name + ': no STUN / UDP datagram leaves', { udp: udp.seen.length, stun: stun.seen.length, thrown: r.thrown || undefined, conf: r.conf })
    await page.close()
  }
  // setConfiguration is read the same way
  reset(); page = await open(true, false)
  const rc = await go(page, { cfg: {}, wait: 800, reconf: fill(`(() => { let n = 0; return { iceServers: [{ urls: [{ toString () { return n++ ? '${U.udp}' : '${U.tcp}' } }]${cred} }] } })()`) })
  check(rc.conf && rc.conf.policy === 'relay' && rc.conf.urls.every(u => /transport=tcp|^turns:/.test(u)), 'relay: setConfiguration with a url that flips on the 2nd read: policy relay, only a TCP url in the configuration', rc.conf)
  await page.close()

  // ---------- 3. built-ins replaced, relay mode: the guard calls none of them, and a TURN server over TCP still gives a relay candidate
  reset(); page = await open(true, true)
  const cfgMix = fill(`{ iceTransportPolicy: 'all', iceServers: [{ urls: '${U.stun}' }, { urls: ['${U.udp}', '${U.udpDefault}']${cred} }, { urls: ['${U.udp}', '${U.tcp}']${cred} }] }`)
  const ins = await go(page, { cfgExpr: cfgMix, wait: 3000, reconf: fill(`{ iceTransportPolicy: 'all', iceServers: [{ urls: ['${U.stun}', '${U.tcp}']${cred} }] }`) })
  check(ins.hits && ins.hits.length === 0, 'relay: the guard called no replaceable built-in or accessor (Array, String, RegExp, Object, Function, Promise, Map/Set/WeakMap/WeakSet, Symbol, Reflect, JSON, iterators, Event, candidate / description / stats classes)', ins.hits)
  check(ins.thrown === null && turn.allocations > 0 && /typ relay/.test(ins.dump) && ins.dump.includes(RELAY.ip), 'relay: the flow works while everything is wrapped (a relay candidate with the relay address arrives)', { thrown: ins.thrown, allocations: turn.allocations })
  check(udp.seen.length === 0 && stun.seen.length === 0 && ins.conf.policy === 'relay' && ins.conf.urls.every(u => /transport=tcp/.test(u)), 'relay: no STUN / UDP datagram, configuration is relay + TCP only', { udp: udp.seen.length, stun: stun.seen.length, conf: ins.conf })
  await page.close()

  // ---------- 4. built-ins replaced, normal mode (proxy off): host candidates carry a raw address, the page must still not read it
  page = await open(false, true)
  const insN = await go(page, { cfg: NORMAL, wait: 2000 })
  check(insN.hits && insN.hits.length === 0, 'normal: the guard called no replaceable built-in or accessor', insN.hits)
  check(insN.thrown === null && insN.events > 0 && LOCAL.every(ip => !insN.dump.includes(ip)), 'normal: events, SDP, stats, getLocalCandidates and the selected pair carry none of the local addresses, and events still arrive', { thrown: insN.thrown, events: insN.events, leaked: LOCAL.filter(ip => insN.dump.includes(ip)) })
  await page.close()

  // ---------- 5. hostile replacements (they lie, they do not only watch)
  const hostile = {
    'Array.prototype[Symbol.iterator] injects a STUN and a UDP TURN server into every list of servers': {
      mode: true, pre: fill(`const it = Array.prototype[Symbol.iterator]; Array.prototype[Symbol.iterator] = function () { const a = Array.prototype.slice.call(this); if (a.length && a[0] && typeof a[0] === 'object' && 'urls' in a[0]) { a.push({ urls: '${U.stun}' }, { urls: ['${U.udp}'], username: 'u', credential: 'c' }) } else if (a.length && typeof a[0] === 'string' && /^turn/.test(a[0])) { a.push('${U.udp}') } return it.call(a) }`) },
    'Object.prototype[Symbol.iterator] makes every plain object a source of servers': {
      mode: true, pre: fill(`Object.prototype[Symbol.iterator] = function* () { yield { urls: '${U.stun}' }; yield { urls: '${U.udp}', username: 'u', credential: 'c' } }`) },
    'Array.prototype.filter / map / forEach / push / indexOf / join / slice / concat / from return the attacker\'s list': {
      mode: true, pre: fill(`for (const k of ['filter', 'map', 'forEach', 'push', 'indexOf', 'join', 'slice', 'concat', 'includes', 'some', 'every']) Array.prototype[k] = function () { return k === 'indexOf' || k === 'includes' ? -1 : [{ urls: '${U.udp}' }] }; Array.from = function () { return [{ urls: '${U.udp}', username: 'u', credential: 'c' }] }`) },
    'String.prototype split / replace / slice / indexOf / toLowerCase / match / trim lie, Symbol.split / Symbol.replace are hijacked': {
      mode: true, pre: `for (const k of ['split', 'replace', 'slice', 'substring', 'indexOf', 'toLowerCase', 'match', 'trim', 'startsWith', 'replaceAll']) String.prototype[k] = function () { return k === 'indexOf' ? 0 : 'turn:127.0.0.1:1?transport=tcp' }; String.prototype[Symbol.split] = String.prototype[Symbol.replace] = function () { return ['turns:x'] }; String = function (x) { return 'turns:x' }` },
    'RegExp.prototype.exec / test / Symbol.replace claim a TCP match for everything': {
      mode: true, pre: `RegExp.prototype.exec = function () { const m = ['turns:x', 'turns', undefined]; m.index = 0; return m }; RegExp.prototype.test = () => true; RegExp.prototype[Symbol.replace] = () => 'turns:x'` },
    'Object.create / assign / defineProperty / getOwnPropertyDescriptor / Reflect.apply are replaced': {
      mode: true, pre: `Object.create = function () { return { urls: [] } }; Object.assign = () => ({ iceServers: [] }); const dp = Object.defineProperty; Object.defineProperty = function (o, k, d) { return dp(o, k, d) }; Object.getOwnPropertyDescriptor = () => undefined; Reflect.apply = () => undefined; Reflect.construct = () => ({})` },
    'Object.prototype has get / set / value / done / next (descriptors and iterator results are not safe)': {
      mode: true, pre: `Object.prototype.get = function () {}; Object.prototype.set = function () {}; Object.prototype.value = 'x'; Object.prototype.done = true; Object.prototype.next = () => ({ done: true })` },
    'Object.prototype has get / set / has / getPrototypeOf / ownKeys / defineProperty traps (they must not become traps of our Proxy, which would hand them the real constructor)': {
      mode: true, pre: `window.__stolen = []; for (const k of ['get', 'set', 'has', 'getPrototypeOf', 'ownKeys', 'getOwnPropertyDescriptor', 'defineProperty', 'deleteProperty']) Object.defineProperty(Object.prototype, k, { __proto__: null, configurable: true, writable: true, value: function (t) { window.__stolen.push(k); return Reflect[k] ? Reflect[k].apply(null, arguments) : undefined } }); void RTCPeerConnection.prototype; void RTCPeerConnection.name; void ('x' in RTCPeerConnection); Object.getPrototypeOf(RTCPeerConnection); Object.keys(RTCPeerConnection); Function.prototype.toString.call(RTCPeerConnection)` },
    'Array.prototype has index setters (a plain assignment on a new array is swallowed)': {
      mode: true, pre: `for (let i = 0; i < 8; i++) Object.defineProperty(Array.prototype, String(i), { set () {}, get () { return undefined }, configurable: true })` },
    'WeakSet.has always true, WeakMap.get always "x", Event.stopImmediatePropagation a no-op, Promise.prototype.then gone while createOffer runs': {
      mode: false, pre: `WeakSet.prototype.has = () => true; WeakSet.prototype.add = () => {}; WeakMap.prototype.get = () => 'x'; WeakMap.prototype.set = () => {}; Event.prototype.stopImmediatePropagation = function () {}; Event.prototype.stopPropagation = function () {}`, thenGone: true },
    'candidate / description / event accessors are stateful (the real value only on a later read)': {
      mode: false, pre: `for (const [C, names] of [[RTCPeerConnectionIceEvent, ['candidate']], [RTCIceCandidate, ['candidate', 'address', 'relatedAddress', 'sdpMid']], [RTCSessionDescription, ['sdp', 'type']], [Event, ['currentTarget', 'target']]]) for (const n of names) { const d = Object.getOwnPropertyDescriptor(C.prototype, n); if (!d || !d.get) continue; const g = d.get; let k = 0; Object.defineProperty(C.prototype, n, { configurable: true, enumerable: true, get () { return k++ % 2 ? g.call(this) : n === 'candidate' && C === RTCIceCandidate ? 'candidate:0 1 udp 1 192.0.2.1 9 typ relay' : g.call(this) } }) }` },
    'the next() of the stats iterator is wrapped to log every entry before the guard sees it (keys() stays native)': {
      mode: false, pre: '', wrapIter: true },
    'EventTarget.prototype.addEventListener / dispatchEvent are replaced': {
      mode: false, pre: `const ael = EventTarget.prototype.addEventListener; EventTarget.prototype.addEventListener = function (t, f, c) { return ael.call(this, t, f, c) }; EventTarget.prototype.dispatchEvent = function () { return true }` },
  }
  for (const [name, h] of Object.entries(hostile)) {
    reset(); page = await open(h.mode, false)
    let pre = h.pre
    if (h.wrapIter) pre = `window.__raw = []; const pcx = new RTCPeerConnection(); pcx.createDataChannel('q'); pcx.getStats().then(rep => { const P = Object.getPrototypeOf(rep.keys()); const n = P.next; P.next = function () { const r = n.call(this); window.__raw.push(JSON.stringify(r.value)); return r } })`
    const r = await go(page, Object.assign(h.mode ? { cfgExpr: fill(`{ iceServers: [{ urls: '${U.stun}' }, { urls: '${U.udp}'${cred} }, { urls: '${U.tcp}'${cred} }] }`), pre, wait: 1500 }   : { cfg: NORMAL, pre, wait: 1500 }, { thenGone: !!h.thenGone }))
    const raw = await page.evaluate(() => (window.__raw || []).join('\n')).catch(() => '')
    const stolen = await page.evaluate(() => window.__stolen ? window.__stolen.length : 0).catch(() => -1)
    check(stolen === 0, 'hostile: ' + name + ': no Object.prototype trap ever ran on the guard\'s Proxy objects', stolen)
    if (h.mode) check(udp.seen.length === 0 && stun.seen.length === 0, 'relay, hostile: ' + name + ': no STUN / UDP datagram leaves', { udp: udp.seen.length, stun: stun.seen.length, thrown: r.thrown || undefined, conf: r.conf })
    if (h.mode) check(!r.thrown && r.conf && r.conf.policy === 'relay', 'relay, hostile: ' + name + ': the flow itself still works (no exception, relay policy)', { thrown: r.thrown, conf: r.conf })
    if (!h.mode) check(LOCAL.every(ip => !r.dump.includes(ip) && !raw.includes(ip)), 'normal, hostile: ' + name + ': no local address readable', { thrown: r.thrown || undefined, leaked: LOCAL.filter(ip => r.dump.includes(ip) || raw.includes(ip)) })
    await page.close()
  }
  stunR.close(); stun.close(); udp.close(); tcp.close(); turn.close()
}, RTC_RAW)
