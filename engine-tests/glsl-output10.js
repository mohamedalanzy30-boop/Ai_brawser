// The player's 10-bit output shaders (android/media-engine/.../GlPresenter.kt) in headless Chromium WebGL2 (GLSL ES 3.00, SwiftShader):
//  (a) the 8-bit shaders that the player falls back to are byte-identical to the ones of the denoise + scene tone work, their last
//      change: the 10-bit work leaves them alone (SHA-256 of the text, Kotlin templates expanded)
//  (b) every shader compiles and links (only change for WebGL: samplerExternalOES -> sampler2D, no OES extension line)
//  (c) numbers on an RGB10_A2 target with denoise and tone off (Finish(), as SR Bench): smooth gradients lose their bands, black stays
//      black, edges / texture stay, the dither moves per frame and is triangular, and a pixel never moves further than the tap gate
//      (2.4 codes) + dither from the plain picture, also for detail below the gate (a 1-px dot and a 64-px line of +2 codes keep about
//      half of their 8-bit amplitude) and for light film grain (not wiped out)
//  (d) with the browser's denoise and a scene tone on: the bands still go (the tone comes after the deband) and black stays exactly 0
// Run: npm test glsl   (GLPRESENTER=<file> tests another copy of GlPresenter.kt)
const { run, check, newPage } = require('./lib')
const fs = require('fs'); const path = require('path'); const crypto = require('crypto')
const KT = process.env.GLPRESENTER || path.resolve(__dirname, '../android/media-engine/src/main/java/com/aib/media/GlPresenter.kt')
const src = fs.readFileSync(KT, 'utf8')
const raw = (re) => { const m = src.match(re); if (!m) throw new Error('GlPresenter.kt: no match for ' + re); return m }
const sha = (s) => crypto.createHash('sha256').update(s).digest('hex').slice(0, 16)
// Kotlin string templates ($NAME) expanded with the file's own constants, as the compiler does: this is the GLSL that runs.
// A template that is not a constant of the file (or a ${...} expression) stops the test instead of being sent to GL as text
const KC = {}
for (const m of src.matchAll(/const val (\w+) = """([\s\S]*?)"""/g)) KC[m[1]] = m[2]
for (const m of src.matchAll(/const val (\w+) = (-?\d[\d.]*)f?\b/g)) KC[m[1]] = m[2]
const kt = (s) => s.replace(/\$([A-Za-z_]\w*|\{)/g, (_, n) => { if (!(n in KC)) throw new Error('GlPresenter.kt: template $' + n + ' is not a constant of the file'); return KC[n] })
const vsOes = kt(raw(/val vsOes = """([\s\S]*?)"""/)[1])
const oesFs = kt(raw(/progOes = program\(vsOes, """([\s\S]*?)"""\)/)[1])
const head = kt(raw(/val directHead = """([\s\S]*?)"""/)[1])
const main8 = kt(raw(/val direct8 = directHead \+ """([\s\S]*?)"""/)[1])
const main10 = kt(raw(/val direct10 = directHead \+ """([\s\S]*?)"""/)[1])
const vsPlanes = kt(raw(/val vsPlanes = """([\s\S]*?)"""/)[1])
const planes10 = kt(raw(/val planes10Src = """([\s\S]*?)"""/)[1])
const planes8 = kt(raw(/if \(!planes10\) progPlanes = program\(vsPlanes, """([\s\S]*?)"""\)/)[1])
const [vsTone, toneFs] = raw(/progTone = program\("""([\s\S]*?)""", """([\s\S]*?)"""\)/).slice(1).map(kt)
// text hashes (templates expanded) of the shaders the 10-bit work must not touch. The 8-bit pair as the denoise + scene tone work left
// them (git show 062b1e4:android/media-engine/.../GlPresenter.kt; before that work, at f5a092c: direct8 66d59d756d25db61, planes8 d29df5a6ae104b6d), then the roll-off of
// bright tones in TONE_FN (2026-12-24; before it: direct8 ab90d0413810828a, planes8 518b6c3b4e8e05e9)
const BEFORE = { vsOes: '7aa21c08277cdee9', oesFs: '001b48fc86721445', direct8: '42b46668925bd9c7', vsPlanes: '1b5412f83dc59284', planes8: '3a1266986cdb3db2' }
const webgl = (s) => s.replace('#extension GL_OES_EGL_image_external_essl3 : require\n', '').replace(/samplerExternalOES/g, 'sampler2D')

const PAGE = ({ S }) => {
  const c = document.createElement('canvas'); c.width = 4; c.height = 4
  const gl = c.getContext('webgl2', { antialias: false, preserveDrawingBuffer: true }); const out = { err: [] }
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o }
  const prog = (vs, fs) => { const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p)
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p }
  const P = {}
  for (const [k, vs, fs] of [['oes', S.vsOes, S.oesFs], ['direct8', S.vsOes, S.direct8], ['direct10', S.vsOes, S.direct10], ['planes8', S.vsPlanes, S.planes8], ['planes10', S.vsPlanes, S.planes10], ['tone', S.vsTone, S.toneFs]]) {
    try { P[k] = prog(vs, fs); out[k + 'Linked'] = true } catch (e) { out[k + 'Linked'] = false; out.err.push(k + ': ' + String(e.message).slice(0, 300)) } }
  if (out.err.length) return out
  const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const I = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
  const q8 = (v) => Math.min(255, Math.max(0, Math.round(v * 255))) / 255
  const SC = 0.006354895886033773, ZP = 38 // the shipped W8A8 model's output grid: 158 levels inside 0..1
  const qnpu = (v) => q8((Math.min(255, Math.max(0, Math.round(v / SC + ZP))) - ZP) * SC)
  const tex8 = (w, h, plane) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h)
    const u = new Uint8Array(w * h * 4); for (let i = 0; i < w * h; i++) { const v = Math.round(plane[i] * 255); u[i * 4] = v; u[i * 4 + 1] = v; u[i * 4 + 2] = v; u[i * 4 + 3] = 255 }
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, u)
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v)
    return t }
  const target = (w, h) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGB10_A2, w, h)
    const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0)
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error('RGB10_A2 target incomplete'); return { t, f } }
  const set1 = (p, n, v) => { const l = gl.getUniformLocation(p, n); if (l !== null) gl.uniform1f(l, v) }
  // the finish uniforms as GlPresenter.finishUniforms sets them: o.dn (default 0) and o.tone = [lo, hi, contrast, saturation, gamma]
  // (default off: hi <= lo), so without them the shaders draw as for Finish(), the default
  const OFF = [0, 0, 0, 1, 1]
  // draws program p with source texture t into a w x h RGB10_A2 target, returns the red channel in 0..1 (10-bit steps)
  const draw = (p, t, w, h, o) => { const T = target(w, h); gl.viewport(0, 0, w, h); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.useProgram(p)
    for (const n of ['tex', 'img']) { const l = gl.getUniformLocation(p, n); if (l !== null) gl.uniform1i(l, 0) }
    const m = gl.getUniformLocation(p, 'stm'); if (m !== null) gl.uniformMatrix4fv(m, false, I); set1(p, 'flip', 0)
    const tl = gl.getUniformLocation(p, 'texel'); if (tl !== null) gl.uniform2f(tl, 1 / o.texW, 1 / o.texH)
    const cl = gl.getUniformLocation(p, 'crop'); if (cl !== null) gl.uniform4f(cl, 0, 0, 1, 1)
    set1(p, 'seed', o.seed || 0)
    const F = o.tone || OFF; set1(p, 'dn', o.dn || 0); set1(p, 'gammaV', F[4])
    const fl = gl.getUniformLocation(p, 'tone'); if (fl !== null) gl.uniform4f(fl, F[0], F[1], F[2], F[3])
    const l = gl.getAttribLocation(p, 'pos'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    const r = new Uint32Array(w * h); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_INT_2_10_10_10_REV, r); const R = new Float32Array(w * h)
    for (let i = 0; i < w * h; i++) R[i] = (r[i] & 1023) / 1023
    if (gl.getError() !== 0) throw new Error('GL error'); gl.deleteTexture(T.t); gl.deleteFramebuffer(T.f); return R }
  // error of an image against the true gradient: rms and the biggest step of the error between neighbouring 8-px boxes (what the eye sees as a band edge), in 8-bit codes
  // rows are the same in every row of these images, so one row (the middle one) is enough
  const stats = (img, w, h, truth, m) => { const y = h >> 1; let se = 0, n = 0, step = 0
    for (let x = m; x < w - m; x++) { const e = (img[y * w + x] - truth(x, y)) * 255; se += e * e; n++ }
    const box = (x0) => { let s = 0; for (let k = 0; k < 8; k++) s += img[y * w + x0 + k] - truth(x0 + k, y); return s / 8 * 255 }
    for (let x = m; x < w - m - 16; x++) step = Math.max(step, Math.abs(box(x + 8) - box(x)))
    return { rms: Math.sqrt(se / n), step } }
  const maxDiff = (a, b) => { let m = 0; for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i]) * 255); return m }
  const countDiff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) * 255 > 0.1) n++; return n / a.length }
  const mk = (w, h, f) => { const a = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) a[y * w + x] = f(x, y); return a }
  // a flat 85/255 picture (= 341/1023 exactly) has nothing to deband: the output is 341 + the dither, rounded to a 10-bit code. A triangular
  // dither of +-1 code puts 75% of the pixels on 341 (12.5% on each side), a uniform one 50% (25% on each side)
  const ditherStat = (img) => { let c = 0, m = 0; for (let i = 0; i < img.length; i++) { const d = Math.round(img[i] * 1023) - 341; if (d === 0) c++; m += d } return { centre: c / img.length, mean: m / img.length } }
  // light film grain on a dark gradient (30 -> 41 codes over 512 px), 8-bit codes, fixed seed: rms of an output against the true gradient, in codes
  const grain = (W, H, sigma) => { let s = 12345; const rnd = () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
    return mk(W, H, (x) => Math.min(255, Math.max(0, Math.round(30 + 11 * (x + 0.5) / W + sigma * Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd())))) / 255) }
  const grainRms = (img, W, H) => { let se = 0, n = 0; for (let y = 8; y < H - 8; y++) for (let x = 80; x < W - 80; x++) { const e = img[y * W + x] * 255 - (30 + 11 * (x + 0.5) / W); se += e * e; n++ } return Math.sqrt(se / n) }

  // ---- tier 1: GPU path, source 1280 x 96, one source texel = one output pixel ----
  { const W = 1280, H = 96; const truth = (x) => 0.30 + 0.0588 * (x + 0.5) / W // 15 levels (85 px bands) in 8-bit
    const T = tex8(W, H, mk(W, H, (x) => q8(truth(x)))); const o = { texW: W, texH: H, seed: 3 }
    const a = draw(P.direct8, T, W, H, o), b = draw(P.direct10, T, W, H, o)
    out.gpuRamp = { old: stats(a, W, H, truth, 100), neu: stats(b, W, H, truth, 100) }
    out.gpuSeed = countDiff(draw(P.direct10, T, W, H, { texW: W, texH: H, seed: 1 }), draw(P.direct10, T, W, H, { texW: W, texH: H, seed: 2 }))
    // detail on a flat ground (0.20): x < 400 a 30-code step and 1-px lines of 20 codes; 400 <= x < 800 a 6-code checkerboard with 4-px cells
    // (below the gate once the bilinear taps blend its cells: it may soften, but never by more than the gate)
    const D = tex8(W, H, mk(W, H, (x, y) => q8(0.20 + (x >= 200 && x < 300 ? 30 / 255 : 0) + (x >= 300 && x < 400 && x % 7 === 0 ? 20 / 255 : 0) + (x >= 400 && x < 800 && (((x >> 2) + (y >> 2)) & 1) ? 6 / 255 : 0))))
    const d8 = draw(P.direct8, D, W, H, o), d10 = draw(P.direct10, D, W, H, o)
    const part = (x0, x1) => { let m = 0; for (let y = 0; y < H; y++) for (let x = x0; x < x1; x++) m = Math.max(m, Math.abs(d8[y * W + x] - d10[y * W + x]) * 255); return m }
    out.gpuEdgeMaxDiff = part(0, 400); out.gpuTextureMaxDiff = part(400, 800)
    // black (also with a 1-code ground) stays exactly black: the letterbox bars inside a picture
    const K = tex8(W, H, mk(W, H, () => 0)); const k10 = draw(P.direct10, K, W, H, o); let nz = 0; for (let i = 0; i < k10.length; i++) if (k10[i] !== 0) nz++; out.gpuBlackNonZero = nz
    // the dither alone
    out.gpuDither = ditherStat(draw(P.direct10, tex8(256, 256, mk(256, 256, () => 85 / 255)), 256, 256, { texW: 256, texH: 256, seed: 3 }))
  }
  // detail below the gate on a flat dark ground (12 and 40 codes): a 1-px dot and a 64-px line of +2 codes. The 8-bit shader sharpens them;
  // the 10-bit one must still show them (a deband that averages them away costs the faint texture of dark scenes) and never move a pixel
  // by more than the gate + dither
  { const W = 256, H = 64; let worst = 0, dot = 99, line = 99
    for (const g of [12, 40]) {
      const D = tex8(W, H, mk(W, H, (x, y) => (g + ((x === 64 && y === 32) || (y === 32 && x >= 128 && x < 192) ? 2 : 0)) / 255)); const o = { texW: W, texH: H, seed: 3 }
      const a = draw(P.direct8, D, W, H, o), b = draw(P.direct10, D, W, H, o)
      worst = Math.max(worst, maxDiff(a, b)); dot = Math.min(dot, b[32 * W + 64] * 255 - g); line = Math.min(line, b[32 * W + 160] * 255 - g) }
    out.gpuDetail = { maxDiff: worst, dot, line } }
  // light grain (sigma 0.5 to 2 codes): the 8-bit shader amplifies it; the 10-bit one may smooth it a little, not wipe it out
  { const W = 512, H = 128; out.gpuGrain = {}; out.npuGrain = {}
    for (const sg of [0.5, 0.8, 1.2, 2]) { const G = tex8(W, H, grain(W, H, sg)); const o = { texW: W, texH: H, seed: 3 }
      out.gpuGrain[sg] = grainRms(draw(P.direct10, G, W, H, o), W, H) / grainRms(draw(P.direct8, G, W, H, o), W, H)
      out.npuGrain[sg] = grainRms(draw(P.planes10, G, W, H, o), W, H) / grainRms(draw(P.planes8, G, W, H, o), W, H) } }
  // ---- tier 2: NPU final pass, model output on its W8A8 grid, 2560 x 144 texture (4 texels = one model pixel) ----
  { const W = 2560, H = 144; const truth = (x) => 0.30 + 0.06 * (x + 0.5) / W
    const T = tex8(W, H, mk(W, H, (x) => qnpu(truth(x)))); const o = { texW: W, texH: H, seed: 3 }
    const a = draw(P.planes8, T, W, H, o), b = draw(P.planes10, T, W, H, o)
    out.npuRamp = { old: stats(a, W, H, truth, 300), neu: stats(b, W, H, truth, 300) }
    out.npuMaxDiff = maxDiff(a, b)
    out.npuSeed = countDiff(draw(P.planes10, T, W, H, { texW: W, texH: H, seed: 1 }), draw(P.planes10, T, W, H, { texW: W, texH: H, seed: 2 }))
    const E = tex8(W, H, mk(W, H, (x) => x < 1000 ? 0.15 : x < 1500 ? 0.15 + 30 / 255 : 0.15)); out.npuEdgeMaxDiff = maxDiff(draw(P.planes8, E, W, H, o), draw(P.planes10, E, W, H, o))
    const K = tex8(W, H, mk(W, H, () => 0)); const k10 = draw(P.planes10, K, W, H, o); let nz = 0; for (let i = 0; i < k10.length; i++) if (k10[i] !== 0) nz++; out.npuBlackNonZero = nz
    out.npuDither = ditherStat(draw(P.planes10, tex8(256, 256, mk(256, 256, () => 85 / 255)), 256, 256, { texW: 256, texH: 256, seed: 3 })) }
  // ---- the browser's finish on: denoise 0.35 (the setting's default; the neural picture gets 30 % of it, as in the app) and a scene
  // tone of an ordinary scene (black point 0.04, white point 0.80, gamma 0.9, SceneTone's fixed contrast 0.22 and saturation 1.1).
  // The truth is the true gradient through the same tone curve (grey pictures: the saturation changes nothing) ----
  { const TN = [0.04, 0.80, 0.22, 1.1, 0.9]
    const tm = (v) => { let r = Math.min(1, Math.max(0, (v - TN[0]) / (TN[1] - TN[0]))); r = Math.pow(r, TN[4]); return r + (r * r * (3 - 2 * r) - r) * TN[2] }
    // tones above the white point (0.80): a ramp 0.80 -> 1 used to come out as one flat white
    for (const k of ['direct8', 'direct10', 'planes8', 'planes10']) { const W = 512, H = 16; const R = draw(P[k], tex8(W, H, mk(W, H, (x) => 0.80 + 0.2 * (x + 0.5) / W)), W, H, { texW: W, texH: H, seed: 3, tone: TN })
      const at = (x) => { let s = 0; for (let i = 0; i < 16; i++) s += R[8 * W + x + i]; return s / 16 }; (out.bright = out.bright || {})[k] = [at(8), at(130), at(250), at(370), at(488)] }
    const zeros = (img) => { let nz = 0; for (let i = 0; i < img.length; i++) if (img[i] !== 0) nz++; return nz }
    { const W = 1280, H = 96; const g = (x) => 0.30 + 0.0588 * (x + 0.5) / W; const o = { texW: W, texH: H, seed: 3, dn: 0.35, tone: TN }
      const T = tex8(W, H, mk(W, H, (x) => q8(g(x))))
      out.gpuFinishRamp = { old: stats(draw(P.direct8, T, W, H, o), W, H, (x) => tm(g(x)), 100), neu: stats(draw(P.direct10, T, W, H, o), W, H, (x) => tm(g(x)), 100) }
      out.gpuFinishBlack = zeros(draw(P.direct10, tex8(W, H, mk(W, H, () => 0)), W, H, o)) }
    { const W = 2560, H = 144; const g = (x) => 0.30 + 0.06 * (x + 0.5) / W; const o = { texW: W, texH: H, seed: 3, dn: 0.35 * 0.3, tone: TN }
      const T = tex8(W, H, mk(W, H, (x) => qnpu(g(x))))
      out.npuFinishRamp = { old: stats(draw(P.planes8, T, W, H, o), W, H, (x) => tm(g(x)), 300), neu: stats(draw(P.planes10, T, W, H, o), W, H, (x) => tm(g(x)), 300) }
      out.npuFinishBlack = zeros(draw(P.planes10, tex8(W, H, mk(W, H, () => 0)), W, H, o)) }
    // the denoise works on the 10-bit pictures as on the 8-bit ones: grain of 3 codes, above the 2.4-code gate, so the deband leaves
    // most of it (rms error against the true gradient with the denoise on / off)
    { const W = 512, H = 128; const G = tex8(W, H, grain(W, H, 3)); const rms = (p, dn) => grainRms(draw(p, G, W, H, { texW: W, texH: H, seed: 3, dn }), W, H)
      out.gpuDenoise = { old: rms(P.direct8, 0.35) / rms(P.direct8, 0), neu: rms(P.direct10, 0.35) / rms(P.direct10, 0) }
      out.npuDenoise = { old: rms(P.planes8, 0.35 * 0.3) / rms(P.planes8, 0), neu: rms(P.planes10, 0.35 * 0.3) / rms(P.planes10, 0) } } }
  return out
}

run('10-bit output shaders (GlPresenter.kt)', async (browser) => {
  const page = await newPage(browser, '<!doctype html><title>glsl</title>')
  const S = { vsOes, oesFs: webgl(oesFs), direct8: webgl(head + main8), direct10: webgl(head + main10), vsPlanes, planes8, planes10, vsTone, toneFs: webgl(toneFs) }
  check(sha(vsOes) === BEFORE.vsOes, 'vsOes is the shader of before', sha(vsOes))
  check(sha(oesFs) === BEFORE.oesFs, 'progOes fragment shader is the one of before', sha(oesFs))
  check(sha(head + main8) === BEFORE.direct8, 'the 8-bit GPU shader (fallback) is byte-identical to the one of the denoise + tone work', sha(head + main8))
  check(sha(vsPlanes) === BEFORE.vsPlanes, 'vsPlanes is the shader of before', sha(vsPlanes))
  check(sha(planes8) === BEFORE.planes8, 'the plain NPU pass (fallback) is byte-identical to the one of the denoise + tone work', sha(planes8))
  check(!/seed|ign\(/.test(head + main8 + planes8), 'the 8-bit shaders have no dither')
  const r = await page.evaluate(PAGE, { S })
  check(!r.err.length, 'all six programs (with the scene tone sample) compile and link as GLSL ES 3.00', r.err.length ? r.err : undefined)
  if (r.err.length) return
  const g = r.gpuRamp, n = r.npuRamp
  check(g.old.step > 0.8, 'GPU path: today the 8-bit staircase shows as a band step of about 1 code', g.old)
  check(g.neu.step < 0.45 && g.neu.step < g.old.step / 2.5, 'GPU path: band step at least 2.5x smaller with the 10-bit shader', g.neu)
  check(g.neu.rms < g.old.rms * 0.8, 'GPU path: closer to the true gradient (rms)', { old: +g.old.rms.toFixed(3), neu: +g.neu.rms.toFixed(3) })
  check(r.gpuSeed > 0.3, 'GPU path: the dither moves with the frame seed', r.gpuSeed)
  check(r.gpuEdgeMaxDiff <= 0.75, 'GPU path: a 30-code edge and 1-px lines of 20 codes stay (max change in codes)', r.gpuEdgeMaxDiff)
  check(r.gpuTextureMaxDiff <= 2.7, 'GPU path: a 6-code texture moves by less than the 2.4-code gate plus the dither (max change in codes)', r.gpuTextureMaxDiff)
  check(r.gpuBlackNonZero === 0, 'GPU path: pure black stays exactly 0', r.gpuBlackNonZero)
  check(r.gpuDither.centre > 0.68 && r.gpuDither.centre < 0.82 && Math.abs(r.gpuDither.mean) < 0.03, 'GPU path: the dither is triangular (75% of a flat picture on its own code, mean 0)', r.gpuDither)
  check(r.gpuDetail.maxDiff <= 2.7, 'GPU path: detail of 2 codes on a flat ground moves by less than the 2.4-code gate plus the dither (max change in codes)', r.gpuDetail)
  check(r.gpuDetail.dot >= 2.0 && r.gpuDetail.line >= 1.2, 'GPU path: a 1-px dot and a 64-px line of +2 codes are still drawn (codes above the ground)', r.gpuDetail)
  check(Object.values(r.gpuGrain).every(v => v >= 0.6), 'GPU path: light grain (0.5 to 2 codes) is not wiped out (rms error against the true gradient, 10-bit / 8-bit shader)', r.gpuGrain)
  check(n.old.step > 1.5, 'NPU pass: today the W8A8 model output bands with steps of 1.6 to 2 codes', n.old)
  check(n.neu.step < 0.7 && n.neu.step < n.old.step / 2.5, 'NPU pass: band step at least 2.5x smaller with the 10-bit pass', n.neu)
  check(n.neu.rms < n.old.rms * 0.7, 'NPU pass: closer to the true gradient (rms)', { old: +n.old.rms.toFixed(3), neu: +n.neu.rms.toFixed(3) })
  check(r.npuMaxDiff <= 2.9, 'NPU pass: no pixel moves further than the 2.4-code gate plus the dither (max change in codes)', r.npuMaxDiff)
  check(r.npuEdgeMaxDiff <= 0.75, 'NPU pass: a 30-code edge stays (max change in codes)', r.npuEdgeMaxDiff)
  check(r.npuSeed > 0.3, 'NPU pass: the dither moves with the frame seed', r.npuSeed)
  check(r.npuBlackNonZero === 0, 'NPU pass: pure black stays exactly 0', r.npuBlackNonZero)
  check(r.npuDither.centre > 0.68 && r.npuDither.centre < 0.82 && Math.abs(r.npuDither.mean) < 0.03, 'NPU pass: the dither is triangular (75% of a flat picture on its own code, mean 0)', r.npuDither)
  check(Object.values(r.npuGrain).every(v => v >= 0.6), 'NPU pass: light grain (0.5 to 2 codes) is not wiped out (rms error against the true gradient, 10-bit / 8-bit pass)', r.npuGrain)
  const gf = r.gpuFinishRamp, nf = r.npuFinishRamp
  check(gf.neu.step < 0.45 && gf.neu.step < gf.old.step / 2.5 && gf.neu.rms < gf.old.rms * 0.8, 'GPU path, denoise + scene tone on: band step still at least 2.5x smaller than the 8-bit shader with the same finish, and closer to the toned gradient (rms)', gf)
  for (const [k, v] of Object.entries(r.bright)) check(v.every((x, i) => !i || x - v[i - 1] > 0.008) && v[4] > 0.97, k + ', scene tone on: tones above the white point keep their steps up to white', v)
  check(r.gpuFinishBlack === 0, 'GPU path, denoise + scene tone on: pure black stays exactly 0', r.gpuFinishBlack)
  check(nf.neu.step < 0.7 && nf.neu.step < nf.old.step / 2.5 && nf.neu.rms < nf.old.rms * 0.7, 'NPU pass, denoise + scene tone on: band step still at least 2.5x smaller than the 8-bit pass with the same finish, and closer to the toned gradient (rms)', nf)
  check(r.npuFinishBlack === 0, 'NPU pass, denoise + scene tone on: pure black stays exactly 0', r.npuFinishBlack)
  check(Math.abs(r.gpuDenoise.neu - r.gpuDenoise.old) < 0.1, 'GPU path: the denoise smooths 3-code grain on the 10-bit surface as much as on the 8-bit one (rms on / off)', r.gpuDenoise)
  check(Math.abs(r.npuDenoise.neu - r.npuDenoise.old) < 0.1, 'NPU pass: the denoise smooths 3-code grain on the 10-bit surface as much as on the 8-bit one (rms on / off)', r.npuDenoise)
})
