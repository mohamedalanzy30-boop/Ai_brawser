package com.aib.media

import android.content.Context
import android.os.Handler
import android.os.HandlerThread
import android.view.Surface

/**
 * FrameSource -> Enhancer -> Presenter on one render thread: what PlayerActivity.Renderer did, in parts.
 * Frames the NPU cannot finish in time are simply replaced by newer ones, so audio is never disturbed.
 * @param out the window surface to draw into
 * @param onStatus status line for the player (posted about twice a second)
 */
class SrPipeline(ctx: Context, out: Surface, private val log: (String) -> Unit, mode: Governor.Mode = Governor.Mode.BEST, private val onStatus: (String) -> Unit) {
    @Volatile var aiWanted = true
    /** Heat / battery governor (Settings: أفضل جودة / متوازن / توفير). The self-test turns it off to measure the paths as they are. */
    val governor = Governor(mode)
    @Volatile var governorOn = true
    /** Self-test only: wait for the GPU before timing a frame, so both paths are timed the same way. */
    @Volatile var measureGpu = false
    private val thread = HandlerThread("ai-render").apply { start() }
    private val h = Handler(thread.looper)
    private val source = SurfaceTextureSource()
    private val presenter = GlPresenter(out, log)
    val enhancer = NpuEnhancer(ctx, h, log)
    private val thermal = ThermalWatch(ctx, h)
    private var lastNeural: Boolean? = null
    @Volatile private var vidW = 0; @Volatile private var vidH = 0; @Volatile private var par = 1f
    private val stMatrix = FloatArray(16)
    private val outPix: java.nio.ByteBuffer = java.nio.ByteBuffer.allocateDirect(enhancer.outWidth * enhancer.outHeight * 4).order(java.nio.ByteOrder.nativeOrder())
    private var cur: NpuEnhancer.Bucket? = null
    private val gate = SrPolicy.BudgetGate()
    private val fps = SrPolicy.FpsMeter()
    private val stage = DoubleArray(4); private var stageN = 0
    private var frames = 0
    /** Optional listener for every shown frame (self-test): path label ("GPU" or the NPU label), frame ms, model size or null. */
    @Volatile var onFrameTimed: ((path: String, ms: Double, slot: Enhancer.Slot?, settled: Boolean) -> Unit)? = null

    fun start(onSurface: (Surface) -> Unit) = h.post {
        presenter.start()
        try { thermal.start() } catch (e: Throwable) { log("[player] thermal watch failed: ${e.message}") }
        source.attach(h) { onFrameAvailable() }
        onSurface(source.surface!!)
        enhancer.prepare()
    }
    fun stop() { h.post { thermal.stop(); enhancer.close(); source.release(); presenter.release(); thread.quitSafely() } }
    fun setViewSize(w: Int, hh: Int) = h.post { presenter.setViewSize(w, hh) }
    fun setVideoSize(w: Int, hh: Int, p: Float) { vidW = w; vidH = hh; par = if (p > 0) p else 1f; h.post { gate.reset() } }

    private fun onFrameAvailable() {
        try { render() } catch (e: Throwable) { log("[player] render error: ${e.message}") }
    }

    private fun render() {
        if (!source.attached) return
        source.latch(stMatrix)
        val now = System.nanoTime(); fps.frame(now)
        val vw = vidW; val vh = vidH
        if (vw <= 0 || vh <= 0) return
        val dispAspect = vw * par / vh
        // heat / battery: hand over to the GPU shader before the phone throttles and frames start to stutter
        val gov = if (aiWanted && governorOn) governor.update(thermal.status, thermal.powerSave, thermal.headroom, now / 1_000_000) else null
        val neural = aiWanted && gov?.neural != false
        if (gov != null && gov.neural != lastNeural) {
            if (lastNeural != null || !gov.neural) log("[player] governor ${governor.mode}: ${if (gov.neural) "neural allowed again" else "GPU (${gov.note})"} thermal=${thermal.status} saver=${thermal.powerSave} headroom=${thermal.headroom}")
            lastNeural = gov.neural
        }
        // neural path for sources up to 660p, each through the model of its own size; 720p+ is already sharp on this screen
        val b = if (neural) enhancer.select(vw * par, vh.toFloat()) else { enhancer.clearSelection(); null }
        if (b !== cur) { cur = b; gate.reset() }
        val t0 = System.nanoTime()
        var ms: Double
        if (b != null && b.ready) {
            val input = presenter.readInput(source, b.width, b.height, dispAspect, stMatrix)
            val t1 = System.nanoTime()
            enhancer.run(b, input, outPix)
            val t3 = System.nanoTime()
            presenter.showEnhanced(outPix, dispAspect)
            if (measureGpu) presenter.finish()
            val t4 = System.nanoTime()
            val st = enhancer.lastStages
            stage[0] += (t1 - t0) / 1e6 + st[0]; stage[1] += st[1]; stage[2] += st[2]; stage[3] += st[3] + (t4 - t3) / 1e6
            if (++stageN == 120) { log("[player] SR ${b.width}x${b.height} per frame: read ${"%.1f".format(stage[0] / 120)}ms, in ${"%.1f".format(stage[1] / 120)}ms, NPU ${"%.1f".format(stage[2] / 120)}ms, out ${"%.1f".format(stage[3] / 120)}ms"); stage.fill(0.0); stageN = 0 }
            ms = (System.nanoTime() - t0) / 1e6
            // too slow for this video's frame rate for 1 s -> this size is marked slow: a smaller model (if the picture
            // fits it) or the GPU shader takes over, so playback never stutters
            val budget = 1000.0 / Math.max(fps.fps, 1.0)
            if (gate.feed(ms, budget, now)) enhancer.dropSlow(b, gate.emaMs, budget)
            onFrameTimed?.invoke(b.label, ms, b, true)
        } else {
            presenter.showDirect(source, dispAspect, vw, vh, stMatrix)
            if (measureGpu) presenter.finish()
            ms = (System.nanoTime() - t0) / 1e6
            // settled = no model is still being prepared for this picture
            onFrameTimed?.invoke("GPU", ms, b, b == null || b.state == SrPolicy.State.SLOW || b.state == SrPolicy.State.FAILED)
        }
        presenter.swap()
        if (frames % 15 == 0) onStatus(SrPolicy.statusText(vw, vh, aiWanted, b?.let { it.width to it.height }, b?.state, b?.label ?: "", enhancer.anySlow, gate.emaMs,
            note = gov?.takeIf { !it.neural }?.note ?: enhancer.unavailableNote))
        frames++
    }
}
