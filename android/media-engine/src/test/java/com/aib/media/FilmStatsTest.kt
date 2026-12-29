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

    /** a film closing as the next one opens: each writes its line on its own thread */
    @Test fun runsEndingTogetherAreAllKept() {
        val dir = Files.createTempDirectory("films").toFile()
        try {
            val f = File(dir, "films.txt"); val failed = java.util.concurrent.atomic.AtomicReference<Throwable>()
            (0 until 5).map { t -> Thread { try { for (i in 0 until 10) FilmStats.append(f, "run $t.$i", at = 0L) } catch (e: Throwable) { failed.set(e) } }.apply { start() } }.forEach { it.join() }
            assertEquals(null, failed.get())
            assertEquals(50, f.readLines().map { it.substringAfterLast(' ') }.toSet().size)
        } finally { dir.deleteRecursively() }
    }

    @Test fun batteryFromTheBroadcastExtras() {
        assertEquals(FilmStats.Battery(83, false), FilmStats.Battery.of(83, 100, 0))
        assertEquals("level out of another scale, rounded", FilmStats.Battery(71, true), FilmStats.Battery.of(142, 200, 2))
        assertEquals("a level above the scale stays 100", 100, FilmStats.Battery.of(120, 100, 0).percent)
        assertEquals("missing extras (-1): unknown", FilmStats.Battery(null, null), FilmStats.Battery.of(-1, -1, -1))
        assertEquals("no scale: the level means nothing", null, FilmStats.Battery.of(50, 0, 1).percent)
    }

    @Test fun batteryText() {
        val start = FilmStats.Battery(83, false); val end = FilmStats.Battery(71, false)
        assertEquals("31.4 min, playing 28.0 min, battery 83->71% (on battery)", FilmStats.battery(31.42, 28.0, start, end, false))
        assertEquals("plugged at the start", "31.4 min, playing 28.0 min, battery 83->71% (charging)", FilmStats.battery(31.42, 28.0, FilmStats.Battery(83, true), end, false))
        assertEquals("plugged at the end", "31.4 min, playing 28.0 min, battery 83->71% (charging)", FilmStats.battery(31.42, 28.0, start, FilmStats.Battery(71, true), false))
        assertEquals("plugged and unplugged in between", "31.4 min, playing 28.0 min, battery 83->71% (charging)", FilmStats.battery(31.42, 28.0, start, end, true))
        assertEquals("nothing readable", "0.0 min, playing 0.0 min, battery ?->?% (power ?)", FilmStats.battery(Double.NaN, Double.NaN, FilmStats.Battery.UNKNOWN, FilmStats.Battery.UNKNOWN, false))
        assertEquals("only the start unreadable", "2.0 min, playing 2.0 min, battery ?->71% (power ?)", FilmStats.battery(2.0, 2.0, FilmStats.Battery.UNKNOWN, end, false))
    }

    @Test fun batteryEndsTheLine() {
        val s = FilmStats()
        repeat(30) { s.gpuFrame(4.0, 33.3) }
        val extra = "mode BEST, memory 300 MB, " + FilmStats.battery(0.5, 0.4, FilmStats.Battery(77, false), FilmStats.Battery(77, false), false)
        val line = s.summary("640x360", 24.0, extra)!!
        assertTrue(line, line.contains(", heat 0, mode BEST, memory 300 MB, 0.5 min, playing 0.4 min, battery 77->77% (on battery) | GPU frame "))
        // .github/scripts/emulator-selftest.sh looks for this tail
        assertTrue(line, line.contains(", battery 77->77% (on battery)"))
    }

    /** Pauses are not playing time: 10 min of a 24 fps film with a 20 min pause in the middle and a seek is about 10 min, not 30. */
    @Test fun playClockLeavesPausesOut() {
        val c = FilmStats.PlayClock(); var t = 5_000_000_000L
        val frame = 41_666_667L; val perFiveMin = (5 * 60_000_000_000L / frame).toInt()
        repeat(perFiveMin) { t += frame; c.frame(t) }
        t += 20 * 60_000_000_000L // paused 20 minutes
        repeat(perFiveMin) { t += frame; c.frame(t) }
        t += 3_000_000_000L // a seek that took 3 s to show its first frame
        c.frame(t)
        assertEquals(10.0, c.minutes, 0.02)
        // slow frames (a 45 ms model) still count in full, as does a 5 fps slideshow
        val slow = FilmStats.PlayClock(); var u = 0L
        repeat(1334) { u += 45_000_000L; slow.frame(u) }
        assertEquals(1.0, slow.minutes, 0.01)
        val slides = FilmStats.PlayClock(); var v = 0L
        repeat(301) { v += 200_000_000L; slides.frame(v) }
        assertEquals(1.0, slides.minutes, 0.01)
    }
}
