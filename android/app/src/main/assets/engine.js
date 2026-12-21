/* In-page helpers of the browser app (runs inside the page, no network needed): page images are upscaled on the GPU (WebGL2:
   Catmull-Rom resample -> denoise/deblock -> contrast-adaptive sharpen), the film the user chose gets the AI player button and
   is handed to the native player (which enhances it on the NPU or GPU), and site players read further ahead.
   Native code sets configuration with window.__minEnhanceSet({...}). */
;(function () {
  if (window.__minEnhance) return
  const cfg = {
    enabled: true, target: 1440, sharpness: 0.6, denoise: 0.35, images: true, gestures: false, autoNative: true
  }
  Object.assign(cfg, window.__minCfg0 || {})
  /* Read-ahead for site players: hls.js and video.js normally fetch only ~30 s ahead; the video the user chose
     keeps loading up to 10 minutes ahead (capped at ~200 MB), so a slow or dropping connection does not stall the
     movie. Only that video: muted previews/thumbnails keep the player's default, or a page full of previews would
     download hundreds of MB at once and stall everything (see boostBuffer, called when a video is chosen). */
  const tuneHlsInst = (h) => { try { const c = h && h.config; if (c && !c.__aib) { c.__aib = 1; c.maxBufferLength = 600; c.maxMaxBufferLength = 600; c.maxBufferSize = 200 * 1000 * 1000; c.backBufferLength = 120 } } catch (e) { /* ignore */ } }
  const tuneVjs = (V) => { try { const v = V && (V.Vhs || V.Hls); if (v && !v.__aib) { v.__aib = 1; v.GOAL_BUFFER_LENGTH = 600; v.MAX_GOAL_BUFFER_LENGTH = 600; v.GOAL_BUFFER_LENGTH_RATE = 1 } } catch (e) { /* ignore */ } }
  ;(function hookHls () { // remember which hls.js instance feeds which <video> (also gives the real .m3u8 address)
    const hook = (H) => {
      try {
        const p = H && H.prototype; if (!p || !p.attachMedia || p.__aib) return
        p.__aib = 1; const orig = p.attachMedia
        p.attachMedia = function (m) { try { if (m) { m.__aibHls = this; if (m.__aibChosen) tuneHlsInst(this) } } catch (e) { /* ignore */ } return orig.apply(this, arguments) }
      } catch (e) { /* ignore */ }
    }
    if (window.Hls) hook(window.Hls)
    else {
      let val
      try { Object.defineProperty(window, 'Hls', { configurable: true, enumerable: true, get () { return val }, set (v) { val = v; hook(v) } }) } catch (e) { /* ignore */ }
    }
    window.addEventListener('load', () => hook(window.Hls)) // players that load later through a bundler
  })()
  function boostBuffer (v) { if (v.__aibHls) tuneHlsInst(v.__aibHls); tuneVjs(window.videojs) }
  // the video's length (0 = unknown / live): the app uses it to tell the film's stream from a trailer the page loaded first
  const durOf = (v) => (isFinite(v.duration) && v.duration > 0 ? v.duration : 0)
  const srcOf = (v) => { try { const u = v.__aibHls && v.__aibHls.url; if (u && /^https?:/.test(u)) return u } catch (e) { /* ignore */ } return v.currentSrc || v.src || '' }
  const nativeShort = () => Math.round(Math.min(screen.width, screen.height) * (window.devicePixelRatio || 1))
  const effTarget = () => cfg.target || nativeShort()
  try { // WebView: screen.orientation.lock() rejects, which breaks many players' fullscreen; native code rotates instead
    if (screen.orientation) { screen.orientation.lock = () => Promise.resolve(); screen.orientation.unlock = () => {} }
  } catch (e) { /* ignore */ }
  // live list: the periodic jobs below return at once in frames without any video (most ad and widget iframes)
  const videoEls = document.getElementsByTagName('video')
  const log = (...a) => { try { console.warn('[AIB]', ...a) } catch (e) { /* ignore */ } }

  /* ---------------- shaders ---------------- */
  const VS = `#version 300 es
in vec2 p; out vec2 uv;
void main(){ uv = p*0.5+0.5; uv.y = 1.0-uv.y; gl_Position = vec4(p,0.,1.); }`

  const FS_MAIN = `#version 300 es
precision highp float;
uniform sampler2D tex; uniform vec2 texSize; uniform float sharp, denoise;
uniform vec4 tone; // lo, hi, contrast, saturation ; hi<=lo => off
uniform float gammaV;
in vec2 uv; out vec4 o;
vec4 catmull(vec2 c){
  vec2 pos=c*texSize; vec2 t=floor(pos-0.5)+0.5; vec2 f=pos-t;
  vec2 w0=f*(-0.5+f*(1.0-0.5*f)); vec2 w1=1.0+f*f*(-2.5+1.5*f);
  vec2 w2=f*(0.5+f*(2.0-1.5*f)); vec2 w3=f*f*(-0.5+0.5*f);
  vec2 s0=w0+w1; vec2 s1=w2+w3; vec2 f0=w1/s0; vec2 f1=w3/s1;
  vec2 t0=(t-1.0+f0)/texSize; vec2 t1=(t+1.0+f1)/texSize;
  return (texture(tex,vec2(t0.x,t0.y))*s0.x+texture(tex,vec2(t1.x,t0.y))*s1.x)*s0.y
       + (texture(tex,vec2(t0.x,t1.y))*s0.x+texture(tex,vec2(t1.x,t1.y))*s1.x)*s1.y; }
void main(){
  vec4 c=catmull(uv); vec2 px=0.75/texSize;
  vec3 a=catmull(uv+vec2(0.,-px.y)).rgb, b=catmull(uv+vec2(-px.x,0.)).rgb,
       d=catmull(uv+vec2(px.x,0.)).rgb, e=catmull(uv+vec2(0.,px.y)).rgb;
  // edge-preserving denoise / deblock: pull towards neighbours that are similar to the centre
  vec3 acc=c.rgb; float wsum=1.0; float k=denoise*28.0;
  vec3 n[4]=vec3[4](a,b,d,e);
  for(int i=0;i<4;i++){ float w=exp(-k*dot(n[i]-c.rgb,n[i]-c.rgb)*8.0); acc+=n[i]*w; wsum+=w; }
  vec3 base=mix(c.rgb,acc/wsum,clamp(denoise*1.6,0.,1.));
  vec3 mn=min(min(a,b),min(d,min(e,base))), mx=max(max(a,b),max(d,max(e,base)));
  vec3 amp=sqrt(clamp(min(mn,1.0-mx)/max(mx,1e-4),0.,1.));
  vec3 wv=-amp*mix(0.125,0.2,sharp);
  vec3 r=((a+b+d+e)*wv+base)/(1.0+4.0*wv);
  if(tone.y>tone.x){ // adaptive tone mapping (SDR -> HDR-like)
    r=clamp((r-tone.x)/(tone.y-tone.x),0.,1.); r=pow(r,vec3(gammaV));
    r=mix(r, r*r*(3.0-2.0*r), tone.z);
    float l=dot(r,vec3(.2126,.7152,.0722)); r=mix(vec3(l),r,tone.w); }
  o=vec4(clamp(r,0.,1.),1.); }`

  function compile (gl, type, src) {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s)
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s))
    return s
  }
  function program (gl, fs, vs) {
    const p = gl.createProgram()
    gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vs || VS)); gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fs))
    gl.bindAttribLocation(p, 0, 'p'); gl.linkProgram(p)
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p))
    const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS)
    for (let i = 0; i < n; i++) { const nm = gl.getActiveUniform(p, i).name; u[nm] = gl.getUniformLocation(p, nm) }
    return { p, u }
  }
  function texture (gl, w, h, filter) {
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t)
    const f = filter || gl.LINEAR
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, f); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, f)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    if (w) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null)
    return t
  }

  /* ---------------- renderer (one, shared by all images) ---------------- */
  function makeRenderer (canvas) {
    const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' })
    if (!gl) return null
    // a renderer that fails half-built (a shader the driver rejects, the context lost meanwhile) is never returned, so nobody
    // could free its context: free it here, or every failed attempt would keep one of the page's few contexts
    try { return buildRenderer(gl, canvas) } catch (e) {
      try { const x = gl.getExtension('WEBGL_lose_context'); if (x) x.loseContext() } catch (e2) { /* already lost */ }
      throw e
    }
  }
  function buildRenderer (gl, canvas) {
    const R = { gl, canvas, w: 0, h: 0 }
    R.main = program(gl, FS_MAIN)
    const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf)
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
    R.texCur = texture(gl)
    R.resize = function (w, h) { R.w = w; R.h = h }
    R.bind = function (unit, tex) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tex) }
    R.pass = function (prog, w, h, setup) {
      gl.viewport(0, 0, w, h); gl.useProgram(prog.p); setup(prog.u); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    }
    R.upload = function (source) { // upload the new frame (throws on tainted media)
      R.bind(0, R.texCur)
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source)
    }
    // only the current picture is ever shown: nothing is blended with earlier frames
    R.draw = function (vw, vh, tone, sharp) {
      R.pass(R.main, R.canvas.width, R.canvas.height, u => {
        R.bind(0, R.texCur); gl.uniform1i(u.tex, 0); gl.uniform2f(u.texSize, vw, vh)
        gl.uniform1f(u.sharp, sharp); gl.uniform1f(u.denoise, cfg.denoise)
        gl.uniform4f(u.tone, tone.lo, tone.hi, tone.contrast, tone.sat); gl.uniform1f(u.gammaV, tone.gamma)
      })
    }
    R.dispose = function () { const e = gl.getExtension('WEBGL_lose_context'); if (e) e.loseContext() }
    return R
  }

  /* ---------------- images ---------------- */
  // All images share ONE WebGL renderer: a context per image used up the browser's limit (16), and then the browser dropped
  // the oldest one, maybe the page's own. It is given back once the queue is done (every frame with pictures kept one).
  const doneImages = new WeakMap() // img -> the source it was processed for
  const imgKey = (img) => img.currentSrc + '\n' + img.src + '\n' + (img.getAttribute('srcset') || '')
  let imgR = null
  function imageRenderer () {
    if (imgR && !imgR.gl.isContextLost()) return imgR
    try { imgR = makeRenderer(document.createElement('canvas')) } catch (e) { imgR = null }
    return imgR
  }
  function releaseImgR () { if (imgR) { try { imgR.dispose() } catch (e) { /* already lost */ } imgR = null } }
  // The enhanced copy is opaque: see-through parts of an image (logos, icons, cut-out photos) came out black. Such images
  // are left alone; a 64x64 copy is enough to find them (readable() was checked first, so it can be read back).
  let alphaCtx = null
  function opaque (img) {
    if (!alphaCtx) { const c = document.createElement('canvas'); c.width = c.height = 64; alphaCtx = c.getContext('2d', { willReadFrequently: true }) }
    alphaCtx.clearRect(0, 0, 64, 64); alphaCtx.drawImage(img, 0, 0, 64, 64)
    const d = alphaCtx.getImageData(0, 0, 64, 64).data
    for (let i = 3; i < d.length; i += 4) if (d[i] < 255) return false
    return true
  }
  function readable (img) { // pixels of a cross-origin image without CORS cannot be read (WebGL throws)
    if (img.crossOrigin != null) return true // CORS request: it only loads if the server allowed it
    try { const u = new URL(img.currentSrc || img.src, location.href); return u.protocol === 'data:' || u.protocol === 'blob:' || u.origin === location.origin } catch (e) { return false }
  }
  function upscaleImage (img) { // returns true when the image was upscaled
    const key = imgKey(img)
    if (doneImages.get(img) === key || !img.complete || !img.naturalWidth || img.dataset.minEnhanced) return false
    const rect = img.getBoundingClientRect(); const dpr = window.devicePixelRatio || 1
    const wantW = Math.min(rect.width * dpr, effTarget() * (img.naturalWidth / img.naturalHeight))
    if (rect.width < 80 || img.naturalWidth >= wantW * 0.9 || img.naturalWidth * img.naturalHeight > 4e6) return false
    doneImages.set(img, key)
    if (!readable(img)) return false
    try { if (!opaque(img)) return false } catch (e) { return false /* tainted after all (redirected to another site) */ }
    const R = imageRenderer(); if (!R) return false
    const scale = Math.min(4, Math.ceil(wantW / img.naturalWidth)); const w = img.naturalWidth * scale; const h = img.naturalHeight * scale
    const out = document.createElement('canvas'); out.width = w; out.height = h
    try {
      R.canvas.width = w; R.canvas.height = h
      R.resize(img.naturalWidth, img.naturalHeight); R.upload(img)
      R.draw(img.naturalWidth, img.naturalHeight, { lo: 0, hi: 0, contrast: 0, sat: 1, gamma: 1 }, cfg.sharpness)
      out.getContext('2d').drawImage(R.canvas, 0, 0) // copied now: the shared canvas is reused for the next image
    } catch (e) { return false /* tainted (e.g. redirected cross-origin) image */ } finally { R.canvas.width = R.canvas.height = 1 }
    // a lazy loader may swap the picture while it is encoded: only replace the source that was upscaled
    out.toBlob(b => { if (b && imgKey(img) === key && !img.dataset.minEnhanced) { img.dataset.minEnhanced = '1'; img.removeAttribute('srcset'); img.src = URL.createObjectURL(b) } }, 'image/webp', 0.92)
    return true
  }

  /* ---------------- fullscreen button (like Samsung Internet) ---------------- */
  const fsBtn = document.createElement('div')
  fsBtn.setAttribute('data-aib-fs', '1')
  fsBtn.style.cssText = 'position:fixed;z-index:2147483647;width:44px;height:44px;border-radius:22px;background:rgba(20,20,20,.72);' +
    'color:#fff;font:22px/44px sans-serif;text-align:center;display:none;touch-action:manipulation;-webkit-tap-highlight-color:transparent;user-select:none'
  let fsTarget = null; let lastTouch = 0
  function playerBox (video) { // climb to the element that wraps the video + its controls
    const r = video.getBoundingClientRect(); let el = video
    for (let i = 0; i < 6 && el.parentElement && el.parentElement !== document.body; i++) {
      const pr = el.parentElement.getBoundingClientRect()
      if (pr.width > r.width * 1.15 + 4 || pr.height > r.height * 1.15 + 4) break
      el = el.parentElement
    }
    return el === video ? (video.parentElement || video) : el
  }
  function enterFs () {
    if (!fsTarget) return
    const cur = document.fullscreenElement || document.webkitFullscreenElement
    if (cur) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return }
    const box = playerBox(fsTarget); const req = box.requestFullscreen || box.webkitRequestFullscreen
    if (req) req.call(box).catch(() => { try { fsTarget.webkitEnterFullscreen && fsTarget.webkitEnterFullscreen() } catch (e) { log('fullscreen failed') } })
    else if (fsTarget.webkitEnterFullscreen) fsTarget.webkitEnterFullscreen()
  }
  fsBtn.addEventListener('click', (e) => { e.stopPropagation(); e.preventDefault(); enterFs() }, true)
  const bump = () => { lastTouch = performance.now() }
  ;['touchstart', 'pointerdown', 'mousemove', 'click'].forEach(ev => document.addEventListener(ev, bump, { capture: true, passive: true }))
  /* ---------------- player controls: speed, PiP, lock, double-tap seek, swipe brightness/volume ---------------- */
  // the app's bridge and its functions, taken now, at document start (plan 5.4): a page may replace window.AIBNative, its
  // functions or Reflect.apply later and must never receive the secret. The app puts its secret in place of AIB_NONCE and
  // ignores a call without it, so a page's or an ad frame's own script cannot use the bridge.
  const NATIVE = window.AIBNative
  const NONCE = 'AIB_NONCE'
  const apply = Reflect.apply
  const nat = Object.create(null)
  if (NATIVE) for (const k of ['openNative', 'autoNative', 'canNative', 'playing', 'position', 'brightness', 'volume', 'pip', 'webgpu']) try { nat[k] = NATIVE[k] } catch (e) { /* old app */ }
  /** a bridge call; [args] is an array literal ending with NONCE (a literal: no setter of a page sees it) */
  const toApp = (f, args) => typeof f === 'function' ? apply(f, NATIVE, args) : undefined
  const ctl = document.createElement('div') // toolbar that holds the fullscreen button and the extra controls
  ctl.setAttribute('data-aib-ctl', '1')
  ctl.style.cssText = 'position:fixed;z-index:2147483647;display:none;gap:8px;flex-direction:row-reverse'
  fsBtn.style.position = 'static'
  const mkBtn = (txt, title, fn) => {
    const b = document.createElement('div'); b.textContent = txt; b.title = title
    b.style.cssText = 'min-width:44px;height:44px;padding:0 8px;box-sizing:border-box;border-radius:22px;background:rgba(20,20,20,.72);color:#fff;font:600 16px/44px sans-serif;text-align:center;user-select:none;-webkit-tap-highlight-color:transparent'
    b.addEventListener('click', (e) => { e.stopPropagation(); e.preventDefault(); lastTouch = performance.now(); fn(b) }, true)
    return b
  }
  const SPEEDS = [1, 1.25, 1.5, 2, 0.75]
  const speedBtn = mkBtn('1×', 'speed', (b) => { if (!fsTarget) return; const i = (SPEEDS.indexOf(fsTarget.playbackRate) + 1) % SPEEDS.length; fsTarget.playbackRate = SPEEDS[i]; b.textContent = SPEEDS[i] + '×'; toast(fsTarget, '⏱ ' + SPEEDS[i] + '×') })
  const pipBtn = mkBtn('⧉', 'picture in picture', () => { if (typeof nat.pip === 'function') toApp(nat.pip, [NONCE]); else if (fsTarget && fsTarget.requestPictureInPicture) fsTarget.requestPictureInPicture().catch(() => {}) })
  const lockBtn = mkBtn('🔒', 'lock', () => lockScreen(true))
  // native player: hardware decoding + neural upscaling on the phone's NPU
  const nativeBtn = mkBtn('AI ▶', 'native AI player', () => { if (!fsTarget || typeof nat.openNative !== 'function') return; const v = fsTarget; toApp(nat.openNative, [srcOf(v), v.currentTime || 0, durOf(v), NONCE]); try { v.pause() } catch (e) { /* ignore */ } })
  nativeBtn.style.background = 'rgba(124,92,255,.85)'
  ctl.append(fsBtn, pipBtn, speedBtn, lockBtn, nativeBtn)

  const bubble = document.createElement('div')
  bubble.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;padding:10px 18px;border-radius:24px;background:rgba(0,0,0,.65);color:#fff;font:600 18px sans-serif;display:none;transform:translate(-50%,-50%)'
  let bubbleTimer = 0
  function toast (v, text, xRel) {
    const r = v.getBoundingClientRect(); const parent = document.fullscreenElement || document.webkitFullscreenElement || document.documentElement
    if (bubble.parentNode !== parent) parent.appendChild(bubble)
    bubble.textContent = text; bubble.style.left = (r.left + r.width * (xRel == null ? 0.5 : xRel)) + 'px'; bubble.style.top = (r.top + r.height / 2) + 'px'; bubble.style.display = 'block'
    clearTimeout(bubbleTimer); bubbleTimer = setTimeout(() => { bubble.style.display = 'none' }, 700)
  }

  // lock: a transparent shield over the whole screen; tap it to show the unlock button
  const shield = document.createElement('div')
  shield.style.cssText = 'position:fixed;inset:0;z-index:2147483647;display:none;background:transparent;touch-action:none'
  const unlockBtn = mkBtn('🔓', 'unlock', () => lockScreen(false)); unlockBtn.style.cssText += ';position:absolute;left:50%;bottom:48px;transform:translateX(-50%);display:none'
  shield.appendChild(unlockBtn)
  let unlockTimer = 0
  const shieldTap = (e) => { if (e.target === unlockBtn) return; e.stopPropagation(); e.preventDefault(); unlockBtn.style.display = 'block'; clearTimeout(unlockTimer); unlockTimer = setTimeout(() => { unlockBtn.style.display = 'none' }, 2500) }
  ;['touchstart', 'touchend', 'click', 'pointerdown', 'pointerup', 'mousedown', 'mouseup'].forEach(ev => shield.addEventListener(ev, shieldTap, { capture: false, passive: false }))
  let locked = false
  function lockScreen (on) {
    locked = on
    if (on) { (document.fullscreenElement || document.webkitFullscreenElement || document.documentElement).appendChild(shield); shield.style.display = 'block'; unlockBtn.style.display = 'none'; ctl.style.display = 'none' } else { shield.style.display = 'none'; lastTouch = performance.now() }
  }
  document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && locked) lockScreen(false) })

  function videoAt (x, y) {
    let best = null; let area = 0
    document.querySelectorAll('video').forEach(v => {
      const r = v.getBoundingClientRect()
      if (r.width < 160 || r.height < 90 || x < r.left || x > r.right || y < r.top || y > r.bottom || v.readyState < 1) return
      if (r.width * r.height > area) { best = v; area = r.width * r.height }
    })
    return best
  }
  // double tap: left third -10s, right third +10s (repeated taps add up)
  let lastTap = { t: 0, x: 0, y: 0 }; let seekAcc = 0; let seekTimer = 0
  const swipe = { on: false, x0: 0, y0: 0, kind: '', v: null, acc: 0, sent: 0 }
  document.addEventListener('touchend', (e) => {
    if (!cfg.gestures || locked || e.changedTouches.length !== 1) return
    if (swipe.on) { swipe.on = false; return }
    const t = e.changedTouches[0]; const v = videoAt(t.clientX, t.clientY)
    if (!v || ctl.contains(e.target)) return
    const now = performance.now()
    if (now - lastTap.t < 330 && Math.abs(t.clientX - lastTap.x) < 70 && Math.abs(t.clientY - lastTap.y) < 70) {
      const r = v.getBoundingClientRect(); const rel = (t.clientX - r.left) / r.width
      if (rel < 0.38 || rel > 0.62) {
        const d = rel < 0.38 ? -10 : 10
        seekAcc = Math.sign(seekAcc) === Math.sign(d) ? seekAcc + d : d
        try { v.currentTime = Math.max(0, Math.min((v.duration || 1e9) - 0.5, v.currentTime + d)) } catch (err) { /* live stream */ }
        toast(v, (d < 0 ? '⏪ ' : '⏩ ') + Math.abs(seekAcc) + 'ث', rel < 0.38 ? 0.2 : 0.8)
        clearTimeout(seekTimer); seekTimer = setTimeout(() => { seekAcc = 0 }, 900)
        e.preventDefault(); e.stopPropagation(); lastTap.t = now // keep the chain going for +20, +30...
        return
      }
    }
    lastTap = { t: now, x: t.clientX, y: t.clientY }
  }, { capture: true, passive: false })
  // vertical swipe in fullscreen: left half brightness, right half volume
  const isFullVideo = (v) => { const r = v.getBoundingClientRect(); return !!(document.fullscreenElement || document.webkitFullscreenElement) || (r.width >= window.innerWidth * 0.95 && r.height >= window.innerHeight * 0.8) }
  document.addEventListener('touchstart', (e) => {
    swipe.on = false; swipe.kind = ''
    if (!cfg.gestures || locked || e.touches.length !== 1 || !NATIVE) return
    const t = e.touches[0]; const v = videoAt(t.clientX, t.clientY)
    if (!v || !isFullVideo(v) || ctl.contains(e.target)) { swipe.v = null; return }
    Object.assign(swipe, { x0: t.clientX, y0: t.clientY, v, acc: 0, sent: 0 })
  }, { capture: true, passive: true })
  document.addEventListener('touchmove', (e) => {
    if (!swipe.v || e.touches.length !== 1) return
    const t = e.touches[0]; const dx = t.clientX - swipe.x0; const dy = t.clientY - swipe.y0
    if (!swipe.on) {
      if (Math.abs(dy) < 22 || Math.abs(dy) < 2 * Math.abs(dx)) return
      if (!e.cancelable) { swipe.v = null; return } // the page is already scrolling: leave it alone
      const r = swipe.v.getBoundingClientRect(); swipe.on = true; swipe.kind = swipe.x0 < r.left + r.width / 2 ? 'b' : 'v'; swipe.y0 = t.clientY
    }
    if (e.cancelable) e.preventDefault()
    e.stopPropagation()
    const r = swipe.v.getBoundingClientRect(); const total = -(t.clientY - swipe.y0) / (r.height * 0.8)
    const step = total - swipe.sent; if (Math.abs(step) < 0.03) return
    swipe.sent = total
    try {
      if (swipe.kind === 'b') toast(swipe.v, '☀ ' + Math.round(toApp(nat.brightness, [step, NONCE]) * 100 || 0) + '%', 0.25)
      else toast(swipe.v, '🔊 ' + Math.round(toApp(nat.volume, [step, NONCE]) * 100) + '%', 0.75)
    } catch (err) { /* bridge missing */ }
  }, { capture: true, passive: false })

  // picture-in-picture: the playing video (and the iframes around it) temporarily fill the page
  const pipSaved = []
  let pipActive = false // an iframe may ask to fill the page only while the app really is in picture-in-picture
  function pipOn (el) { pipSaved.push([el, el.style.cssText]); el.style.cssText += ';position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;max-width:none!important;max-height:none!important;z-index:2147483645!important;background:#000!important;object-fit:contain!important;transform:none!important;margin:0!important' }
  window.__aibPip = function (on) {
    pipActive = !!on
    for (let i = 0; i < window.frames.length; i++) { try { window.frames[i].postMessage({ __aibPip: on }, '*') } catch (e) { /* ignore */ } }
    ctl.style.display = 'none'
    if (!on) { while (pipSaved.length) { const [el, css] = pipSaved.pop(); el.style.cssText = css } return }
    const v = Array.from(document.querySelectorAll('video')).find(x => !x.paused && x.readyState >= 2)
    if (v) { pipOn(v); if (window.parent !== window) window.parent.postMessage({ __aibPipFrame: true }, '*') }
  }
  window.addEventListener('message', (e) => {
    if (!e.data) return
    if (e.data.__aibPip !== undefined && e.source === window.parent) window.__aibPip(e.data.__aibPip)
    if (e.data.__aibPipFrame && pipActive) {
      const f = Array.from(document.querySelectorAll('iframe')).find(x => x.contentWindow === e.source)
      if (f) { pipOn(f); if (window.parent !== window) window.parent.postMessage({ __aibPipFrame: true }, '*') }
    }
  })
  // auto: a real movie (>= 10 min) the user chose to play moves to the native AI player (once per video).
  // Called only for chosen videos, so a muted preview of a long film never opens the player by itself.
  function autoNative (v) {
    if (v.__aibAuto || !cfg.autoNative || typeof nat.autoNative !== 'function' || v.mediaKeys) return
    const go = () => {
      if (v.__aibAuto || v.paused || !v.__aibChosen) return
      const r = v.getBoundingClientRect()
      if (!(v.duration >= 600) || r.width < 200) return
      v.__aibAuto = true
      try { if (toApp(nat.autoNative, [srcOf(v), v.currentTime || 0, durOf(v), NONCE])) v.pause() } catch (err) { /* ignore */ }
    }
    if (v.duration >= 600) go(); else v.addEventListener('durationchange', go, { once: true })
  }
  // tell the app when a video plays here (enables PiP on Home and the ad-redirect guard)
  let reported = false
  setInterval(() => {
    if (!NATIVE || (!videoEls.length && !reported)) return
    const v = Array.from(videoEls).find(x => x.__aibChosen && !x.paused && !x.ended && x.readyState >= 2 && x.videoWidth > 0)
    if (v) { toApp(nat.playing, [true, v.videoWidth, v.videoHeight, NONCE]); reported = true } else if (reported) { toApp(nat.playing, [false, 0, 0, NONCE]); reported = false }
    // where the film is, so reopening the browser after Android closed it continues from there
    if (v && v.duration >= 120) try { toApp(nat.position, [v.currentTime, v.duration, NONCE]) } catch (err) { /* ignore */ }
  }, 1500)
  // [continue watching, app side: AIBNative.position] the film reached its end: the app forgets its position
  // (reopening must not jump to the credits, «أكمل المشاهدة» drops it). The reports above stop at the end and may miss the
  // last seconds; same filter as they use.
  document.addEventListener('ended', (e) => {
    const v = e.target
    if (NATIVE && v instanceof HTMLVideoElement && v.__aibChosen && v.duration >= 120 && isFinite(v.duration)) try { toApp(nat.position, [v.duration, v.duration, NONCE]) } catch (err) { /* ignore */ }
  }, true)

  function updateFsButton () {
    if (locked) return
    if (!videoEls.length && ctl.style.display === 'none' && fsBtn.style.display === 'none') return
    let best = null; let area = 0
    Array.prototype.forEach.call(videoEls, v => {
      const r = v.getBoundingClientRect()
      if (!v.__aibChosen || r.width < 200 || r.height < 110 || r.bottom <= 0 || r.top >= window.innerHeight || v.readyState < 2 || v.ended) return
      if (r.width * r.height > area) { best = v; area = r.width * r.height }
    })
    const inFs = !!(document.fullscreenElement || document.webkitFullscreenElement)
    if (!best || performance.now() - lastTouch > 3500 && !best.paused) { ctl.style.display = 'none'; fsBtn.style.display = 'none'; return }
    fsTarget = best
    const r = best.getBoundingClientRect(); const top = Math.max(8, r.top + 8); const right = Math.min(window.innerWidth - 8, r.right - 8)
    const parent = document.fullscreenElement || document.webkitFullscreenElement || document.documentElement
    if (ctl.parentNode !== parent) parent.appendChild(ctl)
    fsBtn.textContent = inFs ? '✕' : '⛶'
    const extra = cfg.gestures === true // the site's own player controls are used; our extra buttons only if switched on
    speedBtn.style.display = pipBtn.style.display = extra ? 'block' : 'none'
    lockBtn.style.display = extra && inFs ? 'block' : 'none'
    // AI ▶ only when the app knows a real address for this video (YouTube's blob: streams have none: the button only failed there)
    let canNative = typeof nat.openNative === 'function'
    if (canNative && typeof nat.canNative === 'function') try { canNative = toApp(nat.canNative, [srcOf(best), NONCE]) } catch (e) { /* old app */ }
    nativeBtn.style.display = canNative ? 'block' : 'none'
    speedBtn.textContent = best.playbackRate + '×'
    fsBtn.style.display = extra ? 'block' : 'none'; ctl.style.display = 'flex'
    ctl.style.right = (window.innerWidth - right) + 'px'; ctl.style.top = top + 'px'
    fsBtn.style.left = Math.max(8, right - 44) + 'px'; fsBtn.style.top = top + 'px' // reported for diagnostics/tests
  }
  setInterval(updateFsButton, 400)

  /* ---------------- which video did the user choose? ----------------
     Pages full of small previews (thumbnails that play muted on hover/scroll) must not wake the AI by themselves:
     no "video playing" report to the app (bar collapse, keep-screen-on, PiP, pop-up guard), no AI buttons, no native-player hand-off
     and no 10-minute read-ahead. A video counts as chosen once it plays AND it has sound, or it is in fullscreen,
     or it started right after the user tapped (in this frame or in the page around it) and is big on screen. */
  let lastGesture = -1e9 // (0 would count as "just tapped" during the first 2.5 s of a page)
  function gesture (t) {
    lastGesture = Math.max(lastGesture, t || performance.now())
    for (let i = 0; i < window.frames.length; i++) { try { window.frames[i].postMessage({ __aibTap: 1 }, '*') } catch (e) { /* ignore */ } }
  }
  const tap0 = { x: 0, y: 0, t: 0 }
  document.addEventListener('touchstart', (e) => { const t = e.touches[0]; if (t) { tap0.x = t.clientX; tap0.y = t.clientY; tap0.t = performance.now() } }, { capture: true, passive: true })
  document.addEventListener('touchend', (e) => { // a tap, not a scroll
    const t = e.changedTouches[0]
    if (t && Math.abs(t.clientX - tap0.x) < 14 && Math.abs(t.clientY - tap0.y) < 14 && performance.now() - tap0.t < 800) gesture(tap0.t)
  }, { capture: true, passive: true })
  ;['click', 'keydown'].forEach(ev => document.addEventListener(ev, (e) => { if (e.isTrusted) gesture() }, { capture: true, passive: true }))
  window.addEventListener('message', (e) => { if (e.source === window.parent && e.data && e.data.__aibTap) gesture() })
  const fsEl = () => document.fullscreenElement || document.webkitFullscreenElement
  function qualifies (v) {
    if (v.paused || v.ended || v.mediaKeys || !v.isConnected) return false
    const f = fsEl(); if (f && (f === v || f.contains(v))) return true
    const r = v.getBoundingClientRect(); if (r.width < 120 || r.height < 68) return false
    if (!v.muted && v.volume > 0.01) return true
    // muted: only if its playback STARTED right after the tap (a preview that was already looping does not count)
    const at = v.__aibPlayAt || 0
    return at >= lastGesture - 50 && at - lastGesture < 2500 && r.width >= Math.min(screen.width, screen.height) * 0.45
  }
  function check (v) {
    if (!(v instanceof HTMLVideoElement) || v.__aibChosen || !qualifies(v)) return
    v.__aibChosen = true
    log('video chosen', v.videoWidth + 'x' + v.videoHeight, v.muted ? 'muted' : 'sound', 'frame=' + (window.top === window ? 'TOP' : 'FRAME'))
    boostBuffer(v)
    autoNative(v)
  }
  document.addEventListener('play', (e) => { if (e.target instanceof HTMLVideoElement) e.target.__aibPlayAt = performance.now() }, true)
  ;['play', 'playing', 'volumechange'].forEach(ev => document.addEventListener(ev, (e) => check(e.target), true))
  const recheck = () => document.querySelectorAll('video').forEach(check)
  document.addEventListener('fullscreenchange', recheck); document.addEventListener('webkitfullscreenchange', recheck)
  // the same <video> element reused for another clip (single-page sites): it must be chosen again
  document.addEventListener('emptied', (e) => { const v = e.target; if (v instanceof HTMLVideoElement && v.__aibChosen) { v.__aibChosen = false; v.__aibAuto = false } }, true)

  /* ---------------- orchestration ---------------- */
  function scan () {
    if (!cfg.enabled) return
    document.querySelectorAll('video').forEach(check)
    if (cfg.images) document.querySelectorAll('img').forEach(i => { if (!imgQueue.includes(i)) imgQueue.push(i) })
    pumpImages()
  }
  const imgQueue = []; let imgDone = 0; let imgPumping = false
  function pumpImages () { // one image per 120ms, max 40 per page: keeps scrolling and playback smooth
    if (imgPumping) return
    imgPumping = true
    const step = () => {
      const img = imgQueue.shift()
      if (!img || imgDone >= 40 || !cfg.images || !cfg.enabled) { imgPumping = false; imgQueue.length = 0; releaseImgR(); return }
      const did = upscaleImage(img); if (did) imgDone++
      setTimeout(step, did ? 120 : 0)
    }
    step()
  }
  let timer = null
  new window.MutationObserver(() => { clearTimeout(timer); timer = setTimeout(scan, 400) }).observe(document, { childList: true, subtree: true })
  const CFG_KEYS = ['enabled', 'target', 'sharpness', 'denoise', 'images', 'gestures', 'autoNative']
  function forward (c) { // push the config into every child frame (players live in iframes)
    for (let i = 0; i < window.frames.length; i++) { try { window.frames[i].postMessage({ __aibCfg: c }, '*') } catch (e) { /* ignore */ } }
  }
  window.addEventListener('message', (e) => {
    if (e.source !== window.parent || !e.data || !e.data.__aibCfg) return
    const c = {}; for (const k of CFG_KEYS) if (k in e.data.__aibCfg) c[k] = e.data.__aibCfg[k]
    window.__minEnhanceSet(c)
  })
  window.__minEnhanceSet = function (c) {
    Object.assign(cfg, c || {}); forward(c || {})
    if (cfg.enabled) scan()
  }
  window.__minEnhance = { cfg }
  log('init', window.top === window ? 'TOP' : 'FRAME', location.host, 'enabled=' + cfg.enabled, 'target=' + (cfg.target || 'auto'))
  if (window.top === window) {
    // the app's device profile keeps whether WebGPU works here (stays on the phone)
    const gpuSeen = ok => { try { toApp(nat.webgpu, [ok, NONCE]) } catch (e) { /* old app */ } }
    if (navigator.gpu) navigator.gpu.requestAdapter().then(a => { log('webgpu adapter:', a ? 'ok' : 'none'); gpuSeen(!!a) }).catch(e => { log('webgpu adapter error', String(e)); gpuSeen(false) })
    else gpuSeen(false)
  }
  scan()
})()
