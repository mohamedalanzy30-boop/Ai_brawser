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
        assertEquals(4, pick(1280f, 720f)) // the ladder's 2x model (plan 3.5)
        assertEquals(4, pick(960f, 720f)) // 4:3 720p
        assertEquals(0, pick(426f, 240f)) // smaller sources use the smallest model
    }

    @Test fun highResolutionGoesToGpu() {
        assertEquals(-1, pick(1920f, 1080f))
        assertEquals(-1, pick(1200f, 741f)) // over 720p + 20 lines, as 681 was over 660p + 20
        assertEquals(-1, pick(2560f, 1440f))
        assertEquals(4, pick(1280f, 740f)) // a few lines over 720p: the 720p model, shrunk 3 %
    }

    @Test fun slightlyTooBigUsesLargestIfShrinkIsAtMost15Percent() {
        assertEquals(4, pick(1400f, 670f)) // 1280/1400 = 0.914
        assertEquals(-1, pick(1600f, 700f)) // 1280/1600 = 0.8 < 0.85
        val no720 = idle().toMutableList().also { it[4] = State.FAILED } // no 2x model in the pack (the APK has none)
        assertEquals(3, pick(1280f, 680f, no720)) // 1174/1280 = 0.917, as before the ladder
        assertEquals(-1, pick(1400f, 670f, no720)) // 1174/1400 = 0.84 < 0.85, as before the ladder
        assertEquals(3, pick(1280f, 720f, no720)) // 720p with only 660p models: shrunk 8 %
        assertEquals(-1, pick(1280f, 720f, no720.also { it[3] = State.FAILED })) // 960x540 would shrink it 25 %: GPU
    }

    @Test fun slowOrFailedSizesAreSkipped() {
        val st = listOf(State.SLOW, State.IDLE, State.FAILED, State.IDLE, State.SLOW)
        assertEquals(1, pick(640f, 360f, st)) // 360p model slow -> the 480p model takes the 360p picture
        assertEquals(3, pick(960f, 540f, st))
        assertEquals(3, pick(1280f, 720f, st)) // 720p model slow: the 660p one, shrunk 8 %
        assertEquals(-1, pick(640f, 360f, sizes.map { State.SLOW }))
        // stopped after a crash: the film stays on the GPU, no larger model is opened on the same NPU for it
        assertEquals(0, pick(640f, 360f, idle().toMutableList().also { it[0] = State.STOPPED }))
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

    /** Frames the pipeline drew, 45 ms apart (the model's time), as the old meter measured them: the budget followed the model. */
    private fun dropsAt(budget: () -> Double, feed: (Long) -> Unit, renderNs: Long, frames: Int = 300): Int {
        val g = SrPolicy.BudgetGate(); var t = 0L
        for (i in 0 until frames) { t += renderNs; feed(t); if (g.feed(renderNs / 1e6, budget(), t)) return i }
        return -1
    }

    /** The bug: a 30 fps film and a 45 ms model. Timed by the render calls the film looks like 22 fps and the model is never dropped. */
    @Test fun renderCallsHideASlowModel() {
        val m = SrPolicy.FpsMeter()
        assertEquals(-1, dropsAt({ 1000.0 / m.fps }, { m.frame(it) }, 45_000_000L))
    }

    /** A 30 fps film and a 45 ms model: the decoder's timestamps keep the budget at 33 ms, and the model goes in about a second. */
    @Test fun aThirtyFpsFilmFindsA45msModelTooSlow() {
        val r = SrPolicy.FilmRate(); var pts = 0L
        // the decoder releases every frame at the film's pace, whatever the pipeline draws
        val dropped = dropsAt({ r.budgetMs }, { repeat(if (it / 45_000_000L % 3 == 0L) 2 else 1) { pts += 33_333L; r.mediaFrame(pts) } }, 45_000_000L)
        assertEquals(30.0, r.fps, 0.5)
        assertTrue("dropped after about 1 s, was frame $dropped", dropped in 25..35)
        // the frames the pipeline latched say the same thing: the latest one each time (33 or 67 ms apart), never 45
        val seen = SrPolicy.FilmRate(); var t = 0L
        for (i in 0 until 60) { t += 45_000_000L; seen.seenFrame(t / 33_333_333L * 33_333_333L) }
        assertEquals(30.0, seen.fps, 0.5)
        // and the declared rate alone
        val d = SrPolicy.FilmRate(); d.declared(30f)
        assertTrue(dropsAt({ d.budgetMs }, { d.seenFrame(it) }, 45_000_000L) in 25..35)
        // a 24 fps film with the same model: 45 < 41.7 * 1.15, it stays (as before)
        val f24 = SrPolicy.FilmRate(); f24.declared(24f)
        assertEquals(-1, dropsAt({ f24.budgetMs }, { }, 45_000_000L))
    }

    @Test fun filmRateSources() {
        val r = SrPolicy.FilmRate()
        assertEquals("nothing known yet", 30.0, r.fps, 0.0)
        r.declared(-1f) // Format.NO_VALUE
        var pts = 0L; repeat(20) { pts += 41_708L; r.mediaFrame(pts) }
        assertEquals("timestamps when the stream says nothing", 23.976, r.fps, 0.01)
        r.declared(23.976f); assertEquals(23.976, r.fps, 0.001)
        r.declared(1000f); assertEquals("an insane declared rate is ignored", 23.976, r.fps, 0.01)
        r.declared(60f); assertEquals("a declared rate the timestamps contradict is ignored", 23.976, r.fps, 0.01)
        // a stream that says 30 for a 25 fps film (or 24 for a 30 fps one): the timestamps win
        val wrong = SrPolicy.FilmRate(); wrong.declared(30f); repeat(20) { wrong.mediaFrame(it * 40_000L) }
        assertEquals(25.0, wrong.fps, 0.01)
        val low = SrPolicy.FilmRate(); low.declared(24f); repeat(20) { low.mediaFrame(it * 33_333L) }
        assertEquals(30.0, low.fps, 0.01)
        val early = SrPolicy.FilmRate(); early.declared(60f); repeat(5) { early.mediaFrame(it * 41_708L) }
        assertEquals("the declared rate until enough timestamps disagree", 60.0, early.fps, 0.0)
    }

    @Test fun filmRateIgnoresDropsSeeksAndPauses() {
        val r = SrPolicy.FilmRate(); var pts = 0L
        for (i in 0 until 200) {
            pts += if (i % 7 == 0) 66_667L else 33_333L // a frame dropped every 7th
            if (i == 80) pts += 600_000_000L // a seek forward
            if (i == 120) pts -= 300_000_000L // and back
            r.mediaFrame(pts)
        }
        assertEquals(30.0, r.fps, 0.1)
        // 24 fps in a 30 fps stream by 3:2 pulldown with repeats removed: 33, 33, 50 ... the budget follows the closer frames
        val p = SrPolicy.FilmRate(); var q = 0L
        for (i in 0 until 60) { q += if (i % 3 == 2) 50_000L else 33_333L; p.mediaFrame(q) }
        assertEquals(30.0, p.fps, 0.1)
        // variable frame rate around 30: the median
        val v = SrPolicy.FilmRate(); var w = 0L; val rnd = java.util.Random(1)
        repeat(100) { w += 30_000L + rnd.nextInt(6_667); v.mediaFrame(w) }
        assertEquals(30.0, v.fps, 1.5)
    }

    /** 23.976 fps with 3:2 pulldown timestamps (33.4 and 50 ms in turn): the budget must not flip between 30 and 20 fps. */
    @Test fun pulldownDoesNotFlipTheBudget() {
        for (declared in listOf(true, false)) {
            val r = SrPolicy.FilmRate(); if (declared) r.declared(23.976f)
            var pts = 0L; var lo = 1e9; var hi = 0.0
            for (i in 0 until 200) {
                pts += if (i % 2 == 0) 33_367L else 50_050L; r.mediaFrame(pts)
                if (i > 40) { lo = Math.min(lo, r.budgetMs); hi = Math.max(hi, r.budgetMs) }
            }
            assertEquals("declared=$declared", 41.7, lo, 1.2); assertEquals("declared=$declared", 41.7, hi, 1.2)
        }
    }

    @Test fun aSizeDroppedByAFasterPartIsTriedAgain() {
        val d = SrPolicy.Dropped()
        assertFalse("never dropped (load test, device profile): stays", d.retry(1000.0))
        d.drop(25.0)
        assertFalse("25 ms does not fit 60 fps", d.retry(1000.0 / 60))
        assertTrue("but fits 30 fps", d.retry(1000.0 / 30))
        assertFalse("once per drop", d.retry(1000.0 / 30))
        d.drop(25.0); assertTrue(d.retry(1000.0 / 30))
        d.drop(25.0); assertFalse("a film that keeps switching stays on the GPU after two retries", d.retry(1000.0 / 30))
        val slow = SrPolicy.Dropped().apply { drop(45.0) }
        assertFalse("45 ms still too slow at 30 fps", slow.retry(1000.0 / 30))
        assertTrue("fits 0.5x speed", slow.retry(1000.0 / 15))
    }

    /** NpuEnhancer is not unit-testable (ONNX Runtime): the pipeline must still ask for the retry before it picks a model. */
    @Test fun thePipelineRetriesBeforeItSelects() {
        val src = java.io.File("src/main/java/com/aib/media/SrPipeline.kt").readText()
        assertTrue(src.contains("enhancer.retryDropped(rate.budgetMs); enhancer.select("))
    }

    @Test fun playbackSpeedAndBudget() {
        val r = SrPolicy.FilmRate(); r.declared(30f)
        assertEquals(33.3, r.budgetMs, 0.1)
        r.speed = 2f; assertEquals("faster than 1x keeps the 1x budget", 33.3, r.budgetMs, 0.1)
        r.speed = 0.75f; assertEquals("slower than 1x: the longer budget", 44.4, r.budgetMs, 0.1)
        // only the pipeline's frames known (wall clock): at 2x they come twice as often, the film is still 30 fps
        val s = SrPolicy.FilmRate(); s.speed = 2f; var t = 0L
        repeat(20) { t += 16_666_667L; s.seenFrame(t) }
        assertEquals(30.0, s.fps, 0.1); assertEquals(33.3, s.budgetMs, 0.1)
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

    /** A 480p film with only the 640x360 model on the phone (the normal APK): every size that fits failed to load, 640x360 is too small. */
    @Test fun smallFilmWithoutAModelIsNotCalledHighResolution() {
        val states = SrPolicy.SIZES.map { (w, _) -> if (w == 640) State.IDLE else State.FAILED }
        assertEquals(-1, SrPolicy.pick(SrPolicy.SIZES, states, 854f, 480f))
        assertEquals("854×480  العصبي غير متاح لهذا الحجم → تحسين GPU", SrPolicy.statusText(854, 480, true, null, null, "", false, 0.0))
        // a wide 720p film is still high resolution, though it has fewer than 720 rows
        assertEquals("1280×534  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1280, 534, true, null, null, "", false, 0.0))
    }

    @Test fun statusLines() {
        assertEquals("640×360  AI مطفأ", SrPolicy.statusText(640, 360, false, null, null, "", false, 0.0))
        assertEquals("1920×1080  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1920, 1080, true, null, null, "", false, 0.0))
        assertEquals("1280×720  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1280, 720, true, null, null, "", false, 0.0)) // no 720p model
        assertEquals("1280×720  العصبي أبطأ من الفيديو على هذا الحجم → تحسين GPU", SrPolicy.statusText(1280, 720, true, null, null, "", true, 0.0))
        assertEquals("1280×720  حرارة", SrPolicy.statusText(1280, 720, true, null, null, "", false, 0.0, note = "حرارة"))
        assertEquals("1920×1080  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1920, 1080, true, null, null, "", false, 0.0, note = "حرارة"))
        assertEquals("640×360  العصبي أبطأ من الفيديو على هذا الحجم → تحسين GPU", SrPolicy.statusText(640, 360, true, null, null, "", true, 0.0))
        assertEquals("✨ 640×360 → 1440p عصبي (NPU 8bit 640×360)  25ms", SrPolicy.statusText(640, 360, true, 640 to 360, State.READY, "NPU 8bit", false, 25.4))
        assertEquals("640×360  تجهيز النموذج العصبي 640×360…", SrPolicy.statusText(640, 360, true, 640 to 360, State.LOADING, "", false, 0.0))
        assertEquals("640×360  النموذج العصبي موقوف بعد عطل → تحسين GPU", SrPolicy.statusText(640, 360, true, 640 to 360, State.STOPPED, "", false, 0.0))
    }

    @Test fun backendLabelsMatchTheStatusLine() {
        assertEquals("NPU 8bit", Npu.Backend.ofTag("npu-w8a8")?.label)
        assertEquals("NPU", Npu.Backend.ofTag("npu-a16w8")?.label)
        assertEquals("NPU fp16", Npu.Backend.ofTag("npu")?.label)
        assertEquals(null, Npu.Backend.ofTag(""))
    }

    /** Plan 3.5: the ladder's file names, in the order the player tries them. */
    @Test fun modelFilesLadderFirstThenX4v3() {
        assertEquals(listOf("lite-640x360-a8w8qat.onnx", "lite_s-640x360-a8w8qat.onnx", "realesr-x4v3-640x360-w8a8qat.onnx",
            "realesr-x4v3-640x360-a16w8.onnx", "realesr-x4v3-640x360.onnx"), SrPolicy.modelFiles(640, 360).map { it.file })
        assertEquals(listOf(Npu.Backend.W8A8, Npu.Backend.W8A8, Npu.Backend.W8A8, Npu.Backend.A16W8, Npu.Backend.FP16), SrPolicy.modelFiles(640, 360).map { it.backend })
        assertEquals(listOf("lite", "lite_s", "x4v3", "x4v3", "x4v3"), SrPolicy.modelFiles(854, 480).map { it.family })
        // 1280x720: only the 2x student (a 4x model there would make 5120x2880 and throw three quarters away)
        assertEquals(listOf(SrPolicy.ModelFile("unshuf720", Npu.Backend.W8A8, "unshuf720-1280x720-a8w8qat.onnx")), SrPolicy.modelFiles(1280, 720))
        // every size has its files, and no two sizes share one
        val all = SrPolicy.SIZES.flatMap { (w, h) -> SrPolicy.modelFiles(w, h).map { it.file } }
        assertEquals(all.size, all.toSet().size)
        assertEquals(1280 to 720, SrPolicy.MAX_IN_W to SrPolicy.MAX_IN_H)
        assertEquals(SrPolicy.SIZES.last(), SrPolicy.MAX_IN_W to SrPolicy.MAX_IN_H)
    }

    @Test fun x4v3KeepsItsCompiledCopyNames() {
        // the copies phones already compiled are found again after the update (no 4 s compile); students get their own names
        assertEquals("", SrPolicy.modelFiles(640, 360).first { it.family == "x4v3" }.cacheFamily)
        assertEquals("lite_s", SrPolicy.modelFiles(640, 360)[1].cacheFamily)
    }
}
