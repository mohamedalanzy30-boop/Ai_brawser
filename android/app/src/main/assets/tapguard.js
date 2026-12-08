/* Click-hijack guard (movie-site "tap anywhere and another site opens"). Document-start script, injected by the app into EVERY frame
   (after engine.js, in the same script: __aibOn from the site rules is already defined). Off for a site whose «منع النوافذ المنبثقة
   والتحويلات» switch is off (__aibOn('pp', global)); the app puts the global setting in place of the AIB_POPUPS marker on the "var ON" line.
   The app side (TapGuard.kt, PageClient / PageChrome) decides what a navigation that follows a tap may do; this script only handles what the
   page can see and the app cannot:
   1. A TRANSPARENT OVERLAY LINK: on pointerdown (capture, trusted) the element under the finger and its parents are looked at: a fixed /
      absolute box that covers most of the screen (or the player) and paints nothing (opacity ~0, or no background / border / text / picture)
      is a ghost. A ghost that is, or sits in, a link to ANOTHER SITE is switched off (pointer-events:none, marked data-aib-blocked), its click
      is cancelled, and the app is told (AIBNative.tapBlocked(url): a notice only, the app shows «حُظر انتقال إلى ...» with «فتح»; calling it
      can only make the app stricter about that address, never let anything through). A big transparent box that is NOT a link (a click-to-play layer of a player) is left alone:
      it keeps working, but whatever it opens is refused below.
   2. window.open: no trusted user activation = null (WebView refuses these anyway; here the page learns it the same way in every frame);
      the 2nd call after one tap = null; a call made on a tap that landed on a ghost = null + the notice. Calls aimed at the same window
      (_self, _top, _parent, a frame's name) are not pop-ups and pass. A Proxy that looks native: name, length, prototype, toString().
   3. a.click() and form.submit() / requestSubmit() on a tap that landed on a ghost, to another site: cancelled + the notice.
   4. a GET form the person submitted (a trusted submit event after a tap on its submit control, or Enter): AIBNative.tapForm(action) so the
      app lets that one navigation to the form's site through (a POST never reaches the app's check).
   Only trace in the page: the wrapped functions (looking native) and window[Symbol.for('aib.tapGuard')] = 1 (idempotence). */
;(function () {
  'use strict'
  var W = window
  var ON = true /*AIB_POPUPS*/
  try { if (typeof __aibOn === 'function') ON = __aibOn('pp', ON) } catch (e) { /* the global setting stays */ }
  if (!ON) return
  var MARK = Symbol.for('aib.tapGuard')
  if (Object.prototype.hasOwnProperty.call(W, MARK)) return
  try { Object.defineProperty(W, MARK, { value: 1 }) } catch (e) { return }

  /* ---- natives taken now, before the page's scripts run (only what the guard needs to stay out of the page's way) ---- */
  var apply = Reflect.apply; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a, b) === f.call(self, a, b)
  var addEL = uncurry(EventTarget.prototype.addEventListener)
  var stopImm = uncurry(Event.prototype.stopImmediatePropagation); var prevent = uncurry(Event.prototype.preventDefault)
  var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set)
  var getCS = W.getComputedStyle; var getNow = Date.now; var ELEMENT = Element; var ANCHOR = HTMLAnchorElement; var FORM = HTMLFormElement
  var UA = null; try { UA = navigator.userActivation } catch (e) { /* older engine: the tap time below is used */ }
  var log = console.log.bind(console)
  function cs (el) { return apply(getCS, W, [el]) }

  /* ---- sites ---- */
  var pageHost = ''
  try { pageHost = location.hostname; var ao = location.ancestorOrigins; if (ao && ao.length) pageHost = new URL(ao[ao.length - 1]).hostname } catch (e) { /* the frame's own host */ }
  function site (h) { // good enough to tell "same site" from "another site" (the app uses HostLists.site)
    var p = String(h || '').toLowerCase().split('.').filter(Boolean)
    if (p.length <= 2) return p.join('.')
    return p.slice(/^(co|com|net|org|gov|edu|ac|or|ne)$/.test(p[p.length - 2]) ? -3 : -2).join('.')
  }
  var pageSite = site(pageHost)
  function toUrl (u) { try { return new URL(String(u), location.href) } catch (e) { return null } }
  var PLAIN = /^(?:javascript|about|blob|data|mailto|tel|sms|smsto|geo):$/ // addresses that stay on the page or only compose a message
  function otherSite (u) { // another site, or another app (intent:, market:, whatsapp: ...)
    var x = toUrl(u); if (!x) return false
    if (x.protocol === 'http:' || x.protocol === 'https:') return site(x.hostname) !== pageSite
    return !PLAIN.test(x.protocol)
  }

  /* ---- what is on screen: a ghost paints nothing, covers most of the screen (or the player) and sits on top ---- */
  function alphaOf (c) {
    c = String(c)
    if (c === 'transparent') return 0
    var m = /^(?:rgba?|color)\(([^)]*)\)$/.exec(c); if (!m) return 1
    var p = m[1].split('/'); if (p.length === 2) return +p[1] || 0 // rgb(0 0 0 / 0)
    var q = m[1].split(','); return q.length === 4 ? +q[3] : 1
  }
  function chainOpacity (el) {
    var o = 1
    for (var n = el; n && n.nodeType === 1 && o >= 0.02; n = n.parentElement) o *= +cs(n).opacity
    return o
  }
  var PAINTED = /^(VIDEO|CANVAS|SVG|PICTURE|IFRAME|OBJECT|EMBED|AUDIO)$/
  function paintless (el, b) { // nothing of it can be seen: no colour, picture, border, shadow or text (budget: at most b.n elements looked at)
    if (--b.n < 0) return false
    var s = cs(el)
    if (s.display === 'none') return true
    if (alphaOf(s.backgroundColor) > 0.05 || s.backgroundImage !== 'none' || s.boxShadow !== 'none') return false
    if (s.borderTopStyle !== 'none' && parseFloat(s.borderTopWidth) > 0 && alphaOf(s.borderTopColor) > 0.05) return false
    var tag = String(el.tagName).toUpperCase()
    if (tag === 'IMG') { if (el.naturalWidth > 2) return false } else if (PAINTED.test(tag)) return false // (a 1x1 picture is the usual stand-in)
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3) { if (/\S/.test(n.nodeValue) && alphaOf(s.color) > 0.05 && parseFloat(s.fontSize) > 1) return false } else if (n.nodeType === 1 && !paintless(n, b)) return false
    }
    return true
  }
  function area (r) { return Math.max(0, r.right - r.left) * Math.max(0, r.bottom - r.top) }
  function cut (r, vw, vh) { return { left: Math.max(r.left, 0), top: Math.max(r.top, 0), right: Math.min(r.right, vw), bottom: Math.min(r.bottom, vh) } }
  function bigBox (el) {
    var vw = W.innerWidth || 0; var vh = W.innerHeight || 0; var v = vw * vh; if (!v) return false
    var r = cut(el.getBoundingClientRect(), vw, vh); var a = area(r)
    if (a >= 0.45 * v) return true
    if (a < 0.08 * v) return false
    var ps = document.querySelectorAll('video,iframe,embed,object') // laid over the player: covers (nearly) all of it
    for (var i = 0; i < ps.length && i < 12; i++) {
      var p = cut(ps[i].getBoundingClientRect(), vw, vh); var pa = area(p); if (pa < 0.1 * v) continue
      var x = { left: Math.max(r.left, p.left), top: Math.max(r.top, p.top), right: Math.min(r.right, p.right), bottom: Math.min(r.bottom, p.bottom) }
      if (area(x) >= 0.8 * pa) return true
    }
    return false
  }
  /** the ghost the finger landed on (the element or one of its parents), or null */
  function ghostOf (t) {
    for (var n = t, d = 0; n && n.nodeType === 1 && d < 14 && n !== document.body && n !== document.documentElement; n = n.parentElement, d++) {
      if (n.hasAttribute('data-aib-ctl') || n.hasAttribute('data-aib-fs')) return null // the engine's own buttons
      var pos = cs(n).position
      if ((pos === 'fixed' || pos === 'absolute') && bigBox(n) && (chainOpacity(n) < 0.05 || paintless(n, { n: 30 }))) return n
    }
    return null
  }

  /* ---- the last tap ---- */
  var tap = { t: -1e9, enterAt: -1e9, target: null, ghost: null, opened: 0 }
  var dead = new WeakSet() // links switched off
  function fresh () { return getNow() - tap.t < 6000 }
  function active () { return UA ? !!UA.isActive : fresh() }
  function tell (url) { // a notice for the person (the app shows it only after a real touch, and never lets anything through because of it)
    try { var N = W.AIBNative; if (N && typeof N.tapBlocked === 'function') N.tapBlocked(String(url).slice(0, 2000)) } catch (e) { /* no bridge */ }
  }
  function off (el) { try { el.style.setProperty('pointer-events', 'none', 'important'); el.setAttribute('data-aib-blocked', '1') } catch (e) { /* ignore */ } dead.add(el) }
  function onDown (e) {
    if (!e.isTrusted) return
    var t = e.target; tap.t = getNow(); tap.opened = 0; tap.target = t; tap.ghost = null
    if (!t || t.nodeType !== 1 || !(t instanceof ELEMENT)) return
    var g = ghostOf(t); tap.ghost = g
    if (!g) return
    var a = t.closest('a[href]')
    if (a && a.href && !dead.has(a) && otherSite(a.href)) { // a transparent link to another site over the page / the player
      off(g); off(a); log('[AIB] tap guard: blocked an invisible link over the page -> ' + toUrl(a.href).hostname); tell(a.href)
    }
  }
  function onClick (e) {
    if (!e.isTrusted || !(e.target instanceof ELEMENT)) return
    var a = e.target.closest('a[href]')
    if (a && dead.has(a)) { prevent(e); stopImm(e) } // its pointerdown switched it off; this click must not follow it either
  }
  function onKey (e) { if (e.isTrusted && e.key === 'Enter') tap.enterAt = getNow() }
  addEL(W, 'pointerdown', onDown, { capture: true, passive: true })
  addEL(W, 'touchstart', onDown, { capture: true, passive: true }) // (an engine without pointer events)
  addEL(W, 'click', onClick, { capture: true })
  addEL(W, 'keydown', function (e) { if (e.isTrusted) { tap.t = getNow(); tap.opened = 0; tap.ghost = null; onKey(e) } }, { capture: true, passive: true })

  /* ---- a GET form the person submitted: the app lets that navigation through (POST forms are not checked by the app at all) ---- */
  addEL(W, 'submit', function (e) {
    if (!e.isTrusted || tap.ghost) return
    var f = e.target; if (!(f instanceof FORM)) return
    var sub = e.submitter
    var viaTap = !!sub && !!tap.target && fresh() && (sub === tap.target || (typeof sub.contains === 'function' && sub.contains(tap.target))) // the tap was on the submit control
    var viaEnter = getNow() - tap.enterAt < 1500
    if (!viaTap && !viaEnter) return
    var own = function (attr, prop) { return sub && sub.hasAttribute && sub.hasAttribute(attr) ? sub[prop] : null } // (a button without formaction / formmethod answers with the page's own address)
    var method = String(own('formmethod', 'formMethod') || f.method || 'get').toLowerCase()
    if (method !== 'get') return
    var u = toUrl(own('formaction', 'formAction') || f.action); if (!u || (u.protocol !== 'http:' && u.protocol !== 'https:')) return
    try { var N = W.AIBNative; if (N && typeof N.tapForm === 'function') N.tapForm(u.origin + u.pathname) } catch (x) { /* no bridge */ }
  }, { capture: true, passive: true })

  /* ---- wrappers that look native (Proxy + toString answer), the style of webrtc_guard.js ---- */
  var natives = new WeakMap()
  try {
    var fh = Object.create(null)
    fh.apply = function (t, self, args) { var s = wmGet(natives, self); return s === undefined ? apply(t, self, args) : s }
    var ts = new Proxy(Function.prototype.toString, fh)
    wmSet(natives, ts, 'function toString() { [native code] }')
    defProp(Function.prototype, 'toString', { value: ts, writable: true, configurable: true, enumerable: false })
  } catch (e) { /* the wrappers stay visible in toString only */ }
  function wrap (obj, name, trap) {
    try {
      var d = getDesc(obj, name); if (!d || typeof d.value !== 'function') return
      var h = Object.create(null); h.apply = trap
      var p = new Proxy(d.value, h)
      wmSet(natives, p, 'function ' + name + '() { [native code] }')
      d.value = p; defProp(obj, name, d)
    } catch (e) { /* the page keeps the original */ }
  }
  var SAME_WINDOW = /^(_self|_top|_parent)$/
  wrap(W, 'open', function (t, self, args) {
    var target = args.length > 1 && args[1] != null ? String(args[1]).toLowerCase() : '_blank'
    if (SAME_WINDOW.test(target) || (target !== '' && target !== '_blank' && W.frames[target])) return apply(t, self, args) // not a new window: navigations are the app's business
    var url = args.length ? String(args[0]) : ''
    if (!active()) { log('[AIB] tap guard: window.open without a tap'); return null }
    if (tap.opened) { log('[AIB] tap guard: second window.open for one tap'); return null }
    tap.opened = 1
    if (tap.ghost && fresh()) { log('[AIB] tap guard: window.open on a tap over an invisible layer'); var u = toUrl(url); if (u) tell(u.href); return null }
    return apply(t, self, args)
  })
  wrap(HTMLElement.prototype, 'click', function (t, self, args) { // a script clicking a link for the tap that landed on a ghost
    if (self instanceof ANCHOR && tap.ghost && fresh() && otherSite(self.href)) { log('[AIB] tap guard: script click on a link over an invisible layer'); tell(self.href); return undefined }
    return apply(t, self, args)
  })
  ;['submit', 'requestSubmit'].forEach(function (m) {
    wrap(FORM.prototype, m, function (t, self, args) {
      if (self instanceof FORM && tap.ghost && fresh() && otherSite(self.action)) { log('[AIB] tap guard: form sent on a tap over an invisible layer'); tell(self.action); return undefined }
      return apply(t, self, args)
    })
  })
})()
