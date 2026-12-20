// Cookie-banner hiding (assets/cookies.js), run in real Chromium the way the app runs it: a document-start script in every page. It must hide a
// banner on a plain page; on a page whose Content-Security-Policy refuses inline styles (the reading page, and many sites) without logging a
// violation; one that arrives late; put its stylesheet back when the page replaces document.adoptedStyleSheets; fall back to a <style> element
// where a WebView has no constructed stylesheets; give the page its scrolling back; and leave the article alone.
// COOKIES_JS=<file> runs the test against another copy of the script (an older one, or one with a guard taken out, to see its test fail).
const crypto = require('crypto')
const { run, check, fs, path } = require('./lib')
const SRC = fs.readFileSync(process.env.COOKIES_JS || path.join(__dirname, '../android/app/src/main/assets/cookies.js'), 'utf8')

const STYLE = 'body{font:16px sans-serif;margin:0} main{padding:12px}'
const HASH = "'sha256-" + crypto.createHash('sha256').update(STYLE).digest('base64') + "'"
const STRICT = "default-src 'none'; style-src " + HASH // what the reading page sends: its own style by hash, nothing inline
const BANNER = '#onetrust-banner-sdk'
const HTML = (bodyAttrs) => `<!doctype html><html><head><meta charset="utf-8"><title>t</title><style>${STYLE}</style></head>
<body${bodyAttrs || ''}><div id="onetrust-banner-sdk"><p>We use cookies on this site.</p><button>Accept all</button></div><main id="content"><p>The article.</p></main></body></html>`

/** a page at https://site.example/ with these response headers, the script injected at document start (like the app's), and every error it logs */
async function open (browser, headers, o) {
  o = o || {}
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } })
  const errors = []
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()) })
  page.on('pageerror', e => errors.push(String(e)))
  if (o.before) await page.addInitScript({ content: o.before })
  await page.addInitScript({ content: SRC })
  await page.route('https://site.example/', r => r.fulfill({ contentType: 'text/html', headers: headers || {}, body: HTML(o.bodyAttrs) }))
  await page.goto('https://site.example/')
  await sleep(300) // the script's own retries (30 ms) and a violation's log line are done by now
  return { page, errors }
}
const display = (page, sel) => page.evaluate((s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).display : 'missing' }, sel)
const sleep = (ms) => new Promise(r => setTimeout(r, ms))

run('Cookie-banner hiding (cookies.js)', async (browser) => {
  { // a plain page
    const { page, errors } = await open(browser)
    check(await display(page, BANNER) === 'none', 'a plain page: the banner is hidden')
    check(await display(page, '#content') === 'block', 'the article stays')
    check(errors.length === 0, 'nothing is logged as an error', errors)
    const sheets = await page.evaluate(() => document.adoptedStyleSheets.length)
    await page.evaluate(SRC) // the page asks for it a second time (the app injects it into every frame)
    check(await page.evaluate(() => document.adoptedStyleSheets.length) === sheets, 'a second run adds nothing')
    await page.close()
  }

  { // a Content-Security-Policy that refuses inline styles: the reading page's own
    const { page, errors } = await open(browser, { 'content-security-policy': STRICT })
    check(await display(page, '#content') === 'block', 'strict style-src: the page itself drew (its style is allowed by its hash)')
    check(await display(page, BANNER) === 'none', 'strict style-src: the banner is hidden anyway')
    check(!errors.some(e => /Content Security Policy|Refused to apply/i.test(e)), 'strict style-src: no violation is logged', errors)
    await page.evaluate(() => { const d = document.createElement('div'); d.id = 'CybotCookiebotDialog'; d.textContent = 'cookies'; document.body.appendChild(d) })
    check(await display(page, '#CybotCookiebotDialog') === 'none', 'a banner that arrives later is hidden too')
    await page.close()
  }

  { // a page that sets document.adoptedStyleSheets itself drops ours: it comes back
    const { page } = await open(browser)
    await page.evaluate(() => { document.adoptedStyleSheets = [] })
    check(await display(page, BANNER) === 'block', 'a page that replaces the list shows the banner for the moment (the test would mean nothing otherwise)')
    let back = false
    for (let i = 0; i < 12 && !back; i++) { await sleep(250); back = await display(page, BANNER) === 'none' }
    check(back, 'and the stylesheet is put back within a few seconds')
    await page.close()
  }

  { // a WebView without constructed stylesheets: a <style> element, as before
    const { page } = await open(browser, {}, { before: 'delete Document.prototype.adoptedStyleSheets' })
    check(await page.evaluate(() => !('adoptedStyleSheets' in document)), 'the old-WebView case is really without constructed stylesheets')
    let hidden = false // there is no <head> at document start: the script tries again after 30 ms, so a very small page can finish loading first
    for (let i = 0; i < 12 && !hidden; i++) { hidden = await display(page, BANNER) === 'none'; if (!hidden) await sleep(250) }
    check(hidden, 'without them the banner is hidden by a <style> element')
    check(await page.evaluate(() => [...document.querySelectorAll('style')].some(s => /onetrust-banner-sdk/.test(s.textContent))), 'which is in the page')
    await page.close()
  }

  { // a banner that locks the page's scrolling
    const { page } = await open(browser, {}, { bodyAttrs: ' class="app cookie-consent-open"' })
    await page.evaluate(() => { document.body.style.overflow = 'hidden' })
    let open_ = true
    for (let i = 0; i < 12 && open_; i++) { await sleep(250); open_ = await page.evaluate(() => document.body.classList.contains('cookie-consent-open') || document.body.style.overflow === 'hidden') }
    check(!open_, 'the lock the banner put on the body (a class and overflow:hidden) is taken off')
    check(await page.evaluate(() => document.body.classList.contains('app')), "the page's own classes stay")
    await page.close()
  }
})
