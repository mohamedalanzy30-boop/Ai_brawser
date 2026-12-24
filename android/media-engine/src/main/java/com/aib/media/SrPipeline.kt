package com.aib.media

import android.content.Context
import android.os.Handler
import android.os.HandlerThread
import android.view.Surface

/**
 * FrameSource -> Enhancer -> Presenter on one render thread: what PlayerActivity.Renderer did, in parts.
 * Frames the NPU cannot finish in time are simply replaced by newer ones, so audio is never disturbed.
 * @param out the window surface to draw into
 * @param out10 10-bit window surface (R10G10B10A2) and the 10-bit GPU shader when the phone supports it, else the 8-bit output of before (Settings)
 * @param gpuPlanes a model's 8-bit output is turned into pixels by the GPU when its start-up check passes, else by the CPU (Settings)
 * @param rate the film's own frame rate, for the frame budget ([SrPolicy.FilmRate]): the player feeds it the decoder's frames, the
 *   pipeline the frames it latched
 * @param onStatus status line for the player (posted about twice a second)
 */
class SrPipeline(ctx: Context, out: Surface, private val log: (String) -> Unit, mode: Governor.Mode = Governor.Mode.BEST, out10: Boolean = true,
                 private val gpuPlanes: Boolean = true, val rate: SrPolicy.FilmRate = SrPolicy.FilmRate(), private val onStatus: (String) -> Unit) {
    @Volatile var aiWanted = true
        set(v) { field = v; refresh() }
    /** Picture-in-picture: a small window gains nothing from 2560x1440 NPU frames, the GPU path draws it (a loaded model stays ready). */
    @Volatile var pip = false
        set(v) { field = v; refresh() }
    /** Heat / battery governor (Settings: أفضل جودة / متوازن / توفير). The self-test turns it off to measure the paths as they are. */
    val governor = Governor(mode)
    @Volatile var governorOn = true
    /** Self-test only: wait for the GPU before timing a frame, so both paths are timed the same way. */
    @Volatile var measureGpu = false
    /** Denoise and scene tone on every picture (Settings of the browser); set before [start]. Default: none, so SR Bench is unchanged. */
    var finish: Finish = Finish()
        set(v) { field = v; presenter.setFinish(v) }
    private val thread = HandlerThread("ai-render").apply { start() }
    private val h = Handler(thread.looper)
    private val source = SurfaceTextureSource()
    private val presenter = GlPresenter(out, log, out10)
    // the application, not the activity: a model can compile for minutes after the player closed, and the heat receiver is
    // unregistered on the render thread after the activity may be gone
    private val app = ctx.applicationContext
    val enhancer = NpuEnhancer(app, h, log, onLoaded = ::refresh)
    private val thermal = ThermalWatch(app, h)
    private var lastNeural: Boolean? = null
    /** Called once on the render thread: a second of frames was shown, or the pipeline was stopped normally (the 10-bit crash guard clears its mark here). */
    @Volatile var onSettled: (() -> Unit)? = null
    private var settled = false
    private fun settle() { if (settled) return; settled = true; try { onSettled?.invoke() } catch (e: Throwable) { log("[player] settle: ${e.message}") } }
    /** What the window surface turned out to be: 10-bit, or the 8-bit fallback and why (empty until [start] ran on the render thread). */
    val outputNote: String get() = presenter.outputNote
    /** Where a model's 8-bit output becomes pixels: GPU, or CPU and why (empty until [start] ran on the render thread). */
    val planesNote: String get() = if (gpuPlanes) presenter.planesNote else "CPU (off in Settings)"
    private var vidW = 0; private var vidH = 0; private var par = 1f // render thread
    private val stMatrix = FloatArray(16); private val inMatrix = FloatArray(16)
    // 15 MB, only for a picture the CPU has to convert (a float model, or a GPU that failed the 8-bit planes check)
    private val outPix by lazy(LazyThreadSafetyMode.NONE) { java.nio.ByteBuffer.allocateDirect(enhancer.outWidth * enhancer.outHeight * 4).order(java.nio.ByteOrder.nativeOrder()) }
    private var cur: NpuEnhancer.Bucket? = null
    private val gate = SrPolicy.BudgetGate()
    private val stage = DoubleArray(4); private var stageN = 0
    private var frames = 0
    /** When the frame in the texture came (nanoTime, 0: none yet), and the model whose picture of that frame the presenter holds. */
    private var latchedAt = 0L; private var pictureOf: NpuEnhancer.Bucket? = null
    private val redraw = Runnable { if (latchedAt != 0L && System.nanoTime() - latchedAt > STILL_MS * 1_000_000) guarded { draw(live = false) } }
    /** One line for this run when the pipeline stops ([FilmStats]: stage times, neural share, heat), on the render thread. Null: not kept (SR Bench). */
    @Volatile var onRunEnd: ((String) -> Unit)? = null
    private val film = FilmStats()
    // when the run started (elapsedRealtime, 0: never started) and the battery then, for the line's battery part
    private var filmStart = 0L; private var filmBattery = FilmStats.Battery.UNKNOWN
    // how long frames were actually drawn (pauses left out): the battery's percent per hour is of this time
    private val playing = FilmStats.PlayClock()
    // the model's name (size, backend, family), built when it changes, not per frame
    private var filmBucket: NpuEnhancer.Bucket? = null; private var filmFamily = ""; private var filmModel = ""
    /** Optional listener for every shown frame (self-test): path label ("GPU" or the NPU label), frame ms, model size or null. */
    @Volatile var onFrameTimed: ((path: String, ms: Double, slot: Enhancer.Slot?, settled: Boolean) -> Unit)? = null

    /** [onFail]: the render pipeline could not start (no EGL on this surface): the caller plays without it instead of a black screen. */
    fun start(onFail: () -> Unit = {}, onSurface: (Surface) -> Unit) = h.post {
        // the window surface can be gone before this runs (player closed right after it opened): EGL then throws here, on the render
        // thread, which would end the whole app; the next surface gets a new pipeline
        try { presenter.start() } catch (e: Throwable) { log("[player] render start failed: ${e.message}"); onFail(); return@post }
        try { thermal.start() } catch (e: Throwable) { log("[player] thermal watch failed: ${e.message}") }
        filmStart = android.os.SystemClock.elapsedRealtime(); filmBattery = ThermalWatch.battery(app)
        enhancer.gpuPlanes = gpuPlanes && presenter.canShowPlanes
        source.attach(h) { onFrameAvailable() }
        onSurface(source.surface!!)
        enhancer.prepare()
    }
    fun stop() {
        h.post {
            // each on its own: one that throws must not leave the others open (a session, the EGL surface)
            for (end in listOf(thermal::stop, enhancer::close, source::release, presenter::release)) try { end() } catch (e: Throwable) { log("[player] render stop: ${e.message}") }
            // the app's memory as the film ends, the model kept for the next film included (plan 2.7: it must not grow film after film)
            // and the battery at its start and end (plan 2.6: percent per hour); the battery read itself never throws
            onRunEnd?.let { end -> try {
                val power = if (filmStart == 0L) "" else ", " + FilmStats.battery((android.os.SystemClock.elapsedRealtime() - filmStart) / 60_000.0, playing.minutes, filmBattery, ThermalWatch.battery(app), thermal.charged)
                film.summary("${vidW}x$vidH", rate.fps, "mode ${governor.mode}, memory ${android.os.Debug.getPss() / 1024} MB$power")?.let(end)
            } catch (e: Throwable) { log("[player] run summary: ${e.message}") } }
            settle()
            thread.quitSafely()
        }
    }
    fun setViewSize(w: Int, hh: Int) { h.post { presenter.setViewSize(w, hh) }; refresh() }
    // on the render thread, all three at once: written from the caller's, a frame drawn in between had the new width and the old height
    fun setVideoSize(w: Int, hh: Int, p: Float) { h.post { vidW = w; vidH = hh; par = if (p > 0) p else 1f; gate.reset() }; refresh() }

    /**
     * Draws the frame on the screen again when no new one comes. A paused film got nothing until it played on: back from the small
     * window its picture stayed stretched to that window's shape, and the AI switch or a model that became ready did nothing.
     */
    fun refresh() { h.removeCallbacks(redraw); h.postDelayed(redraw, STILL_MS + 1) }

    private inline fun guarded(body: () -> Unit) = try { body() } catch (e: Throwable) { log("[player] render error: ${e.message}") }

    private fun onFrameAvailable() = guarded {
        if (source.attached) {
            source.latch(stMatrix)
            val now = System.nanoTime()
            latchedAt = now; pictureOf = null
            // the film's pace, not this thread's: a frame that took 45 ms must not make a 30 fps film look like a 22 fps one
            rate.seenFrame(source.timestampNs.takeIf { it != 0L } ?: now)
            playing.frame(now)
            draw(live = true)
        }
    }

    /** The latched frame on the screen. [live] false ([refresh]): the same frame once more, so no measurement counts it. */
    private fun draw(live: Boolean) {
        if (!source.attached) return
        val now = System.nanoTime()
        val vw = vidW; val vh = vidH
        if (vw <= 0 || vh <= 0) return
        val dispAspect = vw * par / vh
        // heat / battery: hand over to the GPU shader before the phone throttles and frames start to stutter
        val gov = if (aiWanted && governorOn) governor.update(thermal.status, thermal.powerSave, thermal.headroom, now / 1_000_000) else null
        val neural = aiWanted && !pip && gov?.neural != false
        if (gov != null && gov.neural != lastNeural) {
            if (lastNeural != null || !gov.neural) log("[player] governor ${governor.mode}: ${if (gov.neural) "neural allowed again" else "GPU (${gov.note})"} thermal=${thermal.status} saver=${thermal.powerSave} headroom=${thermal.headroom}")
            lastNeural = gov.neural
        }
        // neural path for sources up to 720p, each through the model of its own size; 1080p+ is already sharp on this screen
        val b = if (neural) { enhancer.retryDropped(rate.budgetMs); enhancer.select(vw * par, vh.toFloat()) } else { enhancer.clearSelection(); null }
        if (b !== cur) { cur = b; gate.reset() }
        val t0 = System.nanoTime()
        if (live && finish.tone && frames % 3 == 0) presenter.sampleTone(source, stMatrix, now / 1_000_000) // every 3rd frame: scene cuts still snap within ~0.1 s
        var ms: Double
        var sRead = 0.0; var sIn = 0.0; var sNpu = 0.0; var sOut = 0.0
        // an NPU error mid-film (driver reset, out of memory...) used to throw here on every frame before the buffer swap: frozen
        // picture, sound going on. Now that model is dropped and the GPU path draws this frame and the next ones
        val enhanced = b != null && b.ready && try { if (b === pictureOf) presenter.showAgain(dispAspect) else {
            SrPolicy.exact(stMatrix, vw, vh, inMatrix)
            val input = presenter.readInput(source, b.width, b.height, dispAspect, inMatrix)
            val t1 = System.nanoTime()
            val planes = enhancer.run(b, input) { outPix }
            val t3 = System.nanoTime()
            if (planes == null) presenter.showEnhanced(outPix, dispAspect)
            else try { presenter.showPlanes(planes, dispAspect) } catch (x: Throwable) {
                // the GPU could not hold the planes (no memory for the texture): the CPU converts them, this frame and the next ones
                enhancer.gpuPlanes = false; log("[player] 8-bit model output on the GPU failed, CPU from now: ${x.message?.take(120)}")
                enhancer.toRgba(planes, outPix); presenter.showEnhanced(outPix, dispAspect)
            }
            pictureOf = b
            if (measureGpu) presenter.finish()
            val t4 = System.nanoTime()
            val st = enhancer.lastStages
            sRead = (t1 - t0) / 1e6 + st[0]; sIn = st[1]; sNpu = st[2]; sOut = st[3] + (t4 - t3) / 1e6
            if (live) { stage[0] += sRead; stage[1] += sIn; stage[2] += sNpu; stage[3] += sOut; stageN++ }
            if (stageN == 120) { log("[player] SR ${b.width}x${b.height} per frame: read ${"%.1f".format(stage[0] / 120)}ms, in ${"%.1f".format(stage[1] / 120)}ms, NPU ${"%.1f".format(stage[2] / 120)}ms, out ${"%.1f".format(stage[3] / 120)}ms"); stage.fill(0.0); stageN = 0 }
            }; true
        } catch (x: Throwable) { enhancer.dropFailed(b, x); stage.fill(0.0); stageN = 0; false }
        val budget = rate.budgetMs
        if (!live) {
            if (!enhanced) presenter.showDirect(source, dispAspect, vw, vh, stMatrix)
        } else if (b != null && enhanced) {
            ms = (System.nanoTime() - t0) / 1e6
            // too slow for this video's frame rate for 1 s -> this size is marked slow: a smaller model (if the picture
            // fits it) or the GPU shader takes over, so playback never stutters
            if (gate.feed(ms, budget, now)) enhancer.dropSlow(b, gate.emaMs, budget)
            if (b !== filmBucket || filmFamily != b.family) { filmBucket = b; filmFamily = b.family; filmModel = "${b.width}x${b.height} ${b.label} ${b.family}" }
            film.neuralFrame(sRead, sIn, sNpu, sOut, ms, budget, filmModel)
            onFrameTimed?.invoke(b.label, ms, b, true)
        } else {
            presenter.showDirect(source, dispAspect, vw, vh, stMatrix)
            if (measureGpu) presenter.finish()
            ms = (System.nanoTime() - t0) / 1e6
            film.gpuFrame(ms, budget)
            // settled = no model is still being prepared for this picture
            onFrameTimed?.invoke("GPU", ms, b, b == null || b.state == SrPolicy.State.SLOW || b.state == SrPolicy.State.FAILED)
        }
        presenter.swap()
        if (live) film.heat(thermal.status)
        if (!live || frames % 15 == 0) onStatus(SrPolicy.statusText(vw, vh, aiWanted, b?.let { it.width to it.height }, b?.state, b?.label ?: "", enhancer.anySlow, gate.emaMs,
            note = gov?.takeIf { !it.neural }?.note ?: enhancer.unavailableNote))
        if (live && ++frames == SETTLED_FRAMES) settle()
    }

    private companion object {
        const val SETTLED_FRAMES = 48
        /** No new frame for this long: the film stands still (3 frames at 24 fps). */
        const val STILL_MS = 125L
    }
}
