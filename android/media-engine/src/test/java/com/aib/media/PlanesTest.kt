package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder

class PlanesTest {
    /** The table both the CPU and the GPU follow = the conversion of before, applied to what the removed DequantizeLinear computed. */
    @Test fun sameAsTheFloatPath() {
        for ((scale, zero) in listOf(0.006354895886033773f to 38, 1f / 255f to 0, 0.0041f to 128)) for (q in 0..255) {
            val f = (q - zero).toFloat() * scale // ONNX DequantizeLinear
            assertEquals("q $q, zero $zero", (f * 255f + 0.5f).toInt().coerceIn(0, 255), Enhancer.Planes.pixel(q, scale, zero))
        }
    }

    /** Every 0..255 of each colour reaches the model as it is, in its own plane, whichever core and byte order wrote it; alpha does not. */
    @Test fun aFrameGoesInAsItsOwnNumbers() {
        val n = 256; val r = { i: Int -> i }; val g = { i: Int -> 255 - i }; val b = { i: Int -> (i * 7 + 13) and 255 }
        for (order in listOf(ByteOrder.LITTLE_ENDIAN, ByteOrder.BIG_ENDIAN)) {
            val frame = ByteBuffer.allocate(4 * n).order(order)
            for (i in 0 until n) frame.put(r(i).toByte()).put(g(i).toByte()).put(b(i).toByte()).put(-1)
            frame.rewind(); val px = IntArray(n).also { frame.asIntBuffer().get(it) }; val out = ByteArray(3 * n)
            for ((lo, hi) in listOf(100 to n, 0 to 100)) Enhancer.Planes.split(px, out, n, lo, hi, order == ByteOrder.LITTLE_ENDIAN)
            for (i in 0 until n) assertEquals("$order pixel $i", listOf(r(i), g(i), b(i)), (0..2).map { out[it * n + i].toInt() and 255 })
        }
    }

    /** x4v3's encoding (the app's model until 0.2.166) reaches below 0 and above 1 (-0.24 to 1.38): both ends are cut, and the values only go up. */
    @Test fun anEncodingWiderThanThePicture() {
        val s = 0.006354895886033773f; val z = 38
        assertEquals(0, Enhancer.Planes.pixel(0, s, z))
        assertEquals(0, Enhancer.Planes.pixel(z, s, z))
        assertEquals(255, Enhancer.Planes.pixel(255, s, z))
        assertTrue((0..254).all { Enhancer.Planes.pixel(it, s, z) <= Enhancer.Planes.pixel(it + 1, s, z) })
    }
}
