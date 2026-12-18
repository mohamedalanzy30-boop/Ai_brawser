/* Click-hijack guard (movie-site "tap anywhere and another site opens"). Document-start script, injected by the app into EVERY frame
   (after engine.js, in the same script: __aibOn from the site rules is already defined). Off for a site whose «منع النوافذ المنبثقة
   والتحويلات» switch is off (__aibOn('pp', global)); the app puts the global setting in place of the AIB_POPUPS marker on the "var ON" line
   and its secret in place of AIB_NONCE.
   The app side (TapGuard.kt, TapGate.kt, PageChrome) decides what a navigation that follows a tap may do; this script handles what the page
   can see and the app cannot, and tells the app what the finger touched. Everything it says to the app goes through the app's bridge with
   the secret (a page cannot read it: it lives in this closure; the bridge object and its three calls are taken now, before the page's scripts):
   1. WHICH LINK was under the finger (tapLink: on a trusted pointerdown, and on the click - Enter and TalkBack's double tap also click). The
      app needs it for linked pictures (the hit test only has the picture) and to tell the tapped link from the address a script went to.
   2. A GHOST LINK: a link to ANOTHER SITE (or app, or a first-party redirector like /go/ /out/ /click/) that the finger landed on and that
      (a) is large (a quarter of the screen, or nearly all of a player) and lies OVER other content (a video, a picture, a frame, text) that
      is not inside it - however it is painted: opacity, filter, blend mode, a hidden label, a stretched 1x1 picture, a transparent gradient,
      a position that is not fixed, a closed or open shadow root, a second wrapper - or (b) is one of three or more links to the same
      address laid over content (a player cut into tiles), or (c) the old paint test: a fixed / absolute box over most of the screen that
      paints nothing. A ghost is switched off (pointer-events:none, marked data-aib-blocked), its click cancelled, and the app told (tapBlocked: a
      notice only; it can make the app stricter about that address, never let anything through). A big transparent box that is NOT a link (a
      click-to-play layer of a player) keeps working; what it opens is refused by the app.
   3. A FRAME that is a ghost: an iframe over a quarter of the screen with effective opacity under 0.35 (opacity, filter) gets pointer-events:none
      (a tap in a frame never reaches the page's own script, so this is found by looking at the frames, on load and when the page changes).
   4. window.open: no trusted user activation = null; the 2nd call after one tap = null; a call made on a tap that landed on a ghost = null +
      the notice. Calls aimed at the same window (_self, _top, _parent, a frame's name) are not pop-ups and pass.
   5. a.click() and form.submit() / requestSubmit() on a tap that landed on a ghost, to another site: cancelled + the notice; a submit event whose
      button is a ghost likewise (a POST never reaches the app's check).
   6. a GET form the person submitted (a trusted submit event after a tap on its submit control, or Enter - the soft keyboard's Go key
      sends one): tapForm(action), so the app lets that one navigation to the form's site through.
   7. EVERY OTHER WINDOW OF THIS ORIGIN in the tab (the block at the end, the same in webrtc_guard.js): a script can call another
      window's open / click / submit on this page's links and forms. Those get 4. and 5. with this document's taps and the window's own
      activation (no "second window.open" count there: a copy of the guard running in that window has its own), and their document
      .open / write cannot erase this document's listeners. Empty frames and pop-ups (about:blank: the injection never runs there) have
      nothing else.
   Elements, links and forms are told apart with the engine's own accessors, not instanceof: an element made by another window of this
   origin (a frame's document.createElement) is not an instance of this window's Element, and must not slip past the checks.
   NOT covered: taps inside an empty frame whose content the page wrote are not looked at (no ghost check, no tapLink: the app's hit test
   alone decides there); the windows the block at the end lists as not covered.
   Only trace in the page: the wrapped functions (looking native) and the non-enumerable mark Symbol.for('aib.tapGuard') = 1 on window
   and on document (a second copy in the same document returns at once). */
;(function () {
  'use strict'
  var W = window
  var ON = true /*AIB_POPUPS*/
  try { if (typeof __aibOn === 'function') ON = __aibOn('pp', ON) } catch (e) { /* the global setting stays */ }
  if (!ON) return
  var MARK = Symbol.for('aib.tapGuard')
  var hasOwn = Function.prototype.call.bind(Object.prototype.hasOwnProperty); var DOC = document
  // one copy per document. The window may carry the mark already: an empty frame or pop-up covered from its parent (the block at the
  // end) keeps its window object when it shows its first document of this origin, and this copy then guards that document as usual
  if (hasOwn(DOC, MARK)) return
  try { Object.defineProperty(DOC, MARK, { __proto__: null, value: 1 }); if (!hasOwn(W, MARK)) Object.defineProperty(W, MARK, { __proto__: null, value: 1 }) } catch (e) { return }
  var NONCE = 'AIB_NONCE'

  /* ---- natives taken now, before the page's scripts run (only what the guard needs to stay out of the page's way) ---- */
  var apply = Reflect.apply; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a, b) === f.call(self, a, b)
  var addEL = uncurry(EventTarget.prototype.addEventListener)
  var stopImm = uncurry(Event.prototype.stopImmediatePropagation); var prevent = uncurry(Event.prototype.preventDefault)
  var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set); var wsHas = uncurry(WeakSet.prototype.has); var wsAdd = uncurry(WeakSet.prototype.add)
  var getCS = W.getComputedStyle; var getNow = Date.now; var create = Object.create; var ProxyC = Proxy
  function getterOf (proto, name) { try { var d = proto && getDesc(proto, name); if (d && d.get) return uncurry(d.get) } catch (e) {} return null }
  // the engine's own accessors tell an element / a link / a form of ANY window of this origin (instanceof knows this window's only)
  var nodeTypeOf = getterOf(Node.prototype, 'nodeType'); var anchorHref = getterOf(HTMLAnchorElement.prototype, 'href')
  var formAction = getterOf(HTMLFormElement.prototype, 'action'); var docOf = getterOf(W, 'document'); var uaActive = typeof UserActivation === 'function' ? getterOf(UserActivation.prototype, 'isActive') : null
  function isEl (x) { try { return nodeTypeOf ? nodeTypeOf(x) === 1 : !!x && x.nodeType === 1 } catch (e) { return false } }
  function hrefIfAnchor (x) { try { return anchorHref(x) } catch (e) { return null } } // (throws for anything else)
  function actionIfForm (x) { try { return formAction(x) } catch (e) { return null } }
  var rectOf = uncurry(Element.prototype.getBoundingClientRect); var tagsOf = uncurry(Document.prototype.getElementsByTagName)
  var pointsOf = uncurry(Document.prototype.elementsFromPoint)
  var shadowPointsOf = typeof ShadowRoot === 'function' && ShadowRoot.prototype.elementsFromPoint ? uncurry(ShadowRoot.prototype.elementsFromPoint) : null
  var hasAttr = uncurry(Element.prototype.hasAttribute); var mkRange = uncurry(Document.prototype.createRange)
  var setT = W.setTimeout.bind(W)
  var UA = null; try { UA = navigator.userActivation } catch (e) { /* older engine: the tap time below is used */ }
  var log = console.log.bind(console)
  function cs (el) { return apply(getCS, W, [el]) }

  /* ---- the app's bridge, taken now (a page may replace window.AIBNative later: it must never get the secret) ---- */
  var NATIVE = null; var fBlocked = null; var fForm = null; var fLink = null
  try { NATIVE = W.AIBNative; if (NATIVE) { fBlocked = NATIVE.tapBlocked; fForm = NATIVE.tapForm; fLink = NATIVE.tapLink } } catch (e) { /* no bridge */ }
  function say (f, a, max) { if (typeof f !== 'function') return; try { a = String(a); apply(f, NATIVE, [a.length > max ? '' : a, NONCE]) } catch (e) { /* no bridge */ } }
  function tell (url) { say(fBlocked, url, 2000) } // a notice for the person (the app shows it only after a real touch, and never lets anything through because of it)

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
  var REDIRECTOR = /^\/(?:go|out|click|clk|redir|redirect|r|l|ad|ads|visit|jump|away|exit|track)(?:\/|$)/i // a first-party redirector: the site's own address that sends the person to an ad
  function hostile (u) { // an address a ghost link must not be allowed to carry
    var x = toUrl(u); if (!x) return false
    if (otherSite(u)) return true
    return (x.protocol === 'http:' || x.protocol === 'https:') && REDIRECTOR.test(x.pathname)
  }

  /* ---- the tree, across shadow roots ---- */
  function parentOf (n) { var p = n.parentNode; return p && p.nodeType === 11 && p.host ? p.host : p }
  function within (n, box) { for (var k = 0; n && k < 80; n = parentOf(n), k++) if (n === box) return true; return false }
  function isLink (n) { return n.nodeType === 1 && (n.localName === 'a' || n.localName === 'area') && (hasAttr(n, 'href') || hasAttr(n, 'xlink:href')) }
  function linkOf (t) { for (var n = t, k = 0; n && n.nodeType === 1 && k < 80; n = parentOf(n), k++) if (isLink(n)) return n; return null }
  function hrefOf (a) { var h = a.href; if (h && typeof h === 'object') h = h.baseVal; var u = toUrl(h); return u ? u.href : '' }
  function imageOf (area) { // the picture an image map is drawn on
    var m = area.parentNode; var name = m && m.name; if (!name) return null
    var im = tagsOf(document, 'img')
    for (var i = 0; i < im.length && i < 200; i++) if (im[i].getAttribute('usemap') === '#' + name) return im[i]
    return null
  }

  /* ---- what is on screen ---- */
  function alphaOf (c) {
    c = String(c)
    if (c === 'transparent') return 0
    var m = /^(?:rgba?|color)\(([^)]*)\)$/.exec(c); if (!m) return 1
    var p = m[1].split('/'); if (p.length === 2) return +p[1] || 0 // rgb(0 0 0 / 0)
    var q = m[1].split(','); return q.length === 4 ? +q[3] : 1
  }
  function colorAlpha (v) { // the strongest alpha among the colours of a computed value (gradients, shadows)
    var best = 0; var re = /rgba?\(([^)]*)\)/g; var m
    while ((m = re.exec(String(v)))) { var q = m[1].split(/[,\/ ]+/).filter(Boolean); best = Math.max(best, q.length >= 4 ? (+q[3] || 0) : 1) }
    return best
  }
  function filterAlpha (f) { var m = /opacity\(\s*([\d.]+)(%?)\s*\)/.exec(String(f || '')); return m ? (+m[1]) / (m[2] ? 100 : 1) : 1 }
  function chainOpacity (el) { // what is left of the element after its own and its parents' opacity, filters and blend modes
    var o = 1
    for (var n = el, k = 0; n && n.nodeType === 1 && o >= 0.02 && k < 80; n = parentOf(n), k++) {
      var s = cs(n); o *= (+s.opacity) * filterAlpha(s.filter)
      if (s.mixBlendMode && s.mixBlendMode !== 'normal') o = 0 // (white on white: nothing of it can be seen)
    }
    return o
  }
  var PAINTED = /^(VIDEO|CANVAS|SVG|PICTURE|IFRAME|OBJECT|EMBED|AUDIO)$/
  function area (r) { return Math.max(0, r.right - r.left) * Math.max(0, r.bottom - r.top) }
  function cut (r, vw, vh) { return { left: Math.max(r.left, 0), top: Math.max(r.top, 0), right: Math.min(r.right, vw), bottom: Math.min(r.bottom, vh) } }
  function textSeen (el, tn, s) { // a text the person can read: coloured, not tiny, and drawn inside the element (text-indent: -9999px puts it outside)
    if (Math.min(alphaOf(s.color), alphaOf(s.webkitTextFillColor || s.color)) <= 0.25 || parseFloat(s.fontSize) < 8) return false
    try {
      var r = mkRange(document); r.selectNodeContents(tn); var b = r.getBoundingClientRect(); var x = rectOf(el)
      var ix = Math.min(b.right, x.right) - Math.max(b.left, x.left); var iy = Math.min(b.bottom, x.bottom) - Math.max(b.top, x.top)
      return ix > 0 && iy > 0 && ix * iy >= 300
    } catch (e) { return true }
  }
  function paintless (el, b) { // nothing of it can be seen: no colour, picture, border, shadow or text (budget: at most b.n elements looked at)
    if (--b.n < 0) return false
    var s = cs(el)
    if (s.display === 'none') return true
    if (alphaOf(s.backgroundColor) > 0.25) return false
    var bi = s.backgroundImage; if (bi !== 'none' && (/url\(/.test(bi) || colorAlpha(bi) > 0.25)) return false
    var sh = s.boxShadow; if (sh !== 'none' && colorAlpha(sh) > 0.25 && /[1-9]/.test(String(sh).replace(/rgba?\([^)]*\)/g, ''))) return false
    if (s.borderTopStyle !== 'none' && parseFloat(s.borderTopWidth) > 0 && alphaOf(s.borderTopColor) > 0.25) return false
    var tag = String(el.tagName).toUpperCase()
    if (tag === 'IMG') { var nat = el.naturalWidth * el.naturalHeight; if (nat >= 256 && area(rectOf(el)) <= 16 * nat) return false } // (a 1x1 or 4x4 picture stretched over the screen is the usual stand-in)
    else if (PAINTED.test(tag)) return false
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3) { if (/\S/.test(n.nodeValue) && textSeen(el, n, s)) return false } else if (n.nodeType === 1 && !paintless(n, b)) return false
    }
    return true
  }
  function share (r, vw, vh) { return area(cut(r, vw, vh)) }
  function huge (el) { // most of the screen
    var vw = W.innerWidth || 0; var vh = W.innerHeight || 0; var v = vw * vh; if (!v) return false
    return share(rectOf(el), vw, vh) >= 0.45 * v
  }
  function large (el) { // a quarter of the screen, or (nearly) all of a player
    var vw = W.innerWidth || 0; var vh = W.innerHeight || 0; var v = vw * vh; if (!v) return false
    var r = cut(rectOf(el), vw, vh); var a = area(r)
    if (a >= 0.25 * v) return true
    if (a < 0.04 * v) return false
    var ps = tagsOf(document, 'video'); var fr = tagsOf(document, 'iframe') // laid over the player: covers (nearly) all of it
    var list = []; for (var i = 0; i < ps.length && i < 6; i++) list.push(ps[i]); for (var j = 0; j < fr.length && j < 6; j++) list.push(fr[j])
    for (var m = 0; m < list.length; m++) {
      if (list[m] === el) continue
      var p = cut(rectOf(list[m]), vw, vh); var pa = area(p); if (pa < 0.1 * v) continue
      var x = { left: Math.max(r.left, p.left), top: Math.max(r.top, p.top), right: Math.min(r.right, p.right), bottom: Math.min(r.bottom, p.bottom) }
      if (area(x) >= 0.8 * pa) return true
    }
    return false
  }
  function stack (x, y) { // every element under (x, y), open shadow roots included
    var out = []
    function add (root, fn, depth) {
      var els; try { els = fn(root, x, y) } catch (e) { return }
      for (var i = 0; i < els.length && out.length < 80; i++) { out.push(els[i]); var sr = els[i].shadowRoot; if (sr && shadowPointsOf && depth < 3) add(sr, shadowPointsOf, depth + 1) }
    }
    add(document, pointsOf, 0)
    return out
  }
  var INKED = /^(VIDEO|CANVAS|PICTURE|IFRAME|OBJECT|EMBED|IMG|SVG)$/
  function inked (el) { // something the person sees: a video, a picture, a frame, text
    if (INKED.test(String(el.tagName).toUpperCase())) return true
    for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 3 && /\S/.test(n.nodeValue)) return true
    return false
  }
  function coversOther (els, box, a) { // other content lies under the finger below this box (the page's own, not part of the link); els = stack(point)
    for (var i = 0; i < els.length; i++) {
      var el = els[i]; if (el === document.body || el === document.documentElement) continue
      if (within(el, box) || within(box, el) || (a && (within(el, a) || within(a, el)))) continue
      if (inked(el)) return true
    }
    return false
  }
  function layered (el) { var p = cs(el).position; return p === 'fixed' || p === 'absolute' || p === 'sticky' || p === 'relative' }
  function invisible (el) { return chainOpacity(el) < 0.35 || paintless(el, { n: 40 }) }
  function repeats (a) { // how many links of the page go to the same address
    var h = hrefOf(a); var all = tagsOf(document, 'a'); var c = 0
    for (var i = 0; i < all.length && i < 800; i++) if (all[i].href === h) c++
    return c
  }
  function tiled (a) { // three or more invisible links to this address that together cover most of the screen (a player cut into tiles)
    var vw = W.innerWidth || 0; var vh = W.innerHeight || 0; var v = vw * vh; if (!v) return false
    var h = a.href; var all = tagsOf(document, 'a'); var sum = 0; var n = 0
    for (var i = 0; i < all.length && i < 800; i++) {
      if (all[i].href !== h) continue
      n++; if (n > 60) break
      if (invisible(all[i])) sum += share(rectOf(all[i]), vw, vh)
    }
    return n >= 3 && sum >= 0.45 * v
  }
  /** the ghost the finger landed on (a box of the chain from the touched element up), or null */
  function ghostOf (t, a, pt) {
    var chain = []; var ai = -1
    for (var n = t, k = 0; n && n.nodeType === 1 && k < 60; n = parentOf(n), k++) {
      if (n === document.body || n === document.documentElement) break
      if (hasAttr(n, 'data-aib-ctl') || hasAttr(n, 'data-aib-fs')) return null // the engine's own buttons
      chain.push(n); if (n === a) ai = chain.length - 1
    }
    if (a && a.localName === 'area') { var im = imageOf(a); if (im) { chain.push(im); ai = chain.length - 1 } }
    var i, box, els = null
    var under = function () { return els || (els = stack(pt.x, pt.y)) }
    var bad = !!a && !dead.has(a) && hostile(hrefOf(a))
    for (i = 0; i < chain.length; i++) {
      box = chain[i]
      if (bad && i <= ai && large(box) && coversOther(under(), box, a)) return box // the link (or a box of it) lies over other content
      if (layered(box) && huge(box) && invisible(box)) return box // a box over most of the screen that paints nothing, link or not (and the wrapper above a link)
    }
    if (bad && repeats(a) >= 3) { // a player cut into tiles
      if (tiled(a)) return chain[Math.max(ai, 0)]
      for (i = 0; i <= ai && i < chain.length; i++) if (coversOther(under(), chain[i], a)) return chain[i]
    }
    return null
  }

  /* ---- the last tap ---- */
  var tap = { t: -1e9, enterAt: -1e9, type: '', target: null, ghost: null, opened: 0 }
  var dead = new WeakSet() // links and frames switched off
  function fresh () { return getNow() - tap.t < 6000 }
  function activeOf (ua) { return function () { try { return ua && uaActive ? !!uaActive(ua) : ua ? !!ua.isActive : fresh() } catch (e) { return fresh() } } }
  var active = activeOf(UA)
  function off (el) { try { el.style.setProperty('pointer-events', 'none', 'important'); el.setAttribute('data-aib-blocked', '1') } catch (e) { /* ignore */ } dead.add(el) }
  function targetOf (e) { var p = typeof e.composedPath === 'function' ? e.composedPath() : null; return p && p.length ? p[0] : e.target }
  function pointOf (e) { var p = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]) || e; return { x: +p.clientX || 0, y: +p.clientY || 0 } }
  function onDown (e) {
    if (!e.isTrusted) return
    if (e.type === 'touchstart' && tap.type === 'pointerdown' && getNow() - tap.t < 400) return // (the same touch, already looked at)
    var t = targetOf(e); tap.t = getNow(); tap.type = e.type; tap.opened = 0; tap.target = t; tap.ghost = null
    if (!isEl(t)) { say(fLink, '', 3000); return }
    var a = linkOf(t)
    var g = ghostOf(t, a, pointOf(e)); tap.ghost = g
    var killed = !!(g && a && !dead.has(a) && hostile(hrefOf(a)))
    say(fLink, a && !killed ? hrefOf(a) : '', 3000) // (a ghost link is not "the link the person tapped")
    if (!g) return
    if (killed) { // a transparent link to another site over the page / the player
      off(g); off(a); offTiles(a); log('[AIB] tap guard: blocked an invisible link over the page -> ' + (toUrl(a.href) || {}).hostname); tell(hrefOf(a))
    }
  }
  function offTiles (a) { // the other pieces of a player cut into tiles
    var h = a.href; var all = tagsOf(document, 'a')
    for (var i = 0; i < all.length && i < 800; i++) if (all[i] !== a && all[i].href === h && !dead.has(all[i]) && invisible(all[i])) off(all[i])
  }
  function onClick (e) {
    var t = targetOf(e); var a = isEl(t) ? linkOf(t) : null
    if (!e.isTrusted) { // a script's own click event on a link, for a tap that landed on a ghost (dispatchEvent(new MouseEvent('click')))
      if (a && tap.ghost && fresh() && otherSite(hrefOf(a))) { prevent(e); stopImm(e); log('[AIB] tap guard: script click event on a link over an invisible layer'); tell(hrefOf(a)) }
      return
    }
    if (a && !tap.ghost && !dead.has(a) && e.detail > 0 && hostile(hrefOf(a))) { // a layer the page put under the finger after the touch began (its own pointerdown handler)
      var g = ghostOf(t, a, pointOf(e))
      if (g) { tap.ghost = g; tap.t = getNow(); off(g); off(a); offTiles(a); log('[AIB] tap guard: blocked a link that appeared under the finger -> ' + (toUrl(a.href) || {}).hostname); tell(hrefOf(a)) }
    }
    say(fLink, a && !dead.has(a) ? hrefOf(a) : '', 3000)
    if (a && dead.has(a)) { prevent(e); stopImm(e) } // its pointerdown switched it off; this click must not follow it either
  }
  function onKey (e) { if (e.isTrusted) { tap.t = getNow(); tap.type = 'keydown'; tap.opened = 0; tap.ghost = null; if (e.key === 'Enter') tap.enterAt = getNow() } }

  /* ---- frames over the page that cannot be seen: a tap in a frame never reaches this script, so look at the frames themselves ---- */
  var framesOff = []
  function scanFrames () {
    var fs = tagsOf(document, 'iframe'); if (!fs.length && !framesOff.length) return
    var i, f
    for (i = framesOff.length - 1; i >= 0; i--) { // a frame that fades in is a frame again
      f = framesOff[i]
      if (chainOpacity(f) >= 0.9) { try { f.style.removeProperty('pointer-events'); f.removeAttribute('data-aib-blocked') } catch (e) { /* ignore */ } dead.delete(f); framesOff.splice(i, 1) }
    }
    for (i = 0; i < fs.length && i < 40; i++) {
      f = fs[i]; if (dead.has(f)) continue
      if (large(f) && chainOpacity(f) < 0.35) {
        off(f); framesOff.push(f); recheck = 0; var src = f.src || ''
        log('[AIB] tap guard: switched off an invisible frame over the page -> ' + ((toUrl(src) || {}).hostname || 'about:blank'))
        if (/^https?:/i.test(src)) tell(src)
      }
    }
  }
  var scanAt = 0; var scanned = -1e9; var recheck = 0
  function scanSoon () { // at once when the page changes (a frame must be switched off before a finger can reach it), at most ten times a second
    if (scanAt) return
    scanAt = setT(function () {
      scanAt = 0; scanned = getNow(); try { scanFrames() } catch (e) { /* the page keeps working */ }
      if (framesOff.length && recheck++ < 30) setT(scanSoon, 500) // (a frame that fades in is not a mutation again: look at the ones switched off for a while)
    }, Math.max(0, 100 - (getNow() - scanned)))
  }
  try {
    new MutationObserver(scanSoon).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'src', 'width', 'height'] })
  } catch (e) { /* no observer: the load handlers below still look once */ }

  /* ---- a GET form the person submitted: the app lets that navigation through (POST forms are not checked by the app at all) ---- */
  function onSubmit (e) {
    if (!e.isTrusted) return
    var f = e.target; if (actionIfForm(f) === null) return
    var sub = e.submitter
    var own = function (attr, prop) { return sub && sub.hasAttribute && sub.hasAttribute(attr) ? sub[prop] : null } // (a button without formaction / formmethod answers with the page's own address)
    var u = toUrl(own('formaction', 'formAction') || f.action)
    if (tap.ghost && fresh() && u && otherSite(u.href)) { prevent(e); stopImm(e); log('[AIB] tap guard: form sent by a tap on an invisible layer'); tell(u.href); return } // (a POST is not seen by the app: stop it here)
    if (tap.ghost) return
    var viaTap = !!sub && !!tap.target && fresh() && (sub === tap.target || (typeof sub.contains === 'function' && sub.contains(tap.target))) // the tap was on the submit control
    var viaEnter = getNow() - tap.enterAt < 1500
    if (!viaTap && !viaEnter) return
    var method = String(own('formmethod', 'formMethod') || f.method || 'get').toLowerCase()
    if (method !== 'get') return
    if (!u || (u.protocol !== 'http:' && u.protocol !== 'https:')) return
    say(fForm, u.origin + u.pathname, 2000)
  }

  /* ---- the listeners: now, and again after document.open() (it erases every listener of the document and of its window, ours too) ---- */
  var CAP = { __proto__: null, capture: true }; var CAPQ = { __proto__: null, capture: true, passive: true } // (no prototype: a once / signal on the page's Object.prototype never reaches them)
  function listen () {
    addEL(W, 'pointerdown', onDown, CAPQ)
    addEL(W, 'touchstart', onDown, CAPQ) // (an engine without pointer events)
    addEL(W, 'click', onClick, CAP)
    addEL(W, 'keydown', onKey, CAPQ)
    addEL(W, 'DOMContentLoaded', scanSoon, CAPQ); addEL(W, 'load', scanSoon, CAPQ)
    addEL(W, 'submit', onSubmit, CAP)
  }
  listen()

  /* ---- wrappers that look native (Proxy + toString answer), the style of webrtc_guard.js; they may be made while the page runs (a frame
     covered below): nothing is looked up on the page's objects then (descriptors without a prototype, Proxy and Object.create taken above) ---- */
  var natives = new WeakMap()
  function look (w) { // Function.prototype.toString of window w answers "[native code]" for every wrapper of ours
    try {
      var FP = w.Function.prototype
      var fh = create(null)
      fh.apply = function (t, self, args) { var s = wmGet(natives, self); return s === undefined ? apply(t, self, args) : s }
      var ts = new ProxyC(FP.toString, fh)
      wmSet(natives, ts, 'function toString() { [native code] }')
      defProp(FP, 'toString', { __proto__: null, value: ts, writable: true, configurable: true, enumerable: false })
    } catch (e) { /* the wrappers stay visible in toString only */ }
  }
  function wrap (obj, name, trap) {
    try {
      var d = getDesc(obj, name); if (!d || typeof d.value !== 'function') return
      var h = create(null); h.apply = trap
      var p = new ProxyC(d.value, h)
      wmSet(natives, p, 'function ' + name + '() { [native code] }')
      defProp(obj, name, { __proto__: null, value: p, writable: d.writable, enumerable: d.enumerable, configurable: d.configurable })
    } catch (e) { /* the page keeps the original */ }
  }
  var SAME_WINDOW = /^(_self|_top|_parent)$/
  // own: this window's open (the second window.open for one tap is refused). A covered frame or pop-up has no own copy of the rule:
  // one copy may still start there later (its first document of this origin), and its rule must not count a tap twice.
  function openTrap (Win, isActive, own) {
    return function (t, self, args) {
      var target = args.length > 1 && args[1] != null ? String(args[1]).toLowerCase() : '_blank'
      if (SAME_WINDOW.test(target) || (target !== '' && target !== '_blank' && Win.frames[target])) return apply(t, self, args) // not a new window: navigations are the app's business
      var url = args.length ? String(args[0]) : ''
      if (!isActive()) { log('[AIB] tap guard: window.open without a tap'); return null }
      if (own) {
        if (tap.opened) { log('[AIB] tap guard: second window.open for one tap'); return null }
        tap.opened = 1
      }
      if (tap.ghost && fresh()) { log('[AIB] tap guard: window.open on a tap over an invisible layer'); var u = toUrl(url); if (u) tell(u.href); return null }
      return apply(t, self, args)
    }
  }
  function clickTrap (t, self, args) { // a script clicking a link for the tap that landed on a ghost
    var h = hrefIfAnchor(self)
    if (h !== null && tap.ghost && fresh() && otherSite(h)) { log('[AIB] tap guard: script click on a link over an invisible layer'); tell(h); return undefined }
    return apply(t, self, args)
  }
  function submitTrap (t, self, args) {
    var u = actionIfForm(self)
    if (u !== null && tap.ghost && fresh() && otherSite(u)) { log('[AIB] tap guard: form sent on a tap over an invisible layer'); tell(u); return undefined }
    return apply(t, self, args)
  }
  function guardRealm (R, isActive, own) { // the ways a script of window R opens something without a finger on it
    var EP = null; var FP = null; try { EP = R.HTMLElement.prototype; FP = R.HTMLFormElement.prototype } catch (e) {}
    wrap(R, 'open', openTrap(R, isActive, own))
    wrap(EP, 'click', clickTrap)
    wrap(FP, 'submit', submitTrap); wrap(FP, 'requestSubmit', submitTrap)
  }
  // document.open() (also the one a write to a loaded document makes) erases the listeners of this document and of its window: ours
  // go back, whichever window's open / write / writeln did it
  function relisten (t, self, args) { try { return apply(t, self, args) } finally { if (self === DOC) listen() } }
  function keepListening (R) { var DP = null; try { DP = R.Document.prototype } catch (e) {} wrap(DP, 'open', relisten); wrap(DP, 'write', relisten); wrap(DP, 'writeln', relisten) }
  look(W)
  guardRealm(W, active, true)
  keepListening(W)
  var coveredDocs = new WeakSet()
  function cover (R) { // install(w) of the block below: every other window of this origin that the page can reach, once per document
    if (R === W) return
    var d = null; try { d = docOf ? docOf(R) : R.document } catch (e) { return }
    if (!d || wsHas(coveredDocs, d)) return
    wsAdd(coveredDocs, d)
    if (!hasOwn(R, MARK)) try { defProp(R, MARK, { __proto__: null, value: 1 }) } catch (e) {} // an empty frame or pop-up: no copy runs there
    look(R)
    var ua = null; try { ua = R.navigator.userActivation } catch (e) {}
    guardRealm(R, activeOf(ua), false) // (a copy of its own, if any, keeps its own rules: these only add this document's taps)
    keepListening(R)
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

  coverWindows(W, MARK, cover, natives)
})()
