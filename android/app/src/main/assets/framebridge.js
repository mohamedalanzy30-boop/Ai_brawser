/* Frame bridge measurement (Phase 3 step A, measurement only). Injected ONLY while the user runs
   Settings > عام > «قياس جسر الإطارات (تجريبي)» (or the adb extra aib_framebridge); never on ordinary pages.
   Captures frames of the chosen video at 640x360, posts each as an ArrayBuffer to native code through the
   WebMessageListener object window[cfg.name], and times every step. Nothing is shown to the page or sent anywhere else.

   Protocol (strings are JSON; frames are binary):
     page -> native  {t:'hello', top, rvfc, vf}                native -> page {t:'hello', ab}
     page -> native  {t:'claim', w, h, chosen, muted, top}     native -> page {t:'accept', k} | {t:'stop', why}
     page -> native  {t:'sync', k, i, t0}  x N                 native -> page {t:'sync', i, tn}
     page -> native  {t:'syncres', k, s:[[t0,tn,t1]...]}       native -> page {t:'go'} (once the NPU model is ready or n/a)
     page -> native  ArrayBuffer: HEADER (12 x Float64 LE) + pixels   native -> page {t:'r', id} (received), {t:'d', id} (displayed)
     page -> native  {t:'done', k, ...summary} | {t:'error', k, code, msg}
   Header: [magic, k, id, w, h, fmt, captureStart, captureEnd, send, mediaTime, presentedFrames, afterPresentMs]
   (times = performance.timeOrigin + performance.now(), ms). fmt: 1 RGBA, 2 I420, 3 NV12, 4 BGRA, 5 RGBX, 6 BGRX, 7 I420A */
;(function () {
  if (window.__aibFb) return
  const cfg = Object.assign({ name: 'AIBFrameBridge', frames: 120, w: 640, h: 360, mode: 'auto', autoplay: false, waitMs: 90000, maxInFlight: 2, syncRounds: 12 }, window.__aibFbCfg || {})
  const port = window[cfg.name]
  const st = window.__aibFb = { cfg, state: 'start', notes: [] }
  if (!port || !port.postMessage) { st.state = 'no-bridge'; return }
  const HEADER = 96; const MAGIC = 1717920817
  const FMT = { RGBA: 1, I420: 2, NV12: 3, BGRA: 4, RGBX: 5, BGRX: 6, I420A: 7 }
  const W = cfg.w; const H = cfg.h
  const epoch = () => performance.timeOrigin + performance.now()
  const log = (...a) => { try { console.log('[AIBFrameBridge]', ...a) } catch (e) { /* ignore */ } }
  const send = (o) => port.postMessage(JSON.stringify(o))
  let k = 0 // session token from native
  const waiters = []
  const acks = new Map() // id -> record
  let inFlight = 0
  port.onmessage = function (e) {
    let m; try { m = typeof e.data === 'string' ? JSON.parse(e.data) : null } catch (err) { return }
    if (!m) return
    if (m.t === 'r' || m.t === 'd') return ack(m)
    for (let i = 0; i < waiters.length; i++) if (waiters[i].types.includes(m.t)) { const w = waiters.splice(i, 1)[0]; w.resolve(m); return }
  }
  const wait = (types, ms) => new Promise((resolve) => {
    const w = { types, resolve }; waiters.push(w)
    setTimeout(() => { const i = waiters.indexOf(w); if (i >= 0) { waiters.splice(i, 1); resolve(null) } }, ms)
  })
  const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms))
  const top = window.top === window

  /* the video: the one engine.js chose (v.__aibChosen: played with sound, fullscreen, or right after a tap), else the largest
     playing one; never DRM-protected media (no frames may be read from it) */
  function pick () {
    const vs = Array.from(document.querySelectorAll('video'))
    const usable = v => v.readyState >= 2 && v.videoWidth > 0 && !v.ended
    const area = v => { const r = v.getBoundingClientRect(); return r.width * r.height }
    const big = v => { const r = v.getBoundingClientRect(); return r.width >= 200 && r.height >= 110 }
    const best = list => list.sort((a, b) => area(b) - area(a))[0] || null
    return best(vs.filter(v => v.__aibChosen && !v.paused && usable(v))) || best(vs.filter(v => !v.paused && usable(v) && big(v))) ||
      (cfg.autoplay ? best(vs.filter(v => v.readyState >= 1 && big(v))) : null)
  }

  let canvas = null; let ctx2d = null
  function cap2d (v) { // fallback: draw scaled into a 2D canvas and read the pixels back (throws SecurityError on cross-origin video)
    if (!ctx2d) { canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H; ctx2d = canvas.getContext('2d', { willReadFrequently: true }) }
    ctx2d.drawImage(v, 0, 0, W, H)
    const img = ctx2d.getImageData(0, 0, W, H)
    const buf = new ArrayBuffer(HEADER + img.data.length)
    new Uint8Array(buf, HEADER).set(img.data)
    return { buf, fmt: FMT.RGBA }
  }
  let vfRgba = true // copyTo(format: 'RGBA') support (Chromium 127+); false after the first refusal
  async function capVF (v) { // VideoFrame of the video (scaled first when it is not already 640x360), copied out as RGBA
    let bmp = null; let f = null
    try {
      if (v.videoWidth !== W || v.videoHeight !== H) { bmp = await createImageBitmap(v, { resizeWidth: W, resizeHeight: H, resizeQuality: 'low' }); f = new VideoFrame(bmp, { timestamp: 0 }) } else f = new VideoFrame(v, { timestamp: 0 })
      if (vfRgba) {
        try {
          const buf = new ArrayBuffer(HEADER + W * H * 4)
          await f.copyTo(new Uint8Array(buf, HEADER), { format: 'RGBA' })
          return { buf, fmt: FMT.RGBA }
        } catch (e) { if (e && e.name === 'SecurityError') throw e; vfRgba = false; st.notes.push('VideoFrame.copyTo(RGBA) refused: ' + (e && e.message)) }
      }
      const rect = { x: 0, y: 0, width: Math.min(W, f.codedWidth), height: Math.min(H, f.codedHeight) }
      const n = f.allocationSize({ rect })
      const buf = new ArrayBuffer(HEADER + n)
      await f.copyTo(new Uint8Array(buf, HEADER), { rect })
      return { buf, fmt: FMT[f.format] || 0 }
    } finally { if (f) f.close(); if (bmp) bmp.close() }
  }

  function b64 (u8) { let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s) }

  const rec = [] // per frame: [id, mediaTime, sendEpoch, rAckEpoch, dAckEpoch, lagSec, afterPresentMs, captureMs]
  let fps = 0; let lastProgress = 0
  function ack (m) {
    const r = acks.get(m.id); if (!r) return
    const now = epoch(); lastProgress = now
    if (m.t === 'r') { r[3] = now; return }
    r[4] = now
    const v = st.video
    if (v && !v.paused && !v.seeking) r[5] = v.currentTime - r[1] // where the sound is now minus the picture this frame shows
    acks.delete(m.id); inFlight--
  }

  async function run () {
    send({ t: 'hello', top, rvfc: 'requestVideoFrameCallback' in HTMLVideoElement.prototype, vf: typeof VideoFrame === 'function' })
    const hello = await wait(['hello'], 10000)
    if (!hello) { st.state = 'no-native'; return }
    const ab = !!hello.ab
    // wait for a playing video (the user starts it after the reload)
    const t0 = performance.now(); let v = null
    while (!(v = pick())) {
      if (performance.now() - t0 > cfg.waitMs) { st.state = 'no-video'; if (top) send({ t: 'error', k, code: 'novideo', msg: 'no playing video in this frame' }); return }
      if (cfg.autoplay) { const c = Array.from(document.querySelectorAll('video')).find(x => x.paused && x.readyState >= 1); if (c) { c.muted = true; c.play().catch(() => {}) } }
      await sleep(400)
    }
    if (v.mediaKeys) { send({ t: 'error', k, code: 'drm', msg: 'protected (DRM) video: frames are not readable' }); st.state = 'drm'; return }
    send({ t: 'claim', w: v.videoWidth, h: v.videoHeight, chosen: !!v.__aibChosen, muted: v.muted, top })
    const acc = await wait(['accept', 'stop'], 10000)
    if (!acc || acc.t !== 'accept') { st.state = 'not-claimed'; return }
    k = acc.k; st.video = v; st.state = 'sync'
    const samples = []
    for (let i = 0; i < cfg.syncRounds; i++) {
      const a = epoch(); send({ t: 'sync', k, i, t0: a })
      const m = await wait(['sync'], 2000); const b = epoch()
      if (m && m.i === i) samples.push([a, m.tn, b])
    }
    send({ t: 'syncres', k, s: samples })
    st.state = 'wait-go'
    const go = await wait(['go'], 15 * 60000) // the NPU model may compile first
    if (!go) { send({ t: 'error', k, code: 'nogo', msg: 'native never said go' }); return }
    // method
    let method = cfg.mode
    if (method === 'auto') method = typeof VideoFrame === 'function' ? 'videoframe' : 'canvas'
    const rvfc = 'requestVideoFrameCallback' in HTMLVideoElement.prototype
    st.state = 'capture'; st.method = method
    let id = 0; let skipped = 0; let finished = false; let fmt = 0; let failed = null
    const mts = []
    lastProgress = epoch()
    if (v.paused) v.play().catch(() => {})
    async function grab (md) {
      const myId = ++id; inFlight++
      const tc0 = epoch()
      let c
      try { c = method === 'videoframe' ? await capVF(v) : cap2d(v) } catch (e) {
        inFlight--
        if (e && e.name === 'SecurityError') { failed = { code: 'notreadable', msg: 'frames not readable (cross-origin video without CORS): ' + e.message } } else if (method === 'videoframe') { st.notes.push('VideoFrame path failed, canvas fallback: ' + (e && e.message)); method = 'canvas'; st.method = 'canvas (fallback)' } else failed = { code: 'capture', msg: String(e && e.message) }
        return
      }
      const tc1 = epoch()
      fmt = c.fmt
      const mt = md ? md.mediaTime : v.currentTime
      const after = md ? (tc0 - performance.timeOrigin) - md.presentationTime : -1 // capture started this long after the frame was shown
      const h = new Float64Array(c.buf, 0, 12)
      h[0] = MAGIC; h[1] = k; h[2] = myId; h[3] = W; h[4] = H; h[5] = c.fmt; h[6] = tc0; h[7] = tc1; h[9] = mt; h[10] = md ? md.presentedFrames : 0; h[11] = after
      const r = [myId, mt, 0, 0, 0, null, after, tc1 - tc0]; acks.set(myId, r); rec.push(r)
      const ts = epoch(); h[8] = ts; r[2] = ts
      if (ab) port.postMessage(c.buf)
      else port.postMessage('F' + b64(new Uint8Array(c.buf))) // old WebView without ArrayBuffer messages: base64 text (slower, noted in the report)
    }
    await new Promise((resolve) => {
      const end = () => { if (!finished) { finished = true; resolve() } }
      const tick = (now, md) => {
        if (finished) return
        if (failed || id >= cfg.frames) { if (inFlight <= 0 || epoch() - lastProgress > 5000) end(); else (rvfc ? v.requestVideoFrameCallback(tick) : requestAnimationFrame(() => tick())); return }
        if (rvfc) v.requestVideoFrameCallback(tick); else requestAnimationFrame(() => tick())
        if (md) mts.push(md.mediaTime)
        if (!rvfc) { const t = v.currentTime; if (t === tick.last) return; tick.last = t; mts.push(t) }
        if (inFlight >= cfg.maxInFlight) { skipped++; return }
        grab(md)
      }
      if (rvfc) v.requestVideoFrameCallback(tick); else requestAnimationFrame(() => tick())
      const guard = setInterval(() => { if (finished) return clearInterval(guard); if (epoch() - lastProgress > 20000 || v.ended) { st.notes.push(v.ended ? 'video ended before all frames' : 'no progress for 20 s (video paused or stalled?)'); clearInterval(guard); end() } }, 1000)
    })
    if (failed) { send({ t: 'error', k, code: failed.code, msg: failed.msg }); st.state = failed.code; return }
    const d = mts.slice(1).map((t, i) => t - mts[i]).filter(x => x > 1 / 120 && x < 0.2).sort((a, b) => a - b)
    fps = d.length ? 1 / d[d.length >> 1] : 0
    const done = {
      t: 'done', k, method: st.method, fmt, rvfc, ab, fps, skipped, sent: id, frames: rec.map(r => [r[0], r[1], r[3] ? r[3] - r[2] : null, r[5], r[6], r[7]]),
      video: { w: v.videoWidth, h: v.videoHeight, muted: v.muted, rate: v.playbackRate }, notes: st.notes, isolated: !!window.crossOriginIsolated
    }
    st.result = done; st.state = 'done'
    send(done)
  }
  run().catch(e => { st.state = 'error'; try { send({ t: 'error', k, code: 'script', msg: String(e && e.stack || e) }) } catch (x) { /* ignore */ } })
})()
