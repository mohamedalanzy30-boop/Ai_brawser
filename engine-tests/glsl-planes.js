// The player's 8-bit planes shader (plan 2.1, android/media-engine/.../GlPresenter.kt: vsUnpack / unpackFs) in headless Chromium WebGL2
// (GLSL ES 3.00, SwiftShader). A W8A8 model now hands back its 8-bit output (tools/srq/u8_output.py) and the GPU turns it into the
// RGBA8 picture the CPU used to make (NpuEnhancer: Enhancer.Planes.pixel, float32 as in Kotlin). Checked here:
//  (a) the shader compiles and links next to the plain NPU pass it feeds
//  (b) every value 0..255 of each plane, with the shipped model's encoding, an identity and 24 random encodings: the same RGBA8 value
//      as the CPU, as GlPresenter.checkPlanes does on the phone at every film start (64x4 test planes in three orders)
//  (c) a full 2560x1440 frame of random planes: every pixel as the CPU makes it, planes in R, G, B order, rows top-first like the RGBA8
//      upload (no flip), alpha 255
//  (d) the chain the player runs: planes -> unpack into the RGBA8 texture -> NPU pass on the screen equals RGBA8 upload -> NPU pass,
//      pixel for pixel, with denoise and scene tone on
// Run: npm test glsl   (GLPRESENTER=<file> tests another copy of GlPresenter.kt)
const { run, check, newPage } = require('./lib')
const fs = require('fs'); const path = require('path')
const KT = process.env.GLPRESENTER || path.resolve(__dirname, '../android/media-engine/src/main/java/com/aib/media/GlPresenter.kt')
const src = fs.readFileSync(KT, 'utf8')
const raw = (re) => { const m = src.match(re); if (!m) throw new Error('GlPresenter.kt: no match for ' + re); return m }
// Kotlin string templates ($NAME) expanded with the file's own constants, as in glsl-output10.js
const KC = {}
for (const m of src.matchAll(/const val (\w+) = """([\s\S]*?)"""/g)) KC[m[1]] = m[2]
for (const m of src.matchAll(/const val (\w+) = (-?\d[\d.]*)f?\b/g)) KC[m[1]] = m[2]
const kt = (s) => s.replace(/\$([A-Za-z_]\w*|\{)/g, (_, n) => { if (!(n in KC)) throw new Error('GlPresenter.kt: template $' + n + ' is not a constant of the file'); return KC[n] })
const vsUnpack = kt(raw(/val vsUnpack = """([\s\S]*?)"""/)[1])
const unpackFs = kt(raw(/val unpackFs = """([\s\S]*?)"""/)[1])
const vsPlanes = kt(raw(/val vsPlanes = """([\s\S]*?)"""/)[1])
const planes8 = kt(raw(/if \(!planes10\) progPlanes = program\(vsPlanes, """([\s\S]*?)"""\)/)[1])
const SHIPPED = [0.006354895886033773, 38] // tools/srq/models/x4v3-w8a8-qat-64.onnx, output QuantizeLinear

const PAGE = ({ S, encodings }) => {
  const c = document.createElement('canvas'); c.width = 4; c.height = 4
  const gl = c.getContext('webgl2', { antialias: false, preserveDrawingBuffer: true }); const out = { err: [] }
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o }
  const prog = (vs, fs) => { const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p)
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p }
  let U, P8
  try { U = prog(S.vsUnpack, S.unpackFs) } catch (e) { out.err.push('unpack: ' + String(e.message).slice(0, 300)) }
  try { P8 = prog(S.vsPlanes, S.planes8) } catch (e) { out.err.push('planes8: ' + String(e.message).slice(0, 300)) }
  if (out.err.length) return out
  const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const quad = (p) => { const l = gl.getAttribLocation(p, 'pos'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4) }
  // Enhancer.Planes.pixel in float32: (((q - zero) * scale) * 255f + 0.5f).toInt().coerceIn(0, 255)
  const f = Math.fround
  const pixel = (q, s, z) => Math.min(255, Math.max(0, Math.trunc(f(f(f(f(q - z) * f(s)) * 255) + 0.5))))
  // GlPresenter.planeStorage: w x h x 3 R8 array texture, nearest
  const planesTex = (w, h, data) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D_ARRAY, t)
    gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.R8, w, h, 3, 0, gl.RED, gl.UNSIGNED_BYTE, data)
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, gl.NEAREST); return t }
  // GlPresenter outTex (RGBA8, linear, clamp) with its framebuffer (outFbo)
  const rgbaTex = (w, h) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null)
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v)
    const fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0)
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error('RGBA8 target incomplete'); return { t, fb } }
  // GlPresenter.unpack: into the w x h corner of the target
  const unpack = (pt, o, w, h, s, z) => { gl.bindFramebuffer(gl.FRAMEBUFFER, o.fb); gl.viewport(0, 0, w, h); gl.useProgram(U)
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, null); gl.bindTexture(gl.TEXTURE_2D_ARRAY, pt)
    gl.uniform1i(gl.getUniformLocation(U, 'pl'), 0); gl.uniform2f(gl.getUniformLocation(U, 'deq'), s, z); quad(U) }
  const read = (fb, w, h) => { gl.bindFramebuffer(gl.FRAMEBUFFER, fb); const px = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px); return px }
  const cmp = (got, planes, n, s, z) => { let worst = 0, off = 0, alpha = 0
    for (let ch = 0; ch < 3; ch++) for (let i = 0; i < n; i++) { const d = Math.abs(got[4 * i + ch] - pixel(planes[ch * n + i], s, z)); if (d) off++; if (d > worst) worst = d }
    for (let i = 0; i < n; i++) if (got[4 * i + 3] !== 255) alpha++
    return { worst, off, alpha } }

  // (b) every value, three orders (GlPresenter.checkPlanes)
  { const w = 64, h = 4, n = w * h; const d = new Uint8Array(3 * n)
    for (let i = 0; i < n; i++) { d[i] = i; d[n + i] = 255 - i; d[2 * n + i] = (i * 7 + 13) & 255 }
    const pt = planesTex(w, h, d); const o = rgbaTex(w, h); out.values = []
    for (const [s, z] of encodings) { unpack(pt, o, w, h, s, z); out.values.push({ s, z, ...cmp(read(o.fb, w, h), d, n, s, z) }) } }

  // (c) a full frame of random planes, shipped encoding
  const W = 2560, H = 1440, N = W * H; let seed = 7
  const rnd = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
  const P = new Uint8Array(3 * N); for (let i = 0; i < 3 * N; i++) P[i] = Math.floor(rnd() * 256)
  const [s, z] = encodings[0]
  const pt = planesTex(W, H, P); const outT = rgbaTex(W, H)
  unpack(pt, outT, W, H, s, z)
  out.frame = cmp(read(outT.fb, W, H), P, N, s, z)
  out.glError = gl.getError()

  // (d) the same frame through the RGBA8 upload of before, then both through the plain NPU pass onto a 1280x720 "screen"
  const cpu = new Uint8Array(4 * N)
  for (let i = 0; i < N; i++) { cpu[4 * i] = pixel(P[i], s, z); cpu[4 * i + 1] = pixel(P[N + i], s, z); cpu[4 * i + 2] = pixel(P[2 * N + i], s, z); cpu[4 * i + 3] = 255 }
  const upT = rgbaTex(W, H); gl.bindTexture(gl.TEXTURE_2D, upT.t); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, cpu)
  const SW = 1280, SH = 720
  const show = (t) => { const o = rgbaTex(SW, SH); gl.bindFramebuffer(gl.FRAMEBUFFER, o.fb); gl.viewport(0, 0, SW, SH); gl.useProgram(P8)
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.uniform1i(gl.getUniformLocation(P8, 'img'), 0)
    gl.uniform4f(gl.getUniformLocation(P8, 'crop'), 0.05, 0.1, 0.95, 0.9); gl.uniform2f(gl.getUniformLocation(P8, 'texel'), 1 / W, 1 / H)
    gl.uniform1f(gl.getUniformLocation(P8, 'dn'), 0.35 * 0.3) // GlPresenter.finishUniforms(progPlanes, NN_DENOISE), browser default 0.35
    gl.uniform4f(gl.getUniformLocation(P8, 'tone'), 0.04, 0.93, 0.3, 1.1); gl.uniform1f(gl.getUniformLocation(P8, 'gammaV'), 0.92)
    quad(P8); return read(o.fb, SW, SH) }
  const a = show(outT.t), b = show(upT.t); let diff = 0, nz = 0
  for (let i = 0; i < a.length; i++) { if (a[i] !== b[i]) diff++; if (a[i]) nz++ }
  out.chain = { differing: diff, nonzero: nz, total: a.length }
  return out
}

run('8-bit planes shader (GlPresenter.kt)', async (browser) => {
  const page = await newPage(browser, '<!doctype html><title>glsl</title>')
  let seed = 11; const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff }
  const random = Array.from({ length: 24 }, () => [0.0015 + rnd() * 0.02, Math.floor(rnd() * 256)])
  const encodings = [SHIPPED, [1 / 255, 0], ...random]
  check(/texelFetch/.test(unpackFs) && /sampler2DArray/.test(unpackFs), 'GlPresenter.kt has the planes shader (texelFetch on a 3-layer array texture)')
  const r = await page.evaluate(PAGE, { S: { vsUnpack, unpackFs, vsPlanes, planes8 }, encodings })
  check(!r.err.length, 'the planes shader and the plain NPU pass compile and link as GLSL ES 3.00', r.err.length ? r.err : undefined)
  if (r.err.length) return
  const sh = r.values[0], id = r.values[1], rest = r.values.slice(2)
  check(sh.worst === 0 && sh.alpha === 0, 'every value 0..255 of each plane, shipped encoding: the RGBA8 value the CPU makes (768 values)', sh)
  check(id.worst === 0 && id.alpha === 0, 'every value of each plane, identity q / 255: the same as the CPU', id)
  const worst = Math.max(...rest.map(v => v.worst)), off = rest.reduce((t, v) => t + v.off, 0)
  check(worst <= 1, '24 random encodings: never more than one level from the CPU (the start-up check on the phone allows 1)', { worst, valuesOff: off, of: rest.length * 768 })
  check(r.frame.worst === 0 && r.frame.alpha === 0, 'a 2560x1440 frame of random planes: every pixel as the CPU makes it, R G B in order, rows top-first, alpha 255', r.frame)
  check(r.glError === 0, 'no GL error', r.glError)
  check(r.chain.differing === 0 && r.chain.nonzero > r.chain.total / 2, 'planes -> GPU unpack -> NPU pass draws the very picture of RGBA8 upload -> NPU pass (denoise and tone on)', r.chain)
})
