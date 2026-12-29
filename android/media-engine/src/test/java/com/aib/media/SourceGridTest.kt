package com.aib.media

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Where a decoder's picture sits in its buffer: the GPU path's texel grid, the model's input, whole-pixel viewports. */
class SourceGridTest {
    /** Android's GLConsumer / SurfaceTexture transform (computeTransformMatrix): crop, the texels left out, rotation, flip; column-major */
    private fun matrix(w: Int, h: Int, bufW: Int, bufH: Int, turned: Boolean = false, left: Int = 0, rgb: Boolean = false): FloatArray {
        val out = if (rgb) 0.5f else 1f
        var tx = 0f; var ty = 0f; var sx = 1f; var sy = 1f
        if (w < bufW) { tx = (left + out) / bufW; sx = (w - 2 * out) / bufW }
        if (h < bufH) { ty = out / bufH; sy = (h - 2 * out) / bufH }
        // texture point (x, y) = crop(flip(rotate(s, t)))
        fun at(s: Float, t: Float): Pair<Float, Float> { val (a, b) = if (turned) (1 - t) to s else s to t; return (a * sx + tx) to ((1 - b) * sy + ty) }
        val o = at(0f, 0f); val i = at(1f, 0f); val j = at(0f, 1f)
        return FloatArray(16).also { it[0] = i.first - o.first; it[1] = i.second - o.second; it[4] = j.first - o.first; it[5] = j.second - o.second; it[10] = 1f; it[12] = o.first; it[13] = o.second; it[15] = 1f }
    }
    private fun at(m: FloatArray, s: Float, t: Float) = floatArrayOf(m[0] * s + m[4] * t + m[12], m[1] * s + m[5] * t + m[13])

    @Test fun aPictureThatFillsItsBufferKeepsItsOwnGrid() {
        assertArrayEquals(floatArrayOf(1f / 640, 1f / 360), SrPolicy.texel(matrix(640, 360, 640, 360), 640, 360), 1e-9f)
        assertArrayEquals(floatArrayOf(1f / 1280, 1f / 720), SrPolicy.texel(matrix(1280, 720, 1280, 720), 1280, 720), 1e-9f)
    }

    @Test fun aLargerBufferGivesItsOwnTexels() {
        for ((w, h, bw, bh) in listOf(intArrayOf(640, 360, 640, 368), intArrayOf(854, 480, 896, 480), intArrayOf(854, 480, 864, 480), intArrayOf(1920, 1080, 1920, 1088),
            intArrayOf(1920, 1080, 2048, 1088), intArrayOf(426, 240, 432, 240), intArrayOf(3840, 2160, 3840, 2176), intArrayOf(640, 268, 640, 272)))
            for (rgb in listOf(false, true))
                assertArrayEquals("$w x $h in $bw x $bh", floatArrayOf(1f / bw, 1f / bh), SrPolicy.texel(matrix(w, h, bw, bh, rgb = rgb), w, h), 1e-8f)
        assertArrayEquals(floatArrayOf(1f / 704, 1f / 368), SrPolicy.texel(matrix(640, 360, 704, 368, left = 16), 640, 360), 1e-8f)
    }

    /** a phone film stored on its side: 1080x1920 on the screen, 1920x1088 in the buffer */
    @Test fun aTurnedFilmRunsItsHeightAlongTheBuffersWidth() {
        assertArrayEquals(floatArrayOf(1f / 1920, 1f / 1088), SrPolicy.texel(matrix(1920, 1080, 1920, 1088, turned = true), 1080, 1920), 1e-8f)
        assertArrayEquals(floatArrayOf(1f / 1280, 1f / 720), SrPolicy.texel(matrix(1280, 720, 1280, 720, turned = true), 720, 1280), 1e-8f)
    }

    @Test fun anUnknownTransformNeverBreaksTheShader() {
        assertTrue(SrPolicy.texel(FloatArray(16), 640, 360).all { it > 0f && it.isFinite() })
        assertTrue(SrPolicy.texel(matrix(640, 360, 640, 368), 0, 0).all { it > 0f && it.isFinite() })
    }

    /** the model's input pixels fall on the middle of the decoded ones: the first, the last and every one between */
    @Test fun theModelGetsTheDecodedPixels() {
        val m = FloatArray(16)
        for (turned in listOf(false, true)) {
            SrPolicy.exact(matrix(640, 360, 704, 368, turned = turned), if (turned) 360 else 640, if (turned) 640 else 360, m)
            val w = if (turned) 360 else 640; val h = if (turned) 640 else 360
            for ((i, j) in listOf(0 to 0, w - 1 to 0, 0 to h - 1, w - 1 to h - 1, w / 3 to h / 5)) {
                val p = at(m, (i + 0.5f) / w, (j + 0.5f) / h); val x = p[0] * 704; val y = p[1] * 368
                assertEquals("turned $turned x of $i,$j", 0.5f, x - Math.floor(x.toDouble()).toFloat(), 0.01f)
                assertEquals("turned $turned y of $i,$j", 0.5f, y - Math.floor(y.toDouble()).toFloat(), 0.01f)
                assertTrue(x > 0 && x < 640 && y > 0 && y < 360)
            }
        }
        val whole = matrix(640, 360, 640, 360); SrPolicy.exact(whole, 640, 360, m); assertArrayEquals(whole, m, 0f)
    }

    /** the picture drawn into the model's input fills the crop that is shown of its output: no undrawn row at the bottom or side */
    @Test fun wholePixelsLeaveNoDarkLine() {
        assertArrayEquals(intArrayOf(0, 46, 640, 268), SrPolicy.fitPixels(640, 360, 640f / 268))
        assertArrayEquals(intArrayOf(0, 46, 640, 267), SrPolicy.fitPixels(640, 360, 720f / 300)) // 266.67 rows: was drawn on 266, shown as 267.67
        assertArrayEquals(intArrayOf(0, 0, 640, 360), SrPolicy.fitPixels(640, 360, 16f / 9))
        assertArrayEquals(intArrayOf(80, 0, 480, 360), SrPolicy.fitPixels(640, 360, 4f / 3))
        assertArrayEquals(intArrayOf(0, 0, 0, 0), SrPolicy.fitPixels(0, 0, 1.5f)) // a surface not laid out yet
        for ((w, h) in listOf(640 to 360, 854 to 480, 2560 to 1440, 3088 to 1440, 1440 to 3088, 1 to 1)) for (a in 30..300) {
            val r = SrPolicy.fitPixels(w, h, a / 100f); val f = SrPolicy.fitRect(w, h, a / 100f)
            assertTrue(r[0] >= 0 && r[1] >= 0 && r[0] + r[2] <= w && r[1] + r[3] <= h)
            if (w > 1) assertTrue(Math.abs(r[2] - f[2]) <= 0.5f && Math.abs(r[3] - f[3]) <= 0.5f)
        }
    }
}
