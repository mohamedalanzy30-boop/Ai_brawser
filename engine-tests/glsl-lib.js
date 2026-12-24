// Shared by the glsl-*.js tests: the player's shaders read from GlPresenter.kt, and a page that can compile them.
// GLPRESENTER=<file> tests another copy of GlPresenter.kt.
const { newPage } = require('./lib')
const fs = require('fs'); const path = require('path')
const DIR = path.resolve(__dirname, '../android/media-engine/src/main/java/com/aib/media')
const src = fs.readFileSync(process.env.GLPRESENTER || path.join(DIR, 'GlPresenter.kt'), 'utf8')
/** The shaders kept as constants of a Kotlin file, by name (templates not expanded). */
const texts = (s) => Object.fromEntries([...s.matchAll(/const val (\w+) = """([\s\S]*?)"""/g)].map(m => [m[1], m[2]]))
const KC = texts(src)
for (const m of src.matchAll(/const val (\w+) = (-?\d[\d.]*)f?\b/g)) KC[m[1]] = m[2]
const raw = (re) => { const m = src.match(re); if (!m) throw new Error('GlPresenter.kt: no match for ' + re); return m }
// Kotlin string templates ($NAME) expanded with the file's own constants, as the compiler does: this is the GLSL that runs.
// A template that is not a constant of the file (or a ${...} expression) stops the test instead of being sent to GL as text
const kt = (s) => s.replace(/\$([A-Za-z_]\w*|\{)/g, (_, n) => { if (!(n in KC)) throw new Error('GlPresenter.kt: template $' + n + ' is not a constant of the file'); return kt(KC[n]) })
/** The shader text in the first group of re, templates expanded. */
const shader = (re) => kt(raw(re)[1])
/** WebGL has no external textures: a plain one in their place. */
const webgl = (s) => s.replace('#extension GL_OES_EGL_image_external_essl3 : require\n', '').replace(/samplerExternalOES/g, 'sampler2D')
/** An empty page with window.glProgram(gl, vs, fs): the linked program, or an Error with GL's own message. */
async function glslPage (browser) {
  const page = await newPage(browser, '<!doctype html><title>glsl</title>')
  await page.evaluate(() => {
    const sh = (gl, t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o }
    window.glProgram = (gl, vs, fs) => { const p = gl.createProgram(); gl.attachShader(p, sh(gl, gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl, gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p)
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p }
  })
  return page
}
module.exports = { DIR, raw, texts, shader, webgl, glslPage }
