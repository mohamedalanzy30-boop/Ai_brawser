package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class FilmStatsTest {
    @Test fun meanAndP95OfEachStage() {
        val s = FilmStats()
        // 100 neural frames at 24 fps (budget 41.7 ms): NPU 10..29.8 ms, the whole frame 30 ms except five at 60 ms
        for (i in 0 until 100) s.neuralFrame(2.0, 1.0, 10.0 + i * 0.2, 12.0, if (i < 95) 30.0 else 60.0, 1000.0 / 24, "640x360 NPU")
        assertEquals(19.9, s.npu.mean, 1e-9)
        assertEquals("95 of 100 NPU times are 28.8 ms or less", 28.8, s.npu.p95(), 1e-9)
        assertEquals(30.0, s.neural.p95(), 1e-9)
        assertEquals(60.0, s.neural.max, 1e-9)
        assertEquals("over 1000/24 + 15% = 47.9 ms: the five 60 ms frames", 5, s.over)
        val line = s.summary("640x360", 24.0)!!
        assertTrue(line, line.startsWith("640x360 @24.0fps, 100 frames: neural 100.0% (640x360 NPU), over budget 5.0%, heat 0 | neural ms mean/p95: read 2.0/2.0 in 1.0/1.0 NPU 19.9/28.8 out 12.0/12.0 frame 31.5/30.0"))
        assertTrue("no GPU frames, no GPU part: $line", !line.contains("GPU frame"))
    }

    @Test fun gpuFramesShareAndHeat() {
        val s = FilmStats()
        repeat(30) { s.neuralFrame(1.0, 1.0, 15.0, 10.0, 28.0, 33.3, "640x360 NPU") }
        repeat(70) { s.gpuFrame(4.0, 33.3) }
        s.heat(1); s.heat(3); s.heat(2)
        val line = s.summary("854x480", 30.0, "mode BEST")!!
        assertTrue(line, line.startsWith("854x480 @30.0fps, 100 frames: neural 30.0% (640x360 NPU), over budget 0.0%, heat 3, mode BEST |"))
        assertTrue(line, line.endsWith(" | GPU frame 4.0/4.0"))
    }

    @Test fun aRunUnderASecondIsNotKept() {
        val s = FilmStats()
        repeat(FilmStats.MIN_FRAMES - 1) { s.gpuFrame(5.0, 41.7) }
        assertNull(s.summary("640x360", 24.0))
        s.gpuFrame(5.0, 41.7)
        assertTrue(s.summary("640x360", 24.0)!!.contains("neural 0.0%"))
    }

    @Test fun oddTimesDoNotBreakTheNumbers() {
        val s = FilmStats.Series()
        s.add(Double.NaN); s.add(-3.0); s.add(1000.0) // a clock jump, a stall of a second
        assertEquals(3, s.n)
        assertEquals("the stall is past the last bucket: p95 is the largest time", 1000.0, s.p95(), 1e-9)
        assertEquals(0.0, FilmStats.Series().p95(), 0.0)
    }

    @Test fun theFileKeepsTheLast50Runs() {
        val dir = Files.createTempDirectory("films").toFile()
        try {
            val f = File(dir, "films.txt")
            for (i in 1..60) FilmStats.append(f, "run $i", at = 0L)
            val lines = f.readLines()
            assertEquals(FilmStats.KEEP, lines.size)
            assertTrue(lines.first(), lines.first().endsWith(" run 11"))
            assertTrue(lines.last(), lines.last().matches(Regex("\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2} run 60")))
            assertTrue("no temporary file left", !File(dir, "films.txt.tmp").exists())
        } finally { dir.deleteRecursively() }
    }
}
