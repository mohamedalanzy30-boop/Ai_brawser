// Reading mode's extractor (assets/reader_extract.js, plan phase 4 B), run in real Chromium on pages the way MainActivity.openReader
// runs it (evaluateJavascript of the file's text in the page on screen). It must keep the article (its title, paragraphs, headings,
// quote, list, code, pictures with captions, a data table), leave out everything around it (menus, related links, comments, share
// buttons, footer, hidden parts, ads), find nothing in a page that holds no article, give only http/https picture addresses, and stay
// inside its limits on a hostile or huge page. What it returns is only data: Reader.parse (ReaderTest) checks it again in the app.
const { run, check, fs, path } = require('./lib')
const SRC = fs.readFileSync(process.env.READER_JS || path.join(__dirname, '../android/app/src/main/assets/reader_extract.js'), 'utf8') // READER_JS: a changed copy, to see each guard's test fail
const SITE = 'https://news.example'

const SENT = [
  'The council voted on Tuesday to rebuild the old bridge, a project that has been argued over for nearly ten years.',
  'Engineers said the new crossing would carry twice the traffic, and that work could start before the end of the spring.',
  'Residents who live near the river were mostly in favour, although several asked who would pay for the diversions.',
  'A report from the transport office, published last week, put the total cost well below the first estimate.',
  'Nobody at the meeting disputed that the old structure was unsafe, only how quickly it should be replaced.',
  'The mayor promised a public meeting in the autumn, where the plans and the timetable would be shown in full.']
const P = (i) => SENT[i % SENT.length] + ' ' + SENT[(i + 1) % SENT.length]
const LONG = (word, n) => (word + ' ').repeat(n).trim()
/** the same page scaffolding for the article tests: menus, banner, sidebar, comments, footer around the part that must stay */
const NEWS = `<!doctype html><html lang="en"><head><title>Bridge vote | The Daily Site</title><meta property="og:title" content="Bridge vote | The Daily Site"></head>
<body class="has-sidebar home-page"><div id="cookie-banner" class="cookie-consent"><p>${LONG('We use cookies to give you the best possible experience on this site.', 3)} <a href="/c">Accept</a></p></div>
<header class="site-header"><a href="/">The Daily Site</a><nav><ul><li><a href="/w">World</a></li><li><a href="/s">Sport</a></li><li><a href="/t">Tech</a></li></ul></nav></header>
<div id="page" class="site"><main id="content"><article class="post">
<header><h1>Council votes to rebuild the old bridge</h1><div class="byline">By A. Writer, 3 May</div></header>
<div class="entry-content">
<p>${P(0)}</p>
<p>${P(1)}</p>
<figure><img src="/img/bridge.svg" width="800" height="450" alt="The old bridge at dusk"><figcaption>The old bridge at dusk, looking north.</figcaption></figure>
<h2>What it will cost</h2>
<p>${P(2)}</p>
<blockquote><p>${P(3)}</p></blockquote>
<ul><li>Work starts in spring</li><li>Two lanes each way</li><li>A footpath on the east side</li></ul>
<pre>step 1
  step 2</pre>
<p style="display:none">${LONG('Hidden paragraph that must not show up in reading mode.', 3)}</p>
<div style="display:none"><p>${LONG('Another hidden paragraph inside a hidden box that must not show up either.', 3)}</p></div>
<div class="share-buttons"><p>${LONG('Share this story on social media networks by clicking the buttons below it now.', 2)}</p></div>
<p>${P(4)}</p>
</div>
<aside class="related"><h3>Related stories</h3><ul><li><a href="/1">Related story one about trains</a></li><li><a href="/2">Related story two about buses</a></li><li><a href="/3">Related story three about roads</a></li></ul></aside>
</article>
<section id="comments" class="comments"><h2>Comments</h2>
<div class="comment"><p>${LONG('First reader comment that is long enough to look like a real one, with many words in it.', 2)}</p></div>
<div class="comment"><p>${LONG('Second reader comment that is also long, because people like to write a great deal below articles.', 2)}</p></div></section>
</main><aside class="sidebar"><p>${LONG('Sidebar promotion text that is long enough to count as a paragraph in a naive scoring pass over the page.', 2)}</p></aside></div>
<footer><p>${LONG('Copyright footer text that is long enough to count as a paragraph in a naive scoring pass over the page.', 2)}</p></footer></body></html>`

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450"><rect width="800" height="450" fill="#468"/></svg>'

run('reading mode extractor: the article stays, what surrounds it goes, nothing is found where there is no article', async (browser) => {
  const ctx = await browser.newContext({ viewport: { width: 400, height: 800 } })
  await ctx.route(SITE + '/**', r => {
    const u = new URL(r.request().url())
    if (u.pathname.endsWith('.svg')) return r.fulfill({ contentType: 'image/svg+xml', body: SVG })
    const html = pages[u.pathname.slice(1)]
    return html === undefined ? r.fulfill({ status: 404, body: 'no' }) : r.fulfill({ contentType: 'text/html; charset=utf-8', body: html })
  })
  const pages = {}
  /** loads [html] as a page of the fake site and runs the extractor the way the app does; returns { raw, a (parsed or null), ms } */
  const extract = async (name, html) => {
    pages[name] = html
    const page = await ctx.newPage()
    page.on('pageerror', e => console.log('   [pageerror ' + name + ']', e.message))
    await page.goto(SITE + '/' + name, { waitUntil: 'load' })
    const t0 = Date.now()
    const raw = await page.evaluate(SRC)
    const ms = Date.now() - t0
    await page.close()
    let a = null
    if (raw !== null) { check(typeof raw === 'string', name + ': a text comes back, not an object', typeof raw); a = JSON.parse(raw) }
    return { raw, a, ms }
  }
  const kinds = (a) => a.b.map(b => b.k + (b.k === 'h' ? b.l : '')).join(' ')
  const all = (a) => a.b.map(b => [b.x, ...(b.i || []), ...((b.r || []).flat())].filter(Boolean).join(' ')).join('\n')

  // ---- a news page
  const n = await extract('news', NEWS)
  check(n.a && n.a.v === 1 && n.a.title === 'Council votes to rebuild the old bridge' && n.a.lang === 'en', 'news: the title is the article\'s own heading, not the page title with the site name', n.a && [n.a.v, n.a.title, n.a.lang])
  check(n.a && kinds(n.a) === 'p p img c h2 p q ul pre p', 'news: the parts come in reading order (paragraphs, picture, caption, heading, quote, list, code)', n.a && kinds(n.a))
  const img = n.a && n.a.b.find(b => b.k === 'img')
  check(img && img.s === SITE + '/img/bridge.svg' && img.x === 'The old bridge at dusk', 'news: the picture is an absolute address with its description', img)
  const list = n.a && n.a.b.find(b => b.k === 'ul')
  check(list && list.i.length === 3 && list.i[2] === 'A footpath on the east side', 'news: the list keeps its items', list)
  check(n.a && n.a.b.find(b => b.k === 'pre').x === 'step 1\n  step 2', 'news: code keeps its line breaks and indentation')
  check(n.a && n.a.b[0].x === P(0) && n.a.b.find(b => b.k === 'q').x === P(3), 'news: paragraph and quote text are whole', n.a && n.a.b[0].x)
  const text = n.a ? all(n.a) : ''
  for (const gone of ['World', 'Sport', 'Related story', 'Hidden paragraph', 'Another hidden', 'Share this story', 'First reader comment', 'Second reader comment', 'Sidebar promotion', 'Copyright footer', 'cookies', 'By A. Writer', 'Comments'])
    check(!text.includes(gone), 'news: «' + gone + '» is not in the article')
  check(n.ms < 1500, 'news: the extractor is quick', n.ms + ' ms')

  // ---- the same page with Arabic text and a right-to-left document
  const ar = await extract('ar', `<!doctype html><html lang="ar" dir="rtl"><head><title>مقال</title></head><body><nav><a href="/">الرئيسية</a></nav><article><h1>إعادة بناء الجسر القديم</h1>
<p>${LONG('صوّت المجلس يوم الثلاثاء على إعادة بناء الجسر القديم، وهو مشروع كثر الجدل حوله منذ نحو عشر سنوات، وقال المهندسون إن العبور الجديد سيحمل ضعف الحركة.', 2)}</p>
<p>${LONG('وأشار التقرير الصادر الأسبوع الماضي إلى أن التكلفة الإجمالية أقل بكثير من التقدير الأول، ولم يعترض أحد على أن البنية القديمة غير آمنة.', 2)}</p></article></body></html>`)
  check(ar.a && ar.a.title === 'إعادة بناء الجسر القديم' && ar.a.lang === 'ar' && ar.a.b.length === 2 && ar.a.b[0].x.startsWith('صوّت المجلس') && !all(ar.a).includes('الرئيسية'),
    'arabic: the title, the language and the two paragraphs are kept, the menu is not', ar.a && [ar.a.title, ar.a.lang, ar.a.b.length])

  // ---- paragraphs separated with <br><br> inside one <div>, with bold and a link inside the third
  const br = await extract('br', `<!doctype html><html><head><title>Story</title></head><body><div id="post"><h1>A story told with line breaks</h1><div class="text">${P(0)}<br><br>${P(1)}<br> <br>Third paragraph with <b>bold</b> and a <a href="/x">link</a> in it, ${P(2)}<br>second line of the third paragraph.</div></div></body></html>`)
  check(br.a && kinds(br.a) === 'p p p' && br.a.b[2].x.startsWith('Third paragraph with bold and a link in it,') && br.a.b[2].x.endsWith('second line of the third paragraph.') && !br.a.b[2].x.includes('\n'),
    'br: two line breaks split paragraphs, one is a space, bold and links keep their words', br.a && br.a.b.map(b => b.x.slice(0, 30)))

  // ---- the body split into sections with deeper nesting: the <article> around them is taken whole
  const sec = await extract('sections', `<!doctype html><html><head><title>Sections</title></head><body><article><h1>A long read in sections</h1>
<section class="intro"><div><p>${P(0)}</p></div></section>
<section class="one"><div><p>${P(1)}</p><p>${P(2)}</p><p>${P(3)}</p></div></section>
<section class="two"><div><h2>Part two</h2><p>${P(4)}</p></div></section></article>
<div class="footer-links"><p>${LONG('Footer links paragraph, long enough to be scored as text of its own on this page.', 2)}</p></div></body></html>`)
  check(sec.a && kinds(sec.a) === 'p p p p h2 p' && sec.a.b[0].x === P(0) && !all(sec.a).includes('Footer links'), 'sections: the intro and every section are in, in order, and the footer is not', sec.a && kinds(sec.a))

  // ---- a data table stays as rows; a table of links does not
  const tab = await extract('table', `<!doctype html><html><head><title>Table</title></head><body><article><h1>Doses by weight</h1><p>${P(0)}</p>
<table><tr><th>Weight</th><th>Dose</th></tr><tr><td>10 kg</td><td>5 mg</td></tr><tr><td>20 kg</td><td>10 mg</td></tr></table><p>${P(1)}</p>
<table class="navbox"><tr><td><a href="/a">Alpha topic</a></td><td><a href="/b">Beta topic</a></td></tr><tr><td><a href="/c">Gamma topic</a></td><td><a href="/d">Delta topic</a></td></tr></table><p>${P(2)}</p></article></body></html>`)
  const t = tab.a && tab.a.b.find(b => b.k === 't')
  check(tab.a && kinds(tab.a) === 'p t p p' && t.r.length === 3 && t.r[0].join('|') === 'Weight|Dose' && t.r[2].join('|') === '20 kg|10 mg' && !all(tab.a).includes('Alpha topic'),
    'table: the data table keeps its rows and cells, the navigation box is dropped', tab.a && [kinds(tab.a), t && t.r])

  // ---- lazy pictures take their real address; icons, pixels and the placeholder's own size do not count
  const lazy = await extract('lazy', `<!doctype html><html><head><title>Lazy</title></head><body><article><h1>Pictures</h1><p>${P(0)}</p>
<img src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==" data-src="/img/lazy.svg" width="600" height="340" alt="Lazy one">
<a href="/big"><img src="/img/linked.svg" alt="A linked photo"></a><img src="/img/pixel.gif" width="1" height="1" alt=""><img src="/img/icon.svg" width="24" height="24" alt="icon">
<p>${P(1)}</p><img src="/img/linked.svg" alt="The same photo again"><p>${P(2)}</p></article></body></html>`)
  check(lazy.a && lazy.a.b.filter(b => b.k === 'img').map(b => b.s + '|' + b.x).join(',') === `${SITE}/img/lazy.svg|Lazy one,${SITE}/img/linked.svg|A linked photo`,
    'lazy: the data-src address is used, a linked photo is found, the pixel, the icon and a repeated photo are not', lazy.a && lazy.a.b.filter(b => b.k === 'img'))

  // ---- a short story between a long comment thread and a box of headlines: the story is what is read, not whatever has more paragraphs
  const noisy = await extract('noisy', `<!doctype html><html><head><title>Short story</title></head><body><main><article><h1>A short story with a long thread</h1>
<div class="entry"><p>${P(0)}</p><p>${P(1)}</p><p>${P(2)}</p>
<ul class="links"><li><a href="/a">Read the full story about the trains</a></li><li><a href="/b">Read the full story about the buses</a></li><li><a href="/c">Read the full story about the roads</a></li></ul>
<details><summary>Frequently asked</summary><p>${LONG('Collapsed answer that is shown only after a tap on its question and is long enough to count as text.', 2)}</p></details>
<p aria-hidden="true">${LONG('Decorative copy of a paragraph that a screen reader is told to skip, long enough to count as text.', 2)}</p>
<p>${P(3)}</p></div></article>
<section class="comments">${Array.from({ length: 12 }, (_, i) => `<div class="comment"><p>Comment number ${i}: ${P(i)}</p></div>`).join('')}</section>
<div class="more-stories">${Array.from({ length: 40 }, (_, i) => `<p><a href="/story/${i}">Headline number ${i} that is long enough to be scored as a paragraph of its own</a></p>`).join('')}</div></main></body></html>`)
  check(noisy.a && kinds(noisy.a) === 'p p p p p p' && noisy.a.b[0].x === P(0) && noisy.a.b[3].x === 'Frequently asked' && noisy.a.b[4].x.startsWith('Collapsed answer'),
    'noisy: the story is what is read (a collapsed <details> keeps its question and its answer), nothing from the thread or the headlines', noisy.a && kinds(noisy.a))
  for (const gone of ['Comment number', 'Headline number', 'Read the full story', 'Decorative copy'])
    check(noisy.a && !all(noisy.a).includes(gone), 'noisy: «' + gone + '» is not in the article', noisy.a && all(noisy.a).slice(0, 120))

  // ---- a layout table (its cells hold paragraphs) is walked, not made a data table
  const layout = await extract('layout', `<!doctype html><html><head><title>Layout</title></head><body><article><h1>Laid out in a table</h1><p>${P(0)}</p><p>${P(1)}</p>
<table><tr><td><p>${P(2)}</p></td><td><p>${P(3)}</p></td></tr><tr><td><p>${P(4)}</p></td><td><p>${P(5)}</p></td></tr></table><p>${P(6)}</p></article></body></html>`)
  check(layout.a && kinds(layout.a) === 'p p p p p p p', 'layout: a table whose cells hold paragraphs is read paragraph by paragraph, not made a data table', layout.a && kinds(layout.a))

  // ---- text that is in the page but not shown (a second layout for small screens, hidden by a rule of the page) must not win the scoring
  const dup = await extract('dup', `<!doctype html><html><head><title>Duplicate</title><style>.small-screens { display: none }</style></head><body>
<div class="small-screens">${Array.from({ length: 14 }, (_, i) => `<p>${P(i)} Copy ${i}.</p>`).join('')}</div>
<article><h1>The story shown</h1><p>${P(0)}</p><p>${P(1)}</p><p>${P(2)}</p></article></body></html>`)
  check(dup.a && kinds(dup.a) === 'p p p' && !all(dup.a).includes('Copy '), 'dup: a hidden copy of the page with more paragraphs does not win', dup.a && [kinds(dup.a), all(dup.a).slice(0, 80)])

  // ---- no article: a login page, a menu page, a page with one short paragraph
  const login = await extract('login', `<!doctype html><html><head><title>Sign in</title></head><body><form><h1>Sign in</h1><label>Email <input></label><label>Password <input type="password"></label><button>Go</button><p>Forgot your password? Ask for a new one by email.</p></form></body></html>`)
  check(login.raw === null, 'login page: nothing to read', login.raw && login.raw.slice(0, 80))
  const menu = await extract('menu', `<!doctype html><html><head><title>Menu</title></head><body><h1>Sections</h1><ul>${Array.from({ length: 40 }, (_, i) => `<li><a href="/s${i}">Section number ${i} of the site</a></li>`).join('')}</ul></body></html>`)
  check(menu.raw === null, 'menu page: a list of links is not an article', menu.raw && menu.raw.slice(0, 80))
  const short = await extract('short', `<!doctype html><html><head><title>Short</title></head><body><article><h1>Short note</h1><p>${SENT[0]}</p></article></body></html>`)
  check(short.raw === null, 'short page: one sentence is not an article', short.raw && short.raw.slice(0, 80))
  const brief = await extract('brief', `<!doctype html><html><head><title>Brief</title></head><body><article><h1>Three lines</h1><p>${SENT[0]}</p><p>${SENT[1]}</p><p>${SENT[2]}</p></article></body></html>`)
  check(brief.raw === null, 'brief page: three sentences that score well are still too little to be an article', brief.raw && brief.raw.slice(0, 80))
  const empty = await extract('empty', '<!doctype html><html><head><title>Empty</title></head><body></body></html>')
  check(empty.raw === null, 'empty page: nothing', empty.raw)

  // ---- a hostile page: bad addresses, scripts and styles in the text, a thousand-fold page, a text without end
  const bad = await extract('hostile', `<!doctype html><html><head><title>Hostile</title><style>.x{color:red}</style><script>window.__x = 1</script></head><body><article><h1>Hostile page</h1>
<p>${P(0)} <script>document.title = 'pwned'</script><style>p { color: blue }</style></p>
<img src="javascript:alert(1)" width="300" height="200" alt="js"><img src="data:image/png;base64,iVBORw0KGgo=" width="300" height="200" alt="data"><img src="file:///etc/passwd" width="300" height="200" alt="file"><img src="data:image/svg+xml;base64,${Buffer.from(SVG).toString('base64')}" width="300" height="200" alt="a data picture that really shows">
<img src="blob:https://news.example/1234" width="300" height="200" alt="blob"><img src="ftp://news.example/a.png" width="300" height="200" alt="ftp"><img src="//news.example/img/proto.svg" width="300" height="200" alt="protocol relative">
<script style="display:block">var visibleScript = 'secret-code'</script><style style="display:block">.leak { color: green }</style>
<p>${P(1)}</p><p>${'x'.repeat(100000)}</p><pre>${'y'.repeat(100000)}</pre><p>${P(2)}</p></article></body></html>`)
  check(bad.a && bad.a.b.filter(b => b.k === 'img').map(b => b.s).join() === SITE + '/img/proto.svg', 'hostile: only the http/https picture is passed on, made absolute (a data: picture that really shows is not)', bad.a && bad.a.b.filter(b => b.k === 'img').map(b => b.s))
  check(bad.a && !all(bad.a).includes('pwned') && !all(bad.a).includes('color:') && !all(bad.a).includes('secret-code') && !all(bad.a).includes('.leak'), 'hostile: script and style text are not article text, even when the page makes them visible', bad.a && all(bad.a).slice(0, 200))
  check(bad.a && Math.max(...bad.a.b.map(b => (b.x || '').length)) <= 20000 && bad.a.b.length === 6, 'hostile: a text without end, in a paragraph or in code, is cut at 20000 characters', bad.a && bad.a.b.map(b => (b.x || b.s || '').length))
  const huge = await extract('huge', `<!doctype html><html><head><title>Huge</title></head><body><article><h1>A very long page</h1>${Array.from({ length: 6000 }, (_, i) => `<p>${P(i)} Paragraph number ${i}.</p>`).join('')}</article></body></html>`)
  check(huge.a && huge.a.b.length <= 2500 && huge.raw.length < 700000 && huge.ms < 8000, 'huge: 6000 paragraphs give at most 2500 blocks and 300,000 characters, in a few seconds', huge.a && [huge.a.b.length, huge.raw.length, huge.ms + ' ms'])
  const deep = await extract('deep', `<!doctype html><html><head><title>Deep</title></head><body><article><h1>Deeply nested</h1>${'<div>'.repeat(400)}<p>${P(0)}</p><p>${P(1)}</p><p>${P(2)}</p>${'</div>'.repeat(400)}</article></body></html>`)
  check(deep.a && deep.a.b.length === 3, 'deep: 400 nested boxes are walked without overflowing the stack', deep.a && deep.a.b.length)

  // ---- a page that takes the extractor's built-ins away (what a hostile page can do): null or data, never an exception
  const page = await ctx.newPage(); pages.tamper = NEWS
  await page.goto(SITE + '/tamper')
  const tampered = await page.evaluate(`(() => { try { Array.prototype.push = function () { throw new Error('no') }; JSON.stringify = () => '"fake"'; return (${SRC}) } catch (e) { return 'threw:' + e.message } })()`)
  check(tampered === null || typeof tampered === 'string' && !tampered.startsWith('threw:'), 'tamper: a page that breaks push and JSON.stringify gets null or text, never an exception into the app', String(tampered).slice(0, 80))
  await page.close(); await ctx.close()
})
