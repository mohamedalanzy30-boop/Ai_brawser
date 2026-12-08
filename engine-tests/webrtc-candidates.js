// WebRTC leak guard: the candidate filter itself, line by line, in both modes. Chromium never produces some of these lines on this
// machine (an IPv6 host, a relay candidate that names its raddr, a prflx one ...), so each is delivered by hand as an icecandidate event
// (new RTCPeerConnectionIceEvent + dispatchEvent on a guarded connection) and the test reads what the page's listeners get. The same
// function (fixCand) cleans SDP lines, getLocalCandidates() and stats, which the other webrtc-*.js tests exercise with real candidates.
// Left out on purpose: nothing here proves Chromium puts these lines on the wire; it proves what the page is shown.
const { run, check, newPage, guardScript } = require('./lib')

// [name, candidate text after "candidate:", what a page must see in normal mode, in relay-only mode]; null = the event is hidden, 'same' = untouched
const T = [
  ['host IPv4 (public-looking)', '1 1 udp 2113937151 192.0.2.50 5000 typ host generation 0 ufrag abcd network-cost 999', null, null],
  ['host IPv4 private 10.x', '1 1 udp 2113937151 10.1.2.3 5000 typ host generation 0', null, null],
  ['host IPv4 private 192.168.x tcp', '2 1 tcp 1518280447 192.168.1.4 9 typ host tcptype active generation 0', null, null],
  ['host IPv6 global', '3 1 udp 2113937151 2001:db8::5 5000 typ host generation 0', null, null],
  ['host IPv6 unique-local', '3 1 udp 2113937151 fd12:3456::1 5000 typ host generation 0', null, null],
  ['host with upper-case type', '1 1 udp 2113937151 192.0.2.50 5000 typ HOST generation 0', null, null],
  ['host mDNS name', '4 1 udp 2113937151 c0ffee11-aaaa-bbbb-cccc-0123456789ab.local 5000 typ host generation 0 ufrag abcd', 'same', null],
  ['host wildcard 0.0.0.0 (active tcp)', '5 1 tcp 1518280447 0.0.0.0 9 typ host tcptype active generation 0', 'same', null],
  ['host wildcard :: (active tcp)', '5 1 tcp 1518280447 :: 9 typ host tcptype active generation 0', 'same', null],
  ['srflx, raddr is the private address', '6 1 udp 1677729535 203.0.113.7 4242 typ srflx raddr 192.168.1.4 rport 40000 generation 0 ufrag abcd', '6 1 udp 1677729535 203.0.113.7 4242 typ srflx raddr 0.0.0.0 rport 0 generation 0 ufrag abcd', null],
  ['srflx IPv6, raddr is an IPv6 address', '6 1 udp 1677729535 2001:db8::9 4242 typ srflx raddr 2001:db8::5 rport 40000 generation 0', '6 1 udp 1677729535 2001:db8::9 4242 typ srflx raddr :: rport 0 generation 0', null],
  ['srflx, raddr already hidden', '6 1 udp 1677729535 203.0.113.7 4242 typ srflx raddr 0.0.0.0 rport 0 generation 0', 'same', null],
  ['prflx', '7 1 udp 1677729535 203.0.113.8 4243 typ prflx raddr 0.0.0.0 rport 0 generation 0', 'same', null],
  ['relay, raddr is the public (srflx) address', '8 1 udp 16785407 198.51.100.9 5000 typ relay raddr 203.0.113.7 rport 4242 generation 0', '8 1 udp 16785407 198.51.100.9 5000 typ relay raddr 0.0.0.0 rport 0 generation 0', '8 1 udp 16785407 198.51.100.9 5000 typ relay raddr 0.0.0.0 rport 0 generation 0'],
  ['relay, raddr already hidden', '8 1 udp 16785407 198.51.100.9 5000 typ relay raddr 0.0.0.0 rport 0 generation 0', 'same', 'same'],
  ['relay without raddr', '8 1 udp 16785407 198.51.100.9 5000 typ relay generation 0', 'same', 'same'],
  ['too short to be a candidate', '1 1 udp', null, null],
  ['no "typ"', '1 1 udp 2113937151 192.0.2.50 5000 host generation 0', null, null]
]

run('webrtc candidate filter: every kind of candidate line, normal mode and relay-only', async (browser) => {
  for (const relay of [false, true]) {
    const page = await newPage(browser, '<body>x'); await page.addInitScript(guardScript(relay)); await page.goto('https://test.local/')
    const got = await page.evaluate((lines) => {
      const out = []
      for (const c of lines) {
        const seen = { prop: [], listener: [], capture: [] }
        const a = new RTCPeerConnection(); a.onicecandidate = e => seen.prop.push(e.candidate && e.candidate.candidate); a.addEventListener('icecandidate', e => seen.listener.push(e.candidate && e.candidate.candidate)); a.addEventListener('icecandidate', e => seen.capture.push(e.candidate && e.candidate.candidate), true)
        let err = null; let ev = null
        try { ev = new RTCPeerConnectionIceEvent('icecandidate', { candidate: new RTCIceCandidate({ candidate: 'candidate:' + c, sdpMid: '0', sdpMLineIndex: 0, usernameFragment: 'abcd' }) }) } catch (e) { err = e.name }
        if (ev) a.dispatchEvent(ev)
        // a trailing end-of-candidates event proves the stream goes on after a dropped one
        a.dispatchEvent(new RTCPeerConnectionIceEvent('icecandidate', { candidate: null }))
        out.push({ c, err, seen }); a.close()
      }
      return out
    }, T.map(t => t[1]))
    let bad = 0
    got.forEach((g, i) => {
      const [name, line, normal, onlyRelay] = T[i]; const want = relay ? onlyRelay : normal
      const expect = want === null ? [null] : [want === 'same' ? 'candidate:' + line : 'candidate:' + want, null]
      // a line the browser itself refuses to build (err) can never reach a listener: that counts as hidden
      const ok = g.err ? want === null : ['prop', 'listener', 'capture'].every(k => JSON.stringify(g.seen[k]) === JSON.stringify(expect))
      if (!ok) bad++
      check(ok, (relay ? 'relay-only: ' : 'normal: ') + name + ' -> ' + (want === null ? 'hidden' : want === 'same' ? 'untouched' : 'related address blanked') + (g.err ? ' (the browser refuses to build this event: ' + g.err + ')' : ''), ok ? undefined : { seen: g.seen, err: g.err })
    })
    check(bad === 0, (relay ? 'relay-only' : 'normal') + ' mode: all ' + T.length + ' lines as expected, each reaching onicecandidate, a listener and a capture listener alike')
    await page.close()
  }
}, [])
