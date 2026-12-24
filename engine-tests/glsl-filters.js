// The player's picture filters without AI (android/media-engine/.../FilterShaders.kt, drawn by FilterStage.kt) in headless Chromium
// WebGL2 (GLSL ES 3.00, SwiftShader): every shader compiles, and each filter is measured on drawn pictures whose right answer is known:
// colour at full size, two woven fields, haze, a frame between two (a moving scene with a disc that moves the other way), a scene cut,
// noise over eight frames, film grain and the 8-bit dither. The motion search runs with FilterStage's sizes and order.
// Run: npm test glsl-filters
const { run, check, newPage } = require('./lib')
const fs = require('fs'); const path = require('path')
const DIR = path.resolve(__dirname, '../android/media-engine/src/main/java/com/aib/media')
const S = {}; for (const m of fs.readFileSync(path.join(DIR, 'FilterShaders.kt'), 'utf8').matchAll(/const val (\w+) = """([\s\S]*?)"""/g)) S[m[1]] = m[2]
const gp = fs.readFileSync(path.join(DIR, 'GlPresenter.kt'), 'utf8')
const KC = {}; for (const m of gp.matchAll(/const val (\w+) = """([\s\S]*?)"""/g)) KC[m[1]] = m[2]
const kt = (re) => gp.match(re)[1].replace(/\$([A-Za-z_]\w*)/g, (_, n) => KC[n])
S.vsOes = kt(/val vsOes = """([\s\S]*?)"""/); const head = kt(/val directHead = """([\s\S]*?)"""/)
S.plain = head + kt(/val direct8 = directHead \+ """([\s\S]*?)"""/); S.deband = head + kt(/val direct10 = directHead \+ """([\s\S]*?)"""/)
const dither = gp.match(/DITHER_10 = "([^"]*)"; const val DITHER_8 = "([^"]*)"/)
check(S.deband.split(dither[1]).length === 2, 'the 10-bit dither is found once, to be made an 8-bit one')
S.deband8 = S.deband.replace(dither[1], dither[2]); S.grain = S.plain.replace('void main(){', 'void picture(){') + S.GRAIN
const webgl = (s) => s.replace('#extension GL_OES_EGL_image_external_essl3 : require\n', '').replace(/samplerExternalOES/g, 'sampler2D')
for (const k in S) S[k] = webgl(S[k])

const PAGE = ({ S }) => {
  const c = document.createElement('canvas'); const gl = c.getContext('webgl2', { antialias: false }); const out = { err: [] }
  if (!gl.getExtension('EXT_color_buffer_float')) throw new Error('no float targets'); gl.getExtension('OES_texture_float_linear')
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o }
  const P = {}; const prog = (k, vs, fs) => { try { const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); P[k] = p } catch (e) { out.err.push(k + ': ' + String(e.message).slice(0, 300)) } }
  for (const k of ['PROBE', 'GRAB', 'LUMA', 'HALF', 'MEDIAN', 'FUSE']) prog(k, S.VS, S[k])
  prog('BETWEEN', S.VS_BETWEEN, S.BETWEEN)
  for (const [k, d] of [['first', '#define FIRST\n'], ['step', '#define ROUNDS 1\n'], ['fine', '#define ROUNDS 3\n']]) prog(k, S.VS, '#version 300 es\n' + d + S.SEARCH)
  for (const k of ['plain', 'deband8', 'grain']) prog(k, S.vsOes, S[k])
  if (out.err.length) return out
  const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const I = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
  const texture = (w, h, inner, f, type, data) => { const t = gl.createTexture(); t.w = w; t.h = h; gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, inner, w, h, 0, f, type, data)
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v)
    return t }
  const draw = (k, w, h, kind, U) => { const p = P[k]; const t = kind === 'f' ? texture(w, h, gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT, null) : kind === '10' ? texture(w, h, gl.RGB10_A2, gl.RGBA, gl.UNSIGNED_INT_2_10_10_10_REV, null) : texture(w, h, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, null)
    const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); gl.viewport(0, 0, w, h); gl.useProgram(p); let unit = 0
    for (const [n, v] of Object.entries(Object.assign({ stm: I }, U))) { const l = gl.getUniformLocation(p, n); if (l === null) continue
      if (v instanceof WebGLTexture) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(v.d3 ? gl.TEXTURE_3D : gl.TEXTURE_2D, v); gl.uniform1i(l, unit++) } else if (v.length === 16) gl.uniformMatrix4fv(l, false, v); else if (v.length) gl['uniform' + v.length + 'fv'](l, v); else gl.uniform1f(l, v) }
    const at = gl.getAttribLocation(p, 'pos'); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); const e = gl.getError(); if (e) throw new Error(k + ': GL error 0x' + e.toString(16)); return t }
  // r, g, b of every pixel in 0..1, rows as GL has them
  const read = (t) => { draw('HALF', t.w, t.h, 'f', { img: t }); const a = new Float32Array(t.w * t.h * 4); gl.readPixels(0, 0, t.w, t.h, gl.RGBA, gl.FLOAT, a); return a }
  const pic = (w, h, f) => { const u = new Uint8Array(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = f(x, y); for (let k = 0; k < 3; k++) u[(y * w + x) * 4 + k] = Math.min(255, Math.max(0, Math.round(v[k] * 255))); u[(y * w + x) * 4 + 3] = 255 } return texture(w, h, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, u) }
  const psnr = (a, b, w, h, m = 8) => { let s = 0, n = 0; for (let y = m; y < h - m; y++) for (let x = m; x < w - m; x++) for (let k = 0; k < 3; k++) { const d = a[(y * w + x) * 4 + k] - b[(y * w + x) * 4 + k]; s += d * d; n++ } return Math.min(99, 10 * Math.log10(n / s)) }
  let seed = 7; const rnd = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
  // a scene that has detail of every size and can be drawn at any place: waves in many directions
  const waves = (n, s) => { const W = []; for (let i = 0; i < n; i++) { const a = rnd() * Math.PI, l = 7 * Math.pow(14, rnd()); W.push([Math.cos(a) * 6.283 / l, Math.sin(a) * 6.283 / l, rnd() * 6.283, 0.25 / Math.sqrt(n) * Math.pow(l / 30, 0.4) * s, [rnd() + 0.4, rnd() + 0.4, rnd() + 0.4]]) } return (x, y) => { const v = [0.45, 0.45, 0.45]; for (const q of W) { const z = Math.sin(x * q[0] + y * q[1] + q[2]) * q[3]; for (let k = 0; k < 3; k++) v[k] += z * q[4][k] } return v } }
  const ground = waves(24, 1), ball = waves(18, 1.3), other = waves(20, 1.2); const W = 640, H = 360
  const scene = (t) => (x, y) => { const dx = x - (330 - 5 * t), dy = y - (180 + 2 * t); return dx * dx + dy * dy < 80 * 80 ? ball(dx, dy).map(v => v * 0.9 + 0.1) : ground(x - 4 * t, y - 1.5 * t) }
  const u = (w, h) => [1 / w, 1 / h]
  const lum = (t) => { const a = draw('LUMA', 320, 180, '8', { img: t }), b = draw('HALF', 160, 90, '8', { img: a }); return [a, b, draw('HALF', 80, 45, '8', { img: b })] }
  const field = (a, b) => { const A = lum(a), B = lum(b); const s = (k, l, mv, sz, px, st, lam) => draw(k, sz[0], sz[1], 'f', Object.assign({ a: A[l], b: B[l], px: u(...px), pstep: u(...st), lam }, mv ? { mv, cellv: u(mv.w, mv.h) } : {})); const med = (t) => draw('MEDIAN', t.w, t.h, 'f', { mv: t, cellv: u(t.w, t.h) })
    let f = s('first', 2, null, [80, 45], [80, 45], [80, 45], 0.0006); f = med(s('step', 1, f, [80, 45], [160, 90], [160, 90], 0.0008)); f = s('step', 0, f, [160, 90], [320, 180], [320, 180], 0.0008); return med(s('fine', 0, f, [160, 90], [640, 360], [320, 180], 0.0004)) }
  const between = (a, b) => draw('BETWEEN', W, H, '10', { a, b, mv: field(a, b), texel: u(W, H), cellv: u(160, 90) })
  { const a = pic(W, H, scene(0)), m = pic(W, H, scene(1)), b = pic(W, H, scene(2)); const A = read(a), M = read(m), B = read(b); const mix = A.map((v, i) => (v + B[i]) / 2)
    out.between = { repeat: psnr(A, M, W, H), blend: psnr(mix, M, W, H), motion: psnr(read(between(a, b)), M, W, H), still: psnr(read(between(a, a)), A, W, H) }
    const z = pic(W, H, (x, y) => other(x, y)); out.cut = psnr(read(between(a, z)), read(z), W, H) }
  { const noisy = (t) => pic(W, H, (x, y) => scene(t)(x, y).map(v => v + (rnd() + rnd() + rnd() - 1.5) * 0.047)); let p = noisy(0), last; for (let t = 1; t < 8; t++) { last = noisy(t); p = draw('FUSE', W, H, '10', { a: p, b: last, mv: field(p, last), texel: u(W, H) }) }
    const T = read(pic(W, H, scene(7))); out.fuse = { noisy: psnr(read(last), T, W, H), fused: psnr(read(p), T, W, H) } }
  // ---- one pass over the decoder's frame ----
  const none = texture(1, 1, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); const cube = gl.createTexture(); cube.d3 = true; gl.bindTexture(gl.TEXTURE_3D, cube); gl.texImage3D(gl.TEXTURE_3D, 0, gl.R8, 1, 1, 1, 0, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array(1)); gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
  const grab = (t, o) => draw('GRAB', t.w, t.h, '10', Object.assign({ tex: t, air: none, curve: cube, texel: u(t.w, t.h), chroma: 0, weave: 0, gain: 1, haze: 0, local: 0, light: [1, 1, 1] }, o))
  { // colour kept at half the width and height, as video does, then blended up as the phone does it
    const s = (x, y) => { const v = scene(0)(x, y); const k = Math.sin(x / 5) * Math.sin(y / 6) > 0 ? 1 : 0.55; return [v[0] * k, v[1] * k * 0.6, v[2] * 0.4 * k] }
    const full = read(pic(W, H, s)); const Y = (i) => 0.2126 * full[i] + 0.7152 * full[i + 1] + 0.0722 * full[i + 2]; const small = new Float32Array(W * H / 4 * 3)
    for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) for (let k = 0; k < 3; k++) { let q = 0; for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { const o = ((y + j) * W + x + i) * 4; q += (full[o + k] - Y(o)) / 4 } small[(y / 2 * W / 2 + x / 2) * 3 + k] = q }
    const at = (x, y, k) => small[(Math.min(H / 2 - 1, Math.max(0, y)) * W / 2 + Math.min(W / 2 - 1, Math.max(0, x))) * 3 + k]
    const v = pic(W, H, (x, y) => { const fx = (x - 0.5) / 2, fy = (y - 0.5) / 2, i = Math.floor(fx), j = Math.floor(fy), a = fx - i, b = fy - j; return [0, 1, 2].map(k => Y((y * W + x) * 4) + (at(i, j, k) * (1 - a) + at(i + 1, j, k) * a) * (1 - b) + (at(i, j + 1, k) * (1 - a) + at(i + 1, j + 1, k) * a) * b) })
    out.chroma = { before: psnr(read(v), full, W, H), after: psnr(read(grab(v, { chroma: 1 })), full, W, H) } }
  { const s0 = scene(0), s1 = scene(1.5); const woven = pic(W, H, (x, y) => (y & 1 ? s1 : s0)(x, y)), one = pic(W, H, s0); const T = read(one)
    out.weave = { woven: psnr(read(woven), T, W, H), apart: psnr(read(grab(woven, { weave: 1 })), T, W, H), progressive: psnr(read(grab(one, { weave: 1 })), T, W, H) }
    const combs = (t) => { const a = read(draw('PROBE', 128, 72, '8', { tex: t, texel: u(W, H), combs: 1 })); let n = 0; for (let i = 3; i < a.length; i += 4) n += a[i]; return n / (a.length / 4) }
    out.combs = { woven: combs(woven), progressive: combs(one) } }
  { // the same share of the light lost everywhere: t = 0.6, the haze's light 0.85
    const air = texture(1, 1, gl.RGBA16F, gl.RGBA, gl.FLOAT, new Float32Array([0, 0.6, 0, 0])); const s = scene(0); const clear = read(pic(W, H, s)); const h = pic(W, H, (x, y) => s(x, y).map(v => v * 0.6 + 0.85 * 0.4))
    out.haze = { hazy: psnr(read(h), clear, W, H), after: psnr(read(grab(h, { air, haze: 1, light: [0.85, 0.85, 0.85] })), clear, W, H) } }
  out.same = (() => { const t = pic(W, H, scene(0)); return psnr(read(grab(t, {})), read(t), W, H) })()
  // ---- the last shader ----
  const last = (k, t, o) => draw(k, t.w, t.h, '8', Object.assign({ tex: t, flip: 0, texel: u(t.w, t.h), dn: 0, tone: [0, 0, 0, 1], gammaV: 1, seed: 3 }, o))
  { const w = 1024, h = 64; const ramp = pic(w, h, (x) => { const v = 0.2 + 0.03 * x / w; return [v, v, v] }); const err = (k) => { const a = read(last(k, ramp)); let worst = 0; for (let x = 100; x < w - 116; x += 8) { let s = 0; for (let y = 8; y < h - 8; y++) for (let i = 0; i < 16; i++) s += a[(y * w + x + i) * 4]; worst = Math.max(worst, Math.abs(s / (48 * 16) - 0.2 - 0.03 * (x + 7.5) / w) * 255) } return worst }
    out.bands = { plain: err('plain'), deband8: err('deband8') } }
  { const sd = (v, o) => { const t = pic(128, 128, () => [v, v, v]); const a = read(last('grain', t, o)); let s = 0, q = 0, n = 0; for (let i = 0; i < a.length; i += 4) { const d = (a[i] - v) * 255; s += d; q += d * d; n++ } return { mean: s / n, rms: Math.sqrt(q / n), a } }
    const a = sd(0.4, { grain: 0.03, grainSeed: 5 }), b = sd(0.4, { grain: 0.03, grainSeed: 6 }); let same = 0; for (let i = 0; i < a.a.length; i += 4) if (a.a[i] === b.a[i]) same++
    out.grain = { mid: a.rms, mean: a.mean, bright: sd(0.95, { grain: 0.03, grainSeed: 5 }).rms, black: sd(0, { grain: 0.03, grainSeed: 5 }).rms, same: same / (a.a.length / 4) } }
  return out
}

run('Picture filters without AI (FilterShaders.kt)', async (browser) => {
  const page = await newPage(browser, '<!doctype html><title>glsl</title>')
  const r = await page.evaluate(PAGE, { S })
  check(!r.err.length, 'every filter shader compiles and links as GLSL ES 3.00', r.err.length ? r.err : undefined); if (r.err.length) return
  const b = r.between
  check(b.motion > b.blend + 8 && b.motion > 30, 'smooth motion: the picture in between is the scene halfway, not two pictures at once (dB against the true one)', b)
  check(b.still > 50, 'smooth motion: a still scene stays as it is (dB)', b.still)
  check(r.cut > 50, 'smooth motion: over a scene cut the new scene is shown, no mixture (dB)', r.cut)
  check(r.fuse.fused > r.fuse.noisy + 3, 'denoise along the motion: eight noisy frames (dB against the clean one)', r.fuse)
  check(r.chroma.after > r.chroma.before + 0.5, 'colour at full size: closer to the picture before 4:2:0 (dB)', r.chroma)
  check(r.weave.apart > r.weave.woven + 8, 'two woven fields: one moment again (dB)', r.weave)
  check(r.weave.progressive > 34, 'two woven fields: a picture that was whole stays nearly the same (dB)', r.weave.progressive)
  check(r.combs.woven > 0.05 && r.combs.progressive < 0.002, 'combs are counted in the woven picture only (share of the points)', r.combs)
  check(r.haze.after > r.haze.hazy + 15, 'haze comes off (dB against the clear picture)', r.haze)
  check(r.same > 60, 'with every switch off the pass changes nothing (dB)', r.same)
  check(r.bands.deband8 < r.bands.plain / 2 && r.bands.deband8 < 0.25, '8-bit surface: a slow gradient without bands (worst error of a 16-px box, codes)', r.bands)
  check(r.grain.mid > 1 && r.grain.mid < 4 && Math.abs(r.grain.mean) < 0.2, 'film grain: 1 to 4 codes in the middle tones, the brightness stays', r.grain)
  check(r.grain.black === 0 && r.grain.bright < r.grain.mid, 'film grain: none in black, less in bright parts')
  check(r.grain.same < 0.5, 'film grain: another pattern in the next frame', r.grain.same)
})
