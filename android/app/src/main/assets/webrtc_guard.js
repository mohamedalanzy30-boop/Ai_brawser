/* WebRTC leak guard. Document-start script, injected by the app into EVERY frame: each frame is its own realm and runs its own copy in
   each document that begins to load (an iframe / srcdoc / blob: frame / cross-origin frame / pop-up). The first, empty document of a
   frame or pop-up never begins to load, so this copy covers those of its own origin itself, before the page can reach them (the block
   at the end, the same in tapguard.js). The app prepends one line, "const __AIB_RELAY_ONLY = true|false;" (missing or not a boolean = true:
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
     JS cannot read it); the empty frames that the block at the end lists as not covered; Promise species of a page that replaces Promise[Symbol.species] (it
     only sees the already cleaned value).
   Only trace in the page: the wrapped constructor/methods (name, length, toString, instanceof, prototype chain, statics kept; Function
   .prototype.toString answers "[native code]" for them) and the non-enumerable mark Symbol.for('aib.webrtcGuard') = 1 on window (this
   realm is patched) and on document (a second injection in the same document returns at once; the first one's mode wins). The real
   constructors live only in closures and as the Proxy target: RTCPeerConnection.prototype.constructor is repointed at the wrapper. */
;(function () {
  'use strict'
  var W = window
  var RELAY = typeof __AIB_RELAY_ONLY === 'boolean' ? __AIB_RELAY_ONLY : true
  var UDP_TURN = false // false: only TURN over TCP/TLS survives relay mode (see above)
  if (typeof W.RTCPeerConnection !== 'function' && typeof W.webkitRTCPeerConnection !== 'function') return
  var MARK = Symbol.for('aib.webrtcGuard')

  /* ---- everything below is captured NOW, before any script of the page runs ---- */
  var apply = Reflect.apply; var construct = Reflect.construct; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var create = Object.create; var ProxyC = Proxy; var ObjProto = Object.prototype; var ArrayC = Array; var arrayFrom = Array.from; var toStr = String; var ITER = Symbol.iterator
  var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a, b) === f.call(self, a, b), no lookup on self or on Function.prototype
  var hasOwn = uncurry(Object.prototype.hasOwnProperty)
  var sIndexOf = uncurry(String.prototype.indexOf); var sSlice = uncurry(String.prototype.slice); var sLower = uncurry(String.prototype.toLowerCase)
  var reExec = uncurry(RegExp.prototype.exec) // RegExp.prototype.test / String.prototype.replace / split would look up exec and Symbol.* on the page's objects
  var arrValues = uncurry(Array.prototype.values)
  var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set); var wsHas = uncurry(WeakSet.prototype.has); var wsAdd = uncurry(WeakSet.prototype.add)
  var thenP = uncurry(Promise.prototype.then)
  var addEL = uncurry(EventTarget.prototype.addEventListener); var dispatch = uncurry(EventTarget.prototype.dispatchEvent); var stopImm = uncurry(Event.prototype.stopImmediatePropagation)
  var RSD = W.RTCSessionDescription; var ICE = W.RTCIceCandidate; var ICEV = W.RTCPeerConnectionIceEvent; var ICEE = W.RTCPeerConnectionIceErrorEvent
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

  /* ---- native look: Function.prototype.toString answers for every function of ours (and for itself), in each window ---- */
  function look (w) {
    try {
      var FP = w.Function.prototype
      var fh = create(null) // a Proxy handler with no prototype: a get / apply / construct that the page put on Object.prototype is not a trap (it would receive the real target)
      fh.apply = function (t, self, args) { var s = wmGet(natives, self); return s === undefined ? apply(t, self, args) : s }
      var fpt = new ProxyC(FP.toString, fh)
      wmSet(natives, fpt, 'function toString() { [native code] }')
      defProp(FP, 'toString', { __proto__: null, value: fpt, writable: true, configurable: true, enumerable: false })
    } catch (e) {}
  }
  // method / getter with the original's name and length, not constructible and without .prototype like a native one
  function mk (name, impl, orig) {
    var fn = ({ [name] () { return apply(impl, this, arguments) } })[name]
    try { defProp(fn, 'length', { __proto__: null, value: orig ? orig.length : 0, configurable: true }) } catch (e) {}
    wmSet(natives, fn, 'function ' + name + '() { [native code] }')
    return fn
  }
  function patchMethod (proto, name, wrap) {
    try {
      var d = proto && getDesc(proto, name); if (!d || typeof d.value !== 'function') return
      defProp(proto, name, { __proto__: null, value: mk(name, wrap(d.value), d.value), writable: d.writable, enumerable: d.enumerable, configurable: d.configurable })
    } catch (e) {}
  }
  function patchGetter (proto, name, fix) {
    try {
      var d = proto && getDesc(proto, name); if (!d || !d.get) return
      var og = d.get; var impl = function () { return fix(apply(og, this, [])) }
      var g = getDesc({ get [name] () { return apply(impl, this, []) } }, name).get
      wmSet(natives, g, 'function get ' + name + '() { [native code] }')
      defProp(proto, name, { __proto__: null, get: g, set: d.set, enumerable: d.enumerable, configurable: d.configurable })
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

  /* ---- the constructors (RTCPeerConnection and webkitRTCPeerConnection: one function in Chromium, one wrapper) ---- */
  function wrapCtor (Real) {
    var h = create(null) // no prototype: Object.prototype.get / has / getPrototypeOf ... of the page would be traps that receive the REAL constructor as target
    h.construct = function (t, args, nt) {
      if (RELAY) { var a = []; for (var i = 1; i < args.length; i++) setIdx(a, i, args[i]); setIdx(a, 0, fixCfg(args[0])); args = a }
      var pc = construct(t, args, nt); hook(pc); return pc
    }
    var P = new ProxyC(Real, h) // a Proxy keeps name, length, statics, prototype and subclassing (new.target) exactly as they were
    wmSet(natives, P, 'function ' + Real.name + '() { [native code] }')
    try { // pc.constructor must not hand out the real one
      var cd = getDesc(Real.prototype, 'constructor')
      if (cd && cd.value === Real) defProp(Real.prototype, 'constructor', { __proto__: null, value: P, writable: cd.writable, enumerable: cd.enumerable, configurable: cd.configurable })
    } catch (e) {}
    return P
  }

  /* ---- one window: this one at document start, and (coverWindows below) every frame or pop-up of this origin that the injection
     does not reach, as soon as the page can reach it. Everything here may run while the page's scripts run: nothing is looked up on
     the page's objects (loops instead of forEach, descriptors without a prototype, the built-ins taken above). ---- */
  function install (W) {
    if (typeof W.RTCPeerConnection !== 'function' && typeof W.webkitRTCPeerConnection !== 'function') return
    if (hasOwn(W, MARK)) return
    try { defProp(W, MARK, { __proto__: null, value: 1 }) } catch (e) { return }
    look(W)
    var PC = (W.RTCPeerConnection || W.webkitRTCPeerConnection).prototype
    patchMethod(PC, 'createOffer', offerLike)
    patchMethod(PC, 'createAnswer', offerLike)
    var DESCS = ['localDescription', 'currentLocalDescription', 'pendingLocalDescription'] // (loops, not forEach: a frame is patched while the page runs)
    for (var di = 0; di < DESCS.length; di++) patchGetter(PC, DESCS[di], fixDesc)
    // RTCStatsReport hands out a NEW entry object on every get / iteration, so the entries are fixed at the moment the page reads them
    // (this covers pc.getStats(), sender.getStats() and receiver.getStats() alike). The report is walked with its native forEach, never
    // with its native iterator: a page can wrap that iterator's next() (via keys(), which stays native) and see the entries before we do.
    var RSRw = W.RTCStatsReport
    if (RSRw) {
      var RP = RSRw.prototype; var origEntries = RP.entries; var nativeForEach = RP.forEach ? uncurry(RP.forEach) : null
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
      try {
        var ed = getDesc(RP, 'entries'); var sd = getDesc(RP, ITER)
        if (ed && sd && sd.value === origEntries) defProp(RP, ITER, { __proto__: null, value: ed.value, writable: sd.writable, enumerable: sd.enumerable, configurable: sd.configurable })
      } catch (e) {}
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
    var made = [null, null] // [real, wrapper]: in Chromium both names hold one function, which gets one wrapper
    var CTORS = ['RTCPeerConnection', 'webkitRTCPeerConnection']
    for (var ci = 0; ci < CTORS.length; ci++) {
      try {
        var d = getDesc(W, CTORS[ci]); if (!d || typeof d.value !== 'function') continue
        var P = made[0] === d.value ? made[1] : null
        if (!P) { P = wrapCtor(d.value); setIdx(made, 0, d.value); setIdx(made, 1, P) }
        defProp(W, CTORS[ci], { __proto__: null, value: P, writable: d.writable, enumerable: d.enumerable, configurable: d.configurable })
      } catch (e) {}
    }
  }

  /* ---- windows the injection does not reach. THIS BLOCK IS THE SAME in webrtc_guard.js and tapguard.js (engine-tests/realms.js checks it) ----
     WebView runs this script in a document that begins to load (androidx.webkit addDocumentStartJavaScript). The first, empty document
     of a frame or of a pop-up (about:blank before any navigation, or while its address is still loading) never does, and it has the
     origin of the page that made it, so that page could take from it everything the guard replaced (seen on the CI emulator, plan 1.5).
     A page can also call the functions of another window of its origin (a frame's appendChild, write, click ...) on its own nodes. So
     every window of this origin in the tab (frames of any depth, also inside frames of other origins, and the pop-ups opened here) gets
     install(w) and has its ways to new windows watched, as soon as the page can reach it:
     - a frame's contentWindow / contentDocument / getSVGDocument() (iframe, frame, object, embed), window.open(), document.open(url,
       name, features): before the window or document is handed to the page;
     - frames[i], window[i] and window[name] after the page put nodes in a document (appendChild, insertBefore, replaceChild, append,
       prepend, before, after, replaceWith, replaceChildren, insertAdjacentElement / HTML, innerHTML, outerHTML, setHTMLUnsafe,
       document.body =, document.write / writeln, execCommand, Range insertNode / surroundContents): when that call returns, also
       when it throws, if it may have made a frame (a frame element or a node holding one, markup naming one, or a value that is
       neither a node nor a string; write and execCommand always). A frame a custom element makes when it is put in the page comes
       through these calls too; frames in a shadow root are not in frames[i] (only contentWindow / contentDocument reach them);
     - frames the HTML parser makes: an empty frame fires load while it is inserted (a capture listener on the document sees it), and
       until DOMContentLoaded a MutationObserver runs before the parser's next script. document.open() erases a document's listeners:
       both are put back after it, and a write to a document that is not being parsed (which opens it again) first opens it here.
     A frame of another origin is never reached (its own document runs its own copy), only looked through for frames of this origin.
     NOT covered (a page has to be written against this guard to use them): a frame whose address is still loading and a script run by
     the SAME call (one document.write, or one appendChild of a fragment, holding both) when that script reads frames[i] / window[name],
     and a write that opens a document again while it is still loading (after DOMContentLoaded, before load) doing the same with an empty
     frame; frames put in a page by other paths (table and select helpers, options[i] = ...) and read through frames[i] before one of
     the calls above runs. */
  function coverWindows (TOP, MARK, install, natives) {
    var apply = Reflect.apply; var getDesc = Object.getOwnPropertyDescriptor; var defProp = Object.defineProperty
    var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a) === f.call(self, a), nothing looked up later
    var hasOwn = uncurry(Object.prototype.hasOwnProperty); var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set)
    var wsHas = uncurry(WeakSet.prototype.has); var wsAdd = uncurry(WeakSet.prototype.add); var addEL = uncurry(EventTarget.prototype.addEventListener)
    function getter (o, n) { var d = null; try { d = o ? getDesc(o, n) : null } catch (e) {} return d && typeof d.get === 'function' ? uncurry(d.get) : null }
    // the engine's own accessors, taken now: they work on any window or document (length / closed / indexes on another origin's too),
    // and a page cannot replace them there
    var lenOf = getter(TOP, 'length'); var closedOf = getter(TOP, 'closed'); var docOf = getter(TOP, 'document')
    var DP = TOP.Document && TOP.Document.prototype
    var viewOf = getter(DP, 'defaultView'); var stateOf = getter(DP, 'readyState'); var scriptOf = getter(DP, 'currentScript')
    var targetOf = getter(TOP.Event && TOP.Event.prototype, 'target'); var nameOf = getter(TOP.Element && TOP.Element.prototype, 'localName')
    var MO = TOP.MutationObserver; var observe = MO ? uncurry(MO.prototype.observe) : null; var unobserve = MO ? uncurry(MO.prototype.disconnect) : null
    var typeOf = getter(TOP.Node && TOP.Node.prototype, 'nodeType'); var reExec = uncurry(RegExp.prototype.exec)
    var qsEl = TOP.Element ? uncurry(TOP.Element.prototype.querySelector) : null
    var qsFrag = TOP.DocumentFragment ? uncurry(TOP.DocumentFragment.prototype.querySelector) : null
    var FRAME_SEL = 'iframe,frame,object,embed'; var FRAME_TAG = /<(?:i?frame|object|embed)/i // (a tag name starts right after "<")
    var seen = new WeakMap() // window -> its frames when last looked at: [frame, frame, ...]
    var watched = new WeakSet() // documents whose window's ways in are wrapped here (a frame that navigates gets a new document, maybe a new window)
    var hooks = new WeakMap() // document -> its listeners and observer, put back after document.open()
    var roots = [TOP] // the top of this tab, then the pop-ups opened here
    try { if (TOP.top) roots[0] = TOP.top } catch (e) {}
    function setAt (a, i, v) { defProp(a, i, { __proto__: null, value: v, writable: true, enumerable: true, configurable: true }) } // (a page's setter on Array.prototype never runs)
    function docIn (w) { try { return docOf ? docOf(w) : w.document } catch (e) { return null } }
    function reach (w) { // a window the page can reach now: if it is of this origin, cover it
      if (!w) return
      try { hasOwn(w, MARK) } catch (e) { return } // another origin (it cannot be read)
      try { install(w) } catch (e) {}
      var doc = docIn(w)
      if (doc && !wsHas(watched, doc)) { wsAdd(watched, doc); try { watch(w, false) } catch (e) {} }
    }
    function walk (w, depth, all) { // the frames of w and the frames inside them; all: reach each one again (one has navigated)
      var n = 0; try { n = lenOf ? lenOf(w) : w.length } catch (e) { return }
      var was = all ? null : wmGet(seen, w); var now = was && was.length === n ? was : null
      for (var i = 0; now && i < n; i++) { var c = null; try { c = w[i] } catch (e) {} if (c !== now[i]) now = null }
      if (!now) {
        now = []
        for (var j = 0; j < n; j++) { var d = null; try { d = w[j] } catch (e) {} setAt(now, j, d); reach(d) }
        wmSet(seen, w, now)
      }
      if (depth < 8) for (var k = 0; k < n; k++) if (now[k]) walk(now[k], depth + 1, all)
    }
    function sweep (all) {
      for (var r = 0; r < roots.length; r++) {
        var w = roots[r]; var shut = false; try { shut = closedOf ? closedOf(w) : w.closed } catch (e) {}
        if (shut && r > 0) { for (var k = r; k + 1 < roots.length; k++) setAt(roots, k, roots[k + 1]); roots.length--; r--; continue }
        if (w !== TOP) reach(w)
        walk(w, 0, all)
      }
    }
    function root (w) { for (var r = 0; r < roots.length; r++) if (roots[r] === w) return; setAt(roots, roots.length, w) }
    function opened (w) { if (w) { reach(w); root(w) } } // a pop-up: one more top to look into
    function viewReach (doc) { if (doc && viewOf) reach(viewOf(doc)) }
    function isFrame (el) { var n = ''; try { n = nameOf(el) } catch (e) {} return n === 'iframe' || n === 'frame' || n === 'object' || n === 'embed' }
    function frameish (x) { // could putting x in a document make a frame? (looking at it runs nothing of the page)
      if (typeof x === 'string') return reExec(FRAME_TAG, x) !== null
      if (x === null || (typeof x !== 'object' && typeof x !== 'function')) return false
      var t = 0; try { t = typeOf(x) } catch (e) { return true } // not a node: it may turn into markup
      if (t === 1) { if (isFrame(x)) return true; try { return qsEl(x, FRAME_SEL) !== null } catch (e) { return true } }
      if (t === 11) { try { return qsFrag(x, FRAME_SEL) !== null } catch (e) { return true } } // a fragment, looked at before it empties
      return false // text, comment ...
    }
    function frameishIn (args) { for (var i = 0; i < args.length; i++) if (frameish(args[i])) return true; return false }
    // wrappers with the original's name and length; Function.prototype.toString answers "[native code]" for them (natives)
    function method (o, name) { var d = null; try { d = o ? getDesc(o, name) : null } catch (e) {} return d && typeof d.value === 'function' ? d : null }
    function put (o, name, d, fn) { // fn in place of o[name], with the same descriptor
      try { defProp(fn, 'length', { __proto__: null, value: d.value.length, configurable: true }) } catch (e) {}
      wmSet(natives, fn, 'function ' + name + '() { [native code] }')
      try { defProp(o, name, { __proto__: null, value: fn, writable: d.writable, enumerable: d.enumerable, configurable: d.configurable }) } catch (e) {}
    }
    function afterCall (o, name, then, always) { // o[name](...) unchanged, then then(result, arguments); always: run then() also when it throws
      var d = method(o, name); if (!d) return
      var orig = d.value
      put(o, name, d, always
        ? ({ [name] () { try { return apply(orig, this, arguments) } finally { try { then() } catch (e) {} } } })[name]
        : ({ [name] () { var r = apply(orig, this, arguments); try { then(r, arguments) } catch (e) {} return r } })[name])
    }
    function afterPut (o, name) { // o[name](...) unchanged; if it may have made a frame, the windows are looked at after it (also when it throws)
      var d = method(o, name); if (!d) return
      var orig = d.value
      put(o, name, d, ({ [name] () {
        var go = true; try { go = frameishIn(arguments) } catch (e) {}
        try { return apply(orig, this, arguments) } finally { if (go) try { later() } catch (e) {} }
      } })[name])
    }
    function beforeWrite (o, name, openNow) { // a write to a document that no script of its own is parsing opens it again (and erases its
      var d = method(o, name); if (!d) return // listeners) before the markup is parsed: here it is opened first, and ours are put back
      var orig = d.value
      put(o, name, d, ({ [name] () {
        try { if (openNow && wmGet(hooks, this) && stateOf(this) === 'complete' && scriptOf(this) === null) apply(openNow, this, []) } catch (e) {}
        try { return apply(orig, this, arguments) } finally { try { later() } catch (e) {} }
      } })[name])
    }
    function afterGet (o, name, then) {
      var d = null; try { d = o ? getDesc(o, name) : null } catch (e) {}
      if (!d || typeof d.get !== 'function') return
      var og = d.get
      var g = getDesc({ get [name] () { var v = apply(og, this, []); try { then(v) } catch (e) {} return v } }, name).get
      wmSet(natives, g, 'function get ' + name + '() { [native code] }')
      try { defProp(o, name, { __proto__: null, get: g, set: d.set, enumerable: d.enumerable, configurable: d.configurable }) } catch (e) {}
    }
    function afterSet (o, name) { // markup set through o.name: as afterPut
      var d = null; try { d = o ? getDesc(o, name) : null } catch (e) {}
      if (!d || typeof d.set !== 'function') return
      var os = d.set
      var s = getDesc({ set [name] (v) { var go = true; try { go = frameish(v) } catch (e) {} try { apply(os, this, [v]) } finally { if (go) try { later() } catch (e) {} } } }, name).set
      wmSet(natives, s, 'function set ' + name + '() { [native code] }')
      try { defProp(o, name, { __proto__: null, get: d.get, set: s, enumerable: d.enumerable, configurable: d.configurable }) } catch (e) {}
    }
    function later () { sweep(false) }
    function watch (W, parser) { // W's ways to a window; parser: W's document is still being parsed (this script's own window)
      function proto (n) { var C = null; try { C = W[n] } catch (e) {} return typeof C === 'function' ? C.prototype : null }
      var FRAMES = ['HTMLIFrameElement', 'HTMLFrameElement', 'HTMLObjectElement']
      for (var f = 0; f < FRAMES.length; f++) {
        var fp = proto(FRAMES[f])
        afterGet(fp, 'contentWindow', reach)
        afterGet(fp, 'contentDocument', viewReach)
        afterCall(fp, 'getSVGDocument', viewReach)
      }
      afterCall(proto('HTMLEmbedElement'), 'getSVGDocument', viewReach)
      afterCall(W, 'open', opened)
      var docP = proto('Document')
      afterCall(docP, 'open', function (r, args) { // three arguments: window.open; else the document was opened again, without its listeners
        if (args.length > 2) opened(r); else if (wmGet(hooks, r)) hook(r, true)
      })
      var openNow = method(docP, 'open'); openNow = openNow && openNow.value // (the one just made: it puts the listeners back)
      beforeWrite(docP, 'write', openNow); beforeWrite(docP, 'writeln', openNow)
      var PUT = [['Node', 'appendChild', 'insertBefore', 'replaceChild'],
        ['Element', 'append', 'prepend', 'before', 'after', 'replaceWith', 'replaceChildren', 'insertAdjacentElement', 'insertAdjacentHTML', 'setHTMLUnsafe'],
        ['CharacterData', 'before', 'after', 'replaceWith'], ['DocumentType', 'before', 'after', 'replaceWith'],
        ['Document', 'append', 'prepend', 'replaceChildren', 'execCommand'], ['Range', 'insertNode', 'surroundContents']]
      for (var p = 0; p < PUT.length; p++) {
        var pp = proto(PUT[p][0]); for (var m = 1; m < PUT[p].length; m++) if (PUT[p][m] === 'execCommand') afterCall(pp, PUT[p][m], later, true); else afterPut(pp, PUT[p][m])
      }
      afterSet(proto('Element'), 'innerHTML'); afterSet(proto('Element'), 'outerHTML'); afterSet(docP, 'body')
      var doc = docIn(W)
      if (doc) hook(doc, parser)
    }
    function hook (doc, parser) { // the same listener objects every time: adding one again changes nothing
      var h = wmGet(hooks, doc)
      if (!h) {
        h = { __proto__: null, mo: null }
        h.load = function (e) { var t = null; try { t = targetOf(e) } catch (x) {} if (isFrame(t)) sweep(true) }
        h.parsed = function () { if (h.mo) unobserve(h.mo) } // the parser is done: later frames come through the calls above
        wmSet(hooks, doc, h)
      }
      try { addEL(doc, 'load', h.load, true) } catch (e) {}
      if (parser && MO) {
        try {
          if (!h.mo) h.mo = new MO(later)
          observe(h.mo, doc, { __proto__: null, childList: true, subtree: true })
          addEL(doc, 'DOMContentLoaded', h.parsed, true)
        } catch (e) {}
      }
    }
    var own = docIn(TOP); if (own) wsAdd(watched, own)
    watch(TOP, true)
    sweep(false)
  }
  /* ---- end of the block that is the same in both guards ---- */

  // one copy per document: a second injection in the same document returns at once (the first one's mode wins). A window covered
  // from its parent as an empty frame or pop-up keeps that guard when it shows its own document of this origin (the same window
  // object stays, so do the mark and the patched prototypes): then this copy only watches the new document, and needs toString's
  // answer for its own wrappers
  var DOC = document
  if (hasOwn(DOC, MARK)) return
  try { defProp(DOC, MARK, { __proto__: null, value: 1 }) } catch (e) { return }
  if (hasOwn(W, MARK)) look(W)
  install(W)
  coverWindows(W, MARK, install, natives)
})()
