// The WebRTC leak test page (assets/rtcleak.html, plan 5.1): Settings > التشخيص > «فحص تسريب WebRTC». It gathers ICE candidates in
// five places (the page, about:blank, srcdoc, blob, a pop-up) and must call a place protected only when nothing but a TURN relay
// comes back. A local fake STUN server stands in for Cloudflare's (window.__aibRtcLeakStun) and answers with a made-up "public"
// address, so a leak is visible. Each guarded run has an unguarded control first: a page that calls everything protected fails.
const { run, check, guardScript, udpSink, fs, path, RTC_MDNS } = require('./lib')
const PAGE = fs.readFileSync(path.join(__dirname, '../android/app/src/main/assets/rtcleak.html'), 'utf8')
const URL_ = 'https://appassets.min.local/rtcleak'
const REFLEX = { ip: '203.0.113.7', port: 4242 } // TEST-NET-3: what the fake STUN server calls the public address
const PLACES = ['page', 'blank', 'srcdoc', 'blob', 'popup']

run('rtcleak page: a leak shows in every place without the guard, nothing with it, and the verdicts say so', async (browser) => {
  const stun = await udpSink(REFLEX)
  /** one run of the page: guard = undefined (none), true (relay only: the proxy is on), false (the guard without a proxy) */
  const test = async (guard, state, extra) => {
    const ctx = await browser.newContext({ viewport: { width: 400, height: 800 } })
    await ctx.addInitScript('window.__aibRtcLeakStun = "stun:127.0.0.1:' + stun.port + '";')
    if (guard !== undefined) await ctx.addInitScript(guardScript(guard)) // pages and pop-ups, as WebView's document-start script
    if (extra) await ctx.addInitScript(extra)
    const page = await ctx.newPage(); const lines = []
    page.on('pageerror', e => console.log('   [pageerror]', e.message))
    page.on('console', m => { const t = m.text(); if (t.startsWith('[AIB] rtcleak ')) lines.push(t.slice(14)) })
    // as the app serves it (PageClient.rtcLeakPage): the proxy's state written in
    await page.route(URL_, r => r.fulfill({ contentType: 'text/html', body: PAGE.replace("'AIB_PROXY_STATE'", "'" + state + "'") }))
    await page.goto(URL_)
    stun.seen.length = 0
    await page.click('#go')
    for (let t = 0; t < 200 && !lines.some(l => l.startsWith('result ')); t++) await page.waitForTimeout(100)
    const ui = await page.evaluate(() => ({ sum: (document.getElementById('sum') || {}).textContent || '', rows: [...document.querySelectorAll('tbody tr')].map(r => r.textContent), proxy: document.getElementById('proxy').textContent }))
    await ctx.close()
    const at = (k) => lines.find(l => l.startsWith(k + ' ')) || ''
    return { lines, ui, at, result: at('result'), stunSeen: stun.seen.length }
  }

  // ---- control: no guard, the proxy said to be on (strict). Every place leaks the "public" address of the STUN answer
  const c = await test(undefined, 'ready')
  console.log('   control:', c.lines.join(' | '))
  check(PLACES.every(k => / policy=all open=[1-9]\d* /.test(c.at(k)) && c.at(k).includes(REFLEX.ip)), 'control: each of the five places sees candidates and the STUN answer\'s address', PLACES.map(c.at))
  check(c.result === 'result proxy=ready strict=true protected=0/5 leaks=5' && c.stunSeen > 0, 'control: the result says 0 of 5 protected, 5 leaks, and the STUN server was asked', [c.result, c.stunSeen])
  check(c.ui.rows.length === 5 && c.ui.rows.every(r => r.includes('تسريب') && r.includes(REFLEX.ip)) && c.ui.sum.includes('0 من 5'), 'control: the table shows a leak with the address in each row, and the summary 0 of 5', c.ui)

  // ---- the guard as with a proxy (relay only): nothing comes back anywhere, the STUN server is never asked
  const g = await test(true, 'ready')
  console.log('   guarded:', g.lines.join(' | '))
  check(PLACES.every(k => g.at(k) === k + ' policy=relay open=0 real=-'), 'guarded: each place is relay-only with no candidate and no address', PLACES.map(g.at))
  check(g.result === 'result proxy=ready strict=true protected=5/5 leaks=0' && g.stunSeen === 0, 'guarded: 5 of 5 protected and the STUN server never asked', [g.result, g.stunSeen])
  check(g.ui.rows.every(r => r.includes('محمي')) && g.ui.sum.includes('محمي في الأماكن الخمسة') && g.ui.proxy === 'الوسيط: يعمل.', 'guarded: the table and the summary say protected, the proxy line says it works', g.ui)

  // ---- the guard without a proxy (as every page is guarded): not strict; the address shows, said to be what any site sees
  const o = await test(false, 'off')
  check(o.result === 'result proxy=off strict=false protected=0/5 leaks=5', 'proxy off: not strict, and the same address shows (it is not hidden without a proxy)', o.result)
  check(o.ui.sum.includes('الوسيط مطفأ') && o.ui.rows.every(r => r.includes('كما يظهر لكل موقع')) && o.ui.proxy.startsWith('الوسيط: مطفأ'), 'proxy off: the page says to turn the proxy on and retest, without calling it a leak', o.ui)

  // ---- the proxy wanted but the page left unguarded in one way only: strict because of the state, not the page's own policy
  const w = await test(undefined, 'applying')
  check(w.result.startsWith('result proxy=applying strict=true protected=0/5'), 'proxy applying, no guard: strict from the state alone', w.result)

  // ---- one place where WebRTC never answers (createOffer stuck in the page itself): told as stuck, the others and the result still come
  const st = await test(undefined, 'off', 'if (window.top === window && !window.opener) RTCPeerConnection.prototype.createOffer = function () { return new Promise(() => {}) }')
  console.log('   stuck:', st.lines.join(' | '))
  check(st.at('page') === 'page policy=all open=0 real=- err=stuck-offer' && PLACES.slice(1).every(k => / policy=all open=[1-9]\d* /.test(st.at(k))) &&
    st.result === 'result proxy=off strict=false protected=0/5 leaks=4' && st.ui.rows[0].includes('لم ينتهِ الفحص هنا في وقته'),
  'a stuck place: said as stuck-offer in its row, the four others and the result still come', [st.lines, st.ui.rows[0]])

  // ---- the parser on candidate lines (an mDNS name is no address; raddr and the SDP c= line count)
  const ctx = await browser.newContext(); const p = await ctx.newPage()
  await p.route(URL_, r => r.fulfill({ contentType: 'text/html', body: PAGE })); await p.goto(URL_)
  const j = await p.evaluate(() => [
    judge({ cands: ['candidate:1 1 udp 2122260223 8c6f1a2e-1b2c-4d5e-8f90-123456789abc.local 50000 typ host generation 0'], sdpAddrs: [] }),
    judge({ cands: ['candidate:1 1 udp 2122260223 192.168.1.20 50000 typ host'], sdpAddrs: [] }),
    judge({ cands: ['a=candidate:2 1 udp 1686052607 198.51.100.4 40000 typ srflx raddr 10.0.0.5 rport 50000'], sdpAddrs: [] }),
    judge({ cands: ['candidate:3 1 udp 41885439 192.0.2.9 3478 typ relay raddr 0.0.0.0 rport 0'], sdpAddrs: ['0.0.0.0'] }),
    judge({ cands: [], sdpAddrs: ['2001:db8::7'] }),
    judge({ cands: ['candidate:4 1 udp 1 aa.local 1 typ srflx raddr 0.0.0.0 rport 0', 'candidate:4 1 udp 1 aa.local 1 typ srflx raddr 0.0.0.0 rport 0'], sdpAddrs: [] })
  ])
  await ctx.close()
  const T = (a, b) => JSON.stringify(a) === JSON.stringify(b)
  check(T(j, [{ open: 1, addrs: [] }, { open: 1, addrs: ['192.168.1.20'] }, { open: 1, addrs: ['198.51.100.4', '10.0.0.5'] }, { open: 0, addrs: [] }, { open: 0, addrs: ['2001:db8::7'] }, { open: 1, addrs: [] }]),
    'judge(): mDNS host = open, no address; raw host and srflx with raddr = addresses; relay = nothing; the SDP address counts; duplicates once', j)
  stun.close()
}, RTC_MDNS)
