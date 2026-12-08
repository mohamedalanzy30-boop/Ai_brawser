// WebRTC leak guard, relay-only mode (the proxy is on): assets/webrtc_guard.js with "const __AIB_RELAY_ONLY = true;" in front.
// A STUN binding request and a UDP TURN allocation leave the phone directly, not through the proxy, and show the real address; so the
// constructor / setConfiguration config is rewritten to iceTransportPolicy 'relay' + TURN over TCP/TLS only. No internet: STUN and
// TURN are sockets on 127.0.0.1 that count what arrives (lib.js udpSink / tcpSink). Each check has an unguarded control run first, so a
// guard that does nothing fails here. WEBRTC_GUARD_JS=<other script> runs the same checks against it.
const { run, check, newPage, guardScript, RTC_RAW, udpSink, tcpSink, turnServer, ipsIn, rawIp, rtcProbe } = require('./lib')
const REFLEX = { ip: '203.0.113.7', port: 4242 } // what the fake STUN server says the "public" address is (TEST-NET-3)

run('webrtc relay-only: no host/srflx candidate, STUN and UDP TURN never contacted, no raw IP anywhere, config cannot be undone', async (browser) => {
  const stun = await udpSink(REFLEX); const turnUdp = await udpSink(); const turnTcp = await tcpSink()
  const reset = () => { stun.seen.length = 0; turnUdp.seen.length = 0; turnTcp.conns = 0; turnTcp.bytes = 0 }
  const urls = { stun: 'stun:127.0.0.1:' + stun.port, udp: 'turn:127.0.0.1:' + turnUdp.port + '?transport=udp', udpDefault: 'turn:127.0.0.1:' + turnUdp.port, tcp: 'turn:127.0.0.1:' + turnTcp.port + '?transport=tcp' }
  const cred = { username: 'u', credential: 'c' }
  const cfgAll = { iceTransportPolicy: 'all', iceServers: [{ urls: urls.stun }, Object.assign({ urls: [urls.udp] }, cred), Object.assign({ urls: [urls.udpDefault, urls.tcp] }, cred)] }
  const open = async (guard) => { const page = await newPage(browser, '<body>x'); if (guard !== null) await page.addInitScript(guardScript(guard)); await page.goto('https://test.local/'); return page }
  const cfgOf = (page, cfg) => page.evaluate((c) => { const pc = new RTCPeerConnection(c); const g = pc.getConfiguration(); pc.close(); return { policy: g.iceTransportPolicy, urls: g.iceServers.flatMap(s => s.urls) } }, cfg)

  // ---- control: no guard. The leak exists and is visible to the page and to the sockets
  reset()
  let page = await open(null)
  const ctl = await page.evaluate(rtcProbe, { cfg: cfgAll, wait: 2500 })
  const ctlCands = [].concat(ctl.prop, ctl.listener, ctl.capture).filter(Boolean).join('\n')
  check(stun.seen.some(s => s.stun) && turnUdp.seen.some(s => s.stun), 'control (no guard): the STUN binding request and the UDP TURN allocation reach their servers directly', { stun: stun.seen.length, turnUdp: turnUdp.seen.length })
  check(/typ host/.test(ctlCands) && ctlCands.includes('typ srflx') && ctlCands.includes(REFLEX.ip), 'control: the page sees host and srflx candidates (and the "public" address)', ctlCands.split('\n').map(c => c.split(' ').slice(4, 8).join(' ')))
  check(ipsIn(ctlCands + ctl.local).length >= 2, 'control: raw IPs are in the candidates and the SDP', ipsIn(ctlCands + ctl.local))
  await page.close()

  // ---- guarded, relay only: the same page, the same config
  reset()
  page = await open(true)
  const r = await page.evaluate(rtcProbe, { cfg: cfgAll, wait: 2500 })
  const cands = [].concat(r.prop, r.listener, r.capture).filter(Boolean)
  check(cands.length === 0, 'no candidate at all reaches onicecandidate, addEventListener, or a capture listener (so no host, no srflx)', cands)
  check(ipsIn([r.offer, r.local, r.pending, r.reoffer].join('\n')).length === 0 && !/a=candidate/.test([r.local, r.reoffer].join('')), 'no raw IP and no candidate line in createOffer / localDescription / pendingLocalDescription / a later createOffer', { local: ipsIn(r.local), reoffer: ipsIn(r.reoffer) })
  check(r.stats.every(s => !rawIp(s.address) && !rawIp(s.ip) && !rawIp(s.relatedAddress)) && (r.iceLocal || []).length === 0, 'getStats and getLocalCandidates carry no local address', { stats: r.stats.length, iceLocal: r.iceLocal })
  check(stun.seen.length === 0, 'the STUN server (UDP, would bypass a proxy) is never contacted', stun.seen)
  check(turnUdp.seen.length === 0, 'the UDP TURN server is never contacted either (its allocation would show the real address)', turnUdp.seen)
  check(turnTcp.conns > 0, 'the TURN server over TCP is still contacted (relay stays possible)', { conns: turnTcp.conns, bytes: turnTcp.bytes })
  check(r.config.iceTransportPolicy === 'relay' && JSON.stringify(r.config.iceServers.flatMap(s => s.urls)) === JSON.stringify([urls.tcp]), 'getConfiguration: relay, and only the TCP TURN url is left of the 4 the page gave', { policy: r.config.iceTransportPolicy, urls: r.config.iceServers.flatMap(s => s.urls) })
  console.log('   note: with relay policy and no reachable TURN server Chromium keeps iceGatheringState "' + r.gathering + '" (no end-of-candidates event): a page that waits for "complete" waits for its own timeout')

  // ---- the other side of "fail closed": a TURN server over TCP that really allocates. The relay candidate must arrive, so a call can still form through it
  const RELAY = { ip: '198.51.100.9', port: 5000 } // TEST-NET-2: what the fake TURN server hands out
  const turn = await turnServer(RELAY); reset()
  const tcfg = { iceTransportPolicy: 'all', iceServers: [{ urls: urls.stun }, Object.assign({ urls: [urls.udp] }, cred), { urls: 'turn:127.0.0.1:' + turn.port + '?transport=tcp', username: 'user', credential: 'pass' }] }
  const tp = await page.evaluate(rtcProbe, { cfg: tcfg, wait: 4000 })
  const relays = [tp.prop, tp.listener, tp.capture].map(a => a.filter(Boolean))
  check(turn.allocations > 0 && relays.every(a => a.length > 0 && a.every(c => / typ relay /.test(c) && c.includes(' ' + RELAY.ip + ' ' + RELAY.port + ' '))), 'TURN over TCP that answers: relay candidates reach onicecandidate, a listener and a capture listener, and nothing else does', { allocations: turn.allocations, events: relays.map(a => a.length) })
  check(/a=candidate:\S+ 1 udp \d+ 198\.51\.100\.9 5000 typ relay/.test(tp.local) && /c=IN IP4 198\.51\.100\.9/.test(tp.local) && !/typ (host|srflx)/.test(tp.local + tp.reoffer), 'the SDP keeps the relay candidate and its c= line (it is the relay\'s address, not the user\'s)', ipsIn(tp.local))
  check(tp.stats.length > 0 && tp.stats.every(s => s.candidateType === 'relay' && s.address === RELAY.ip), 'stats: the relay entries keep their address (only a local address is removed)', tp.stats.map(s => [s.candidateType, s.address]))
  check(ipsIn([tp.local, tp.reoffer, tp.prop.join('\n')].join('\n')).every(ip => ip === RELAY.ip) && stun.seen.length === 0 && turnUdp.seen.length === 0, 'the only IP in the whole SDP and event stream is the relay\'s; STUN and UDP TURN still never contacted', { ips: ipsIn(tp.local), stun: stun.seen.length, udp: turnUdp.seen.length })
  turn.close()

  // ---- config rewriting: every shape of constructor argument, and the later setConfiguration
  const T = (a, b) => JSON.stringify(a) === JSON.stringify(b)
  const cases = [
    ['no argument', undefined, []],
    ['null', null, []],
    ['empty object', {}, []],
    ['STUN only', { iceServers: [{ urls: urls.stun }, { urls: [urls.stun, 'stun:127.0.0.1:2'] }] }, []],
    ['STUN + UDP TURN (explicit and default transport)', { iceServers: [{ urls: [urls.udp, urls.udpDefault, urls.stun], ...cred }] }, []],
    ['turn over tcp kept, udp dropped inside one entry', { iceServers: [{ urls: [urls.udp, urls.tcp], ...cred }] }, [urls.tcp]],
    ['turns: kept (TLS over TCP)', { iceServers: [{ urls: 'turns:127.0.0.1:5349', ...cred }] }, ['turns:127.0.0.1:5349']],
    ['turns: with transport=udp (DTLS) dropped', { iceServers: [{ urls: 'turns:127.0.0.1:5349?transport=udp', ...cred }] }, []],
    ['upper case scheme and transport (Chromium lower-cases the scheme)', { iceServers: [{ urls: 'TURN:127.0.0.1:3478?transport=TCP', ...cred }] }, ['turn:127.0.0.1:3478?transport=TCP']],
    ['iceTransportPolicy all + pool of pre-gathered candidates', { iceTransportPolicy: 'all', iceCandidatePoolSize: 3, iceServers: [{ urls: urls.stun }] }, []],
    ['bundlePolicy and other members survive', { bundlePolicy: 'max-bundle', iceServers: [] }, []]
  ]
  for (const [name, cfg, want] of cases) {
    const g = await cfgOf(page, cfg)
    check(g.policy === 'relay' && T(g.urls, want), 'constructor config: ' + name, g)
  }
  check((await page.evaluate(() => { const pc = new RTCPeerConnection({ bundlePolicy: 'max-bundle' }); const b = pc.getConfiguration().bundlePolicy; pc.close(); return b })) === 'max-bundle', 'members the guard does not touch are kept (bundlePolicy)')
  const sc = await page.evaluate((u) => {
    const pc = new RTCPeerConnection({ iceServers: [] })
    pc.setConfiguration({ iceTransportPolicy: 'all', iceServers: [{ urls: u.stun }, { urls: [u.udp, u.tcp], username: 'u', credential: 'c' }] })
    const g = pc.getConfiguration(); pc.close(); return { policy: g.iceTransportPolicy, urls: g.iceServers.flatMap(s => s.urls) }
  }, urls)
  check(sc.policy === 'relay' && T(sc.urls, [urls.tcp]), 'setConfiguration cannot switch back to policy "all" or add STUN / UDP TURN', sc)
  const bad = await page.evaluate(() => { const out = {}; for (const [k, v] of Object.entries({ number: 5, string: 'x', badServers: { iceServers: 5 }, noUrls: { iceServers: [{}] } })) { try { new RTCPeerConnection(v); out[k] = 'created' } catch (e) { out[k] = e.name } } return out })
  const badCtl = await (async () => { const p = await open(null); const o = await p.evaluate(() => { const out = {}; for (const [k, v] of Object.entries({ number: 5, string: 'x', badServers: { iceServers: 5 }, noUrls: { iceServers: [{}] } })) { try { new RTCPeerConnection(v); out[k] = 'created' } catch (e) { out[k] = e.name } } return out }); await p.close(); return o })()
  check(T(bad, badCtl), 'invalid arguments fail with the same error class as the native constructor (the guard does not create a connection out of them)', { guarded: bad, native: badCtl })
  const sub = await page.evaluate((u) => {
    class P extends RTCPeerConnection { hi () { return 'hi' } }
    const p = new P({ iceTransportPolicy: 'all', iceServers: [{ urls: u }] }); const g = p.getConfiguration()
    const out = { hi: p.hi(), inst: p instanceof P && p instanceof RTCPeerConnection, policy: g.iceTransportPolicy, urls: g.iceServers.length }
    p.close(); return out
  }, urls.stun)
  check(sub.hi === 'hi' && sub.inst && sub.policy === 'relay' && sub.urls === 0, 'a subclass (class P extends RTCPeerConnection) works and is rewritten too', sub)
  const wk = await page.evaluate((u) => { const pc = new webkitRTCPeerConnection({ iceTransportPolicy: 'all', iceServers: [{ urls: u }] }); const g = pc.getConfiguration(); pc.close(); return g.iceTransportPolicy + ' ' + g.iceServers.length }, urls.stun)
  check(wk === 'relay 0', 'webkitRTCPeerConnection is rewritten the same way', wk)
  await page.close()

  // ---- the app forgot the "const __AIB_RELAY_ONLY" line: fail closed, not open
  page = await open(undefined)
  const miss = await cfgOf(page, { iceTransportPolicy: 'all', iceServers: [{ urls: urls.stun }] })
  check(miss.policy === 'relay' && miss.urls.length === 0, 'without the __AIB_RELAY_ONLY line the guard behaves as relay-only (fail closed)', miss)
  await page.close()
  stun.close(); turnUdp.close(); turnTcp.close()
}, RTC_RAW)
