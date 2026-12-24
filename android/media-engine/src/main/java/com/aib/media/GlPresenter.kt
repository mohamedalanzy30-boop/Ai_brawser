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
 * EGL / OpenGL ES 3 output to a window surface. Moved from PlayerActivity.Renderer:
 * the GPU path (Catmull-Rom upscale + contrast-adaptive sharpening) and the neural path (model output cropped to the picture),
 * both followed by the final touch-up the in-page engine used to do on videos: denoise and adaptive scene tone ([Finish]).
 * The neural picture comes as RGBA8 pixels ([showEnhanced]) or as a model's 8-bit planes ([showPlanes]), which a shader turns into the
 * same RGBA8 texture first (checked at [start]: [canShowPlanes]).
 * Create and use on one thread only (the render thread).
 * @param want10 ask for a 10-bit window surface (R10G10B10A2) and the 10-bit shaders of both paths (flat-area deband + dither); anything
 *               that does not work falls back to the 8-bit surface and shaders of before, with one log line saying why
 */
class GlPresenter(private val out: Surface, private val log: (String) -> Unit, private val want10: Boolean = true) : Presenter {
    private var egl: EGLDisplay = EGL14.EGL_NO_DISPLAY
    private var eglCtx: EGLContext = EGL14.EGL_NO_CONTEXT
    private var eglSurf: EGLSurface = EGL14.EGL_NO_SURFACE
    private var progOes = 0; private var progPlanes = 0; private var progDirect = 0; private var progTone = 0
    private var planes10 = false // progPlanes is the 10-bit NPU pass (flat-area deband + dither), not the plain one
    private var fbo = 0; private var fboTex = 0; private var outTex = 0
    // 8-bit planes path: outTex as a render target, the planes as a 3-layer R8 array texture (its 2560x1440 storage made on first use)
    private var outFbo = 0; private var planeTex = 0; private var planeTexFull = false; private var progUnpack = 0
    /** The 8-bit planes of a model become the same RGBA8 picture here as on the CPU (start-up check passed); false: the CPU converts them. */
    @Volatile var canShowPlanes = false; private set
    /** Result of that check for logs and the self-test report, e.g. "GPU (check: 1536 values, max diff 0)" (empty until [start]). */
    @Volatile var planesNote = ""; private set
    private var toneFbo = 0; private var toneTex = 0
    @Volatile private var fin = Finish()
    private val tone = SceneTone()
    private val stage = FilterStage(log)
    private var filters = Filters()
    // the GPU path's shaders as text, and those made of them: from the decoder's texture or a filtered one, with or without deband and grain
    private var vsDirect = ""; private var directPlain = ""; private var directDeband = ""; private var vsTone = ""; private var toneFs = ""
    private val made = HashMap<String, Int>()
    private val tonePix: ByteBuffer = ByteBuffer.allocateDirect(TONE_W * TONE_H * 4).order(ByteOrder.nativeOrder())
    var viewW = 1; private set
    var viewH = 1; private set
    /** True when the window surface is R10G10B10A2 and the 10-bit GPU shader is in use (decided once, in [start]). */
    @Volatile var output10 = false; private set
    /** What the output is, and why not 10-bit if it is not: for the log and the self-test report (set in [start]). */
    @Volatile var outputNote = ""; private set
    private var frameNo = 0 // moves the dither pattern every frame
    private fun nextSeed(): Float { frameNo = (frameNo + 1) and 255; return frameNo.toFloat() }
    private val content = FloatArray(4) // content rect inside the model input (u0,v0,u1,v1)
    private var pixels: ByteBuffer = ByteBuffer.allocateDirect(0) // the model input's pixels, made for the size in use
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
        checkPlanes()
        log("[player] 8-bit model output: $planesNote")
    }

    override fun setViewSize(w: Int, h: Int) { viewW = w; viewH = h }
    override fun setFinish(f: Finish) { fin = f }
    override fun setFilters(f: Filters) { filters = f; stage.filters = f }
    override val filterNote: String get() = stage.broken?.let { "off ($it)" } ?: (filters.toString() + if (stage.interlaced) " interlaced" else "")
    override fun filter(source: FrameSource, srcW: Int, srcH: Int, matrix: FloatArray, live: Boolean): Boolean = stage.frame(source, matrix, srcW, srcH, live)

    override fun sampleTone(source: FrameSource, matrix: FloatArray, nowMs: Long, filtered: Boolean) {
        if (!fin.tone) return
        // the frame averaged down to 32 x 18 (16 taps per pixel, so one noisy pixel cannot move the percentiles), read back: 2 KB
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, toneFbo); GLES30.glViewport(0, 0, TONE_W, TONE_H)
        if (filtered) draw2d(made("tone") { program(vsTone, plain2d(toneFs)) }, stage.output, WHOLE) else drawOes(progTone, source, matrix, flipY = false)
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
        val fit = SrPolicy.fitPixels(w, h, aspect)
        content[0] = fit[0] / w.toFloat(); content[1] = fit[1] / h.toFloat(); content[2] = (fit[0] + fit[2]) / w.toFloat(); content[3] = (fit[1] + fit[3]) / h.toFloat()
        GLES30.glViewport(fit[0], fit[1], fit[2], fit[3])
        drawOes(progOes, source, matrix, flipY = true)
        if (pixels.capacity() != w * h * 4) pixels = ByteBuffer.allocateDirect(w * h * 4).order(ByteOrder.nativeOrder())
        GLES30.glReadPixels(0, 0, w, h, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, pixels.rewind())
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        pixels.rewind()
        return pixels
    }

    override fun showEnhanced(pixels: ByteBuffer, aspect: Float) {
        // one 15 MB upload, GPU bilinear
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, outTex)
        GLES30.glTexSubImage2D(GLES30.GL_TEXTURE_2D, 0, 0, 0, OUT_W, OUT_H, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, pixels.rewind())
        showOut(aspect)
    }

    /**
     * One 11 MB upload instead of ~20 ms of CPU conversion and a 15 MB upload: the shader writes into outTex the RGBA8 values the CPU
     * would have made, and the rest is [showEnhanced]'s. Throws if the GPU cannot hold the planes (the caller then converts them on the CPU).
     */
    override fun showPlanes(planes: Enhancer.Planes, aspect: Float) {
        if (!planeTexFull) {
            while (GLES30.glGetError() != GLES30.GL_NO_ERROR) { }
            planeStorage(planeTex, OUT_W, OUT_H, null)
            val e = GLES30.glGetError(); check(e == GLES30.GL_NO_ERROR) { "plane texture: GL error 0x" + e.toString(16) }
            planeTexFull = true
        } else GLES30.glBindTexture(GLES30.GL_TEXTURE_2D_ARRAY, planeTex)
        GLES30.glTexSubImage3D(GLES30.GL_TEXTURE_2D_ARRAY, 0, 0, 0, 0, OUT_W, OUT_H, 3, GLES30.GL_RED, GLES30.GL_UNSIGNED_BYTE, planes.buf.rewind())
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, outFbo)
        unpack(planeTex, OUT_W, OUT_H, planes.scale, planes.zero)
        showOut(aspect)
    }

    /** (Re)defines [tex] as a w x h x 3 R8 array texture (planes R, G, B of [data] one after the other, or no data), read texel by texel. */
    private fun planeStorage(tex: Int, w: Int, h: Int, data: ByteBuffer?) {
        GLES30.glBindTexture(GLES30.GL_TEXTURE_2D_ARRAY, tex)
        GLES30.glTexImage3D(GLES30.GL_TEXTURE_2D_ARRAY, 0, GLES30.GL_R8, w, h, 3, 0, GLES30.GL_RED, GLES30.GL_UNSIGNED_BYTE, data)
        // texelFetch reads level 0 only, but a texture with the default mipmap filter and one level is incomplete and reads as black
        GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D_ARRAY, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_NEAREST)
        GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D_ARRAY, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_NEAREST)
    }

    /** The planes in [tex] -> RGBA8 in the w x h corner of outTex (outFbo is bound). */
    private fun unpack(tex: Int, w: Int, h: Int, scale: Float, zero: Int) {
        GLES30.glViewport(0, 0, w, h)
        GLES30.glUseProgram(progUnpack)
        // outTex is the target here: nothing on unit 0 may be it
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, 0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D_ARRAY, tex)
        GLES30.glUniform1i(GLES30.glGetUniformLocation(progUnpack, "pl"), 0)
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progUnpack, "deq"), scale, zero.toFloat())
        drawQuad(progUnpack)
    }

    /**
     * Start-up check of the planes path on this GPU, in the context the frames will use: test planes holding every value 0..255 (64x4,
     * three different orders), turned into RGBA8 with two encodings (the shipped model's and an identity) and read back, must equal
     * [Enhancer.Planes.pixel], one level off at most. Sets [canShowPlanes] and [planesNote]; never throws.
     */
    private fun checkPlanes() {
        val t = IntArray(1)
        try {
            while (GLES30.glGetError() != GLES30.GL_NO_ERROR) { }
            if (!linked(progUnpack)) { planesNote = "CPU (planes shader did not link)"; return }
            GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, outFbo)
            val fb = GLES30.glCheckFramebufferStatus(GLES30.GL_FRAMEBUFFER)
            if (fb != GLES30.GL_FRAMEBUFFER_COMPLETE) { planesNote = "CPU (framebuffer 0x" + fb.toString(16) + ")"; return }
            val w = 64; val h = 4; val n = w * h
            val data = ByteBuffer.allocateDirect(3 * n)
            for (i in 0 until n) { data.put(i, i.toByte()); data.put(n + i, (255 - i).toByte()); data.put(2 * n + i, ((i * 7 + 13) and 255).toByte()) }
            GLES30.glGenTextures(1, t, 0); planeStorage(t[0], w, h, data)
            val back = ByteBuffer.allocateDirect(4 * n).order(ByteOrder.nativeOrder())
            var worst = 0; var values = 0
            for ((scale, zero) in CHECK_ENCODINGS) {
                unpack(t[0], w, h, scale, zero)
                GLES30.glReadPixels(0, 0, w, h, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, back.rewind())
                for (c in 0 until 3) for (i in 0 until n) {
                    val want = Enhancer.Planes.pixel(data.get(c * n + i).toInt() and 255, scale, zero)
                    worst = Math.max(worst, Math.abs((back.get(4 * i + c).toInt() and 255) - want)); values++
                }
            }
            val e = GLES30.glGetError()
            canShowPlanes = e == GLES30.GL_NO_ERROR && worst <= 1
            planesNote = if (e != GLES30.GL_NO_ERROR) "CPU (GL error 0x" + e.toString(16) + ")" else (if (canShowPlanes) "GPU" else "CPU") + " (check: $values values, max diff $worst)"
        } catch (x: Throwable) { canShowPlanes = false; planesNote = "CPU (check failed: " + (x.message ?: x.javaClass.simpleName).take(60) + ")" }
        finally {
            GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
            if (t[0] != 0) GLES30.glDeleteTextures(1, t, 0)
        }
    }

    /** The model's picture in outTex, cropped to the real picture, finished (denoise, tone; deband on the 10-bit surface) on the screen. */
    private fun showOut(aspect: Float) {
        screen(aspect)
        GLES30.glUseProgram(progPlanes)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, outTex); GLES30.glUniform1i(GLES30.glGetUniformLocation(progPlanes, "img"), 0)
        GLES30.glUniform4f(GLES30.glGetUniformLocation(progPlanes, "crop"), content[0], content[1], content[2], content[3])
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progPlanes, "texel"), 1f / OUT_W, 1f / OUT_H)
        if (planes10) GLES30.glUniform1f(GLES30.glGetUniformLocation(progPlanes, "seed"), nextSeed())
        finishUniforms(progPlanes, NN_DENOISE)
        drawQuad(progPlanes)
    }

    override fun showAgain(aspect: Float) = showOut(aspect)

    override fun showDirect(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray) {
        screen(aspect)
        GLES30.glUseProgram(progDirect)
        val texel = SrPolicy.texel(matrix, srcW, srcH)
        GLES30.glUniform2f(GLES30.glGetUniformLocation(progDirect, "texel"), texel[0], texel[1])
        if (output10) GLES30.glUniform1f(GLES30.glGetUniformLocation(progDirect, "seed"), nextSeed())
        finishUniforms(progDirect, 1f)
        drawOes(progDirect, source, matrix, flipY = false)
    }

    /** The filtered frame ([FilterStage.output]) or, with [filters] that only change the last shader, the decoder's own. */
    override fun showFiltered(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray, staged: Boolean) {
        val f = filters; val smooth = f.deband || output10
        // no filter in the last shader and none before it: the very program of [showDirect]
        val p = if (!staged && !f.grain && smooth == output10) progDirect else made("direct $staged $smooth ${f.grain}") {
            var fs = if (smooth) directDeband else directPlain
            if (smooth && !output10) fs = fs.replace(DITHER_10, DITHER_8)
            if (f.grain) fs = fs.replace("void main(){", "void picture(){") + FilterShaders.GRAIN
            program(vsDirect, if (staged) plain2d(fs) else fs).also { if (!linked(it)) log("[player] filters: the last shader did not link ($f)") }
        }
        if (!linked(p)) return showDirect(source, aspect, srcW, srcH, matrix)
        screen(aspect)
        GLES30.glUseProgram(p)
        if (staged) GLES30.glUniform2f(GLES30.glGetUniformLocation(p, "texel"), 1f / srcW, 1f / srcH)
        else { val texel = SrPolicy.texel(matrix, srcW, srcH); GLES30.glUniform2f(GLES30.glGetUniformLocation(p, "texel"), texel[0], texel[1]) }
        val seed = nextSeed()
        GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "seed"), seed)
        GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "grainSeed"), seed); GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "grain"), GRAIN)
        // frames already cleaned along the motion are not blurred by the denoise inside one frame as well
        finishUniforms(p, if (staged && f.fusion) 0f else 1f)
        if (staged) draw2d(p, stage.output, stage.placed) else drawOes(p, source, matrix, flipY = false)
    }
    override fun showBetween(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray): Boolean {
        if (!stage.between()) return false
        showFiltered(source, aspect, srcW, srcH, matrix, staged = true); stage.shown()
        return true
    }

    private inline fun made(key: String, make: () -> Int): Int = made.getOrPut(key) { make() }
    /** A shader that reads the decoder's texture, reading an ordinary one instead. */
    private fun plain2d(fs: String) = fs.replace(OES_LINE, "").replace("samplerExternalOES", "sampler2D")
    private fun draw2d(p: Int, texture: Int, matrix: FloatArray) {
        GLES30.glUseProgram(p)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, texture)
        GLES30.glUniform1i(GLES30.glGetUniformLocation(p, "tex"), 0)
        GLES30.glUniformMatrix4fv(GLES30.glGetUniformLocation(p, "stm"), 1, false, matrix, 0); GLES30.glUniform1f(GLES30.glGetUniformLocation(p, "flip"), 0f)
        drawQuad(p)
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
        val f = SrPolicy.fitPixels(viewW, viewH, aspect)
        GLES30.glViewport(f[0], f[1], f[2], f[3])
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
        // the same texture as a render target, for the 8-bit planes path (no new memory); the planes texture gets its storage on first use
        GLES30.glGenFramebuffers(1, t, 0); outFbo = t[0]; GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, outFbo)
        GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, outTex, 0)
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0)
        GLES30.glGenTextures(1, t, 0); planeTex = t[0]; planeTexFull = false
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
        val directHead = """#version 300 es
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
"""
        val direct8 = directHead + """void main(){ vec3 b=T(uv); vec3 n=T(uv+vec2(0.,texel.y)), s=T(uv-vec2(0.,texel.y)), e=T(uv+vec2(texel.x,0.)), w=T(uv-vec2(texel.x,0.));
  vec3 mn=min(b,min(min(n,s),min(e,w))), mx=max(b,max(max(n,s),max(e,w)));
  vec3 c=clamp(cr(uv), mn, mx);
  $DENOISE_FN
  vec3 amp=sqrt(clamp(min(mn,2.-mx)/max(mx,1e-4),0.,1.)); vec3 k=-amp/mix(8.,5.,0.5);
  o=vec4(toneMap(clamp((c+(n+s+e+w)*k)/(1.+4.*k),0.,1.)),1.); }"""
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
  $DENOISE_FN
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
  }
  // scene tone after the deband (it stretches the smooth in-between values), the dither last (it is the 10-bit rounding):
  // black after the tone stays exactly black. With the tone off this is the 10-bit picture of before
  r=toneMap(clamp(r,0.,1.));
  if (max(r.r,max(r.g,r.b)) > 1.5/255.) {
    vec2 q=gl_FragCoord.xy+vec2(seed*1.618,seed*2.718);
    r+=(ign(q)+ign(q.yx+vec2(17.,31.))-1.)/1023.;
  }
  o=vec4(clamp(r,0.,1.),1.); }"""
        if (deband) {
            val p = program(vsOes, direct10)
            if (!linked(p)) throw IllegalStateException("10-bit shader does not link")
            progDirect = p
        } else progDirect = program(vsOes, direct8)
        vsDirect = vsOes; directPlain = direct8; directDeband = direct10; made.clear()
        // scene tone sample: 16 taps per pixel of a TONE_W x TONE_H picture
        vsTone = """#version 300 es
in vec2 pos; out vec2 t;
void main(){ t = pos*0.5+0.5; gl_Position = vec4(pos,0.,1.); }"""
        toneFs = """#version 300 es
#extension GL_OES_EGL_image_external_essl3 : require
precision highp float; uniform samplerExternalOES tex; uniform mat4 stm; in vec2 t; out vec4 o;
void main(){ vec3 s=vec3(0.); vec2 cell=vec2(1./$TONE_W.,1./$TONE_H.);
  for(int j=0;j<4;j++) for(int i=0;i<4;i++){ vec2 q=t+(vec2(float(i),float(j))-1.5)/4.0*cell; s+=texture(tex,(stm*vec4(q,0.,1.)).xy).rgb; }
  o=vec4(s/16.,1.); }"""
        progTone = program(vsTone, toneFs)
        // neural path: model output (rows top-first), cropped to the real picture
        val vsPlanes = """#version 300 es
in vec2 pos; uniform vec4 crop; out vec2 uv;
void main(){ vec2 t = pos*0.5+0.5; t.y = 1.0 - t.y; uv = mix(crop.xy, crop.zw, t); gl_Position = vec4(pos,0.,1.); }"""
        // 10-bit surface: the same flat-area deband + dither as the GPU shader, on the model output (a 2560x1440 RGBA8 texture whose
        // 4 texels are one pixel of the 640x360 model, hence the 4-texel flatness test and 3x wider taps: 48 and 192 texels). The model's
        // 8-bit levels sit 1-2 codes apart; taps further than 2.4 codes from the centre are left out, so a pixel never moves by more than that.
        // Denoise (1-texel neighbours, as in the 8-bit pass) first, scene tone after the deband, dither last, as in the GPU shader
        val planes10Src = """#version 300 es
precision highp float; uniform sampler2D img; uniform vec2 texel; uniform float seed; uniform float dn; in vec2 uv; out vec4 o;
$TONE_FN
vec3 T(vec2 d){ return textureLod(img, uv+d*texel, 0.0).rgb; }
float ign(vec2 p){ return fract(52.9829189*fract(dot(p, vec2(0.06711056,0.00583715)))); }
vec4 dt(vec2 d, vec3 b){ vec3 t=T(d); vec3 e=abs(t-b); float a=step(max(e.r,max(e.g,e.b)),2.4/255.); return vec4(t*a,a); }
void main(){ vec3 b=T(vec2(0.)); vec3 c=b;
  { vec3 n=T(vec2(0.,1.)), s=T(vec2(0.,-1.)), e=T(vec2(1.,0.)), w=T(vec2(-1.,0.));
  $DENOISE_FN }
  vec3 r=c;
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
  }
  r=toneMap(clamp(r,0.,1.));
  if (max(r.r,max(r.g,r.b)) > 1.5/255.) {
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
        // a model's 8-bit planes (plan 2.1; tools/srq/u8_output.py), one layer each: sample q stands for (q - zero) * scale, and its
        // RGBA8 value is that clamped to 0..1, times 255, rounded: Enhancer.Planes.pixel, which the CPU used. Drawn into outTex, so the
        // passes above get the very texture they got before (engine-tests/glsl-planes.js compares it with the CPU, value by value)
        val vsUnpack = """#version 300 es
in vec2 pos; void main(){ gl_Position = vec4(pos,0.,1.); }"""
        val unpackFs = """#version 300 es
precision highp float; uniform highp sampler2DArray pl; uniform vec2 deq; out vec4 o;
void main(){ ivec2 p=ivec2(gl_FragCoord.xy);
  vec3 q=floor(vec3(texelFetch(pl,ivec3(p,0),0).r, texelFetch(pl,ivec3(p,1),0).r, texelFetch(pl,ivec3(p,2),0).r)*255.0+0.5);
  o=vec4(floor(clamp((q-deq.y)*deq.x,0.,1.)*255.0+0.5)/255.0,1.); }"""
        progUnpack = program(vsUnpack, unpackFs)
        if (!planes10) progPlanes = program(vsPlanes, """#version 300 es
precision highp float; uniform sampler2D img; uniform vec2 texel; uniform float dn; in vec2 uv; out vec4 o;
$TONE_FN
void main(){ vec3 c=texture(img, uv).rgb;
  vec3 n=texture(img,uv+vec2(0.,texel.y)).rgb, s=texture(img,uv-vec2(0.,texel.y)).rgb, e=texture(img,uv+vec2(texel.x,0.)).rgb, w=texture(img,uv-vec2(texel.x,0.)).rgb;
  $DENOISE_FN
  o = vec4(toneMap(c),1.); }""")
    }

    private companion object {
        const val TONE_W = 32; const val TONE_H = 18
        const val OES_LINE = "#extension GL_OES_EGL_image_external_essl3 : require\n"
        /** The end of the 10-bit shaders' dither, one step of the surface: a step of 8 bits on the 8-bit surface. */
        const val DITHER_10 = "-1.)/1023."; const val DITHER_8 = "-1.)/255."
        /** Film grain: about 2 of 255 codes in the middle tones (rms). */
        const val GRAIN = 0.03f
        val WHOLE = FloatArray(16) { if (it % 5 == 0) 1f else 0f }
        /** The neural picture is already clean: the page used 30 % of the denoise on it. */
        const val NN_DENOISE = 0.3f
        /** The planes check's encodings: the QAT model's output (tools/srq/models/x4v3-w8a8-qat-64.onnx) and plain q / 255. */
        val CHECK_ENCODINGS = listOf(0.006354895886033773f to 38, (1f / 255f) to 0)
        /**
         * Adaptive tone (SDR -> HDR-like): black/white point, gamma, contrast curve, saturation. hi <= lo = off. What is brighter than
         * the white point (a cloud, a lamp, skin in the sun) used to be cut to flat white; now it is rolled off: straight up to 0.75, then
         * a curve that leaves the line with the same slope and takes full white, and only that, to 1. The extra saturation cannot push a
         * channel over 1 either (that changed the colour of bright things).
         */
        const val TONE_FN = """
uniform vec4 tone; uniform float gammaV;
vec3 toneMap(vec3 r){
  if(tone.y>tone.x){
    float w=1./(tone.y-tone.x); r=max(r-tone.x,0.)*w;
    float m=max((1.-tone.x)*w,1.), k=.75; vec3 t=max(r-k,0.)/(m-k); float s=(m-k)/(1.-k);
    r=pow(min(r,k)+(1.-k)*s*t/(1.+(s-1.)*t),vec3(gammaV));
    r=mix(r, r*r*(3.0-2.0*r), tone.z);
    float l=dot(r,vec3(.2126,.7152,.0722)); r=mix(vec3(l),r,tone.w);
    float top=max(r.r,max(r.g,r.b)); if(top>1.) r=mix(vec3(l),r,clamp((1.-l)/max(top-l,1e-4),0.,1.)); }
  return r; }
float dw(vec3 a, vec3 c, float k){ vec3 d=a-c; return exp(-k*dot(d,d)*8.0); }"""
        /** Edge-preserving denoise / deblock of c from its four neighbours n s e w: pulls towards the ones that look like the centre. */
        const val DENOISE_FN = """if(dn>0.){ float k=dn*28.0; float a=dw(n,c,k), b2=dw(s,c,k), d=dw(e,c,k), g=dw(w,c,k);
    vec3 acc=(c+n*a+s*b2+e*d+w*g)/(1.0+a+b2+d+g); c=mix(c,acc,clamp(dn*1.6,0.,1.)); }"""
    }
}
