// Reading mode's extractor (plan phase 4 B). MainActivity.openReader runs this in the page on screen (evaluateJavascript) and gets back
// one JSON text, {"v":1,"title":"…","lang":"…","b":[blocks]}, or null when the page holds no article. Blocks:
//   {k:'p'|'q'|'c'|'pre', x}  paragraph, quote, picture caption, preformatted     {k:'h', l:2|3|4, x}  heading
//   {k:'ul'|'ol', i:[text]}   list                                               {k:'img', s:url, x:alt}  picture
//   {k:'t', r:[[cell]]}       data table
// The app reads that text as data (Reader.parse checks every part, keeps only http/https addresses, caps sizes) and builds the page
// itself, so a hostile page can change only the words reading mode shows, never the app. Plain DOM reading: no network, no storage.
// Scoring is the usual idea (paragraph text collects at its parent and grandparent, link-heavy and navigation-like parts count
// for nothing), written from scratch and tested in engine-tests/reader.js.
(function () {
  'use strict'
  try {
    var D = document, B = D.body
    if (!B) return null
    var MAX_BLOCKS = 2500, MAX_CHARS = 300000
    var SKIP = { script: 1, style: 1, noscript: 1, template: 1, iframe: 1, frame: 1, object: 1, embed: 1, svg: 1, canvas: 1, video: 1, audio: 1,
      button: 1, select: 1, input: 1, textarea: 1, form: 1, nav: 1, aside: 1, footer: 1, header: 1, dialog: 1, menu: 1, head: 1, link: 1, meta: 1,
      map: 1, datalist: 1, option: 1, math: 1 }
    var INLINE = { a: 1, span: 1, b: 1, strong: 1, i: 1, em: 1, u: 1, small: 1, sup: 1, sub: 1, mark: 1, abbr: 1, cite: 1, code: 1, kbd: 1, q: 1,
      time: 1, bdi: 1, bdo: 1, font: 1, label: 1, big: 1, s: 1, del: 1, ins: 1, dfn: 1, var: 1, samp: 1, wbr: 1, data: 1, ruby: 1, rt: 1, rp: 1 }
    var BLOCKY = 'p,div,ul,ol,li,figure,table,h1,h2,h3,h4,h5,h6,blockquote,pre,img,picture,section,article'
    // class or id words of a part that is not the article: comments, shares, ads, related links, menus, banners
    var BAD = /(?:^|[\s_-])(?:comment|comments|commentlist|disqus|share|sharing|shares|social|promo|promoted|advert|advertisement|ad|ads|adslot|sponsor|sponsored|related|recommended|recirculation|sidebar|menu|navbar|nav|navigation|footer|cookie|cookies|consent|gdpr|popup|modal|newsletter|subscribe|subscription|breadcrumb|breadcrumbs|toolbar|widget|outbrain|taboola|paywall|signup|login|author-box|authorbox|pagination|pager|tags|tag-list|print)(?:$|[\s_-])/i

    function norm (s) { return String(s == null ? '' : s).replace(/[\s\u00a0]+/g, ' ').trim() }
    function txt (e) { return norm(e.textContent) }
    function idc (e) {
      var c = typeof e.className === 'string' ? e.className : (e.getAttribute && e.getAttribute('class')) || ''
      return (e.id || '') + ' ' + c
    }
    function unlikely (e) { return !!SKIP[e.tagName.toLowerCase()] || BAD.test(idc(e)) }
    function hidden (e) {
      if (e.hidden || e.getAttribute('aria-hidden') === 'true') return true
      var s = window.getComputedStyle(e)
      // no box at all: this element or one around it is display:none. A closed <details> is not hidden: Chromium still gives its answer a box, so question and answer are read
      return s.display === 'none' || s.visibility === 'hidden' || s.visibility === 'collapse' || e.getClientRects().length === 0
    }
    function linkText (e) {
      var n = 0, as = e.getElementsByTagName('a')
      for (var i = 0; i < as.length && i < 400; i++) n += txt(as[i]).length
      return n
    }
    function density (e, len) { return len > 0 ? Math.min(1, linkText(e) / len) : 0 }

    // ---- 1. which element holds the article: paragraph text collects at the parent and the grandparent
    var score = new Map(), paras = B.querySelectorAll('p, pre')
    function ancestorsBad (p) {
      for (var c = p.parentElement, n = 0; c && c !== B && n < 4; c = c.parentElement, n++) if (unlikely(c)) return true
      return false
    }
    function give (e, pts) { score.set(e, (score.get(e) || 0) + pts) }
    for (var i = 0; i < paras.length && i < 6000; i++) {
      var p = paras[i], t = txt(p)
      if (t.length < 30 || ancestorsBad(p) || hidden(p)) continue
      var par = p.parentElement
      if (!par) continue
      var pts = 1 + (t.split(/[,،，;؛.。]/).length - 1) + Math.min(Math.floor(t.length / 100), 3)
      give(par, pts)
      if (par.parentElement) give(par.parentElement, pts / 2)
    }
    // text written straight into a <div>, <section>, <td> (paragraphs split by <br><br>) counts like a paragraph of its own
    var tw = D.createTreeWalker(B, 4), own = new Map(), ownSep = new Map(), tn, seen = 0
    while ((tn = tw.nextNode()) && seen++ < 20000) {
      var pe = tn.parentElement, nv = tn.nodeValue
      if (!pe || !/^(div|section|article|main|td|dd)$/i.test(pe.tagName) || nv.length < 20) continue
      own.set(pe, (own.get(pe) || 0) + norm(nv).length)
      ownSep.set(pe, (ownSep.get(pe) || 0) + nv.split(/[,،，;؛.。]/).length - 1)
    }
    own.forEach(function (len, pe) {
      if (len < 80 || ancestorsBad(pe) || unlikely(pe) || hidden(pe) || !pe.parentElement) return
      var pts = 1 + (ownSep.get(pe) || 0) + Math.min(Math.floor(len / 100), 3)
      give(pe.parentElement, pts)
      if (pe.parentElement.parentElement) give(pe.parentElement.parentElement, pts / 2)
    })
    var top = null, topScore = 0
    score.forEach(function (s, e) {
      if (e === D.documentElement) return
      var len = txt(e).length
      s *= 1 - density(e, len)
      score.set(e, s)
      if (s > topScore) { topScore = s; top = e }
    })
    if (!top || topScore < 5) return null
    var root = top
    for (var a = top.parentElement; a && a !== B; a = a.parentElement) { // an <article> or <main> around it that it mostly fills holds the rest of the text
      var at = a.tagName.toLowerCase()
      if (at === 'article' || at === 'main' || a.getAttribute('role') === 'main' || a.getAttribute('itemprop') === 'articleBody') {
        if (txt(top).length >= 0.5 * txt(a).length) root = a
        else break
      }
    }

    // ---- 2. its parts in reading order
    var blocks = [], chars = 0, stop = false, run = '', kind = 'p', seenImg = {}
    var h1 = root.querySelector('h1')
    var title = h1 ? txt(h1) : ''
    if (title.length < 3) { var og = D.querySelector('meta[property="og:title"]'); title = og ? norm(og.getAttribute('content')) : '' }
    if (!title) title = norm(D.title)
    title = title.slice(0, 300)

    function push (b, n) {
      if (blocks.length >= MAX_BLOCKS || chars >= MAX_CHARS) { stop = true; return }
      var last = blocks[blocks.length - 1]
      if (last && last.k === b.k && last.x === b.x && last.s === b.s && b.x !== undefined) return // the same part twice in a row
      blocks.push(b); chars += n
    }
    function flush () {
      var r = run; run = ''
      // two or more line breaks are a paragraph break; a single one is a space
      var parts = r.split(/\n[\s]*\n/)
      for (var j = 0; j < parts.length; j++) {
        var x = norm(parts[j].replace(/\n/g, ' '))
        if (x.length) push({ k: kind, x: x.slice(0, 20000) }, x.length)
      }
    }
    function image (img) {
      var src = img.currentSrc || img.getAttribute('src') || ''
      var lazy = img.getAttribute('data-src') || img.getAttribute('data-lazy-src') || img.getAttribute('data-original') || ''
      var placeholder = !!lazy && (!src || /^data:/i.test(src) || /placeholder|blank|spacer|1x1|loading/i.test(src)) // the real picture is not loaded yet
      if (placeholder) src = lazy
      try { src = new URL(src, D.baseURI).href } catch (e) { return }
      if (!/^https?:\/\//i.test(src) || seenImg[src]) return
      var r = img.getBoundingClientRect()
      // the size it is shown at counts first (a 24 px icon cut from a big file is an icon); not shown: its own size, then its attributes
      var w = r.width || (placeholder ? 0 : img.naturalWidth) || +img.getAttribute('width') || 0
      var h = r.height || (placeholder ? 0 : img.naturalHeight) || +img.getAttribute('height') || 0
      if ((w && w < 150) || (h && h < 60)) return // icons, avatars, spacers, tracking pixels
      if (!w && !lazy && !img.alt) return
      seenImg[src] = 1
      flush()
      push({ k: 'img', s: src.slice(0, 2000), x: norm(img.alt).slice(0, 300) }, 40)
    }
    function table (t) {
      var rows = t.rows, out = []
      if (!rows || rows.length < 2 || rows.length > 60) return false
      if (t.querySelector('p,ul,ol,h1,h2,h3,h4,h5,h6,table table,img,div,pre,blockquote')) return false // a layout table: its cells are walked
      if (density(t, txt(t).length) > 0.5) return true // a table of links (a navigation box): nothing to read, and not walked
      for (var r = 0; r < rows.length; r++) {
        var cells = rows[r].cells, row = []
        for (var c = 0; c < cells.length && c < 10; c++) row.push(txt(cells[c]).slice(0, 400))
        if (row.some(function (x) { return x.length })) out.push(row)
      }
      if (out.length < 2) return false
      flush(); push({ k: 't', r: out }, out.length * 20)
      return true
    }
    function list (l) {
      var items = [], lis = l.children
      for (var j = 0; j < lis.length && items.length < 400; j++) {
        if (lis[j].tagName.toLowerCase() !== 'li' || hidden(lis[j])) continue
        var x = txt(lis[j])
        if (x.length) items.push(x.slice(0, 2000))
      }
      var len = txt(l).length
      if (!items.length || (density(l, len) > 0.6 && len < 800)) return // a link list is a menu, not reading
      flush(); push({ k: l.tagName.toLowerCase() === 'ol' ? 'ol' : 'ul', i: items }, len)
    }
    function walk (n) {
      for (var c = n.firstChild; c && !stop; c = c.nextSibling) {
        if (c.nodeType === 3) { run += c.nodeValue; continue }
        if (c.nodeType !== 1) continue
        var tag = c.tagName.toLowerCase()
        if (tag === 'br') { run += '\n'; continue }
        if (SKIP[tag] || BAD.test(idc(c)) || hidden(c)) continue
        if (tag === 'img') { image(c); continue }
        if (INLINE[tag] && !c.querySelector(BLOCKY)) { run += c.textContent; continue }
        if (INLINE[tag]) { walk(c); continue } // an inline part that holds a block or a picture (a linked photo)
        flush()
        if (/^h[1-6]$/.test(tag)) {
          var ht = txt(c)
          if (ht.length && ht !== title) push({ k: 'h', l: tag === 'h1' || tag === 'h2' ? 2 : tag === 'h3' ? 3 : 4, x: ht.slice(0, 500) }, ht.length)
        } else if (tag === 'ul' || tag === 'ol') list(c)
        else if (tag === 'table') { if (!table(c)) walk(c) }
        else if (tag === 'pre') {
          var pt = (c.textContent || '').replace(/\s+$/, '').slice(0, 20000)
          if (pt.length) push({ k: 'pre', x: pt }, pt.length)
        } else if (tag === 'figcaption') { var ft = txt(c); if (ft.length) push({ k: 'c', x: ft.slice(0, 600) }, ft.length) }
        else if (tag === 'hr') { /* a rule: nothing to read */ }
        else {
          var was = kind
          if (tag === 'blockquote') kind = 'q'
          walk(c); flush()
          kind = was
        }
      }
    }
    walk(root); flush()
    if (chars < 400) return null // not an article: a menu, a form, a short message
    return JSON.stringify({ v: 1, title: title, lang: norm(D.documentElement.lang).slice(0, 20), b: blocks })
  } catch (e) {
    return null
  }
})()
