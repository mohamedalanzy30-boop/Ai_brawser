/* WebRTC leak guard. Document-start script, injected by the app into EVERY frame: each frame is its own realm and runs its own copy, and
   that injection is the only thing that covers an iframe / srcdoc frame / cross-origin frame (a frame the injection misses has an
   unwrapped RTCPeerConnection). The app prepends one line, "const __AIB_RELAY_ONLY = true|false;" (missing or not a boolean = true:
   fail closed). Nothing is sent anywhere; no made-up address is ever shown: what is hidden is removed, or becomes the 0.0.0.0 / ::
   wildcard that Chromium itself uses for "no address".

   Why: WebRTC talks UDP directly, never through the user's HTTP/SOCKS proxy. A STUN binding request therefore shows the real public IP,
   and host candidates show the real local IPs, to any page script.
   RELAY ONLY (proxy on): the constructor / setConfiguration config is rewritten to iceTransportPolicy 'relay' and iceServers to TURN
     entries that run over TCP/TLS (turns:, or turn:...?transport=tcp). STUN is dropped (UDP, would bypass the proxy) and so is UDP TURN
     (same reason: the allocation request leaves from the real address). With no such server no candidate exists and a call cannot form:
     that is intended. Constant UDP_TURN below allows UDP TURN again.
   OTHERWISE (proxy off): the page's config is kept; candidates that expose a raw local IP are hidden from the page JS (see below).
   Both modes also run the filters below, relay mode with the stricter rule "only typ relay passes".
   Covered (each tested in engine-tests/webrtc-*.js): icecandidate events (onicecandidate, addEventListener, capture or not: our capture
     listener is registered at construction, so it runs first and stops the event for the page), icecandidateerror (address/hostCandidate), SDP of createOffer /
     createAnswer (promise and legacy callback forms) and of localDescription / currentLocalDescription / pendingLocalDescription
     (a=candidate lines, c= and a=rtcp connection lines, raddr/rport), RTCStatsReport entries of type local-candidate (address / ip /
     relatedAddress go; get, forEach, entries, values and iteration, so pc.getStats() and RTCRtpSender/Receiver.getStats() alike),
     RTCIceTransport.getLocalCandidates / getSelectedCandidatePair (a raw local side = no pair yet).
     Rules: host + IP literal = dropped (mDNS ".local" and wildcard 0.0.0.0/:: stay); raddr that is an IP literal -> 0.0.0.0 / ::, rport 0
     (what Chromium itself sends when it hides it); a c= address that no remaining candidate carries -> wildcard.
   NOT covered: navigator.mediaDevices.enumerateDevices (out of scope); the public address in srflx candidates when relay-only is off
     (the proxy is off then: the site sees it anyway); anything that is not WebRTC (WebSocket/fetch/WebTransport/HTTP3 outside the proxy,
     DNS, IPv6 direct); the network itself (in the non-relay mode the ICE agent still uses its local address on the wire, only the page
     JS cannot read it); a page that tampers with core built-ins (String/RegExp/Promise prototypes) before calling.
   Only trace in the page: the wrapped constructor/methods (name, length, toString, instanceof, prototype chain, statics kept; Function
   .prototype.toString answers "[native code]" for them) and one non-enumerable window[Symbol.for('aib.webrtcGuard')] = 1 (the
   idempotence mark: a second injection in the same realm returns at once; the first one's mode wins). The real constructors live only
   in closures and as the Proxy target: RTCPeerConnection.prototype.constructor is repointed at the wrapper. */
;(function () {
  'use strict'
  var W = window
  var RELAY = typeof __AIB_RELAY_ONLY === 'boolean' ? __AIB_RELAY_ONLY : true
  var UDP_TURN = false // false: only TURN over TCP/TLS survives relay mode (see above)
  if (typeof W.RTCPeerConnection !== 'function' && typeof W.webkitRTCPeerConnection !== 'function') return
  var MARK = Symbol.for('aib.webrtcGuard')
  if (Object.prototype.hasOwnProperty.call(W, MARK)) return
  try { Object.defineProperty(W, MARK, { value: 1 }) } catch (e) { return }

  var apply = Reflect.apply; var construct = Reflect.construct; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var thenP = Promise.prototype.then; var addEL = EventTarget.prototype.addEventListener; var dispatch = EventTarget.prototype.dispatchEvent
  var RSD = W.RTCSessionDescription; var ICE = W.RTCIceCandidate; var ICEV = W.RTCPeerConnectionIceEvent; var ICEE = W.RTCPeerConnectionIceErrorEvent
  var RSR = W.RTCStatsReport

  /* ---- native look: Function.prototype.toString answers for every function of ours (and for itself) ---- */
  var natives = new WeakMap()
  try {
    var fpt = new Proxy(Function.prototype.toString, { apply: function (t, self, args) { var s = natives.get(self); return s === undefined ? apply(t, self, args) : s } })
    natives.set(fpt, 'function toString() { [native code] }')
    defProp(Function.prototype, 'toString', { value: fpt, writable: true, configurable: true, enumerable: false })
  } catch (e) {}
  // method / getter with the original's name and length, not constructible and without .prototype like a native one
  function mk (name, impl, orig) {
    var fn = ({ [name] () { return apply(impl, this, arguments) } })[name]
    try { defProp(fn, 'length', { value: orig ? orig.length : 0, configurable: true }) } catch (e) {}
    natives.set(fn, 'function ' + name + '() { [native code] }')
    return fn
  }
  function patchMethod (proto, name, wrap) {
    try {
      var d = proto && getDesc(proto, name); if (!d || typeof d.value !== 'function') return
      d.value = mk(name, wrap(d.value), d.value); defProp(proto, name, d)
    } catch (e) {}
  }
  function patchGetter (proto, name, fix) {
    try {
      var d = proto && getDesc(proto, name); if (!d || !d.get) return
      var og = d.get; var impl = function () { return fix(apply(og, this, [])) }
      var g = getDesc({ get [name] () { return apply(impl, this, []) } }, name).get
      natives.set(g, 'function get ' + name + '() { [native code] }'); d.get = g; defProp(proto, name, d)
    } catch (e) {}
  }

  /* ---- what is an address worth hiding ---- */
  var IPV4 = /^\d{1,3}(?:\.\d{1,3}){3}$/; var IPV6 = /^[0-9a-f:.]*:[0-9a-f:.]*(?:%[\w.-]+)?$/i
  function isIp (s) { return typeof s === 'string' && (IPV4.test(s) || IPV6.test(s)) }
  function isRaw (s) { return isIp(s) && s !== '0.0.0.0' && !/^[0:]+$/.test(s) } // wildcards are not an address of the user
  function wild (s) { return s.indexOf(':') < 0 ? '0.0.0.0' : '::' }

  // one candidate, text after "candidate:": "foundation component transport priority address port typ <type> [raddr A rport P] ..."
  // -> the text to show (related address blanked when it is an IP literal), or null = hide the whole candidate
  function fixCand (c) {
    var t = c.split(' ')
    if (t.length < 8 || t[6] !== 'typ') return null // cannot prove it is harmless
    var type = t[7].toLowerCase()
    if (RELAY ? type !== 'relay' : (type === 'host' && isRaw(t[4]))) return null
    for (var i = 8; i + 3 < t.length; i++) if (t[i] === 'raddr' && t[i + 2] === 'rport' && isRaw(t[i + 1])) { t[i + 1] = wild(t[i + 1]); t[i + 3] = '0' }
    return t.join(' ')
  }
  function cleanSdp (sdp) {
    if (typeof sdp !== 'string') return sdp
    var kept = [] // addresses of the candidates that stay: a c= line may still carry those (they are in the SDP anyway)
    var s = sdp.replace(/^a=candidate:([^\r\n]*)(\r?\n)?/gm, function (all, c, eol) {
      var f = fixCand(c); if (f === null) return ''
      kept.push(c.split(' ')[4]); return 'a=candidate:' + f + (eol || '')
    })
    return s.replace(/^(c=IN IP[46] |a=rtcp:\d+ IN IP[46] )(\S+)/gm, function (all, p, a) { return isRaw(a) && kept.indexOf(a) < 0 ? p + wild(a) : all })
  }
  function fixDesc (d) { // RTCSessionDescription (getters) or RTCSessionDescriptionInit (createOffer/Answer results)
    if (!d || typeof d.sdp !== 'string') return d
    var s = cleanSdp(d.sdp); if (s === d.sdp) return d
    return RSD && d instanceof RSD ? new RSD({ type: d.type, sdp: s }) : Object.assign({}, d, { sdp: s })
  }
  function fixCandObj (c) { // RTCIceCandidate -> itself, a copy with the related address blanked, or null
    if (!c || typeof c.candidate !== 'string') return c
    var body = c.candidate.replace(/^(?:a=)?candidate:/, ''); var f = fixCand(body)
    if (f === body) return c
    if (f === null) return null
    return new ICE({ candidate: 'candidate:' + f, sdpMid: c.sdpMid == null && c.sdpMLineIndex == null ? '' : c.sdpMid, sdpMLineIndex: c.sdpMLineIndex, usernameFragment: c.usernameFragment })
  }
  function fixStat (v) { // stats entry of a local candidate: the address fields go, in place (the entry is a fresh copy for this reader)
    if (!v || v.type !== 'local-candidate') return v
    var hide = RELAY ? v.candidateType !== 'relay' : v.candidateType === 'host'
    try {
      if (hide && isRaw(v.address)) delete v.address
      if (hide && isRaw(v.ip)) delete v.ip
      if (isRaw(v.relatedAddress)) { delete v.relatedAddress; delete v.relatedPort }
    } catch (e) {}
    return v
  }

  /* ---- relay-only: the configuration ---- */
  function keepUrl (u) {
    var m = /^\s*(turns?):[^?]*(\?.*)?$/i.exec(String(u)); if (!m) return false // not turn:/turns: (stun:, junk): gone
    var tr = /[?&]transport=([a-z]+)/i.exec(m[2] || ''); var tcp = tr && tr[1].toLowerCase() === 'tcp'
    if (UDP_TURN) return true
    return m[1].toLowerCase() === 'turns' ? !tr || tcp : !!tcp // turns: is TLS over TCP; turn: is UDP unless ?transport=tcp
  }
  function fixCfg (cfg) {
    if (cfg != null && typeof cfg !== 'object' && typeof cfg !== 'function') return cfg // the native constructor throws on this
    var out = Object.create(cfg == null ? Object.prototype : cfg) // every other member is read from the page's own object
    defProp(out, 'iceTransportPolicy', { value: 'relay', enumerable: true })
    var s = cfg == null ? undefined : cfg.iceServers // read once: a getter cannot show us one list and the browser another
    var list = s === undefined ? [] : s != null && typeof s[Symbol.iterator] === 'function' ? Array.from(s) : null
    if (!list) { defProp(out, 'iceServers', { value: s, enumerable: true }); return out } // not a sequence: the native code throws
    var keep = []
    for (var i = 0; i < list.length; i++) {
      var e = list[i]; var u = e !== null && typeof e === 'object' ? (e.urls !== undefined ? e.urls : e.url) : undefined
      var urls = typeof u === 'string' ? [u] : u != null && typeof u[Symbol.iterator] === 'function' ? Array.from(u) : null
      if (!urls) { keep.push(e); continue } // malformed entry: the native code throws, no connection object exists
      var ok = urls.filter(keepUrl); if (!ok.length) continue
      var ne = Object.create(e); defProp(ne, 'urls', { value: ok, enumerable: true }); defProp(ne, 'url', { value: undefined, enumerable: true }); keep.push(ne)
    }
    defProp(out, 'iceServers', { value: keep, enumerable: true })
    return out
  }

  /* ---- events: a capture listener registered at construction runs before any listener of the page ---- */
  var synth = new WeakSet() // the events we re-dispatch with a cleaned candidate
  function onCand (e) {
    if (synth.has(e)) return
    try {
      var c = e.candidate; if (!c || typeof c.candidate !== 'string' || c.candidate === '') return // end of candidates
      var body = c.candidate.replace(/^(?:a=)?candidate:/, ''); var f = fixCand(body)
      if (f === body) return
      e.stopImmediatePropagation()
      if (f === null) return
      var ev = new ICEV('icecandidate', { candidate: new ICE({ candidate: 'candidate:' + f, sdpMid: c.sdpMid, sdpMLineIndex: c.sdpMLineIndex, usernameFragment: c.usernameFragment }) })
      synth.add(ev); apply(dispatch, e.currentTarget, [ev])
    } catch (x) { try { e.stopImmediatePropagation() } catch (y) {} }
  }
  function hostIsRaw (h) { var m = typeof h === 'string' && /^(?:\[([^\]]*)\]|([^:]+)):\d+$/.exec(h); return !!m && isRaw(m[1] || m[2]) }
  function onErr (e) { // the spec puts the local address that talked to the STUN/TURN server into this event
    if (synth.has(e)) return
    try {
      if (!isRaw(e.address) && !hostIsRaw(e.hostCandidate)) return
      e.stopImmediatePropagation()
      var ev = new ICEE('icecandidateerror', { address: null, port: null, url: e.url, errorCode: e.errorCode, errorText: e.errorText })
      synth.add(ev); apply(dispatch, e.currentTarget, [ev])
    } catch (x) { try { e.stopImmediatePropagation() } catch (y) {} }
  }
  function hook (pc) {
    try { if (ICE && ICEV) apply(addEL, pc, ['icecandidate', onCand, true]) } catch (e) {}
    try { if (ICEE) apply(addEL, pc, ['icecandidateerror', onErr, true]) } catch (e) {}
  }

  /* ---- prototypes ---- */
  var PC = (W.RTCPeerConnection || W.webkitRTCPeerConnection).prototype
  function offerLike (orig) {
    return function () {
      var a = arguments
      if (typeof a[0] === 'function') { var cb = a[0]; a = Array.from(a); a[0] = function (d) { return apply(cb, this, [fixDesc(d)]) } } // legacy callback form
      var p = apply(orig, this, a)
      return p && typeof p.then === 'function' ? apply(thenP, p, [fixDesc]) : p
    }
  }
  patchMethod(PC, 'createOffer', offerLike)
  patchMethod(PC, 'createAnswer', offerLike)
  ;['localDescription', 'currentLocalDescription', 'pendingLocalDescription'].forEach(function (n) { patchGetter(PC, n, fixDesc) })
  // RTCStatsReport hands out a NEW entry object on every get / iteration, so the entries are fixed at the moment the page reads them
  // (this covers pc.getStats(), sender.getStats() and receiver.getStats() alike)
  if (RSR) {
    var RP = RSR.prototype; var origEntries = RP.entries
    patchMethod(RP, 'get', function (orig) { return function () { return fixStat(apply(orig, this, arguments)) } })
    patchMethod(RP, 'forEach', function (orig) {
      return function (cb, thisArg) {
        if (typeof cb !== 'function') return apply(orig, this, [cb, thisArg]) // the native code throws the TypeError
        var self = this; return apply(orig, this, [function (v, k) { return apply(cb, thisArg, [fixStat(v), k, self]) }])
      }
    })
    patchMethod(RP, 'values', function (orig) { return function () { return Array.from(apply(orig, this, []), fixStat)[Symbol.iterator]() } })
    patchMethod(RP, 'entries', function (orig) { return function () { return Array.from(apply(orig, this, []), function (e) { fixStat(e[1]); return e })[Symbol.iterator]() } })
    try { var ed = getDesc(RP, 'entries'); var sd = getDesc(RP, Symbol.iterator); if (ed && sd && sd.value === origEntries) { sd.value = ed.value; defProp(RP, Symbol.iterator, sd) } } catch (e) {}
  }
  if (W.RTCIceTransport && ICE) {
    patchMethod(W.RTCIceTransport.prototype, 'getLocalCandidates', function (orig) {
      return function () { var out = []; var a = apply(orig, this, []); for (var i = 0; i < a.length; i++) { var c = fixCandObj(a[i]); if (c) out.push(c) } return out }
    })
    patchMethod(W.RTCIceTransport.prototype, 'getSelectedCandidatePair', function (orig) {
      return function () { // local side hidden (raw host) -> "no pair selected yet"; the connection itself is not touched
        var p = apply(orig, this, []); if (!p) return p
        var l = fixCandObj(p.local); return l === p.local ? p : l === null ? null : { local: l, remote: p.remote }
      }
    })
  }
  if (RELAY) patchMethod(PC, 'setConfiguration', function (orig) { return function (cfg) { return apply(orig, this, [fixCfg(cfg)]) } })

  /* ---- the constructors (RTCPeerConnection and webkitRTCPeerConnection: one function in Chromium, one wrapper) ---- */
  var wrapped = new Map()
  function wrapCtor (Real) {
    var P = new Proxy(Real, { // a Proxy keeps name, length, statics, prototype and subclassing (new.target) exactly as they were
      construct: function (t, args, nt) {
        if (RELAY) { args = Array.from(args); args[0] = fixCfg(args[0]) }
        var pc = construct(t, args, nt); hook(pc); return pc
      }
    })
    natives.set(P, 'function ' + Real.name + '() { [native code] }')
    try { var cd = getDesc(Real.prototype, 'constructor'); if (cd && cd.value === Real) { cd.value = P; defProp(Real.prototype, 'constructor', cd) } } catch (e) {} // pc.constructor must not hand out the real one
    return P
  }
  ;['RTCPeerConnection', 'webkitRTCPeerConnection'].forEach(function (n) {
    try {
      var d = getDesc(W, n); if (!d || typeof d.value !== 'function') return
      var P = wrapped.get(d.value); if (!P) { P = wrapCtor(d.value); wrapped.set(d.value, P) }
      d.value = P; defProp(W, n, d)
    } catch (e) {}
  })
})()
