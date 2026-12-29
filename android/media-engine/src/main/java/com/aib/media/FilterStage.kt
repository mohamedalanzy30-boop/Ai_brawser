package com.aib.media

import android.opengl.GLES11Ext
import android.opengl.GLES30
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * The passes of [Filters] on the GPU: the decoder's frame comes in, a texture of the film's own size comes out, which [GlPresenter]
 * then scales and sharpens as it does the decoder's. Render thread only, in the presenter's context. Nothing is made before a filter
 * is on. Whatever this GPU refuses switches the stage off for the film ([broken]) with one line in the log: the film goes on without it.
 */
internal class FilterStage(private val log: (String) -> Unit) {
    var filters = Filters()
        set(v) { if (field == v) return; if (field.fusion != v.fusion || field.motion != v.motion) frames = 0; if (!v.steady) steady.reset(); field = v }
    /** Why the stage stopped working on this phone, or null. */
    var broken: String? = null; private set
    /** The filtered frame, 0 before the first. */
    var output = 0; private set
    /** [output] as SurfaceTexture's transform would place it: all of it, or moved and enlarged a little by [Steady]. */
    val placed = FloatArray(16)
    val interlaced get() = combs.interlaced

    private class Program(val id: Int) { private val at = HashMap<String, Int>(); fun u(n: String) = at.getOrPut(n) { GLES30.glGetUniformLocation(id, n) } }
    private class Target(val tex: Int, val fbo: Int, val w: Int, val h: Int)
    private val programs = HashMap<String, Program>()
    private val small = HashMap<String, Target>()
    private var w = 0; private var h = 0
    private val full = arrayOfNulls<Target>(4) // the grabbed frame, the picture shown, the one before it, the one in between
    private var frames = 0 // of this size with the motion filters on
    private var luma = 0 // which of the two sets of small pictures holds the newest frame
    private var air = 0; private var curves = 0
    private val probe = bytes(Probe.N * 4)
    private val field: FloatBuffer = bytes(FIELD_W * FIELD_H * 16).asFloatBuffer()
    private val upload: FloatBuffer = bytes(Probe.N * 2 * 4).asFloatBuffer()
    private val quad: FloatBuffer = bytes(32).asFloatBuffer().apply { put(floatArrayOf(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f)); position(0) }
    private val exact = FloatArray(16)
    private val maps = PictureMaps(); private val cuts = CutFinder(); private val light = Deflicker(); private val combs = CombFinder(); private val steady = Steady()
    private var count = 0; private var gain = 1f; private var wasX = 0f; private var wasY = 0f
    private fun bytes(n: Int): ByteBuffer = ByteBuffer.allocateDirect(n).order(ByteOrder.nativeOrder())

    /**
     * Filters the frame in [source] into [output]. [live] false: the same frame once more (a switch was changed on a paused film), so
     * nothing that follows the film moves on. False: the stage does not work here, draw the decoder's frame.
     */
    fun frame(source: FrameSource, matrix: FloatArray, vw: Int, vh: Int, live: Boolean): Boolean {
        if (broken != null) return false
        try {
            while (GLES30.glGetError() != GLES30.GL_NO_ERROR) { }
            if (vw != w || vh != h) resize(vw, vh)
            val f = filters; val texel = SrPolicy.texel(matrix, vw, vh); SrPolicy.exact(matrix, vw, vh, exact)
            val each = f.deflicker || f.deinterlace
            if (each && live || f.maps && (count % 3 == 0 || !live)) look(source, f, texel, live)
            if (live) count++
            if (!f.deflicker) gain = 1f
            grab(source, f, texel, full(0))
            if (f.motion) follow(f, live) else { output = full(0).tex; frames = 0 }
            place(steady.dx, steady.dy)
            val e = GLES30.glGetError(); check(e == GLES30.GL_NO_ERROR) { "GL error 0x" + e.toString(16) }
            return true
        } catch (x: Throwable) {
            broken = (x.message ?: x.javaClass.simpleName).take(120); output = 0; log("[player] filters off, this GPU refuses them: $broken")
            return false
        }
    }

    /** The picture halfway from the last frame to this one in [output]'s place until [shown] is called; false when there is none. */
    fun between(): Boolean {
        if (broken != null || !filters.smooth || frames < 2) return false
        val now = full(1); val before = full(2); val to = full(3)
        val p = use("between", FilterShaders.VS_BETWEEN, FilterShaders.BETWEEN); pass(to)
        tex(p, "a", 0, before.tex); tex(p, "b", 1, now.tex); tex(p, "mv", 2, small("mv", 0, 0, false).tex)
        GLES30.glUniform2f(p.u("texel"), 1f / w, 1f / h); GLES30.glUniform2f(p.u("cellv"), 1f / 160, 1f / 90); draw(p)
        output = to.tex; place((wasX + steady.dx) / 2, (wasY + steady.dy) / 2)
        return true
    }
    fun shown() { if (frames > 0) { output = full(1).tex; place(steady.dx, steady.dy) } }

    /** The 128 x 72 picture and what follows from it. */
    private fun look(source: FrameSource, f: Filters, texel: FloatArray, live: Boolean) {
        val t = small("probe", Probe.W, Probe.H, false)
        val p = use("probe", FilterShaders.VS, FilterShaders.PROBE); pass(t); oes(p, source)
        GLES30.glUniform2f(p.u("texel"), texel[0], texel[1]); GLES30.glUniform1f(p.u("combs"), if (f.deinterlace) 1f else 0f); draw(p)
        GLES30.glReadPixels(0, 0, Probe.W, Probe.H, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, probe.rewind()); probe.rewind()
        if (live && f.deinterlace) { val was = combs.interlaced; combs.update(probe); if (combs.interlaced != was) log("[player] interlaced film: ${combs.interlaced}") }
        if (live && f.deflicker) { var s = 0f; for (i in 0 until Probe.N) s += luma(probe, i); gain = light.gain(s / Probe.N) }
        if (f.maps && (count % 3 == 0 || !live)) {
            maps.update(probe, f.dehaze, f.local, cuts.cut(probe) || !live)
            if (f.dehaze) { if (air == 0) air = texture(GLES30.GL_TEXTURE_2D); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, air); upload.clear(); upload.put(maps.air).flip()
                GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RG16F, Probe.W, Probe.H, 0, GLES30.GL_RG, GLES30.GL_FLOAT, upload) }
            if (f.local) { if (curves == 0) curves = texture(GLES30.GL_TEXTURE_3D); GLES30.glBindTexture(GLES30.GL_TEXTURE_3D, curves); upload.clear(); upload.put(maps.curves).flip()
                GLES30.glTexImage3D(GLES30.GL_TEXTURE_3D, 0, GLES30.GL_R16F, PictureMaps.TILES, PictureMaps.TILES, PictureMaps.LEVELS, 0, GLES30.GL_RED, GLES30.GL_FLOAT, upload) }
        }
    }

    private fun grab(source: FrameSource, f: Filters, texel: FloatArray, to: Target) {
        val p = use("grab", FilterShaders.VS, FilterShaders.GRAB); pass(to); oes(p, source)
        // samplers of different kinds must not share a unit, used or not
        GLES30.glActiveTexture(GLES30.GL_TEXTURE1); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, air); GLES30.glUniform1i(p.u("air"), 1)
        GLES30.glActiveTexture(GLES30.GL_TEXTURE2); GLES30.glBindTexture(GLES30.GL_TEXTURE_3D, curves); GLES30.glUniform1i(p.u("curve"), 2)
        GLES30.glUniform2f(p.u("texel"), texel[0], texel[1]); GLES30.glUniform1f(p.u("gain"), gain)
        GLES30.glUniform1f(p.u("chroma"), if (f.chroma) 1f else 0f); GLES30.glUniform1f(p.u("weave"), if (f.deinterlace && combs.interlaced) 1f else 0f)
        GLES30.glUniform1f(p.u("haze"), if (f.dehaze && air != 0) 1f else 0f); GLES30.glUniform1f(p.u("local"), if (f.local && curves != 0) LOCAL else 0f)
        GLES30.glUniform3f(p.u("light"), maps.light[0], maps.light[1], maps.light[2]); draw(p)
    }

    /** Motion from the picture shown last to this frame, then what is wanted of it. */
    private fun follow(f: Filters, live: Boolean) {
        if (!live && frames > 0) { copy(full(0), full(1)); output = full(1).tex; return } // the paused frame with its new colours
        val was = full[1]; full[1] = full[2]; full[2] = was // the picture shown becomes the one before
        luma = 1 - luma
        val s = arrayOf(small("luma$luma-0", 320, 180, false), small("luma$luma-1", 160, 90, false), small("luma$luma-2", 80, 45, false))
        val y = use("luma", FilterShaders.VS, FilterShaders.LUMA); pass(s[0]); tex(y, "img", 0, full(0).tex); draw(y)
        for (i in 1..2) copy(s[i - 1], s[i])
        if (frames == 0) { copy(full(0), full(1)); frames = 1; output = full(1).tex; wasX = 0f; wasY = 0f; steady.reset(); return }
        val o = Array(3) { small("luma${1 - luma}-$it", 0, 0, false) }
        search("first", "#define FIRST\n", o[2], s[2], null, small("m0", 80, 45, true), 80, 45, 80, 45, .0006f)
        search("step", "#define ROUNDS 1\n", o[1], s[1], small("m0", 0, 0, true), small("m1", 80, 45, true), 160, 90, 160, 90, .0008f)
        median(small("m1", 0, 0, true), small("m0", 0, 0, true))
        search("step", "#define ROUNDS 1\n", o[0], s[0], small("m0", 0, 0, true), small("m2", 160, 90, true), 320, 180, 320, 180, .0008f)
        search("fine", "#define ROUNDS 3\n", o[0], s[0], small("m2", 0, 0, true), small("m3", 160, 90, true), 640, 360, 320, 180, .0004f)
        median(small("m3", 0, 0, true), small("mv", 160, 90, true))
        val mv = small("mv", 0, 0, true)
        if (f.fusion) {
            val p = use("fuse", FilterShaders.VS, FilterShaders.FUSE); pass(full(1)); tex(p, "a", 0, full(2).tex); tex(p, "b", 1, full(0).tex); tex(p, "mv", 2, mv.tex)
            GLES30.glUniform2f(p.u("texel"), 1f / w, 1f / h); draw(p)
        } else copy(full(0), full(1))
        if (f.steady) {
            val t = small("field", FIELD_W, FIELD_H, true); copy(mv, t)
            GLES30.glReadPixels(0, 0, FIELD_W, FIELD_H, GLES30.GL_RGBA, GLES30.GL_FLOAT, field.rewind())
            wasX = steady.dx; wasY = steady.dy; steady.update(field, FIELD_W * FIELD_H)
        }
        frames = 2; output = full(1).tex
    }
    private fun search(name: String, define: String, a: Target, b: Target, from: Target?, to: Target, pxW: Int, pxH: Int, stepW: Int, stepH: Int, lam: Float) {
        val p = use(name, FilterShaders.VS, "#version 300 es\n$define${FilterShaders.SEARCH}"); pass(to); tex(p, "a", 0, a.tex); tex(p, "b", 1, b.tex)
        if (from != null) { tex(p, "mv", 2, from.tex); GLES30.glUniform2f(p.u("cellv"), 1f / from.w, 1f / from.h) }
        GLES30.glUniform2f(p.u("px"), 1f / pxW, 1f / pxH); GLES30.glUniform2f(p.u("pstep"), 1f / stepW, 1f / stepH); GLES30.glUniform1f(p.u("lam"), lam); draw(p)
    }
    private fun median(from: Target, to: Target) {
        val p = use("median", FilterShaders.VS, FilterShaders.MEDIAN); pass(to); tex(p, "mv", 0, from.tex); GLES30.glUniform2f(p.u("cellv"), 1f / from.w, 1f / from.h); draw(p)
    }
    private fun copy(from: Target, to: Target) { val p = use("half", FilterShaders.VS, FilterShaders.HALF); pass(to); tex(p, "img", 0, from.tex); draw(p) }

    /** content moved by (dx, dy) of the picture, enlarged so that its edges stay outside */
    private fun place(dx: Float, dy: Float) {
        val z = if (filters.steady) 1 / Steady.ZOOM else 1f; placed.fill(0f); placed[0] = z; placed[5] = z; placed[10] = 1f; placed[15] = 1f
        placed[12] = (1 - z) / 2 - (if (filters.steady) dx else 0f); placed[13] = (1 - z) / 2 - (if (filters.steady) dy else 0f)
    }

    /* ---- GL ---- */
    private fun use(name: String, vs: String, fs: String): Program = programs.getOrPut(name) {
        val p = GLES30.glCreateProgram(); GLES30.glAttachShader(p, compile(GLES30.GL_VERTEX_SHADER, vs)); GLES30.glAttachShader(p, compile(GLES30.GL_FRAGMENT_SHADER, fs)); GLES30.glLinkProgram(p)
        val ok = IntArray(1); GLES30.glGetProgramiv(p, GLES30.GL_LINK_STATUS, ok, 0)
        check(ok[0] != 0) { "$name: " + (GLES30.glGetProgramInfoLog(p) ?: "").take(90) }
        Program(p)
    }.also { GLES30.glUseProgram(it.id) }
    private fun compile(type: Int, src: String): Int {
        val s = GLES30.glCreateShader(type); GLES30.glShaderSource(s, src); GLES30.glCompileShader(s)
        val ok = IntArray(1); GLES30.glGetShaderiv(s, GLES30.GL_COMPILE_STATUS, ok, 0)
        check(ok[0] != 0) { (GLES30.glGetShaderInfoLog(s) ?: "shader").take(110) }
        return s
    }
    private fun texture(kind: Int): Int {
        val t = IntArray(1); GLES30.glGenTextures(1, t, 0); GLES30.glBindTexture(kind, t[0])
        GLES30.glTexParameteri(kind, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR); GLES30.glTexParameteri(kind, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR)
        for (edge in intArrayOf(GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_TEXTURE_WRAP_R)) GLES30.glTexParameteri(kind, edge, GLES30.GL_CLAMP_TO_EDGE)
        return t[0]
    }
    /** [float]: motion (RGBA16F). Else [ten]: a picture in 10 bits per colour, so a filter's in-between values are kept, or 8 bits. */
    private fun target(tw: Int, th: Int, float: Boolean, ten: Boolean): Target {
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); val t = texture(GLES30.GL_TEXTURE_2D)
        if (float) GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA16F, tw, th, 0, GLES30.GL_RGBA, GLES30.GL_HALF_FLOAT, null)
        else if (ten) GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGB10_A2, tw, th, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_INT_2_10_10_10_REV, null)
        else GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGBA8, tw, th, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_BYTE, null)
        val f = IntArray(1); GLES30.glGenFramebuffers(1, f, 0); GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, f[0])
        GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, t, 0)
        val s = GLES30.glCheckFramebufferStatus(GLES30.GL_FRAMEBUFFER); check(s == GLES30.GL_FRAMEBUFFER_COMPLETE) { (if (float) "RGBA16F" else "picture") + " framebuffer 0x" + s.toString(16) }
        return Target(t, f[0], tw, th)
    }
    private fun small(name: String, tw: Int, th: Int, float: Boolean): Target = small.getOrPut(name) { target(tw, th, float, false) }
    private fun full(i: Int): Target = full[i] ?: target(w, h, false, true).also { full[i] = it }
    private fun resize(vw: Int, vh: Int) {
        for (i in full.indices) full[i]?.let { GLES30.glDeleteTextures(1, intArrayOf(it.tex), 0); GLES30.glDeleteFramebuffers(1, intArrayOf(it.fbo), 0); full[i] = null }
        w = vw; h = vh; frames = 0; output = 0; steady.reset()
    }
    private fun pass(t: Target) { GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, t.fbo); GLES30.glViewport(0, 0, t.w, t.h) }
    private fun tex(p: Program, name: String, unit: Int, t: Int) { GLES30.glActiveTexture(GLES30.GL_TEXTURE0 + unit); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, t); GLES30.glUniform1i(p.u(name), unit) }
    private fun oes(p: Program, source: FrameSource) {
        GLES30.glActiveTexture(GLES30.GL_TEXTURE0); GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, source.texture); GLES30.glUniform1i(p.u("tex"), 0)
        GLES30.glUniformMatrix4fv(p.u("stm"), 1, false, exact, 0)
    }
    private fun draw(p: Program) {
        val at = GLES30.glGetAttribLocation(p.id, "pos"); GLES30.glEnableVertexAttribArray(at); GLES30.glVertexAttribPointer(at, 2, GLES30.GL_FLOAT, false, 0, quad)
        GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4)
    }
    private companion object { const val FIELD_W = 32; const val FIELD_H = 18; const val LOCAL = 0.5f }
}
