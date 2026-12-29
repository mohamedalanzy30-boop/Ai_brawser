import ai.onnxruntime.OrtSession
import android.graphics.SurfaceTexture
import android.os.SystemClock
import android.view.Surface
import com.aib.media.Filters
import com.aib.media.Npu
import com.aib.media.NpuWarm
import com.aib.media.Packs
import com.aib.media.SrPipeline
import com.aib.media.SrPolicy
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowStatFs
import org.robolectric.util.ReflectionHelpers
import java.io.File
import java.util.Collections
import java.util.concurrent.atomic.AtomicInteger

/** the NPU's place taken by the desktop CPU */
@Implements(Npu::class) class CpuNpu {
    companion object { @Volatile var saved: File? = null; @Volatile var full = false; val opened = AtomicInteger(); @Volatile var starting: java.util.concurrent.CountDownLatch? = null
        /** a compile waits here, deaf to interrupts like the NPU's own */
        @Volatile var compiling: java.util.concurrent.CountDownLatch? = null }
    @Implementation fun prepare(ctx: android.content.Context) { starting?.await() }
    @Implementation fun hasLibs(ctx: android.content.Context) = true
    @Implementation fun sessionOptions(b: Npu.Backend, contextFile: File?, allowCpuFallback: Boolean, cpuThreads: Int, backendPath: String, extra: Map<String, String>): OrtSession.SessionOptions {
        saved = contextFile; opened.incrementAndGet()
        compiling?.let { l -> while (l.count > 0) try { l.await() } catch (e: InterruptedException) { } }
        // ONNX Runtime refuses the model when it cannot write the compiled copy (tried with the QNN build on a full disk: INVALID_PROTOBUF)
        return OrtSession.SessionOptions().apply { if (full && contextFile != null) addConfigEntry("session.load_model_format", "ORT") }
    }
}
@Implements(Packs::class) class TinyPack {
    companion object { @Volatile var model: ((String) -> ByteArray?) = { null } }
    @Implementation fun modelBytes(ctx: android.content.Context, name: String): ByteArray? = model(name)
}

/** an S25 Ultra for the media engine: its chip, an EGL that answers, room on the disk, and a tiny model in the place of the 640x360 one */
object FakePhone {
    fun bytes(n: String) = javaClass.getResource("/$n")!!.readBytes()
    fun fresh() {
        ReflectionHelpers.setStaticField(android.os.Build::class.java, "SOC_MODEL", "SM8750"); ReflectionHelpers.setStaticField(android.os.Build::class.java, "SOC_MANUFACTURER", "QTI")
        for ((n, c) in listOf("EGL_NO_DISPLAY" to android.opengl.EGLDisplay::class.java, "EGL_NO_CONTEXT" to android.opengl.EGLContext::class.java, "EGL_NO_SURFACE" to android.opengl.EGLSurface::class.java)) // (made by native code on a phone)
            ReflectionHelpers.setStaticField(android.opengl.EGL14::class.java, n, ReflectionHelpers.callConstructor(c, ReflectionHelpers.ClassParameter.from(Long::class.javaPrimitiveType, 0L)))
        GlSaysYes.floatTargets = true; GlSaysYes.finishMs = 0; Screen.swaps.set(0); CpuNpu.opened.set(0); CpuNpu.saved = null; CpuNpu.starting = null; CpuNpu.compiling = null; storage(true)
        TinyPack.model = { if (it == "lsdir-640x360-w8a8-v79.onnx") bytes("tiny-u8.onnx") else null }
    }
    fun storage(room: Boolean) { CpuNpu.full = !room; val n = if (room) 500_000 else 5; ShadowStatFs.registerStats(RuntimeEnvironment.getApplication().filesDir.path, 1_000_000, n, n) }
    /** waits for the pipeline's threads; its clock runs at a fifth of the real one, so a slow test machine does not make a slow model */
    fun until(done: () -> Boolean): Boolean {
        val end = System.currentTimeMillis() + 30_000
        while (System.currentTimeMillis() < end) { SystemClock.setCurrentTimeMillis(SystemClock.uptimeMillis() + 1); ShadowLooper.idleMainLooper(); if (done()) return true; Thread.sleep(5) }
        return done()
    }
    /** the film is over: its pipeline ends on its own thread, and the model it may leave for the next film does not reach the next test */
    fun over(p: SrPipeline) { p.stop(); val t = ReflectionHelpers.getField<Thread>(p, "thread"); check(until { !t.isAlive }) { "the render thread lives on" }; NpuWarm.drop("test over") }
}

/** SrPipeline and NpuEnhancer as the player runs them, on their own threads: loading, hand-over, paused redraws, the kept model. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Player.MANIFEST, shadows = [Screen::class, GlSaysYes::class, CpuNpu::class, TinyPack::class], instrumentedPackages = ["com.aib.media"])
class PipelineTest {
    private val log = Collections.synchronizedList(ArrayList<String>()); private val status = Collections.synchronizedList(ArrayList<String>())
    private val runs = Collections.synchronizedList(ArrayList<String>())
    private lateinit var p: SrPipeline
    /** every pipeline of the test: one left by a «dead» process must not hand its model to the next test */
    private val opened = ArrayList<SrPipeline>()
    private fun bytes(n: String) = FakePhone.bytes(n)

    @Before fun chip() = FakePhone.fresh()
    private fun storage(room: Boolean) = FakePhone.storage(room)
    private val pid = android.os.Process.myPid()
    @After fun end() { org.robolectric.shadows.ShadowProcess.setPid(pid); opened.forEach { FakePhone.over(it) }; println(log.joinToString("\n")) }

    private fun open(): SrPipeline {
        p = SrPipeline(RuntimeEnvironment.getApplication(), Surface(SurfaceTexture(1)), { log.add(it) }, out10 = false) { status.add(it) }
        opened.add(p); p.governorOn = false; p.onRunEnd = { runs.add(it) }
        val ready = AtomicInteger(); p.start { ready.set(1) }
        assertTrue("render thread did not start", until { ready.get() == 1 }); return p
    }
    /** a frame from the decoder: SurfaceTexture tells its listener */
    private fun frame() {
        val st = ReflectionHelpers.getField<SurfaceTexture>(ReflectionHelpers.getField(p, "source"), "st")
        ReflectionHelpers.callStaticMethod<Any>(SurfaceTexture::class.java, "postEventFromNative", ReflectionHelpers.ClassParameter.from(java.lang.ref.WeakReference::class.java, java.lang.ref.WeakReference(st)))
    }
    /** [ms] of the pipeline's clock (Robolectric's), with real time for its threads to work in between */
    private fun pass(ms: Int) { for (i in 0 until ms / 10) { SystemClock.setCurrentTimeMillis(SystemClock.uptimeMillis() + 10); ShadowLooper.idleMainLooper(); Thread.sleep(2) }; Thread.sleep(20) }
    private fun until(done: () -> Boolean) = FakePhone.until(done)
    /** a film: the next frame comes 40 ms after the last one was drawn */
    private fun play(frames: Int, each: (Int) -> Unit = {}) { for (i in 0 until frames) { each(i); val n = Screen.swaps.get(); frame(); until { Screen.swaps.get() > n }; pass(40) } }
    private fun swapsAfter(ms: Int = 400, f: () -> Unit): Int { pass(200); val n = Screen.swaps.get(); f(); pass(ms); return Screen.swaps.get() - n }
    private fun model() = p.enhancer.buckets[0]

    @Test fun aFilmIsDrawnAndItsModelTakesOver() {
        open(); p.setViewSize(2400, 1080); p.setVideoSize(640, 360, 1f)
        frame(); assertTrue(until { Screen.swaps.get() == 1 })
        assertTrue("the model did not load: $log", until { model().ready })
        play(40)
        assertTrue("$status", "NPU 8bit" in status.last())
        assertEquals("NPU 8bit", model().label)
        p.stop(); assertTrue(until { runs.size == 1 }); println(runs[0]); assertTrue(runs[0], "640x360 NPU 8bit lsdir" in runs[0])
    }

    /** paused: no frame comes from the decoder, so every change has to draw the last one again */
    @Test fun aPausedFilmIsDrawnAgainWhenSomethingChanges() {
        open(); p.setViewSize(600, 338); p.setVideoSize(640, 360, 1f); p.aiWanted = false
        frame(); assertTrue(until { Screen.swaps.get() == 1 })
        assertEquals("nothing changed", 0, swapsAfter { })
        assertEquals("back from the small window: the picture stayed stretched to its shape", 1, swapsAfter { p.setViewSize(2400, 1080) })
        assertTrue("$status", status.last().isNotEmpty())
        // the AI switch: the model loads and the paused picture gets it, without a frame from the decoder
        p.aiWanted = true
        assertTrue("the model did not load: $log", until { model().ready })
        assertTrue("the paused picture never got the model: $status", until { "NPU 8bit" in status.last() })
        assertEquals("a second look at the same frame does not run the model again", 1, swapsAfter { p.setViewSize(2000, 1000) })
    }

    @Test fun aRunningFilmIsNotDrawnTwice() {
        open(); p.aiWanted = false; p.setVideoSize(640, 360, 1f); frame(); until { Screen.swaps.get() == 1 }
        assertEquals("frames and only frames", 20, swapsAfter(0) { play(20) { i -> if (i == 5) p.setViewSize(2000, 1000) } })
    }

    /** the size that arrives after the paused film's only frame */
    @Test fun aSizeThatComesAfterTheFrameStillShowsIt() {
        open(); p.aiWanted = false; frame(); pass(100); assertEquals(0, Screen.swaps.get())
        assertEquals(1, swapsAfter { p.setVideoSize(640, 360, 1f) })
    }

    @Test fun theModelIsKeptForTheNextFilm() {
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready }); assertEquals(1, CpuNpu.opened.get())
        val t = ReflectionHelpers.getField<Thread>(p, "thread"); p.stop(); assertTrue(until { !t.isAlive })
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready })
        assertEquals("opened again: $log", 1, CpuNpu.opened.get()); assertTrue(log.any { "kept from the last film" in it })
    }

    /* ---- the app died inside the NPU's native code: the mark on the disk is all that is left of that film ---- */
    private val app get() = RuntimeEnvironment.getApplication()
    private val marks get() = app.getSharedPreferences("npu_guard", 0).all.filterKeys { it.startsWith("mark.") }.values.map { it.toString() }
    /** this process is gone, for [reason]; the next one has another id, and nothing of the old one runs or is kept */
    private fun processDies(reason: Int) {
        val pid = android.os.Process.myPid(); val at = marks.maxOf { it.split("|")[1].toLong() }
        val info = org.robolectric.shadows.ShadowActivityManager.ApplicationExitInfoBuilder.newBuilder().setProcessName(app.packageName).setPid(pid).setReason(reason).setTimestamp(at + 500).build()
        org.robolectric.Shadows.shadowOf(app.getSystemService(android.app.ActivityManager::class.java)).addApplicationExitInfo(info)
        org.robolectric.shadows.ShadowProcess.setPid(pid + 1); CpuNpu.opened.set(0); synchronized(log) { log.clear() }
    }
    private fun closed() { val t = ReflectionHelpers.getField<Thread>(p, "thread"); p.stop(); assertTrue(until { !t.isAlive }) }

    /** the model of an NPU pack (the lean build): not compiled for this chip yet, so the phone does it and keeps the copy */
    private fun packModel() { TinyPack.model = { if (it == "lsdir-640x360-w8a8.onnx") FakePhone.bytes("tiny-u8.onnx") else null } }

    /** the APK's model is compiled for this phone's NPU: nothing is compiled or written, on a full phone too; a copy the phone made of an older one goes */
    @Test fun theModelMadeForThisNpuOpensAsItIs() {
        storage(false); val old = File(app.filesDir, com.aib.media.NpuCache.fileName(com.aib.media.NpuCache.tag("npu-w8a8", 640, 360, "SM8750"), ByteArray(9))).apply { writeText("x") }
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue("$log", until { model().ready })
        assertEquals(1, CpuNpu.opened.get()); assertEquals("nothing to save", null, CpuNpu.saved); assertTrue("the old copy stays: $log", !old.exists())
        assertTrue("$log", log.any { "session on npu-w8a8 (lsdir-640x360-w8a8-v79.onnx)" in it } && log.none { "MB free" in it })
    }

    @Test fun aModelThatKilledTheAppIsNotOpenedForTheNextFilm() {
        packModel()
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready }); play(5)
        assertEquals("$marks", 1, marks.size); CpuNpu.saved!!.writeBytes(ByteArray(10))
        val first = p; processDies(android.app.ApplicationExitInfo.REASON_CRASH_NATIVE)
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue("$log", until { model().state == SrPolicy.State.STOPPED }); play(16)
        assertEquals("opened again after it killed the app: $log", 0, CpuNpu.opened.get())
        assertTrue("the film goes on, and says why: $status", status.last().endsWith("النموذج العصبي موقوف بعد عطل → تحسين GPU"))
        assertTrue("its compiled copy may be what crashed", !CpuNpu.saved!!.exists()); assertTrue("$marks", marks.isEmpty())
        assertEquals(listOf("lsdir-640x360-w8a8.onnx"), com.aib.media.ModelGuard.stopped(app))
        // Settings: the person allows it again
        com.aib.media.ModelGuard.allow(app); closed(); open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue("$log", until { model().ready })
        first.stop()
    }

    @Test fun aKillForLackOfMemoryStopsNothing() {
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready }); assertEquals(1, marks.size)
        val first = p; processDies(android.app.ApplicationExitInfo.REASON_LOW_MEMORY)
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue("$log", until { model().ready })
        assertEquals(1, CpuNpu.opened.get()); assertEquals(emptyList<String>(), com.aib.media.ModelGuard.stopped(app)); first.stop()
    }

    /** the mark goes after a second or two of healthy frames, when the film closes before that, and when the model is refused */
    @Test fun aHealthyModelLeavesNoMark() {
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready }); assertEquals(1, marks.size)
        play(com.aib.media.ModelGuard.HEALTHY + 1); assertEquals("after healthy frames", emptyList<String>(), marks)
        closed(); assertEquals("after the run that leaves it at rest", emptyList<String>(), marks)
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().ready }); assertEquals("the kept model runs too", 1, marks.size)
        closed(); assertEquals("closed at once", emptyList<String>(), marks)
        TinyPack.model = { n -> if (n.contains("640x360")) ByteArray(2000) { 7 } else null }
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue(until { model().state == SrPolicy.State.FAILED }); assertEquals("refused", emptyList<String>(), marks)
    }

    @Test fun aFullPhoneStillGetsItsModel() {
        packModel(); storage(false); open(); p.setVideoSize(640, 360, 1f); frame()
        assertTrue(until { model().ready || model().state == SrPolicy.State.FAILED })
        assertTrue("no neural path on a full phone: $log", model().ready); assertEquals(null, CpuNpu.saved)
    }

    @Test fun aRefusedModelLeavesTheGpuPath() {
        TinyPack.model = { n -> if (n.contains("640x360")) ByteArray(2000) { 7 } else null } // a corrupt file, for every kind tried
        open(); p.setVideoSize(640, 360, 1f); frame()
        assertTrue(until { model().state == SrPolicy.State.FAILED }); val n = Screen.swaps.get()
        frame(); assertTrue(until { Screen.swaps.get() > n }); assertEquals("every file of that size", SrPolicy.modelFiles(640, 360, 79).size, log.count { "SR 640x360 on " in it })
    }

    @Test fun theFloatModelRunsToo() {
        TinyPack.model = { if (it == "lsdir-640x360-w8a8-v79.onnx") bytes("tiny-float.onnx") else null }
        open(); p.setVideoSize(640, 360, 1f); frame(); assertTrue("$log", until { model().ready })
        play(20)
        assertEquals("NPU 8bit", model().label); assertTrue("$log", log.none { "render error" in it || "NPU error" in it })
    }

    /** the filters without AI are for the films no model draws: not one frame of this one, not even while its model loads */
    @Test fun aFilmOfTheModelGetsNoFilters() {
        open(); p.filters = Filters(chroma = true, deband = true); p.setVideoSize(640, 360, 1f)
        frame(); assertTrue(until { model().ready }); play(20)
        assertTrue("${status.last()} $log", "NPU 8bit" in status.last() && log.none { "[player] filters" in it })
        p.aiWanted = false; play(20)
        assertTrue("$log", log.any { "filters: chroma+deband (640x360" in it }); assertTrue(status.last(), status.last().endsWith("فلاتر"))
        p.stop(); assertTrue(until { runs.size == 1 }); assertTrue(runs[0], "filters chroma+deband" in runs[0])
    }

    /** the film's first frames can come before ONNX Runtime is up: whether a model will draw them is not known yet, so the filters wait */
    @Test fun theFiltersWaitUntilTheNeuralPathHasStarted() {
        val up = java.util.concurrent.CountDownLatch(1); CpuNpu.starting = up
        try {
            open(); p.filters = Filters(chroma = true, deband = true); p.setVideoSize(640, 360, 1f); play(5)
            assertTrue("filters on a film the model is about to draw: $log", log.none { "[player] filters" in it })
            p.setVideoSize(1920, 1080, 1f); play(2)
            assertTrue("no model takes 1080p, so nothing to wait for: $log", log.any { "filters: chroma+deband (1920x1080" in it })
        } finally { up.countDown(); CpuNpu.starting = null }
    }

    /** ONNX Runtime can come up while a frame is being drawn: the answer about that frame stays the one its model was picked with */
    @Test fun aNeuralPathThatStartsInTheMiddleOfAFrameLeavesItUndecided() {
        val up = java.util.concurrent.CountDownLatch(1); CpuNpu.starting = up
        try {
            open(); val e = p.enhancer
            assertEquals(null, e.select(640f, 360f)); up.countDown(); assertTrue(until { e.available }); Thread.sleep(200)
            assertTrue("this frame was drawn without its model, and with the filters", e.undecided(640f, 360f))
            assertTrue("the next one has its model", e.select(640f, 360f) != null)
        } finally { up.countDown(); CpuNpu.starting = null }
    }

    /** a picture in between: two for every frame of the decoder, and the frame itself last */
    @Test fun smoothMotionDrawsTwoForOne() {
        open(); p.aiWanted = false; p.setVideoSize(1280, 720, 1f); p.filters = Filters(smooth = true)
        play(10); val n = Screen.swaps.get(); play(20); pass(60)
        assertEquals("$log", 40, Screen.swaps.get() - n)
        // paused on the last frame: a filter switched off there draws it once more, and only once
        assertEquals(1, swapsAfter { p.filters = Filters() })
        assertEquals("frames and only frames again", 20, swapsAfter(0) { play(20) })
    }

    /** a GPU without float targets has no motion search: the film goes on without the filters, and says why once */
    @Test fun aGpuThatRefusesTheFiltersPlaysOn() {
        open(); p.aiWanted = false; p.setVideoSize(1280, 720, 1f); play(3)
        GlSaysYes.floatTargets = false; p.filters = Filters(fusion = true); val n = Screen.swaps.get(); play(20)
        assertEquals(20, Screen.swaps.get() - n); assertEquals("$log", 1, log.count { "filters off, this GPU refuses them" in it })
        assertTrue("$log", log.none { "render error" in it })
    }

    @Test fun aLargeFilmGetsTheLightFiltersOnly() {
        open(); p.aiWanted = false; p.setVideoSize(3840, 2160, 1f); p.filters = Filters(true, true, true, true, true, true, true, true, true, true); play(5)
        assertTrue("$log", log.any { "filters: deband+grain (3840x2160" in it })
    }

    @Test fun theSelfTestTimesEveryFilter() {
        open(); p.aiWanted = false; p.setVideoSize(640, 360, 1f); play(3)
        var line = ""; p.timeFilters { line = it }
        assertTrue(until { line.isNotEmpty() }); assertTrue(line, Regex("filters at 1920x1080, ms per frame: none [0-9.]+ chroma [0-9.]+ .*steady [0-9.]+ all [0-9.]+").matches(line))
    }

    /**
     * An emulator's GPU took 5 s a frame. Five frames of every filter held it for 77 s without a pause, and Android restarts itself after
     * 60; and one frame drawn in one go kept the app's own window waiting behind it, which Android calls a hung app after about 4 s.
     */
    @Test fun theSelfTestDoesNotHoldASlowGpuForLong() {
        open(); p.aiWanted = false; p.setViewSize(1080, 608); p.setVideoSize(640, 360, 1f); play(3)
        fun time(): String { var line = ""; GlSaysYes.finishes.set(0); GlSaysYes.drawn = 0.0; GlSaysYes.longestMs = 0; p.timeFilters { line = it }; assertTrue(until { line.isNotEmpty() }); return line }
        GlSaysYes.msPerMegapixel = 600
        val from = android.os.SystemClock.uptimeMillis(); val line = time(); val whole = android.os.SystemClock.uptimeMillis() - from; GlSaysYes.msPerMegapixel = 0
        val all = Regex(" all ([0-9.]+)").find(line)!!.groupValues[1].toDouble()
        assertTrue("the model of a slow GPU: $line", all > 4000)
        assertTrue("at most 4 s of work in one go: ${GlSaysYes.longestMs} ms of $line", GlSaysYes.longestMs < 4000)
        assertTrue("$whole ms in all: $line", whole < 60_000)
        GlSaysYes.finishMs = 20; time(); GlSaysYes.finishMs = 0
        assertEquals("a phone's GPU still draws all 16, each in one go", 12 * 16, GlSaysYes.finishes.get())
    }
}
