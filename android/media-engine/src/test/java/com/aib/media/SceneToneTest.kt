package com.aib.media

import java.nio.ByteBuffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SceneToneTest {
    private val n = 32 * 18

    /** 32 x 18 grey ramp from [from] to [to] (0..1). */
    private fun ramp(from: Float, to: Float): ByteBuffer {
        val b = ByteBuffer.allocate(n * 4)
        for (i in 0 until n) { val v = ((from + (to - from) * i / (n - 1)) * 255).toInt().toByte(); b.put(v).put(v).put(v).put(255.toByte()) }
        return b
    }

    @Test fun startsNeutral() {
        val t = SceneTone()
        assertEquals(0f, t.lo, 0f); assertEquals(1f, t.hi, 0f); assertEquals(1f, t.gamma, 0f)
    }

    @Test fun firstFrameSnapsToTheScene() {
        val t = SceneTone(); t.update(ramp(0.2f, 0.8f), n, 1000)
        assertEquals(0.12f, t.lo, 0.001f)  // 90 % of the 2nd percentile is 0.19: the black point stops at 0.12
        assertEquals(0.79f, t.hi, 0.02f)   // the 98th percentile
        assertEquals(1.1f, t.gamma, 0.02f) // mid-grey scene: ln(.45) / ln(.57), at most 1.1
    }

    /** snow, sky, a white room: bright, not dull. It used to get its darkest tone as black and a gamma of 1.25 (a third darker). */
    @Test fun aBrightSceneStaysBright() {
        val t = SceneTone(); t.update(ramp(0.5f, 0.92f), n, 1000)
        val mean = 0.71f; val x = Math.pow(((mean - t.lo) / (t.hi - t.lo)).toDouble(), t.gamma.toDouble())
        assertTrue("$x from ${t.lo}..${t.hi} gamma ${t.gamma}", x > 0.68)
    }

    @Test fun sceneCutAppliesAtOnce() {
        val t = SceneTone(); t.update(ramp(0.05f, 0.3f), n, 1000)
        t.update(ramp(0.6f, 0.95f), n, 1010) // 10 ms later: a cut, not a slow fade
        assertEquals(0.12f, t.lo, 0.001f); assertEquals(0.94f, t.hi, 0.03f)
    }

    @Test fun smallChangesInsideASceneAreIgnoredAndBigOnesFollowSlowly() {
        val t = SceneTone(); t.update(ramp(0.05f, 0.65f), n, 1000)
        val lo = t.lo; val hi = t.hi
        t.update(ramp(0.055f, 0.655f), n, 1033) // sensor-noise level: inside the dead zone
        assertEquals(lo, t.lo, 0f); assertEquals(hi, t.hi, 0f)
        t.update(ramp(0.13f, 0.75f), n, 1066) // a real change, same scene (histograms alike): moves part of the way in ~33 ms
        assertTrue("${t.lo}", t.lo > lo && t.lo < 0.1f)
    }

    @Test fun resetGoesBackToNeutral() {
        val t = SceneTone(); t.update(ramp(0.2f, 0.8f), n, 1000); t.reset()
        assertEquals(0f, t.lo, 0f); assertEquals(1f, t.hi, 0f)
    }
}
