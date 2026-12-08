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
   A PAGE THAT TAMPERS WITH ITS OWN BUILT-INS (engine-tests/webrtc-tamper.js): the page can change Array/String/RegExp/Object/Promise/
     WeakSet/Event prototypes, Symbol.iterator, Function.prototype and so on before it calls us, so nothing here looks a method up on a
     value at run time. Every built-in used is captured at start and called through Function.prototype.call.bind (uncurry), the event /
     candidate / description getters are the engine's own accessors captured the same way, strings are taken apart with indexOf / slice
     and a few regexes run through the captured RegExp.prototype.exec, descriptors are null-prototype objects, and the RTCStatsReport is
     read through its native forEach (no iterator whose "next" the page could wrap). The config of the page is read ONCE: every url is
     converted to a string one time, only those strings are checked and only those strings (in objects and sequences of ours) reach the
     browser, so a toString / getter / iterator that answers differently the second time has nothing to change.
   NOT covered: navigator.mediaDevices.enumerateDevices (out of scope); the public address in srflx candidates when relay-only is off
     (the proxy is off then: the site sees it anyway); anything that is not WebRTC (WebSocket/fetch/WebTransport/HTTP3 outside the proxy,
     DNS, IPv6 direct); the network itself (in the non-relay mode the ICE agent still uses its local address on the wire, only the page
     JS cannot read it); a frame the app's injection does not reach; Promise species of a page that replaces Promise[Symbol.species] (it
     only sees the already cleaned value).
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

  /* ---- everything below is captured NOW, before any script of the page runs ---- */
  var apply = Reflect.apply; var construct = Reflect.construct; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var create = Object.create; var ObjProto = Object.prototype; var ArrayC = Array; var arrayFrom = Array.from; var toStr = String; var ITER = Symbol.iterator
  var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a, b) === f.call(self, a, b), no lookup on self or on Function.prototype
  var sIndexOf = uncurry(String.prototype.indexOf); var sSlice = uncurry(String.prototype.slice); var sLower = uncurry(String.prototype.toLowerCase)
  var reExec = uncurry(RegExp.prototype.exec) // RegExp.prototype.test / String.prototype.replace / split would look up exec and Symbol.* on the page's objects
  var arrValues = uncurry(Array.prototype.values)
  var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set); var wsHas = uncurry(WeakSet.prototype.has); var wsAdd = uncurry(WeakSet.prototype.add)
  var thenP = uncurry(Promise.prototype.then)
  var addEL = uncurry(EventTarget.prototype.addEventListener); var dispatch = uncurry(EventTarget.prototype.dispatchEvent); var stopImm = uncurry(Event.prototype.stopImmediatePropagation)
  var RSD = W.RTCSessionDescription; var ICE = W.RTCIceCandidate; var ICEV = W.RTCPeerConnectionIceEvent; var ICEE = W.RTCPeerConnectionIceErrorEvent
  var RSR = W.RTCStatsReport
  function getterOf (proto, name) { // the engine's own accessor, called on the object without any lookup on the page's side
    try { var d = proto && getDesc(proto, name); if (d && d.get) return uncurry(d.get) } catch (e) {}
    return function (o) { return o[name] }
  }
  var rsdSdp = RSD && getterOf(RSD.prototype, 'sdp'); var rsdType = RSD && getterOf(RSD.prototype, 'type')
  var iceCand = ICE && getterOf(ICE.prototype, 'candidate'); var iceMid = ICE && getterOf(ICE.prototype, 'sdpMid')
  var iceLine = ICE && getterOf(ICE.prototype, 'sdpMLineIndex'); var iceUfrag = ICE && getterOf(ICE.prototype, 'usernameFragment')
  var evCand = ICEV && getterOf(ICEV.prototype, 'candidate'); var evTarget = getterOf(Event.prototype, 'currentTarget')
  var eeAddr = ICEE && getterOf(ICEE.prototype, 'address'); var eeHost = ICEE && getterOf(ICEE.prototype, 'hostCandidate'); var eeUrl = ICEE && getterOf(ICEE.prototype, 'url')
  var eeCode = ICEE && getterOf(ICEE.prototype, 'errorCode'); var eeText = ICEE && getterOf(ICEE.prototype, 'errorText')
  var natives = new WeakMap(); var synth = new WeakSet() // synth: the events we re-dispatch with a cleaned candidate
  // own data property / element of an array of ours: [[DefineOwnProperty]], so a setter the page put on Array.prototype or Object.prototype is never reached
  function setIdx (arr, i, v) { defProp(arr, i, { __proto__: null, value: v, writable: true, enumerable: true, configurable: true }) }
  function isObj (x) { return x !== null && (typeof x === 'object' || typeof x === 'function') }

  /* ---- native look: Function.prototype.toString answers for every function of ours (and for itself) ---- */
  try {
    var fh = create(null) // a Proxy handler with no prototype: a get / apply / construct that the page put on Object.prototype is not a trap (it would receive the real target)
    fh.apply = function (t, self, args) { var s = wmGet(natives, self); return s === undefined ? apply(t, self, args) : s }
    var fpt = new Proxy(Function.prototype.toString, fh)
    wmSet(natives, fpt, 'function toString() { [native code] }')
    defProp(Function.prototype, 'toString', { value: fpt, writable: true, configurable: true, enumerable: false })
  } catch (e) {}
  // method / getter with the original's name and length, not constructible and without .prototype like a native one
  function mk (name, impl, orig) {
    var fn = ({ [name] () { return apply(impl, this, arguments) } })[name]
    try { defProp(fn, 'length', { value: orig ? orig.length : 0, configurable: true }) } catch (e) {}
    wmSet(natives, fn, 'function ' + name + '() { [native code] }')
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
      wmSet(natives, g, 'function get ' + name + '() { [native code] }'); d.get = g; defProp(proto, name, d)
    } catch (e) {}
  }

  /* ---- what is an address worth hiding ---- */
  var IPV4 = /^\d{1,3}(?:\.\d{1,3}){3}$/; var IPV6 = /^[0-9a-f:.]*:[0-9a-f:.]*(?:%[\w.-]+)?$/i; var ZEROS = /^[0:]+$/
  function isIp (s) { return typeof s === 'string' && (reExec(IPV4, s) !== null || reExec(IPV6, s) !== null) }
  function isRaw (s) { return isIp(s) && s !== '0.0.0.0' && reExec(ZEROS, s) === null } // wildcards are not an address of the user
  function wild (s) { return sIndexOf(s, ':') < 0 ? '0.0.0.0' : '::' }
  function splitOn (s, ch) { // s.split(ch) for a one-character ch, without String.prototype.split (it looks Symbol.split up on the string's prototype)
    var out = []; var n = 0; var p = 0
    for (;;) {
      var i = sIndexOf(s, ch, p)
      if (i < 0) { setIdx(out, n++, sSlice(s, p)); return out }
      setIdx(out, n++, sSlice(s, p, i)); p = i + 1
    }
  }
  function joinSp (t) { var r = ''; for (var i = 0; i < t.length; i++) r = i === 0 ? t[0] : r + ' ' + t[i]; return r }
  function stripCand (s) { // "a=candidate:x" / "candidate:x" -> "x"
    if (sSlice(s, 0, 2) === 'a=') s = sSlice(s, 2)
    return sSlice(s, 0, 10) === 'candidate:' ? sSlice(s, 10) : s
  }

  // one candidate, text after "candidate:": "foundation component transport priority address port typ <type> [raddr A rport P] ..."
  // -> the text to show (related address blanked when it is an IP literal), or null = hide the whole candidate
  function fixCand (c) {
    var t = splitOn(c, ' ')
    if (t.length < 8 || t[6] !== 'typ') return null // cannot prove it is harmless
    var type = sLower(t[7])
    if (RELAY ? type !== 'relay' : (type === 'host' && isRaw(t[4]))) return null
    for (var i = 8; i + 3 < t.length; i++) if (t[i] === 'raddr' && t[i + 2] === 'rport' && isRaw(t[i + 1])) { t[i + 1] = wild(t[i + 1]); t[i + 3] = '0' }
    return joinSp(t)
  }
  var CONN = /^(c=IN IP[46] |a=rtcp:\d+ IN IP[46] )(\S+)/
  function cleanSdp (sdp) {
    if (typeof sdp !== 'string') return sdp
    var lines = splitOn(sdp, '\n'); var n = lines.length; var kept = []; var nk = 0; var out = []; var no = 0; var i; var line
    for (i = 0; i < n; i++) { // pass 1: candidate lines (a line that stays contributes its address: a c= line may carry it)
      line = lines[i]
      if (sSlice(line, 0, 12) !== 'a=candidate:') { setIdx(out, no++, line); continue }
      var cr = line.length > 0 && sSlice(line, line.length - 1) === '\r'
      var c = sSlice(line, 12, cr ? line.length - 1 : line.length); var f = fixCand(c); if (f === null) continue
      setIdx(kept, nk++, splitOn(c, ' ')[4]); setIdx(out, no++, 'a=candidate:' + f + (cr ? '\r' : ''))
    }
    var r = ''
    for (i = 0; i < no; i++) { // pass 2: c= and a=rtcp lines whose address no remaining candidate has
      line = out[i]; var m = reExec(CONN, line)
      if (m !== null && isRaw(m[2])) { var seen = false; for (var k = 0; k < nk; k++) if (kept[k] === m[2]) seen = true; if (!seen) line = m[1] + wild(m[2]) + sSlice(line, m[0].length) }
      r = i === 0 ? line : r + '\n' + line
    }
    return r
  }
  function fixDesc (d) { // RTCSessionDescription (getters) or RTCSessionDescriptionInit (createOffer/Answer results)
    if (!d) return d
    var s; var type; var isRsd = false
    if (rsdSdp) { try { s = rsdSdp(d); type = rsdType(d); isRsd = true } catch (e) {} }
    if (!isRsd) { s = d.sdp; type = d.type }
    if (typeof s !== 'string') return d
    var n = cleanSdp(s); if (n === s) return d
    return isRsd ? new RSD({ type: type, sdp: n }) : { type: type, sdp: n }
  }
  function fixCandObj (c) { // RTCIceCandidate -> itself, a copy with the related address blanked, or null
    if (!c) return c
    var cs; try { cs = iceCand(c) } catch (e) { return c }
    if (typeof cs !== 'string') return c
    var body = stripCand(cs); var f = fixCand(body)
    if (f === body) return c
    if (f === null) return null
    var mid = iceMid(c); var line = iceLine(c)
    return new ICE({ candidate: 'candidate:' + f, sdpMid: mid == null && line == null ? '' : mid, sdpMLineIndex: line, usernameFragment: iceUfrag(c) })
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
  var TURN_RE = /^\s*(turns?):[^?]*(\?.*)?$/i; var TR_RE = /[?&]transport=([a-z]+)/i
  function keepUrl (u) { // u is a primitive string, converted once by the caller
    var m = reExec(TURN_RE, u); if (m === null) return false // not turn:/turns: (stun:, junk): gone
    var tr = reExec(TR_RE, m[2] === undefined ? '' : m[2]); var tcp = tr !== null && sLower(tr[1]) === 'tcp'
    if (UDP_TURN) return true
    return sLower(m[1]) === 'turns' ? tr === null || tcp : tcp // turns: is TLS over TCP; turn: is UDP unless ?transport=tcp
  }
  // an iterable of ours: the browser walks it with our own next(), so Array.prototype[Symbol.iterator] and %ArrayIteratorPrototype%.next of the page are never consulted
  function seq (items) {
    var n = items.length; var o = create(null)
    defProp(o, ITER, { __proto__: null, value: function () { var i = 0; return { next: function () { return i < n ? { value: items[i++], done: false } : { value: undefined, done: true } } } } })
    return o
  }
  function fixCfg (cfg) {
    if (cfg != null && typeof cfg !== 'object' && typeof cfg !== 'function') return cfg // the native constructor throws on this
    var out = create(cfg == null ? ObjProto : cfg) // every other member is read from the page's own object
    defProp(out, 'iceTransportPolicy', { __proto__: null, value: 'relay', enumerable: true })
    var s = cfg == null ? undefined : cfg.iceServers // read once: a getter cannot show us one list and the browser another
    var list = s === undefined ? [] : isObj(s) && typeof s[ITER] === 'function' ? apply(arrayFrom, ArrayC, [s]) : null
    if (list === null) { defProp(out, 'iceServers', { __proto__: null, value: create(null), enumerable: true }); return out } // not a sequence: ours is not one either, the native code throws the same TypeError
    var keep = []; var nk = 0; var n = list.length
    for (var i = 0; i < n; i++) {
      var e = list[i]; var ne = null
      if (isObj(e)) {
        var u = e.urls; if (u === undefined) u = e.url // each member of the page's objects is read once
        var vals = null; var single = false
        if (typeof u === 'string') { vals = [u]; single = true } else if (isObj(u) && typeof u[ITER] === 'function') vals = apply(arrayFrom, ArrayC, [u])
        else if (u !== undefined) { vals = [toStr(u)]; single = true } // the string side of the union (an object with toString): converted here, once
        if (vals !== null) {
          var ok = []; var no = 0; var m = vals.length
          for (var j = 0; j < m; j++) { var str = toStr(vals[j]); if (keepUrl(str)) setIdx(ok, no++, str) } // the string we checked is the string we forward
          if (no === 0) continue
          ne = create(e) // username / credential come from the page's object as before
          defProp(ne, 'urls', { __proto__: null, value: single && no === 1 ? ok[0] : seq(ok), enumerable: true })
          defProp(ne, 'url', { __proto__: null, value: undefined, enumerable: true })
        }
      }
      setIdx(keep, nk++, ne === null ? create(null) : ne) // a malformed entry becomes an empty one: the native code throws the same TypeError, and no page object reaches it
    }
    defProp(out, 'iceServers', { __proto__: null, value: seq(keep), enumerable: true })
    return out
  }

  /* ---- events: a capture listener registered at construction runs before any listener of the page ---- */
  function onCand (e) {
    if (wsHas(synth, e)) return
    try {
      var c; try { c = evCand(e) } catch (x) { return } // not an RTCPeerConnectionIceEvent (a page-made plain Event)
      if (!c) return
      var cs = iceCand(c); if (typeof cs !== 'string' || cs === '') return // end of candidates
      var body = stripCand(cs); var f = fixCand(body)
      if (f === body) return
      stopImm(e)
      if (f === null) return
      var ev = new ICEV('icecandidate', { candidate: new ICE({ candidate: 'candidate:' + f, sdpMid: iceMid(c), sdpMLineIndex: iceLine(c), usernameFragment: iceUfrag(c) }) })
      wsAdd(synth, ev); dispatch(evTarget(e), ev)
    } catch (x) { try { stopImm(e) } catch (y) {} }
  }
  var HOSTPORT = /^(?:\[([^\]]*)\]|([^:]+)):\d+$/
  function hostIsRaw (h) { var m = typeof h === 'string' ? reExec(HOSTPORT, h) : null; return m !== null && isRaw(m[1] || m[2]) }
  function onErr (e) { // the spec puts the local address that talked to the STUN/TURN server into this event
    if (wsHas(synth, e)) return
    try {
      var addr; try { addr = eeAddr(e) } catch (x) { return }
      if (!isRaw(addr) && !hostIsRaw(eeHost(e))) return
      stopImm(e)
      var ev = new ICEE('icecandidateerror', { address: null, port: null, url: eeUrl(e), errorCode: eeCode(e), errorText: eeText(e) })
      wsAdd(synth, ev); dispatch(evTarget(e), ev)
    } catch (x) { try { stopImm(e) } catch (y) {} }
  }
  function hook (pc) {
    try { if (ICE && ICEV) addEL(pc, 'icecandidate', onCand, true) } catch (e) {}
    try { if (ICEE) addEL(pc, 'icecandidateerror', onErr, true) } catch (e) {}
  }

  /* ---- prototypes ---- */
  var PC = (W.RTCPeerConnection || W.webkitRTCPeerConnection).prototype
  function offerLike (orig) {
    return function () {
      var a = arguments
      if (typeof a[0] === 'function') { // legacy callback form: the callback gets the cleaned description
        var cb = a[0]; var b = []; for (var i = 0; i < a.length; i++) setIdx(b, i, a[i])
        setIdx(b, 0, function (d) { return apply(cb, this, [fixDesc(d)]) }); a = b
      }
      var p = apply(orig, this, a)
      try { return thenP(p, fixDesc) } catch (e) { return p } // then() throws for what is not a promise (the legacy form answers undefined)
    }
  }
  patchMethod(PC, 'createOffer', offerLike)
  patchMethod(PC, 'createAnswer', offerLike)
  ;['localDescription', 'currentLocalDescription', 'pendingLocalDescription'].forEach(function (n) { patchGetter(PC, n, fixDesc) })
  // RTCStatsReport hands out a NEW entry object on every get / iteration, so the entries are fixed at the moment the page reads them
  // (this covers pc.getStats(), sender.getStats() and receiver.getStats() alike). The report is walked with its native forEach, never
  // with its native iterator: a page can wrap that iterator's next() (via keys(), which stays native) and see the entries before we do.
  if (RSR) {
    var RP = RSR.prototype; var origEntries = RP.entries; var nativeForEach = RP.forEach ? uncurry(RP.forEach) : null
    var fixedList = function (rep, wantPairs) { // [[key, fixed entry], ...] or [fixed entry, ...] as a fresh array
      var out = []; var n = 0
      nativeForEach(rep, function (v, k) { var f = fixStat(v); setIdx(out, n++, wantPairs ? [k, f] : f) })
      return out
    }
    patchMethod(RP, 'get', function (orig) { return function () { return fixStat(apply(orig, this, arguments)) } })
    patchMethod(RP, 'forEach', function (orig) {
      return function (cb, thisArg) {
        if (typeof cb !== 'function') return apply(orig, this, [cb, thisArg]) // the native code throws the TypeError
        var self = this; return apply(orig, this, [function (v, k) { return apply(cb, thisArg, [fixStat(v), k, self]) }])
      }
    })
    if (nativeForEach) {
      patchMethod(RP, 'values', function () { return function () { return arrValues(fixedList(this, false)) } })
      patchMethod(RP, 'entries', function () { return function () { return arrValues(fixedList(this, true)) } })
    }
    try { var ed = getDesc(RP, 'entries'); var sd = getDesc(RP, ITER); if (ed && sd && sd.value === origEntries) { sd.value = ed.value; defProp(RP, ITER, sd) } } catch (e) {}
  }
  if (W.RTCIceTransport && ICE) {
    patchMethod(W.RTCIceTransport.prototype, 'getLocalCandidates', function (orig) {
      return function () { var out = []; var n = 0; var a = apply(orig, this, []); for (var i = 0; i < a.length; i++) { var c = fixCandObj(a[i]); if (c) setIdx(out, n++, c) } return out }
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
    var h = create(null) // no prototype: Object.prototype.get / has / getPrototypeOf ... of the page would be traps that receive the REAL constructor as target
    h.construct = function (t, args, nt) {
      if (RELAY) { var a = []; for (var i = 1; i < args.length; i++) setIdx(a, i, args[i]); setIdx(a, 0, fixCfg(args[0])); args = a }
      var pc = construct(t, args, nt); hook(pc); return pc
    }
    var P = new Proxy(Real, h) // a Proxy keeps name, length, statics, prototype and subclassing (new.target) exactly as they were
    wmSet(natives, P, 'function ' + Real.name + '() { [native code] }')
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
