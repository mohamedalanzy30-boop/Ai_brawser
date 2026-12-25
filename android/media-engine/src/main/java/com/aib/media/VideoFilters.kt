package com.aib.media

import java.nio.ByteBuffer
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min

/**
 * The player's picture filters without AI, for the films no model draws (above 360p, or AI switched off). They never run on a frame the
 * NPU made: it is already cleaned and scaled. What the player had before (bicubic upscaling, sharpening, denoise, scene tone) is not here.
 * The default is none: SR Bench and every other user of the engine see the pictures as before.
 */
data class Filters(
    /** colour at the full size of the picture (4:2:0 films) */ val chroma: Boolean = false,
    /** smooth gradients on the 8-bit surface: the 10-bit surface's deband and dither, with the dither of 8 bits */ val deband: Boolean = false,
    /** two woven fields taken apart, only while a film shows them */ val deinterlace: Boolean = false,
    /** the light of a scene kept steady, only while it flickers */ val deflicker: Boolean = false,
    /** contrast per part of the picture (CLAHE) */ val local: Boolean = false,
    /** haze and fog taken off (dark channel) */ val dehaze: Boolean = false,
    /** film grain */ val grain: Boolean = false,
    /** denoise from the frames before, along the motion: takes the place of the denoise inside one frame */ val fusion: Boolean = false,
    /** a picture in between every two (24 -> 48) */ val smooth: Boolean = false,
    /** shaking of a hand-held camera */ val steady: Boolean = false,
) {
    val motion get() = fusion || smooth || steady
    val maps get() = local || dehaze
    /** the film has to go through [FilterStage] first; [deband] and [grain] are part of the last shader */
    val stage get() = chroma || deinterlace || deflicker || maps || motion
    val any get() = stage || deband || grain
    /** What is left when the phone cannot keep up: 0 all, 1 without the motion filters, 2 only what costs one shader, 3 none. */
    fun at(level: Int) = when {
        level <= 0 -> this
        level == 1 -> copy(fusion = false, smooth = false, steady = false)
        level == 2 -> Filters(deband = deband, grain = grain)
        else -> Filters()
    }
    /** for the log and the film's line in the phone report */
    override fun toString() = listOf("chroma" to chroma, "deband" to deband, "deinterlace" to deinterlace, "deflicker" to deflicker, "local" to local,
        "dehaze" to dehaze, "grain" to grain, "fusion" to fusion, "smooth" to smooth, "steady" to steady).filter { it.second }.joinToString("+") { it.first }.ifEmpty { "none" }

    companion object {
        /** Larger frames (4K) go to the screen as they are, and the motion filters stop at 1080p: more pixels than the phone's screen has. */
        const val MAX_PIXELS = 2560 * 1440
        const val MAX_MOTION_PIXELS = 1920 * 1088
        /** A film of more frames than this per second is smooth already. */
        const val SMOOTH_MAX_FPS = 32.0
        fun levelFor(w: Int, h: Int) = when { w * h > MAX_PIXELS -> 2; w * h > MAX_MOTION_PIXELS -> 1; else -> 0 }
    }
}

/** The small picture of a frame ([FilterShaders.PROBE]): RGBA8, rows as GL gives them. */
internal object Probe { const val W = 128; const val H = 72; const val N = W * H }

/** Scene cuts from the brightness histogram, as [SceneTone] finds them. */
internal class CutFinder {
    private val now = FloatArray(16); private var last = FloatArray(16); private var seen = false
    fun cut(px: ByteBuffer): Boolean {
        now.fill(0f); for (i in 0 until Probe.N) now[luma(px, i).toInt() shr 4] += 1f / Probe.N
        var d = 0f; for (i in now.indices) d += abs(now[i] - last[i])
        now.copyInto(last); val first = !seen; seen = true
        return first || d > 0.6f
    }
}
internal fun luma(px: ByteBuffer, i: Int): Float { val o = i * 4; return 0.2126f * (px.get(o).toInt() and 255) + 0.7152f * (px.get(o + 1).toInt() and 255) + 0.0722f * (px.get(o + 2).toInt() and 255) }

/**
 * Light that flickers from frame to frame (lamps filmed at another rate, old films): the brightness of the last [N] frames goes up and
 * down again and again around a line. The gain takes the newest frame to that line. A fade, a pan or a flash is not a flicker: it does not
 * turn around at least [TURNS] times, or it is larger than [MAX] and starts the count again.
 */
internal class Deflicker {
    private val v = DoubleArray(N); private var n = 0
    private var trust = 0.0
    /** The frame's mean brightness (0..255) -> what its colours are multiplied by. */
    fun gain(mean: Float): Float {
        val x = ln(max(mean, 1f).toDouble())
        if (n > 0 && abs(x - v[n - 1]) > MAX) { n = 0; trust = 0.0 }
        if (n == N) { System.arraycopy(v, 1, v, 0, N - 1); n-- }
        v[n++] = x
        if (n < N / 2) return 1f
        var sx = 0.0; var sy = 0.0; var sxx = 0.0; var sxy = 0.0
        for (i in 0 until n) { sx += i; sy += v[i]; sxx += i.toDouble() * i; sxy += i * v[i] }
        val b = (n * sxy - sx * sy) / (n * sxx - sx * sx); val a = (sy - b * sx) / n
        var turns = 0; var size = 0.0
        for (i in 0 until n) size += abs(v[i] - a - b * i) / n
        for (i in 2 until n) { val d1 = v[i - 1] - v[i - 2]; val d2 = v[i] - v[i - 1]; if (d1 * d2 < 0 && min(abs(d1), abs(d2)) > MIN) turns++ }
        val want = if (size > MIN && turns * N >= TURNS * n) 1.0 else 0.0
        trust += (want - trust) * 0.25
        return exp((a + b * (n - 1) - x) * trust).toFloat().coerceIn(0.8f, 1.25f)
    }
    private companion object { const val N = 16; const val TURNS = 4; const val MIN = 0.006; const val MAX = 0.25 }
}

/**
 * An interlaced film: its two fields show two moments, so what moves is combed. Alpha of the probe counts combed points; a still picture
 * with fine stripes has them too, so only cells that changed since the last frame count, and it takes several such frames either way.
 */
internal class CombFinder {
    private val last = FloatArray(Probe.N); private var seen = false; private var score = 0
    val interlaced get() = score >= ON
    fun update(px: ByteBuffer) {
        var moved = 0; var combed = 0f
        for (i in 0 until Probe.N) {
            val l = luma(px, i)
            if (seen && abs(l - last[i]) > 3f) { moved++; combed += (px.get(i * 4 + 3).toInt() and 255) / 255f }
            last[i] = l
        }
        seen = true
        if (moved < Probe.N / 100) return // nothing moves: nothing to learn, and nothing to take apart
        score = if (combed / moved > SHARE) min(score + 1, TOP) else max(score - 1, 0)
    }
    private companion object { const val SHARE = 0.03f; const val ON = 6; const val TOP = 24 }
}

/**
 * Haze and local contrast from the probe's 128 x 72 cells. Haze (dark channel prior): clear air leaves some channel dark in every small
 * area; what is there instead is the haze's own light, so its share tells how much of the scene still gets through (t). t follows the
 * picture's edges as a straight line of the brightness per cell (fast guided filter): [air] holds the two numbers. Contrast (CLAHE):
 * [curves] holds, for 8 x 8 tiles, the limited cumulative histogram at 33 brightnesses. Both ease from scene to scene, no memory is
 * allocated per frame.
 */
internal class PictureMaps {
    val air = FloatArray(Probe.N * 2)
    val light = FloatArray(3) { 1f }
    val curves = FloatArray(TILES * TILES * LEVELS)
    private val r = Array(3) { FloatArray(Probe.N) }; private val y = FloatArray(Probe.N)
    private val dark = FloatArray(Probe.N); private val t = FloatArray(Probe.N); private val tmp = FloatArray(Probe.N); private val sum = DoubleArray((Probe.W + 1) * (Probe.H + 1))
    private val mg = FloatArray(Probe.N); private val mt = FloatArray(Probe.N); private val a = FloatArray(Probe.N); private val b = FloatArray(Probe.N)
    private val bins = IntArray(256); private val hist = FloatArray(LEVELS - 1); private var seen = false

    fun update(px: ByteBuffer, haze: Boolean, local: Boolean, cut: Boolean) {
        val ease = if (cut || !seen) 1f else 0.2f; seen = true
        for (i in 0 until Probe.N) for (c in 0..2) r[c][i] = (px.get(i * 4 + c).toInt() and 255) / 255f
        if (haze) haze(ease)
        if (local) {
            for (i in 0 until Probe.N) {
                val s = if (haze) (air[2 * i] * (r[0][i] + r[1][i] + r[2][i]) / 3 + air[2 * i + 1]).coerceIn(MIN_T, 1f) else 1f
                fun c(k: Int) = if (haze) ((r[k][i] - light[k]) / s + light[k]).coerceIn(0f, 1f) else r[k][i]
                y[i] = 0.2126f * c(0) + 0.7152f * c(1) + 0.0722f * c(2)
            }
            contrast(ease)
        }
    }

    private fun haze(ease: Float) {
        for (i in 0 until Probe.N) tmp[i] = min(r[0][i], min(r[1][i], r[2][i]))
        least(tmp, dark)
        // the haze's own light: the mean colour of the 0.5 % haziest cells
        bins.fill(0); for (d in dark) bins[(d * 255).toInt()]++
        var from = 255; var n = bins[255]; while (n < Probe.N / 200 && from > 0) n += bins[--from]
        for (c in 0..2) { var s = 0f; var k = 0; for (i in 0 until Probe.N) if ((dark[i] * 255).toInt() >= from) { s += r[c][i]; k++ }; light[c] += (max(s / max(k, 1), 0.1f) - light[c]) * ease }
        for (i in 0 until Probe.N) tmp[i] = min(r[0][i] / light[0], min(r[1][i] / light[1], r[2][i] / light[2]))
        least(tmp, t)
        // in haze even the clearest tenth of the picture has it; in clear air that tenth is dark, and pale things (skin, walls, snow) stay
        bins.fill(0); for (v in t) bins[(min(v, 1f) * 255).toInt()]++
        var at = 0; n = bins[0]; while (n < Probe.N / 10) n += bins[++at]
        val much = ((at / 255f - 0.12f) / 0.13f).coerceIn(0f, 1f)
        for (i in 0 until Probe.N) { t[i] = 1 - KEEP * much * min(t[i], 1f); y[i] = (r[0][i] + r[1][i] + r[2][i]) / 3 }
        blur(y, mg); blur(t, mt)
        for (i in 0 until Probe.N) tmp[i] = y[i] * t[i]; blur(tmp, a)
        for (i in 0 until Probe.N) tmp[i] = y[i] * y[i]; blur(tmp, b)
        for (i in 0 until Probe.N) { val k = (a[i] - mg[i] * mt[i]) / (b[i] - mg[i] * mg[i] + 1e-3f); a[i] = k; b[i] = mt[i] - k * mg[i] }
        blur(a, mg); blur(b, mt)
        for (i in 0 until Probe.N) { air[2 * i] += (mg[i] - air[2 * i]) * ease; air[2 * i + 1] += (mt[i] - air[2 * i + 1]) * ease }
    }
    /** the smallest value within one cell around */
    private fun least(from: FloatArray, to: FloatArray) {
        for (j in 0 until Probe.H) for (i in 0 until Probe.W) {
            var m = 1f
            for (q in max(j - 1, 0)..min(j + 1, Probe.H - 1)) for (p in max(i - 1, 0)..min(i + 1, Probe.W - 1)) m = min(m, from[q * Probe.W + p])
            to[j * Probe.W + i] = m
        }
    }
    /** mean of the 9 x 9 cells around (summed-area table) */
    private fun blur(from: FloatArray, to: FloatArray) {
        val w = Probe.W + 1
        for (j in 0 until Probe.H) { var row = 0.0; for (i in 0 until Probe.W) { row += from[j * Probe.W + i]; sum[(j + 1) * w + i + 1] = sum[j * w + i + 1] + row } }
        for (j in 0 until Probe.H) for (i in 0 until Probe.W) {
            val x0 = max(i - R, 0); val x1 = min(i + R + 1, Probe.W); val y0 = max(j - R, 0); val y1 = min(j + R + 1, Probe.H)
            to[j * Probe.W + i] = ((sum[y1 * w + x1] - sum[y0 * w + x1] - sum[y1 * w + x0] + sum[y0 * w + x0]) / ((x1 - x0) * (y1 - y0))).toFloat()
        }
    }
    private fun contrast(ease: Float) {
        val tw = Probe.W / TILES; val th = Probe.H / TILES; val limit = CLIP / (LEVELS - 1)
        for (ty in 0 until TILES) for (tx in 0 until TILES) {
            hist.fill(0f)
            for (j in ty * th until (ty + 1) * th) for (i in tx * tw until (tx + 1) * tw) hist[min((y[j * Probe.W + i] * (LEVELS - 1)).toInt(), LEVELS - 2)] += 1f / (tw * th)
            var over = 0f; for (h in hist) over += max(h - limit, 0f)
            var c = 0f
            for (k in 0 until LEVELS) {
                if (k > 0) c += min(hist[k - 1], limit) + over / (LEVELS - 1)
                val at = (k * TILES + ty) * TILES + tx; curves[at] += (c - curves[at]) * ease
            }
        }
    }
    companion object {
        const val TILES = 8; const val LEVELS = 33
        private const val R = 4; private const val CLIP = 2.5f; private const val KEEP = 0.85f; private const val MIN_T = 0.35f
    }
}

/**
 * The camera's own way through a scene, without its shaking: the motion of most blocks added up is where the picture went, a slow
 * follower of that is where it should have gone. The difference moves the picture, within the [MARGIN] the zoom of [ZOOM] leaves at its
 * edges, so a pan runs on as it is (at most that far behind).
 */
internal class Steady {
    private var x = 0.0; private var y = 0.0; private var sx = 0.0; private var sy = 0.0
    var dx = 0f; private set
    var dy = 0f; private set
    private var xs = FloatArray(0); private var ys = FloatArray(0)
    fun reset() { x = 0.0; y = 0.0; sx = 0.0; sy = 0.0; dx = 0f; dy = 0f }
    /** [field]: x, y, mismatch, 1 per block; [n] blocks. */
    fun update(field: java.nio.FloatBuffer, n: Int) {
        if (xs.size != n) { xs = FloatArray(n); ys = FloatArray(n) }
        var miss = 0f; for (i in 0 until n) { xs[i] = field.get(4 * i); ys[i] = field.get(4 * i + 1); miss += field.get(4 * i + 2) / n }
        if (miss > CUT) { reset(); return }
        xs.sort(); ys.sort(); x += xs[n / 2]; y += ys[n / 2]
        sx = (sx + (x - sx) * FOLLOW).coerceIn(x - MARGIN, x + MARGIN); sy = (sy + (y - sy) * FOLLOW).coerceIn(y - MARGIN, y + MARGIN)
        dx = (sx - x).toFloat(); dy = (sy - y).toFloat()
    }
    companion object { const val MARGIN = 0.04; const val ZOOM = 1f / (1 - 2 * 0.04f); private const val FOLLOW = 0.08; private const val CUT = 0.03f }
}
