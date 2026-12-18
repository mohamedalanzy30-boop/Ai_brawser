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
  var NONCE = 'AIB_NONCE'

  /* ---- natives taken now, before the page's scripts run (only what the guard needs to stay out of the page's way) ---- */
  var apply = Reflect.apply; var defProp = Object.defineProperty; var getDesc = Object.getOwnPropertyDescriptor
  var uncurry = Function.prototype.bind.bind(Function.prototype.call) // uncurry(f)(self, a, b) === f.call(self, a, b)
  var addEL = uncurry(EventTarget.prototype.addEventListener)
  var stopImm = uncurry(Event.prototype.stopImmediatePropagation); var prevent = uncurry(Event.prototype.preventDefault)
  var wmGet = uncurry(WeakMap.prototype.get); var wmSet = uncurry(WeakMap.prototype.set)
  var getCS = W.getComputedStyle; var getNow = Date.now; var ELEMENT = Element; var ANCHOR = HTMLAnchorElement; var FORM = HTMLFormElement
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
  function active () { return UA ? !!UA.isActive : fresh() }
  function off (el) { try { el.style.setProperty('pointer-events', 'none', 'important'); el.setAttribute('data-aib-blocked', '1') } catch (e) { /* ignore */ } dead.add(el) }
  function targetOf (e) { var p = typeof e.composedPath === 'function' ? e.composedPath() : null; return p && p.length ? p[0] : e.target }
  function pointOf (e) { var p = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]) || e; return { x: +p.clientX || 0, y: +p.clientY || 0 } }
  function onDown (e) {
    if (!e.isTrusted) return
    if (e.type === 'touchstart' && tap.type === 'pointerdown' && getNow() - tap.t < 400) return // (the same touch, already looked at)
    var t = targetOf(e); tap.t = getNow(); tap.type = e.type; tap.opened = 0; tap.target = t; tap.ghost = null
    if (!t || t.nodeType !== 1 || !(t instanceof ELEMENT)) { say(fLink, '', 3000); return }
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
    var t = targetOf(e); var a = t instanceof ELEMENT ? linkOf(t) : null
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
  addEL(W, 'pointerdown', onDown, { capture: true, passive: true })
  addEL(W, 'touchstart', onDown, { capture: true, passive: true }) // (an engine without pointer events)
  addEL(W, 'click', onClick, { capture: true })
  addEL(W, 'keydown', function (e) { if (e.isTrusted) { tap.t = getNow(); tap.type = 'keydown'; tap.opened = 0; tap.ghost = null; if (e.key === 'Enter') tap.enterAt = getNow() } }, { capture: true, passive: true })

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
  addEL(W, 'DOMContentLoaded', scanSoon, { capture: true, passive: true }); addEL(W, 'load', scanSoon, { capture: true, passive: true })

  /* ---- a GET form the person submitted: the app lets that navigation through (POST forms are not checked by the app at all) ---- */
  addEL(W, 'submit', function (e) {
    if (!e.isTrusted) return
    var f = e.target; if (!(f instanceof FORM)) return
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
  }, { capture: true })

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
