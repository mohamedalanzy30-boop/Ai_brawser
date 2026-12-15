package com.aib.media

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLContext
import android.opengl.EGLDisplay
import android.opengl.EGLSurface
import android.opengl.GLES11Ext
import android.opengl.GLES30
import android.view.Surface
import com.aib.media.SrPolicy.MAX_IN_H
import com.aib.media.SrPolicy.MAX_IN_W
import com.aib.media.SrPolicy.OUT_H
import com.aib.media.SrPolicy.OUT_W
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * EGL / OpenGL ES 3 output to a window surface. Moved from PlayerActivity.Renderer:
 * the GPU path (Catmull-Rom upscale + contrast-adaptive sharpening) and the neural path (model output cropped to the picture),
 * both followed by the final touch-up the in-page engine used to do on videos: denoise and adaptive scene tone ([Finish]).
 * Create and use on one thread only (the render thread).
 */
class GlPresenter(private val out: Surface, private val log: (String) -> Unit) : Presenter {
    private var egl: EGLDisplay = EGL14.EGL_NO_DISPLAY
    private var eglCtx: EGLContext = EGL14.EGL_NO_CONTEXT
    private var eglSurf: EGLSurface = EGL14.EGL_NO_SURFACE
    private var progOes = 0; private var progPlanes = 0; private var progDirect = 0; private var progTone = 0
    private var fbo = 0; private var fboTex = 0; private var outTex = 0
    private var toneFbo = 0; private var toneTex = 0
    @Volatile private var fin = Finish()
    private val tone = SceneTone()
    private val tonePix: ByteBuffer = ByteBuffer.allocateDirect(TONE_W * TONE_H * 4).order(ByteOrder.nativeOrder())
    var viewW = 1; private set
    var viewH = 1; private set
    private val content = FloatArray(4) // content rect inside the model input (u0,v0,u1,v1)
    private val pixels: ByteBuffer = ByteBuffer.allocateDirect(MAX_IN_W * MAX_IN_H * 4).order(ByteOrder.nativeOrder())
    private val quad: FloatBuffer = ByteBuffer.allocateDirect(8 * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().apply { put(floatArrayOf(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f)); position(0) }

    /** Creates the EGL context on the calling thread and makes it current. */
    fun start() { setupEgl(); setupGl() }

    override fun setViewSize(w: Int, h: Int) { viewW = w; viewH = h }
    override fun setFinish(f: Finish) { fin = f }

    override fun sampleTone(source: FrameSource, matrix: FloatArray, nowMs: Long) {
        if (!fin.tone) return
        // the frame averaged down to 32 x 18 (16 taps per pixel, so one noisy pixel cannot move the percentiles), read back: 2 KB
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, toneFbo); GLES30.glViewport(0, 0, TONE_W, TONE_H)
        drawOes(progTone, source, matrix, flipY = false)
        GLES30.glReadPixels(0, 0, TONE_W, TONE_H, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, tonePix.rewind())
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        tonePix.rewind(); tone.update(tonePix, TONE_W * TONE_H, nowMs)
    }

    /** Denoise and tone uniforms of [p] (the program is current); [dnScale] weakens the denoise for the neural picture, which is already clean. */
    private fun finishUniforms(p: Int, dnScale: Float) {
        val f = fin
        GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "dn"), f.denoise * dnScale)
        if (f.tone) {
            GLES30.glUniform4f(GLES30.glGetUniformLocation(p, "tone"), tone.lo, tone.hi, tone.contrast, tone.saturation)
            GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "gammaV"), tone.gamma)
        } else {
            GLES30.glUniform4f(GLES30.glGetUniformLocation(p, "tone"), 0f, 0f, 0f, 1f) // hi <= lo: off
            GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "gammaV"), 1f)
        }
    }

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
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progPlanes, "texel"), 1f / OUT_W, 1f / OUT_H)
        finishUniforms(progPlanes, NN_DENOISE)
        drawQuad(progPlanes)
    }

    override fun showDirect(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray) {
        screen(aspect)
        GLES30.glUseProgram(progDirect)
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progDirect, "texel"), 1f / Math.max(srcW, 1), 1f / Math.max(srcH, 1))
        finishUniforms(progDirect, 1f)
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

    private fun setupEgl() {
        egl = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY); val v = IntArray(2); EGL14.eglInitialize(egl, v, 0, v, 1)
        val attrs = intArrayOf(EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_RENDERABLE_TYPE, 0x40 /* ES3 */, EGL14.EGL_NONE)
        val cfgs = arrayOfNulls<EGLConfig>(1); val n = IntArray(1); EGL14.eglChooseConfig(egl, attrs, 0, cfgs, 0, 1, n, 0)
        eglCtx = EGL14.eglCreateContext(egl, cfgs[0], EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 3, EGL14.EGL_NONE), 0)
        eglSurf = EGL14.eglCreateWindowSurface(egl, cfgs[0], out, intArrayOf(EGL14.EGL_NONE), 0)
        EGL14.eglMakeCurrent(egl, eglSurf, eglSurf, eglCtx)
        val wh = IntArray(1); EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_WIDTH, wh, 0); viewW = wh[0]; EGL14.eglQuerySurface(egl, eglSurf, EGL14.EGL_HEIGHT, wh, 0); viewH = wh[0]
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

    private fun setupGl() {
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
        // scene-tone sample: the frame averaged down to TONE_W x TONE_H
        GLES30.glGenTextures(1, t, 0); toneTex = t[0]; GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, toneTex)
        GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA8, TONE_W, TONE_H, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, null)
        GLES30.glGenFramebuffers(1, t, 0); toneFbo = t[0]; GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, toneFbo)
        GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, toneTex, 0)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        val vsOes = """#version 300 es
in vec2 pos; uniform mat4 stm; uniform float flip; out vec2 uv;
void main(){ vec2 t = pos*0.5+0.5; if (flip > 0.5) t.y = 1.0 - t.y; uv = (stm*vec4(t,0.,1.)).xy; gl_Position = vec4(pos,0.,1.); }"""
        progOes = program(vsOes, """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision mediump float; uniform samplerExternalOES tex; in vec2 uv; out vec4 o;
void main(){ o = vec4(texture(tex, uv).rgb, 1.); }""")
        // GPU path (720p+, AI off, model loading or too slow): Catmull-Rom upscale (sharper than the bilinear stretch)
        // + contrast-adaptive sharpening; clamped to the local min/max so the bicubic never rings
        progDirect = program(vsOes, """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; uniform samplerExternalOES tex; uniform vec2 texel; uniform float dn; in vec2 uv; out vec4 o;
$TONE_FN
vec3 T(vec2 p){ return texture(tex,p).rgb; }
vec3 cr(vec2 u){ vec2 sp=u/texel; vec2 t1=floor(sp-0.5)+0.5; vec2 f=sp-t1;
  vec2 w0=f*(-0.5+f*(1.0-0.5*f)), w1=1.0+f*f*(-2.5+1.5*f), w2=f*(0.5+f*(2.0-1.5*f)), w3=f*f*(-0.5+0.5*f);
  vec2 w12=w1+w2; vec2 p0=(t1-1.0)*texel, p3=(t1+2.0)*texel, p12=(t1+w2/w12)*texel;
  return (T(vec2(p0.x,p0.y))*w0.x + T(vec2(p12.x,p0.y))*w12.x + T(vec2(p3.x,p0.y))*w3.x)*w0.y
       + (T(vec2(p0.x,p12.y))*w0.x + T(vec2(p12.x,p12.y))*w12.x + T(vec2(p3.x,p12.y))*w3.x)*w12.y
       + (T(vec2(p0.x,p3.y))*w0.x + T(vec2(p12.x,p3.y))*w12.x + T(vec2(p3.x,p3.y))*w3.x)*w3.y; }
void main(){ vec3 b=T(uv); vec3 n=T(uv+vec2(0.,texel.y)), s=T(uv-vec2(0.,texel.y)), e=T(uv+vec2(texel.x,0.)), w=T(uv-vec2(texel.x,0.));
  vec3 mn=min(b,min(min(n,s),min(e,w))), mx=max(b,max(max(n,s),max(e,w)));
  vec3 c=clamp(cr(uv), mn, mx);
  $DENOISE_FN
  vec3 amp=sqrt(clamp(min(mn,2.-mx)/max(mx,1e-4),0.,1.)); vec3 k=-amp/mix(8.,5.,0.5);
  o=vec4(toneMap(clamp((c+(n+s+e+w)*k)/(1.+4.*k),0.,1.)),1.); }""")
        // scene tone sample: 16 taps per pixel of a TONE_W x TONE_H picture
        progTone = program("""#version 300 es
in vec2 pos; out vec2 t;
void main(){ t = pos*0.5+0.5; gl_Position = vec4(pos,0.,1.); }""", """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; uniform samplerExternalOES tex; uniform mat4 stm; in vec2 t; out vec4 o;
void main(){ vec3 s=vec3(0.); vec2 cell=vec2(1./$TONE_W.,1./$TONE_H.);
  for(int j=0;j<4;j++) for(int i=0;i<4;i++){ vec2 q=t+(vec2(float(i),float(j))-1.5)/4.0*cell; s+=texture(tex,(stm*vec4(q,0.,1.)).xy).rgb; }
  o=vec4(s/16.,1.); }""")
        // neural path: model output (rows top-first), cropped to the real picture
        progPlanes = program("""#version 300 es
in vec2 pos; uniform vec4 crop; out vec2 uv;
void main(){ vec2 t = pos*0.5+0.5; t.y = 1.0 - t.y; uv = mix(crop.xy, crop.zw, t); gl_Position = vec4(pos,0.,1.); }""", """#version 300 es
precision highp float; uniform sampler2D img; uniform vec2 texel; uniform float dn; in vec2 uv; out vec4 o;
$TONE_FN
void main(){ vec3 c=texture(img, uv).rgb;
  vec3 n=texture(img,uv+vec2(0.,texel.y)).rgb, s=texture(img,uv-vec2(0.,texel.y)).rgb, e=texture(img,uv+vec2(texel.x,0.)).rgb, w=texture(img,uv-vec2(texel.x,0.)).rgb;
  $DENOISE_FN
  o = vec4(toneMap(c),1.); }""")
    }

    private companion object {
        const val TONE_W = 32; const val TONE_H = 18
        /** The neural picture is already clean: the page used 30 % of the denoise on it. */
        const val NN_DENOISE = 0.3f
        /** Adaptive tone (SDR -> HDR-like), the page's math: black/white point, gamma, contrast curve, saturation. hi <= lo = off. */
        const val TONE_FN = """
uniform vec4 tone; uniform float gammaV;
vec3 toneMap(vec3 r){
  if(tone.y>tone.x){
    r=clamp((r-tone.x)/(tone.y-tone.x),0.,1.); r=pow(r,vec3(gammaV));
    r=mix(r, r*r*(3.0-2.0*r), tone.z);
    float l=dot(r,vec3(.2126,.7152,.0722)); r=mix(vec3(l),r,tone.w); }
  return r; }
float dw(vec3 a, vec3 c, float k){ vec3 d=a-c; return exp(-k*dot(d,d)*8.0); }"""
        /** Edge-preserving denoise / deblock of c from its four neighbours n s e w: pulls towards the ones that look like the centre. */
        const val DENOISE_FN = """if(dn>0.){ float k=dn*28.0; float a=dw(n,c,k), b2=dw(s,c,k), d=dw(e,c,k), g=dw(w,c,k);
    vec3 acc=(c+n*a+s*b2+e*d+w*g)/(1.0+a+b2+d+g); c=mix(c,acc,clamp(dn*1.6,0.,1.)); }"""
    }
}
