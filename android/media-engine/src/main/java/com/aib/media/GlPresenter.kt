package com.aib.media

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLContext
import android.opengl.EGLDisplay
import android.opengl.EGLSurface
import android.opengl.GLES11Ext
import android.opengl.GLES30
import android.os.Build
import android.view.Surface
import com.aib.media.SrPolicy.MAX_IN_H
import com.aib.media.SrPolicy.MAX_IN_W
import com.aib.media.SrPolicy.OUT_H
import com.aib.media.SrPolicy.OUT_W
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * EGL / OpenGL ES 3 output to a window surface. Moved unchanged from PlayerActivity.Renderer:
 * the GPU path (Catmull-Rom upscale + contrast-adaptive sharpening) and the neural path (model output cropped to the picture).
 * Create and use on one thread only (the render thread).
 * @param want10 ask for a 10-bit window surface (R10G10B10A2) and the 10-bit shaders of both paths (flat-area deband + dither); anything
 *               that does not work falls back to the 8-bit surface and shaders of before, with one log line saying why
 */
class GlPresenter(private val out: Surface, private val log: (String) -> Unit, private val want10: Boolean = true) : Presenter {
    private var egl: EGLDisplay = EGL14.EGL_NO_DISPLAY
    private var eglCtx: EGLContext = EGL14.EGL_NO_CONTEXT
    private var eglSurf: EGLSurface = EGL14.EGL_NO_SURFACE
    private var progOes = 0; private var progPlanes = 0; private var progDirect = 0
    private var planes10 = false // progPlanes is the 10-bit NPU pass (flat-area deband + dither), not the plain one
    private var fbo = 0; private var fboTex = 0; private var outTex = 0
    var viewW = 1; private set
    var viewH = 1; private set
    /** True when the window surface is R10G10B10A2 and the 10-bit GPU shader is in use (decided once, in [start]). */
    @Volatile var output10 = false; private set
    /** What the output is, and why not 10-bit if it is not: for the log and the self-test report (set in [start]). */
    @Volatile var outputNote = ""; private set
    private var frameNo = 0 // moves the dither pattern every frame
    private fun nextSeed(): Float { frameNo = (frameNo + 1) and 255; return frameNo.toFloat() }
    private val content = FloatArray(4) // content rect inside the model input (u0,v0,u1,v1)
    private val pixels: ByteBuffer = ByteBuffer.allocateDirect(MAX_IN_W * MAX_IN_H * 4).order(ByteOrder.nativeOrder())
    private val quad: FloatBuffer = ByteBuffer.allocateDirect(8 * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().apply { put(floatArrayOf(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f)); position(0) }

    /**
     * Creates the EGL context on the calling thread and makes it current. 10-bit first (when wanted), then the 8-bit surface of before.
     * Everything of the 10-bit attempt (config, context, surface, two test swaps, shader) must work, else it is thrown away completely
     * (a Surface can only hold one EGL surface) and the 8-bit code runs with a fresh context. No texture or SurfaceTexture exists yet.
     */
    fun start() {
        egl = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY); val v = IntArray(2); EGL14.eglInitialize(egl, v, 0, v, 1)
        var why = "off in settings"
        // Android 10+ only: the two phones this player is made for ship with 11 or newer; older systems stay on the surface they always had
        if (want10 && Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) why = "Android 9 or older"
        else if (want10) {
            try { setupEgl10(); setupGl(true); output10 = true }
            catch (e: Throwable) { why = (e.message ?: e.javaClass.simpleName).take(90); dropEgl() }
        }
        if (!output10) {
            setupEgl()
            // after a dropped 10-bit attempt this is a second window surface on the same Surface: if the driver refuses it, throw (the caller
            // then plays without this pipeline, see SrPipeline.start) instead of going on with nothing to draw on (black picture, sound going on)
            check(eglSurf != EGL14.EGL_NO_SURFACE && EGL14.eglMakeCurrent(egl, eglSurf, eglSurf, eglCtx)) { "8-bit surface, egl 0x" + EGL14.eglGetError().toString(16) }
            setupGl(false)
        }
        outputNote = OutputFormat.note(output10, why, GLES30.glGetString(GLES30.GL_RENDERER) ?: "?", planes10)
        log("[player] output: $outputNote")
    }

    override fun setViewSize(w: Int, h: Int) { viewW = w; viewH = h }

    override fun readInput(source: FrameSource, w: Int, h: Int, aspect: Float, matrix: FloatArray): ByteBuffer {
        // video frame -> model input (aspect kept, black bars), rows top-first for the model
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, fbo); GLES30.glViewport(0, 0, w, h)
        GLES30.glClearColor(0f, 0f, 0f, 1f); GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT)
        val fit = SrPolicy.fitRect(w, h, aspect)
        content[0] = fit[0] / w; content[1] = fit[1] / h; content[2] = (fit[0] + fit[2]) / w; content[3] = (fit[1] + fit[3]) / h
        GLES30.glViewport(fit[0].toInt(), fit[1].toInt(), fit[2].toInt(), fit[3].toInt())
        drawOes(progOes, source, matrix, flipY = true)
        GLES30.glReadPixels(0, 0, w, h, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, pixels.rewind())
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        pixels.rewind()
        return pixels
    }

    override fun showEnhanced(pixels: ByteBuffer, aspect: Float) {
        // one 15 MB upload, GPU bilinear
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, outTex)
        GLES30.glTexSubImage2D(GLES30.GL_TEXTURE_2D, 0, 0, 0, OUT_W, OUT_H, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, pixels.rewind())
        screen(aspect)
        GLES30.glUseProgram(progPlanes)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, outTex); GLES30.glUniform1i(GLES30.glGetUniformLocation(progPlanes, "img"), 0)
        GLES30.glUniform4f(GLES30.glGetUniformLocation(progPlanes, "crop"), content[0], content[1], content[2], content[3])
        if (planes10) {
            GLES30.glUniform2f(GLES30.glGetUniformLocation(progPlanes, "texel"), 1f / OUT_W, 1f / OUT_H)
            GLES30.glUniform1f(GLES30.glGetUniformLocation(progPlanes, "seed"), nextSeed())
        }
        drawQuad(progPlanes)
    }

    override fun showDirect(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray) {
        screen(aspect)
        GLES30.glUseProgram(progDirect)
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progDirect, "texel"), 1f / Math.max(srcW, 1), 1f / Math.max(srcH, 1))
        if (output10) GLES30.glUniform1f(GLES30.glGetUniformLocation(progDirect, "seed"), nextSeed())
        drawOes(progDirect, source, matrix, flipY = false)
    }

    override fun finish() { GLES30.glFinish() }
    override fun swap() { EGL14.eglSwapBuffers(egl, eglSurf) }

    override fun release() {
        EGL14.eglMakeCurrent(egl, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT); EGL14.eglDestroySurface(egl, eglSurf); EGL14.eglDestroyContext(egl, eglCtx); EGL14.eglTerminate(egl)
    }

    /** Default framebuffer, cleared black, viewport = the picture fitted into the view. */
    private fun screen(aspect: Float) {
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        GLES30.glViewport(0, 0, viewW, viewH); GLES30.glClearColor(0f, 0f, 0f, 1f); GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT)
        val f = SrPolicy.fitRect(viewW, viewH, aspect)
        GLES30.glViewport(f[0].toInt(), f[1].toInt(), f[2].toInt(), f[3].toInt())
    }

    private fun drawOes(p: Int, source: FrameSource, matrix: FloatArray, flipY: Boolean) {
        GLES30.glUseProgram(p)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, source.texture)
        GLES30.glUniform1i(GLES30.glGetUniformLocation(p, "tex"), 0)
        GLES30.glUniformMatrix4fv(GLES30.glGetUniformLocation(p, "stm"), 1, false, matrix, 0)
        GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "flip"), if (flipY) 1f else 0f)
        drawQuad(p)
    }
    private fun drawQuad(p: Int) {
        val loc = GLES30.glGetAttribLocation(p, "pos")
        GLES30.glEnableVertexAttribArray(loc); GLES30.glVertexAttribPointer(loc, 2, GLES30.GL_FLOAT, false, 0, quad)
        GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4)
    }

    /** The 8-bit window surface: what the player always had. */
    private fun setupEgl() {
        val attrs = intArrayOf(EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_RENDERABLE_TYPE, 0x40 /* ES3 */, EGL14.EGL_NONE)
        val cfgs = arrayOfNulls<EGLConfig>(1); val n = IntArray(1); EGL14.eglChooseConfig(egl, attrs, 0, cfgs, 0, 1, n, 0)
        eglCtx = EGL14.eglCreateContext(egl, cfgs[0], EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 3, EGL14.EGL_NONE), 0)
        eglSurf = EGL14.eglCreateWindowSurface(egl, cfgs[0], out, intArrayOf(EGL14.EGL_NONE), 0)
        EGL14.eglMakeCurrent(egl, eglSurf, eglSurf, eglCtx)
        val wh = IntArray(1); EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_WIDTH, wh, 0); viewW = wh[0]; EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_HEIGHT, wh, 0); viewH = wh[0]
    }

    /**
     * The 10-bit window surface (R10G10B10A2 = RGBA_1010102, 32 bits per pixel like RGBA_8888: same bytes for the compositor).
     * Throws on anything unusual; the caller then drops it all and uses [setupEgl]. The window format follows the config, so no
     * holder.setFormat (it can relayout the view and does not change what EGL produces).
     */
    private fun setupEgl10() {
        val attrs = intArrayOf(EGL14.EGL_RED_SIZE, 10, EGL14.EGL_GREEN_SIZE, 10, EGL14.EGL_BLUE_SIZE, 10, EGL14.EGL_ALPHA_SIZE, 2, EGL14.EGL_RENDERABLE_TYPE, 0x40 /* ES3 */, EGL14.EGL_NONE)
        val cfgs = arrayOfNulls<EGLConfig>(64); val n = IntArray(1)
        // minimums, sorted with the biggest first: 16-bit (float) configs can come before the 10-bit ones, hence 64 of them to look through
        if (!EGL14.eglChooseConfig(egl, attrs, 0, cfgs, 0, cfgs.size, n, 0) || n[0] <= 0) throw IllegalStateException("no 10-bit window config")
        // sizes in a request are minimums (a 16-bit config can come back): look at what each config really is
        val sizeAttrs = intArrayOf(EGL14.EGL_RED_SIZE, EGL14.EGL_GREEN_SIZE, EGL14.EGL_BLUE_SIZE, EGL14.EGL_ALPHA_SIZE); val one = IntArray(1)
        val sizes = (0 until n[0]).map { i -> IntArray(4) { k -> if (EGL14.eglGetConfigAttrib(egl, cfgs[i], sizeAttrs[k], one, 0)) one[0] else -1 } }
        val pick = OutputFormat.pick1010102(sizes)
        if (pick < 0) throw IllegalStateException("no exact R10G10B10A2 config among ${sizes.size}")
        eglCtx = EGL14.eglCreateContext(egl, cfgs[pick], EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 3, EGL14.EGL_NONE), 0)
        if (eglCtx == EGL14.EGL_NO_CONTEXT) throw IllegalStateException("10-bit context, egl 0x" + EGL14.eglGetError().toString(16))
        eglSurf = EGL14.eglCreateWindowSurface(egl, cfgs[pick], out, intArrayOf(EGL14.EGL_NONE), 0)
        if (eglSurf == EGL14.EGL_NO_SURFACE) throw IllegalStateException("10-bit surface, egl 0x" + EGL14.eglGetError().toString(16))
        if (!EGL14.eglMakeCurrent(egl, eglSurf, eglSurf, eglCtx)) throw IllegalStateException("10-bit makeCurrent, egl 0x" + EGL14.eglGetError().toString(16))
        // a config can exist and still fail when its buffers are allocated: that only shows at the first swaps (two black frames, before any video)
        EGL14.eglGetError()
        GLES30.glClearColor(0f, 0f, 0f, 1f)
        for (i in 0 until 2) {
            GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT)
            if (!EGL14.eglSwapBuffers(egl, eglSurf)) throw IllegalStateException("10-bit swap, egl 0x" + EGL14.eglGetError().toString(16))
        }
        val err = EGL14.eglGetError()
        if (err != EGL14.EGL_SUCCESS) throw IllegalStateException("10-bit test swap, egl 0x" + err.toString(16))
        val wh = IntArray(1); EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_WIDTH, wh, 0); viewW = wh[0]; EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_HEIGHT, wh, 0); viewH = wh[0]
    }

    /** Throws away a context and surface that did not work (the surface first: the Surface takes only one EGL surface). */
    private fun dropEgl() {
        EGL14.eglMakeCurrent(egl, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
        if (eglSurf != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(egl, eglSurf)
        if (eglCtx != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(egl, eglCtx)
        eglSurf = EGL14.EGL_NO_SURFACE; eglCtx = EGL14.EGL_NO_CONTEXT
    }

    private fun compile(type: Int, src: String): Int {
        val s = GLES30.glCreateShader(type); GLES30.glShaderSource(s, src); GLES30.glCompileShader(s)
        val ok = IntArray(1); GLES30.glGetShaderiv(s, GLES30.GL_COMPILE_STATUS, ok, 0)
        if (ok[0] == 0) log("[player] shader: " + GLES30.glGetShaderInfoLog(s))
        return s
    }
    private fun program(vs: String, fs: String): Int {
        val p = GLES30.glCreateProgram(); GLES30.glAttachShader(p, compile(GLES30.GL_VERTEX_SHADER, vs)); GLES30.glAttachShader(p, compile(GLES30.GL_FRAGMENT_SHADER, fs)); GLES30.glLinkProgram(p); return p
    }

    private fun linked(p: Int): Boolean { val ok = IntArray(1); GLES30.glGetProgramiv(p, GLES30.GL_LINK_STATUS, ok, 0); return ok[0] != 0 }

    /** [deband]: the 10-bit GPU shader instead of the 8-bit one (a shader that does not link throws: the 10-bit attempt is dropped). */
    private fun setupGl(deband: Boolean) {
        val t = IntArray(1)
        // model input FBO
        GLES30.glGenTextures(1, t, 0); fboTex = t[0]; GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, fboTex)
        GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA8, MAX_IN_W, MAX_IN_H, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, null)
        GLES30.glGenFramebuffers(1, t, 0); fbo = t[0]; GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, fbo)
        GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, fboTex, 0)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        // model output as one RGBA8 texture (filterable everywhere: hardware bilinear)
        GLES30.glGenTextures(1, t, 0); outTex = t[0]; GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, outTex)
        GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA8, OUT_W, OUT_H, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, null)
        GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR); GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR)
        GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_CLAMP_TO_EDGE); GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_CLAMP_TO_EDGE)
        GLES30.glPixelStorei(GLES30.GL_UNPACK_ALIGNMENT, 4)
        val vsOes = """#version 300 es
in vec2 pos; uniform mat4 stm; uniform float flip; out vec2 uv;
void main(){ vec2 t = pos*0.5+0.5; if (flip > 0.5) t.y = 1.0 - t.y; uv = (stm*vec4(t,0.,1.)).xy; gl_Position = vec4(pos,0.,1.); }"""
        progOes = program(vsOes, """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision mediump float; uniform samplerExternalOES tex; in vec2 uv; out vec4 o;
void main(){ o = vec4(texture(tex, uv).rgb, 1.); }""")
        // GPU path (720p+, AI off, model loading or too slow): Catmull-Rom upscale (sharper than the bilinear stretch)
        // + contrast-adaptive sharpening; clamped to the local min/max so the bicubic never rings
        val directHead = """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; uniform samplerExternalOES tex; uniform vec2 texel; in vec2 uv; out vec4 o;
vec3 T(vec2 p){ return texture(tex,p).rgb; }
vec3 cr(vec2 u){ vec2 sp=u/texel; vec2 t1=floor(sp-0.5)+0.5; vec2 f=sp-t1;
  vec2 w0=f*(-0.5+f*(1.0-0.5*f)), w1=1.0+f*f*(-2.5+1.5*f), w2=f*(0.5+f*(2.0-1.5*f)), w3=f*f*(-0.5+0.5*f);
  vec2 w12=w1+w2; vec2 p0=(t1-1.0)*texel, p3=(t1+2.0)*texel, p12=(t1+w2/w12)*texel;
  return (T(vec2(p0.x,p0.y))*w0.x + T(vec2(p12.x,p0.y))*w12.x + T(vec2(p3.x,p0.y))*w3.x)*w0.y
       + (T(vec2(p0.x,p12.y))*w0.x + T(vec2(p12.x,p12.y))*w12.x + T(vec2(p3.x,p12.y))*w3.x)*w12.y
       + (T(vec2(p0.x,p3.y))*w0.x + T(vec2(p12.x,p3.y))*w12.x + T(vec2(p3.x,p3.y))*w3.x)*w3.y; }
"""
        val direct8 = directHead + """void main(){ vec3 b=T(uv); vec3 n=T(uv+vec2(0.,texel.y)), s=T(uv-vec2(0.,texel.y)), e=T(uv+vec2(texel.x,0.)), w=T(uv-vec2(texel.x,0.));
  vec3 mn=min(b,min(min(n,s),min(e,w))), mx=max(b,max(max(n,s),max(e,w)));
  vec3 c=clamp(cr(uv), mn, mx);
  vec3 amp=sqrt(clamp(min(mn,2.-mx)/max(mx,1e-4),0.,1.)); vec3 k=-amp/mix(8.,5.,0.5);
  o=vec4(clamp((c+(n+s+e+w)*k)/(1.+4.*k),0.,1.),1.); }"""
        // 10-bit surface: the same sharpened picture, and in flat areas (every channel of the 5-point cross within 2.4 codes: a gradient)
        // plus the difference between the average of 12 wider taps (16 and 64 texels away, only those within 2.4 codes of the centre) and
        // the centre itself, plus a 1/1023 triangular dither: the in-between values only survive on a 10-bit surface. Black stays exactly
        // black, edges and texture are not touched (a pixel whose cross is not flat is not touched), and a flat pixel never moves by more
        // than 2.4 codes (+ dither) from the 8-bit shader's picture: detail of 2 codes or less is kept at about half its amplitude, not removed
        val direct10 = directHead + """uniform float seed;
float ign(vec2 p){ return fract(52.9829189*fract(dot(p, vec2(0.06711056,0.00583715)))); }
vec4 dt(vec2 d, vec3 b){ vec3 t=T(uv+d*texel); vec3 e=abs(t-b); float a=step(max(e.r,max(e.g,e.b)),2.4/255.); return vec4(t*a,a); }
void main(){ vec3 b=T(uv); vec3 n=T(uv+vec2(0.,texel.y)), s=T(uv-vec2(0.,texel.y)), e=T(uv+vec2(texel.x,0.)), w=T(uv-vec2(texel.x,0.));
  vec3 mn=min(b,min(min(n,s),min(e,w))), mx=max(b,max(max(n,s),max(e,w)));
  vec3 c=clamp(cr(uv), mn, mx);
  vec3 amp=sqrt(clamp(min(mn,2.-mx)/max(mx,1e-4),0.,1.)); vec3 k=-amp/mix(8.,5.,0.5);
  vec3 r=clamp((c+(n+s+e+w)*k)/(1.+4.*k),0.,1.);
  if (max(r.r,max(r.g,r.b)) > 1.5/255.) {
    vec3 sp=mx-mn;
    if (max(sp.r,max(sp.g,sp.b)) <= 2.4/255.) {
      vec4 a=vec4(b,1.);
      a+=dt(vec2(13.9,8.0),b);
      a+=dt(vec2(0.0,16.0),b);
      a+=dt(vec2(-13.9,8.0),b);
      a+=dt(vec2(-13.9,-8.0),b);
      a+=dt(vec2(0.0,-16.0),b);
      a+=dt(vec2(13.9,-8.0),b);
      a+=dt(vec2(33.3,54.7),b);
      a+=dt(vec2(-30.7,56.2),b);
      a+=dt(vec2(-64.0,1.5),b);
      a+=dt(vec2(-33.3,-54.7),b);
      a+=dt(vec2(30.7,-56.2),b);
      a+=dt(vec2(64.0,-1.5),b);
      r+=a.rgb/a.a-b;
    }
    vec2 q=gl_FragCoord.xy+vec2(seed*1.618,seed*2.718);
    r+=(ign(q)+ign(q.yx+vec2(17.,31.))-1.)/1023.;
  }
  o=vec4(clamp(r,0.,1.),1.); }"""
        if (deband) {
            val p = program(vsOes, direct10)
            if (!linked(p)) throw IllegalStateException("10-bit shader does not link")
            progDirect = p
        } else progDirect = program(vsOes, direct8)
        // neural path: model output (rows top-first), cropped to the real picture
        val vsPlanes = """#version 300 es
in vec2 pos; uniform vec4 crop; out vec2 uv;
void main(){ vec2 t = pos*0.5+0.5; t.y = 1.0 - t.y; uv = mix(crop.xy, crop.zw, t); gl_Position = vec4(pos,0.,1.); }"""
        // 10-bit surface: the same flat-area deband + dither as the GPU shader, on the model output (a 2560x1440 RGBA8 texture whose
        // 4 texels are one pixel of the 640x360 model, hence the 4-texel flatness test and 3x wider taps: 48 and 192 texels). The model's
        // 8-bit levels sit 1-2 codes apart; taps further than 2.4 codes from the centre are left out, so a pixel never moves by more than that
        val planes10Src = """#version 300 es
precision highp float; uniform sampler2D img; uniform vec2 texel; uniform float seed; in vec2 uv; out vec4 o;
vec3 T(vec2 d){ return textureLod(img, uv+d*texel, 0.0).rgb; }
float ign(vec2 p){ return fract(52.9829189*fract(dot(p, vec2(0.06711056,0.00583715)))); }
vec4 dt(vec2 d, vec3 b){ vec3 t=T(d); vec3 e=abs(t-b); float a=step(max(e.r,max(e.g,e.b)),2.4/255.); return vec4(t*a,a); }
void main(){ vec3 b=T(vec2(0.)); vec3 r=b;
  if (max(b.r,max(b.g,b.b)) > 1.5/255.) {
    vec3 n=T(vec2(0.,4.)), s=T(vec2(0.,-4.)), e=T(vec2(4.,0.)), w=T(vec2(-4.,0.));
    vec3 mn=min(b,min(min(n,s),min(e,w))), mx=max(b,max(max(n,s),max(e,w))); vec3 sp=mx-mn;
    if (max(sp.r,max(sp.g,sp.b)) <= 2.4/255.) {
      vec4 a=vec4(b,1.);
      a+=dt(vec2(41.7,24.0),b);
      a+=dt(vec2(0.0,48.0),b);
      a+=dt(vec2(-41.7,24.0),b);
      a+=dt(vec2(-41.7,-24.0),b);
      a+=dt(vec2(0.0,-48.0),b);
      a+=dt(vec2(41.7,-24.0),b);
      a+=dt(vec2(99.9,164.1),b);
      a+=dt(vec2(-92.1,168.6),b);
      a+=dt(vec2(-192.0,4.5),b);
      a+=dt(vec2(-99.9,-164.1),b);
      a+=dt(vec2(92.1,-168.6),b);
      a+=dt(vec2(192.0,-4.5),b);
      r=a.rgb/a.a;
    }
    vec2 q=gl_FragCoord.xy+vec2(seed*1.618,seed*2.718);
    r+=(ign(q)+ign(q.yx+vec2(17.,31.))-1.)/1023.;
  }
  o=vec4(clamp(r,0.,1.),1.); }"""
        planes10 = false
        if (deband) {
            // this one is only a bonus: if it does not link, the plain pass below draws on the 10-bit surface as it always did
            val p = program(vsPlanes, planes10Src)
            if (linked(p)) { progPlanes = p; planes10 = true } else log("[player] output: NPU pass without deband (shader did not link)")
        }
        if (!planes10) progPlanes = program(vsPlanes, """#version 300 es
precision mediump float; uniform sampler2D img; in vec2 uv; out vec4 o;
void main(){ o = vec4(texture(img, uv).rgb, 1.); }""")
    }
}
