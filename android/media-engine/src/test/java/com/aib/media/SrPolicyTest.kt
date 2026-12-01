package com.aib.media

import com.aib.media.SrPolicy.State
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SrPolicyTest {
    private val sizes = SrPolicy.SIZES
    private fun idle() = sizes.map { State.IDLE }
    private fun pick(w: Float, h: Float, st: List<String> = idle()) = SrPolicy.pick(sizes, st, w, h)

    @Test fun eachSourceClassGetsItsOwnModel() {
        assertEquals(0, pick(640f, 360f))
        assertEquals(1, pick(854f, 480f))
        assertEquals(2, pick(960f, 540f))
        assertEquals(3, pick(1174f, 660f))
        assertEquals(0, pick(426f, 240f)) // smaller sources use the smallest model
    }

    @Test fun highResolutionGoesToGpu() {
        assertEquals(-1, pick(1280f, 720f))
        assertEquals(-1, pick(1920f, 1080f))
        assertEquals(-1, pick(1200f, 681f))
    }

    @Test fun slightlyTooBigUsesLargestIfShrinkIsAtMost15Percent() {
        assertEquals(3, pick(1280f, 680f)) // 1174/1280 = 0.917
        assertEquals(-1, pick(1400f, 670f)) // 1174/1400 = 0.84 < 0.85
    }

    @Test fun slowOrFailedSizesAreSkipped() {
        val st = listOf(State.SLOW, State.IDLE, State.FAILED, State.IDLE)
        assertEquals(1, pick(640f, 360f, st)) // 360p model slow -> the 480p model takes the 360p picture
        assertEquals(3, pick(960f, 540f, st))
        assertEquals(-1, pick(640f, 360f, sizes.map { State.SLOW }))
    }

    @Test fun fitRectKeepsAspect() {
        val r = SrPolicy.fitRect(2560, 1440, 4f / 3f)
        assertEquals(1440f, r[3], 0.01f); assertEquals(1920f, r[2], 0.01f); assertEquals(320f, r[0], 0.01f); assertEquals(0f, r[1], 0.01f)
        val w = SrPolicy.fitRect(640, 360, 2.39f)
        assertEquals(640f, w[2], 0.01f); assertEquals(640f / 2.39f, w[3], 0.01f)
    }

    @Test fun fpsMeterFollowsFrameInterval() {
        val m = SrPolicy.FpsMeter(); var t = 0L
        repeat(200) { t += 41_666_667L; m.frame(t) }
        assertEquals(24.0, m.fps, 0.1)
        m.frame(t + 500_000_000L) // a 500 ms pause is ignored
        assertEquals(24.0, m.fps, 0.1)
    }

    @Test fun gateKeepsAModelWithinBudget() {
        val g = SrPolicy.BudgetGate(); var t = 0L
        repeat(500) { t += 41_666_667L; assertFalse(g.feed(45.0, 41.7, t)) } // 45 < 41.7 * 1.15 = 47.96
    }

    @Test fun gateDropsAModelOverBudgetForOneSecond() {
        val g = SrPolicy.BudgetGate(); var t = 0L; var dropped = -1
        for (i in 0 until 100) { t += 41_666_667L; if (g.feed(60.0, 41.7, t)) { dropped = i; break } }
        assertTrue("dropped after about 1 s + 6 frames, was $dropped", dropped in 28..35)
    }

    @Test fun gateDropsAtOnceWhenFarOverBudget() {
        val g = SrPolicy.BudgetGate(); var t = 0L; var dropped = -1
        for (i in 0 until 100) { t += 41_666_667L; if (g.feed(200.0, 41.7, t)) { dropped = i; break } }
        assertEquals(6, dropped) // the 6th frame over budget starts the clock, the next one (over 4x the budget) drops it
    }

    @Test fun statusLines() {
        assertEquals("640×360  AI مطفأ", SrPolicy.statusText(640, 360, false, null, null, "", false, 0.0))
        assertEquals("1920×1080  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1920, 1080, true, null, null, "", false, 0.0))
        assertEquals("640×360  العصبي أبطأ من الفيديو على هذا الحجم → تحسين GPU", SrPolicy.statusText(640, 360, true, null, null, "", true, 0.0))
        assertEquals("✨ 640×360 → 1440p عصبي (NPU 8bit 640×360)  25ms", SrPolicy.statusText(640, 360, true, 640 to 360, State.READY, "NPU 8bit", false, 25.4))
        assertEquals("640×360  تجهيز النموذج العصبي 640×360…", SrPolicy.statusText(640, 360, true, 640 to 360, State.LOADING, "", false, 0.0))
    }

    @Test fun backendLabelsMatchTheStatusLine() {
        assertEquals("NPU 8bit", Npu.Backend.ofTag("npu-w8a8")?.label)
        assertEquals("NPU", Npu.Backend.ofTag("npu-a16w8")?.label)
        assertEquals("NPU fp16", Npu.Backend.ofTag("npu")?.label)
        assertEquals(null, Npu.Backend.ofTag(""))
    }
}
