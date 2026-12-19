package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PlanesTest {
    /** The table both the CPU and the GPU follow = the conversion of before, applied to what the removed DequantizeLinear computed. */
    @Test fun sameAsTheFloatPath() {
        for ((scale, zero) in listOf(0.006354895886033773f to 38, 1f / 255f to 0, 0.0041f to 128)) for (q in 0..255) {
            val f = (q - zero).toFloat() * scale // ONNX DequantizeLinear
            assertEquals("q $q, zero $zero", (f * 255f + 0.5f).toInt().coerceIn(0, 255), Enhancer.Planes.pixel(q, scale, zero))
        }
    }

    /** The shipped model's encoding reaches below 0 and above 1 (-0.24 to 1.38): both ends are cut, and the values only go up. */
    @Test fun shippedEncoding() {
        val s = 0.006354895886033773f; val z = 38
        assertEquals(0, Enhancer.Planes.pixel(0, s, z))
        assertEquals(0, Enhancer.Planes.pixel(z, s, z))
        assertEquals(255, Enhancer.Planes.pixel(255, s, z))
        assertTrue((0..254).all { Enhancer.Planes.pixel(it, s, z) <= Enhancer.Planes.pixel(it + 1, s, z) })
    }
}
