package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SelfTestStatsTest {
    @Test fun gpuPathWithinBothBudgets() {
        val s = SelfTestStats(warmupFrames = 2, targetFrames = 10)
        repeat(2) { s.add("GPU", 100.0, true) } // warm-up, not counted
        repeat(10) { s.add("GPU", 5.0 + it, true) }
        assertTrue(s.done)
        val r = s.report(listOf("AI self-test"))
        assertTrue(r, r.contains("\npath: GPU\n"))
        assertTrue(r, r.contains("average 9.5 ms, worst 14.0 ms"))
        assertTrue(r, r.contains("within 24 fps budget (41.7 ms): yes, every frame"))
        assertTrue(r, r.contains("within 30 fps budget (33.3 ms): yes, every frame"))
        assertFalse(r, r.contains("model:"))
    }

    @Test fun unsettledFramesAreNotCounted() {
        val s = SelfTestStats(warmupFrames = 0, targetFrames = 3)
        repeat(50) { s.add("GPU", 3.0, false) }
        assertEquals(0, s.measured)
        repeat(3) { s.add("NPU 8bit", 30.0, true, "640x360") }
        val r = s.report(emptyList())
        assertTrue(r, r.startsWith("path: NPU 8bit\nmodel: 640x360\n"))
        assertTrue(r, r.contains("within 24 fps budget (41.7 ms): yes, every frame"))
        assertTrue(r, r.contains("within 30 fps budget (33.3 ms): yes, every frame"))
        assertTrue(r, r.contains("(not counted): 50"))
    }

    @Test fun budgetsVerdicts() {
        val s = SelfTestStats(warmupFrames = 0, targetFrames = 4)
        listOf(33.0, 33.0, 33.0, 50.0).forEach { s.add("NPU", it, true, "640x360") }
        val r = s.report(emptyList())
        assertTrue(r, r.contains("within 24 fps budget (41.7 ms): yes on average, 1 frames over"))
        assertTrue(r, r.contains("within 30 fps budget (33.3 ms): no, but within the player's +15% margin (38.3 ms)"))
    }

    @Test fun mainPathIsTheMostUsedAndChangesAreListed() {
        val s = SelfTestStats(warmupFrames = 0, targetFrames = 5)
        repeat(2) { s.add("NPU 8bit", 30.0, true, "640x360") }
        repeat(3) { s.add("GPU", 4.0, true) }
        val r = s.report(emptyList())
        assertTrue(r, r.startsWith("path: GPU\n"))
        assertTrue(r, r.contains("path changed during the test: NPU 8bit 2 frames, GPU 3 frames"))
    }

    @Test fun nothingMeasured() {
        assertTrue(SelfTestStats().report(listOf("x")).contains("path: none"))
    }
}
