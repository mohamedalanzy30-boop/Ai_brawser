// WebRTC leak guard, normal mode (the proxy is off): assets/webrtc_guard.js with "const __AIB_RELAY_ONLY = false;" in front. The page's
// config is kept; a candidate that exposes a raw local IP (type host + IP literal) must not be readable by the page's script, on any
// route: onicecandidate / addEventListener (capture or not) events, icecandidateerror, the SDP of createOffer / createAnswer (promise and
// callback form) / localDescription / pendingLocalDescription, RTCStatsReport entries (pc and sender), RTCIceTransport
// getLocalCandidates / getSelectedCandidatePair. mDNS "<uuid>.local" host candidates and the srflx candidate stay (the proxy is off: the
// site sees the public address anyway), only its raddr is blanked. Loopback only, no internet: a fake STUN server on 127.0.0.1 gives the
// srflx candidate a known "public" address (203.0.113.7). Every channel has an unguarded control run first: if the control does not
// leak there, the check on the guarded run would prove nothing and fails. WEBRTC_GUARD_JS=<other script> runs it against another guard.
const { run, chromium, check, newPage, guardScript, RTC_RAW, RTC_MDNS, udpSink, ipsIn, rawIp, rtcProbe } = require('./lib')
const REFLEX = { ip: '203.0.113.7', port: 4242 }

// raw local IPs per channel of one rtcProbe result (the fake "public" address is allowed: it is the srflx candidate, kept on purpose)
const chans = (r) => {
  const own = (l) => l.filter(ip => ip !== REFLEX.ip)
  const ev = (a) => own(ipsIn(a.filter(Boolean).join('\n')))
  return {
    'onicecandidate': ev(r.prop), 'addEventListener': ev(r.listener), 'addEventListener (capture)': ev(r.capture),
    'localDescription': own(ipsIn(r.local)), 'pendingLocalDescription': own(ipsIn(r.pending)), 'createOffer after gathering': own(ipsIn(r.reoffer)),
    'getStats': own(r.stats.flatMap(s => [s.address, s.ip, s.relatedAddress]).filter(rawIp)), 'getLocalCandidates': own(ipsIn((r.iceLocal || []).join('\n')))
  }
}
const evs = (r) => [r.prop, r.listener, r.capture]

run('webrtc normal mode: no raw local IP on any route (events, SDP, stats, ice transport), mDNS and srflx stay, connections still form', async (rawBrowser) => {
  const stun = await udpSink(REFLEX)
  const cfg = { iceServers: [{ urls: 'stun:127.0.0.1:' + stun.port }] }
  const open = async (browser, guard, html) => { const page = await newPage(browser, html || '<body>x'); if (guard !== null) await page.addInitScript(guardScript(guard)); await page.goto('https://test.local/'); return page }

  /* ---- 1. one connection, every channel ---- */
  let page = await open(rawBrowser, null)
  const ctl = await page.evaluate(rtcProbe, { cfg }); await page.close()
  const cc = chans(ctl); const LOCAL = [...new Set(Object.values(cc).flat())]
  check(LOCAL.length > 0, 'control (no guard, Chromium started without mDNS hiding): the page can read a raw local IP', LOCAL)
  for (const [k, v] of Object.entries(cc)) check(v.length > 0, 'control: ' + k + ' leaks the local IP', v)
  page = await open(rawBrowser, false)
  const g = await page.evaluate(rtcProbe, { cfg })
  for (const [k, v] of Object.entries(chans(g))) check(v.length === 0, 'guarded: ' + k + ' shows no raw local IP', v)
  const srflx = [...g.prop].filter(Boolean).filter(c => / typ srflx /.test(c))
  check(srflx.length > 0 && srflx.every(c => c.includes(' ' + REFLEX.ip + ' ' + REFLEX.port + ' ') && / raddr 0\.0\.0\.0 rport 0 /.test(c)), 'the srflx candidate stays (public address untouched) with its raddr blanked to 0.0.0.0 rport 0', srflx.slice(0, 1))
  check(g.stats.some(s => s.candidateType === 'srflx' && s.address === REFLEX.ip) && g.stats.filter(s => s.candidateType === 'host').every(s => !rawIp(s.address) && !rawIp(s.ip)), 'stats: srflx entry intact, host entries lost address and ip', g.stats.map(s => [s.candidateType, s.address, s.relatedAddress]))
  check(g.stats.some(s => s.candidateType === 'host' && !('address' in s)) , 'stats: the field is removed (undefined), not replaced by an invented value')
  const nSrflx = (a) => a.filter(c => c && / typ srflx /.test(c)).length
  check(g.prop.length === g.listener.length && g.prop.length === g.capture.length && nSrflx(g.prop) === nSrflx(ctl.prop) && nSrflx(g.prop) > 0, 'every kept candidate reaches each of the three listeners exactly once (srflx events: control ' + nSrflx(ctl.prop) + ', guarded ' + nSrflx(g.prop) + '; all events: control ' + ctl.prop.length + ', guarded ' + g.prop.length + ' = without the raw host ones)', { prop: g.prop.length, listener: g.listener.length, capture: g.capture.length })
  check(g.prop.includes(null) && g.gathering === 'complete', 'the end-of-candidates event still arrives and gathering completes', g.gathering)
  check(/c=IN IP4 /.test(g.local) && !/typ host/.test(g.local), 'the SDP stays a normal SDP (c= and m= lines, no host candidate line)')
  // the cleaned SDP is accepted by another peer (the page signals it somewhere)
  const acc = await page.evaluate(async (sdp) => { try { const p = new RTCPeerConnection(); await p.setRemoteDescription({ type: 'offer', sdp }); p.close(); return 'ok' } catch (e) { return e.name + ': ' + e.message } }, g.local)
  check(acc === 'ok', 'a second peer accepts the cleaned localDescription as an offer', acc)

  /* ---- 2. createOffer / createAnswer results are plain objects (RTCSessionDescriptionInit) and the callback form works ---- */
  const forms = await page.evaluate(async (cfg) => {
    const out = {}
    const pc = new RTCPeerConnection(cfg); pc.createDataChannel('x'); await pc.setLocalDescription(await pc.createOffer())
    await new Promise(r => { if (pc.iceGatheringState === 'complete') r(); pc.addEventListener('icegatheringstatechange', () => pc.iceGatheringState === 'complete' && r()); setTimeout(r, 5000) })
    const o = await pc.createOffer(); out.promise = { sdp: o.sdp, ctor: Object.prototype.toString.call(o), keys: Object.keys(o).sort().join() }
    out.callback = await new Promise(r => { try { const x = pc.createOffer(d => r({ sdp: d.sdp }), e => r({ error: String(e) })); if (x && x.catch) x.catch(e => r({ error: String(e) })) } catch (e) { r({ error: e.name }) } })
    out.pending = pc.pendingLocalDescription && pc.pendingLocalDescription.sdp; out.localIsRsd = pc.localDescription instanceof RTCSessionDescription; out.same = pc.localDescription === pc.localDescription
    out.json = JSON.stringify(pc.localDescription); pc.close(); return out
  }, cfg)
  check(ipsIn(forms.promise.sdp).filter(ip => ip !== REFLEX.ip).length === 0 && /typ srflx/.test(forms.promise.sdp), 'createOffer() after gathering: promise form is clean, srflx line kept', ipsIn(forms.promise.sdp))
  check(forms.callback.error ? true : ipsIn(forms.callback.sdp).filter(ip => ip !== REFLEX.ip).length === 0, 'createOffer(successCallback, failureCallback) (legacy form): clean' + (forms.callback.error ? ' [this Chromium rejects the legacy form: ' + forms.callback.error + ']' : ''), forms.callback.error || ipsIn(forms.callback.sdp))
  check(forms.promise.ctor === '[object Object]' && forms.localIsRsd, 'the result types are the native ones (init dictionary from createOffer, RTCSessionDescription from localDescription)', { promise: forms.promise.ctor, rsd: forms.localIsRsd })
  check(ipsIn(forms.json).filter(ip => ip !== REFLEX.ip).length === 0, 'JSON.stringify(localDescription) is clean too')
  const pageCtl = await open(rawBrowser, null)
  const formsCtl = await pageCtl.evaluate(async (cfg) => {
    const pc = new RTCPeerConnection(cfg); pc.createDataChannel('x'); await pc.setLocalDescription(await pc.createOffer())
    await new Promise(r => { pc.addEventListener('icegatheringstatechange', () => pc.iceGatheringState === 'complete' && r()); setTimeout(r, 5000) })
    const o = await pc.createOffer(); const cb = await new Promise(r => { try { const x = pc.createOffer(d => r({ sdp: d.sdp }), e => r({ error: String(e) })); if (x && x.catch) x.catch(e => r({ error: String(e) })) } catch (e) { r({ error: e.name }) } })
    pc.close(); return { promise: o.sdp, callback: cb }
  }, cfg); await pageCtl.close()
  check(ipsIn(formsCtl.promise).some(ip => LOCAL.includes(ip)) && (formsCtl.callback.error || ipsIn(formsCtl.callback.sdp).some(ip => LOCAL.includes(ip))), 'control: both createOffer forms leaked the raw IP', formsCtl.callback.error || 'both leak')

  /* ---- 3. icecandidateerror: the spec puts the local address that talked to the STUN/TURN server in it (Chromium here already masks it, so the event is made by hand) ---- */
  const errEv = (guarded) => async () => {
    const pc = new RTCPeerConnection(); const got = []
    pc.onicecandidateerror = e => got.push({ address: e.address, port: e.port, hostCandidate: e.hostCandidate, url: e.url, errorCode: e.errorCode, errorText: e.errorText })
    pc.dispatchEvent(new RTCPeerConnectionIceErrorEvent('icecandidateerror', { address: '192.0.2.77', port: 5000, hostCandidate: '192.0.2.77:5000', url: 'stun:s.example:1', errorCode: 701, errorText: 'e1' }))
    pc.dispatchEvent(new RTCPeerConnectionIceErrorEvent('icecandidateerror', { address: null, port: null, hostCandidate: '[0:0:0:x:x:x:x:x]:0', url: 'stun:s.example:2', errorCode: 701, errorText: 'e2' }))
    pc.close(); return got
  }
  const ec = await (async () => { const p = await open(rawBrowser, null); const o = await p.evaluate(errEv(false)); await p.close(); return o })()
  const eg = await page.evaluate(errEv(true))
  check(ec[0].address === '192.0.2.77' && ec[0].port === 5000, 'control: the page reads the local address from icecandidateerror', ec[0])
  check(eg.length === 2 && eg[0].address === null && eg[0].port === null && !JSON.stringify(eg[0]).includes('192.0.2.77') && eg[0].url === 'stun:s.example:1' && eg[0].errorCode === 701 && eg[0].errorText === 'e1', 'guarded: the same event arrives with address/port/hostCandidate removed, url and error kept', eg[0])
  check(eg[1].hostCandidate === '[0:0:0:x:x:x:x:x]:0' && eg[1].url === 'stun:s.example:2', 'an error event that already hides the address is passed on untouched (the same masked hostCandidate)', eg[1])
  await page.close()

  /* ---- 4. a connection that really forms: B (no guard, page 2) offers, A (guarded or not, page 1) answers. A's candidates never reach B
          through the page, yet B learns A as a peer-reflexive candidate: ICE works, the page of A cannot read its own local IP ---- */
  const pair = async (guard) => {
    const a = await open(rawBrowser, guard); const b = await open(rawBrowser, null)
    const offer = await b.evaluate(async () => {
      const pc = window.__b = new RTCPeerConnection(); const dc = window.__dc = pc.createDataChannel('d'); window.__open = new Promise(r => { dc.onopen = () => r(true); setTimeout(() => r(false), 9000) })
      pc.addTransceiver('audio'); await pc.setLocalDescription(await pc.createOffer())
      await new Promise(r => { if (pc.iceGatheringState === 'complete') r(); pc.addEventListener('icegatheringstatechange', () => pc.iceGatheringState === 'complete' && r()); setTimeout(r, 5000) })
      return pc.localDescription.sdp
    })
    const ans = await a.evaluate(async (sdp) => {
      const pc = window.__a = new RTCPeerConnection(); window.__ev = []; pc.addEventListener('icecandidate', e => window.__ev.push(e.candidate && e.candidate.candidate))
      await pc.setRemoteDescription({ type: 'offer', sdp }); pc.getTransceivers().forEach(t => { t.direction = 'sendrecv' }); await pc.setLocalDescription(await pc.createAnswer())
      await new Promise(r => { if (pc.iceGatheringState === 'complete') r(); pc.addEventListener('icegatheringstatechange', () => pc.iceGatheringState === 'complete' && r()); setTimeout(r, 5000) })
      return pc.localDescription.sdp
    }, offer)
    await b.evaluate((sdp) => window.__b.setRemoteDescription({ type: 'answer', sdp }), ans)
    const opened = await b.evaluate(() => window.__open)
    const info = await a.evaluate(async () => {
      const pc = window.__a; const out = { state: pc.iceConnectionState }
      await new Promise(r => { const t = setInterval(() => { if (pc.iceConnectionState === 'connected' || pc.iceConnectionState === 'completed') { clearInterval(t); r() } }, 50); setTimeout(r, 4000) })
      out.state = pc.iceConnectionState
      const it = pc.sctp && pc.sctp.transport.iceTransport; const sel = it && it.getSelectedCandidatePair()
      out.pair = sel ? { local: sel.local.candidate, remote: sel.remote.candidate } : null
      out.iceLocal = it ? it.getLocalCandidates().map(c => c.candidate) : null
      out.stats = []; (await pc.getStats()).forEach(v => { if (v.type === 'local-candidate') out.stats.push([v.candidateType, v.address, v.ip, v.relatedAddress]) })
      out.senderStats = []; (await pc.getSenders()[0].getStats()).forEach(v => { if (v.type === 'local-candidate') out.senderStats.push([v.candidateType, v.address, v.ip, v.relatedAddress]) })
      out.current = pc.currentLocalDescription && pc.currentLocalDescription.sdp
      out.events = window.__ev
      return out
    })
    // renegotiation: B offers again, A answers: A's createAnswer() now carries A's gathered candidates
    const re = await b.evaluate(async () => (await window.__b.createOffer()).sdp)
    const answer2 = await a.evaluate(async (sdp) => { const pc = window.__a; await pc.setRemoteDescription({ type: 'offer', sdp }); return (await pc.createAnswer()).sdp }, re)
    await a.close(); await b.close()
    return { opened, info, answer2 }
  }
  const pc0 = await pair(null); const pc1 = await pair(false)
  const own = (l) => l.filter(ip => !ip.startsWith('0.') && ip !== REFLEX.ip)
  const flat = (st) => st.flatMap(s => s.slice(1)).filter(rawIp)
  check(pc0.opened && pc0.info.pair && rawIp(ipsIn(pc0.info.pair.local)[0]), 'control: A connected to B and getSelectedCandidatePair() gives A its raw local address', pc0.info.pair)
  check(pc0.info.stats.some(s => rawIp(s[1])) && flat(pc0.info.senderStats).length > 0 && ipsIn(pc0.answer2).length > 0 && (pc0.info.iceLocal || []).some(c => ipsIn(c).length), 'control: stats, sender stats, createAnswer() and getLocalCandidates() also give the raw address', { stats: flat(pc0.info.stats), sender: flat(pc0.info.senderStats), answer: ipsIn(pc0.answer2) })
  check(pc1.opened === true && (pc1.info.state === 'connected' || pc1.info.state === 'completed'), 'guarded: the connection still forms (B finds A as a peer-reflexive candidate; the data channel opens)', { opened: pc1.opened, state: pc1.info.state })
  check(pc1.info.pair === null, 'guarded: getSelectedCandidatePair() returns null instead of the raw local candidate', pc1.info.pair)
  check(pc1.info.stats.length > 0 && pc1.info.senderStats.length > 0 && flat(pc1.info.stats).length === 0 && flat(pc1.info.senderStats).length === 0, 'guarded: pc.getStats() and sender.getStats() still list their local candidates, without address / ip / relatedAddress', { stats: pc1.info.stats, sender: pc1.info.senderStats })
  check(own(ipsIn(pc1.answer2)).length === 0 && own(ipsIn(pc1.info.current)).length === 0 && own(ipsIn((pc1.info.iceLocal || []).join('\n'))).length === 0 && own(ipsIn(pc1.info.events.filter(Boolean).join('\n'))).length === 0, 'guarded: createAnswer() of the renegotiation, currentLocalDescription, getLocalCandidates() and the events show no raw IP', { answer2: ipsIn(pc1.answer2), current: ipsIn(pc1.info.current), events: pc1.info.events.length })

  /* ---- 5. Chromium WITH mDNS hiding (its default): host candidates are "<uuid>.local". Two peers in ONE page, both guarded, must connect ---- */
  const mdnsBrowser = await chromium.launch({ args: RTC_MDNS })
  try {
    const twoPeers = async (guard) => {
      const p = await open(mdnsBrowser, guard)
      const o = await p.evaluate(async () => {
        const a = new RTCPeerConnection(); const b = new RTCPeerConnection(); const seen = []
        const fwd = (from, to, tag) => from.addEventListener('icecandidate', e => { if (e.candidate) { seen.push(e.candidate.candidate); to.addIceCandidate(e.candidate).catch(() => {}) } })
        fwd(a, b); fwd(b, a)
        const dc = a.createDataChannel('x'); const opened = new Promise(r => { dc.onopen = () => r(true); setTimeout(() => r(false), 8000) })
        await a.setLocalDescription(await a.createOffer()); await b.setRemoteDescription(a.localDescription); await b.setLocalDescription(await b.createAnswer()); await a.setRemoteDescription(b.localDescription)
        const ok = await opened; const sel = a.sctp && a.sctp.transport.iceTransport.getSelectedCandidatePair()
        const r = { opened: ok, seen, sdp: a.localDescription.sdp, pair: sel ? sel.local.candidate : null, ctor: String(Object.getPrototypeOf(a.localDescription)) }
        a.close(); b.close(); return r
      })
      await p.close(); return o
    }
    const m0 = await twoPeers(null); const m1 = await twoPeers(false)
    check(m0.opened && m0.seen.every(c => /\.local /.test(c)), 'control (mDNS on): host candidates are <uuid>.local and two peers connect', m0.seen.length)
    check(m1.opened && m1.seen.length === m0.seen.length && m1.seen.every(c => /\.local /.test(c)), 'guarded, mDNS on: the same ' + m1.seen.length + ' .local candidates reach the page and the two peers still connect', { opened: m1.opened, seen: m1.seen.length })
    check(/\.local /.test(m1.pair || '') && /a=candidate:\S+ 1 udp \d+ \S+\.local \d+ typ host/.test(m1.sdp) && ipsIn(m1.sdp).length === 0, 'guarded, mDNS on: the selected pair and the SDP keep the .local candidate and carry no raw IP', { pair: (m1.pair || '').split(' ').slice(4, 8).join(' ') })
  } finally { await mdnsBrowser.close() }

  /* ---- 6. the price in a browser that does NOT hide hosts with mDNS: two guarded peers of one page cannot use host candidates ---- */
  page = await open(rawBrowser, false)
  const two = await page.evaluate(async () => {
    const a = new RTCPeerConnection(); const b = new RTCPeerConnection()
    a.addEventListener('icecandidate', e => e.candidate && b.addIceCandidate(e.candidate).catch(() => {})); b.addEventListener('icecandidate', e => e.candidate && a.addIceCandidate(e.candidate).catch(() => {}))
    const dc = a.createDataChannel('x'); const opened = new Promise(r => { dc.onopen = () => r(true); setTimeout(() => r(false), 3500) })
    await a.setLocalDescription(await a.createOffer()); await b.setRemoteDescription(a.localDescription); await b.setLocalDescription(await b.createAnswer()); await a.setRemoteDescription(b.localDescription)
    const o = await opened; a.close(); b.close(); return o
  })
  console.log('   note: raw-host Chromium + guard (no mDNS): two peers of one page that only have host candidates ' + (two ? 'DID connect' : 'do not connect (host candidates are hidden from the page, nothing is left to signal) - the price of the guard where the browser has no mDNS'))
  await page.close()
  stun.close()
}, RTC_RAW)
