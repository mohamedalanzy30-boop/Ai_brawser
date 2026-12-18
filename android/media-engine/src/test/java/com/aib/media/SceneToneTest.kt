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
        assertEquals(0.19f, t.lo, 0.02f)   // 90 % of the 2nd percentile
        assertEquals(0.79f, t.hi, 0.02f)   // the 98th percentile
        assertEquals(1.15f, t.gamma, 0.05f) // mid-grey scene: ln(.45) / ln(.5)
    }

    @Test fun sceneCutAppliesAtOnce() {
        val t = SceneTone(); t.update(ramp(0.05f, 0.3f), n, 1000)
        t.update(ramp(0.6f, 0.95f), n, 1010) // 10 ms later: a cut, not a slow fade
        assertEquals(0.55f, t.lo, 0.03f); assertEquals(0.94f, t.hi, 0.03f)
    }

    @Test fun smallChangesInsideASceneAreIgnoredAndBigOnesFollowSlowly() {
        val t = SceneTone(); t.update(ramp(0.2f, 0.8f), n, 1000)
        val lo = t.lo; val hi = t.hi
        t.update(ramp(0.205f, 0.805f), n, 1033) // sensor-noise level: inside the dead zone
        assertEquals(lo, t.lo, 0f); assertEquals(hi, t.hi, 0f)
        t.update(ramp(0.3f, 0.9f), n, 1066) // a real change, same scene (histograms alike): moves part of the way in ~33 ms
        assertTrue(t.lo > lo && t.lo < 0.28f)
    }

    @Test fun resetGoesBackToNeutral() {
        val t = SceneTone(); t.update(ramp(0.2f, 0.8f), n, 1000); t.reset()
        assertEquals(0f, t.lo, 0f); assertEquals(1f, t.hi, 0f)
    }
}
