package com.aib.media

import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min

/**
 * What the player does to every picture after upscaling, set by the person in the browser's settings.
 * [denoise] 0..0.6 (0 = off): edge-preserving denoise / deblock. [tone]: dynamic per-scene tone (the idea behind HDR10+).
 * The default changes nothing, so SR Bench and every other user of the engine see the pictures as before.
 */
data class Finish(val denoise: Float = 0f, val tone: Boolean = false)

/**
 * Dynamic per-scene tone: black point, white point and gamma follow every scene. Moved from the in-page engine
 * (engine.js analyseTone) with the same numbers: a scene cut is found from the brightness histogram and the new values apply
 * at once; inside a scene they follow in about 150 ms but ignore tiny changes, so the picture never pumps or flickers.
 * Pure Kotlin (no GL), so it is unit-tested. One instance per video; call from one thread.
 */
class SceneTone {
    var lo = 0f; private set
    var hi = 1f; private set
    var gamma = 1f; private set
    /** Fixed: contrast curve strength and saturation, as in the page. */
    val contrast = 0.22f
    val saturation = 1.1f

    private var hist: FloatArray? = null
    private var seen = false
    private var lastMs = 0L

    /** Back to the neutral start (a new video or a new size). */
    fun reset() { lo = 0f; hi = 1f; gamma = 1f; hist = null; seen = false; lastMs = 0L }

    /**
     * @param rgba a small RGBA picture (the player gives 32 x 18), @param count how many pixels, @param nowMs a clock in ms
     */
    fun update(rgba: java.nio.ByteBuffer, count: Int, nowMs: Long) {
        val ls = FloatArray(count); val h = FloatArray(8)
        for (i in 0 until count) {
            val o = i * 4
            val l = (0.299f * (rgba.get(o).toInt() and 255) + 0.587f * (rgba.get(o + 1).toInt() and 255) + 0.114f * (rgba.get(o + 2).toInt() and 255)) / 255f
            ls[i] = l; h[min(7, (l * 8).toInt())]++
        }
        ls.sort()
        for (i in 0 until 8) h[i] /= count
        val tLo = ls[(count * 0.02f).toInt()]; val tHi = ls[(count * 0.98f).toInt()]
        val mean = ls.sum() / count
        // a scene that is bright all over (snow, sky, a white room) has no black in it: taking its darkest tone for black and pulling its
        // middle down to 0.45 made it a third darker
        val newLo = min(tLo * 0.9f, MAX_LO); val newHi = max(tHi, tLo + 0.2f)
        val mid = min(0.9f, max(0.1f, (mean - newLo) / max(newHi - newLo, 0.05f)))
        val tGamma = min(MAX_GAMMA, max(0.8f, (ln(0.45) / ln(mid.toDouble())).toFloat()))
        var diff = 0f
        hist?.let { p -> for (i in 0 until 8) diff += abs(h[i] - p[i]) }
        hist = h
        val dt = min(500L, if (lastMs == 0L) 0L else nowMs - lastMs); lastMs = nowMs
        val cut = !seen || diff > 0.45f; seen = true
        val k = if (cut) 1f else (1 - exp(-dt / 150.0)).toFloat()
        val dead = if (cut) 0f else 0.008f // noise-level changes inside a scene are ignored
        if (abs(newLo - lo) > dead) lo += (newLo - lo) * k
        if (abs(newHi - hi) > dead) hi += (newHi - hi) * k
        if (abs(tGamma - gamma) > dead) gamma += (tGamma - gamma) * k
    }

    private companion object {
        /** The black point rises to here at most, and the gamma darkens the middle by this much at most. */
        const val MAX_LO = 0.12f; const val MAX_GAMMA = 1.1f
    }
}
