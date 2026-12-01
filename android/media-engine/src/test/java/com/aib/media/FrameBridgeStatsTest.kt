package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FrameBridgeStatsTest {
    private fun frame(id: Int, c: Double, t: Double?, n: Double?, d: Double?) = FrameBridgeStats.Frame(id, c, t, n, d, (c + (t ?: 0.0) + (n ?: 0.0) + (d ?: 0.0)) + 2)

    @Test fun clockOffsetPicksShortestRoundTrip() {
        // native clock = page clock + 1000 ms; second sample has the shortest round trip
        val s = FrameBridgeStats.clockOffset(listOf(doubleArrayOf(0.0, 1006.0, 10.0), doubleArrayOf(20.0, 1021.0, 22.0), doubleArrayOf(30.0, 1040.0, 50.0)))!!
        assertEquals(1000.0, s.offsetMs, 1e-9)
        assertEquals(2.0, s.rttMs, 1e-9)
        assertEquals(3.0, FrameBridgeStats.oneWayMs(100.0, 1103.0, s), 1e-9)
        assertEquals(0.0, FrameBridgeStats.oneWayMs(100.0, 1090.0, s), 1e-9) // clock error never gives a negative time
        assertNull(FrameBridgeStats.clockOffset(emptyList()))
        assertNull(FrameBridgeStats.clockOffset(listOf(doubleArrayOf(5.0, 1.0, 4.0)))) // receive before send: rejected
    }

    @Test fun fpsAndLag() {
        val t = (0 until 20).map { it / 24.0 } + listOf(5.0) // one seek jump is ignored
        assertEquals(24.0, FrameBridgeStats.fpsFromMediaTimes(t)!!, 1e-6)
        assertNull(FrameBridgeStats.fpsFromMediaTimes(listOf(1.0)))
        assertEquals(1.5, FrameBridgeStats.lagFrames(0.0625, 24.0), 1e-9)
    }

    @Test fun passWithinBudgetAndLag() {
        val s = FrameBridgeStats(warmupFrames = 2)
        repeat(2) { s.add(frame(it, 100.0, 100.0, 100.0, 100.0)) } // warm-up
        for (i in 2 until 12) { s.add(frame(i, 5.0, 3.0, 25.0, 2.0)); s.setLag(i, 1.0 / 24, 24.0) }
        assertEquals(10, s.measured)
        assertEquals(35.0, s.sum(true)!!.avg, 1e-9)
        val (v, _) = s.verdict()
        assertEquals(FrameBridgeStats.Verdict.PASS, v)
        val r = s.report(listOf("frame bridge"), mapOf("transfer" to "transfer (ArrayBuffer)"))
        assertTrue(r, r.contains("capture: avg 5.0 ms, worst 5.0 ms"))
        assertTrue(r, r.contains("transfer (ArrayBuffer): avg 3.0 ms"))
        assertTrue(r, r.contains("sum capture+transfer+neural+display: avg 35.0 ms"))
        assertTrue(r, r.contains("picture behind audio: avg 1.0 frames"))
        assertTrue(r, r.contains("budget 24 fps: 41.7 ms + 15% = 47.9 ms"))
        assertTrue(r, r.contains("verdict: PASS"))
    }

    @Test fun failOnSumOrLag() {
        val a = FrameBridgeStats(warmupFrames = 0)
        for (i in 0 until 10) { a.add(frame(i, 10.0, 10.0, 25.0, 5.0)); a.setLag(i, 0.0, 24.0) }
        assertEquals(FrameBridgeStats.Verdict.FAIL, a.verdict().first) // 50 ms > 47.9
        val b = FrameBridgeStats(warmupFrames = 0)
        for (i in 0 until 10) { b.add(frame(i, 2.0, 2.0, 20.0, 2.0)); b.setLag(i, 3.0 / 24, 24.0) }
        val (v, why) = b.verdict()
        assertEquals(FrameBridgeStats.Verdict.FAIL, v)
        assertTrue(why, why.contains("3.0 frames behind audio"))
    }

    @Test fun neuralNotAvailableIsIncompleteWithEstimate() {
        val s = FrameBridgeStats(warmupFrames = 0)
        for (i in 0 until 10) { s.add(frame(i, 6.0, 4.0, null, 2.0)); s.setLag(i, 0.5 / 24, 24.0) }
        val (v, why) = s.verdict()
        assertEquals(FrameBridgeStats.Verdict.INCOMPLETE, v)
        assertTrue(why, why.contains("neural"))
        val r = s.report(emptyList(), neuralNa = "n/a (no NPU runtime)", knownNeuralMs = "SR Bench W8A8 360p" to 24.7)
        assertTrue(r, r.contains("neural: n/a (no NPU runtime)"))
        assertTrue(r, r.contains("sum capture+transfer+display (no neural): avg 12.0 ms"))
        assertTrue(r, r.contains("estimate with SR Bench W8A8 360p 24.7 ms: 36.7 ms average (NOT measured together)"))
        assertTrue(r, r.contains("verdict: INCOMPLETE"))
    }

    @Test fun bridgeAloneOverBudgetFailsEvenWithoutNeural() {
        val s = FrameBridgeStats(warmupFrames = 0)
        for (i in 0 until 5) s.add(frame(i, 30.0, 20.0, null, 5.0))
        assertEquals(FrameBridgeStats.Verdict.FAIL, s.verdict().first)
    }
}
