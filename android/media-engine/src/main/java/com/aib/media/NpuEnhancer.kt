package com.aib.media

import ai.onnxruntime.OnnxJavaType
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import ai.onnxruntime.TensorInfo
import android.content.Context
import android.os.Handler
import com.aib.media.SrPolicy.OUT_H
import com.aib.media.SrPolicy.OUT_W
import com.aib.media.SrPolicy.State
import java.nio.Buffer
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * Real-ESRGAN general x4v3 on the Snapdragon NPU (ONNX Runtime QNN EP), one fixed-size model per source class.
 * Each model takes the video at its own size and hands back the same 2560x1440 picture.
 * Moved from PlayerActivity.Renderer: model order W8A8 QAT -> A16W8 -> fp16, compiled copy per chip and model content ([NpuCache]),
 * blank-frame speed test (> 55 ms = not used), at most two models kept in memory.
 * Threads: [load] runs on its own loader thread; sessions are handed over, used and closed on the render thread only.
 * A model with 8-bit output (tools/srq/u8_output.py, the W8A8 one CI ships) hands its planes to the presenter ([gpuPlanes]) or
 * converts them here through a 256-entry table; a float model (A16W8, fp16, older packs) is converted here as before.
 *
 * @param render the render thread: the speed test runs there because it owns the shared output buffers
 * @param modelBytes loads a model by file name (app assets today; downloaded packs later), null if absent
 */
class NpuEnhancer(
    private val ctx: Context,
    private val render: Handler,
    private val log: (String) -> Unit,
    private val modelBytes: (String) -> ByteArray? = { n -> Packs.modelBytes(ctx, n) }, // installed NPU pack, else the APK's assets
    private val onLoaded: () -> Unit = {}, // the runtime is up, or a model is ready or given up: a paused film draws its frame again
) : Enhancer {
    companion object {
        const val NOTE_NO_NPU = "لا يوجد معالج عصبي مدعوم → تحسين GPU"
        const val NOTE_NO_PACK = "حزمة المعالج العصبي غير محمّلة → تحسين GPU"
        /** One NPU compile at a time in the whole app (every player and the frame bridge probe), see [load]. */
        private val compileLock = Any()
        /** A speed test still running after this is treated as a stuck NPU. */
        private const val TEST_TIMEOUT_S = 20L
        /** QNN run options: the NPU power vote before a run and after it (plan 2.7: burst for films, low while a model is kept idle). */
        private const val PERF = "qnn.htp_perf_mode"
        private const val PERF_AFTER = "qnn.htp_perf_mode_post_run"
    }
    /** Self-test: ignore what the device profile says (measure every size again). Set before [prepare]. */
    @Volatile var useProfile = true
    /** Why the neural path can never run in this player (no NPU on this phone / no NPU pack yet), or null. */
    @Volatile var unavailableNote: String? = null; private set
    override val outWidth = OUT_W
    override val outHeight = OUT_H

    inner class Bucket(override val width: Int, override val height: Int) : Enhancer.Slot {
        @Volatile var state = State.IDLE
        var session: OrtSession? = null; var inBuf: FloatBuffer? = null; var inTensor: OnnxTensor? = null
        var backend = ""; var testMs = 0L; var lastUsed = 0L
        /** Set when this size is dropped while playing, for [retryDropped]. */
        val dropped = SrPolicy.Dropped()
        /** The model family in use (SrPolicy.ModelFile.family: x4v3 or a ladder student), for the log and the per-film line. */
        var family = ""
        /** The compiled copy's name ([NpuCache.fileName]): what [NpuWarm] keeps the model under when the player closes. */
        var key = ""
        /** The model file in use, and the mark of its run on the disk until it proved itself ([ModelGuard]; null: it did). */
        var file = ""; var mark: String? = null; var healthy = 0
        /** 8-bit output: q stands for (q - [outZero]) * [outScale], [outLut] = its RGBA8 value. [outZero] -1: float output. */
        var outScale = 0f; var outZero = -1; var outLut: IntArray? = null
        override val ready get() = state == State.READY && session != null
        override val label get() = Npu.Backend.ofTag(backend)?.label ?: ""
        /** The process lived through this model's start (or its end): the mark goes. */
        fun proven() { mark?.let { ModelGuard.end(ctx, it) }; mark = null; healthy = 0 }
        fun close() {
            try { session?.close() } catch (e: Exception) { }; try { inTensor?.close() } catch (e: Exception) { }
            session = null; inTensor = null; inBuf = null; outZero = -1; outLut = null; key = ""; family = ""
            proven()
        }
    }

    val buckets = SrPolicy.SIZES.map { (w, h) -> Bucket(w, h) }
    private val loader = java.util.concurrent.Executors.newSingleThreadExecutor()
    @Volatile private var env: OrtEnvironment? = null
    /** Set first thing in [close] (render thread): a model the loader finishes afterwards is closed instead of handed over. */
    @Volatile private var closed = false
    // the model output, made on the render thread when a model of that kind first runs ([output]): 3 float planes (44 MB) for a float
    // model, 3 byte planes (11 MB) for an 8-bit one, so a phone that only runs the 8-bit model never holds the 44 MB
    private var outBuf: FloatBuffer? = null; private var outTensor: OnnxTensor? = null
    private var planeBuf: ByteBuffer? = null; private var planeTensor: OnnxTensor? = null
    /**
     * Set by the pipeline before frames run: the presenter turns 8-bit planes into pixels itself (its start-up check passed), so [run]
     * hands them over instead of converting them. Off (the frame bridge probe, a failed check): [run] always fills its RGBA8 buffer.
     */
    @Volatile var gpuPlanes = false
    private var cur: Bucket? = null
    // a frame's pixels and planes on their way in, made for the model that runs (640x360 needs a quarter of the 1280x720 one)
    private var rgba = IntArray(0)
    private var planes = FloatArray(0)
    private val LUT = FloatArray(256) { it / 255f }
    // model output packed to RGBA8 on 4 cores: 4x less to upload than 3 float planes (44 MB -> 15 MB a frame) and the GPU filters it itself
    private val pool = java.util.concurrent.Executors.newFixedThreadPool(4)
    private val tmp by lazy { Array(4) { Array(3) { FloatArray(OUT_W * 16) } } }
    private val tmpB by lazy { Array(4) { Array(3) { ByteArray(OUT_W * 16) } } }
    private val tmpI by lazy { Array(4) { IntArray(OUT_W * 16) } }
    /** Milliseconds of the last [run]: copy of the input pixels, conversion to planes, NPU, conversion back to RGBA8. */
    val lastStages = DoubleArray(4)

    /** True once ONNX Runtime is up (false on devices / emulators without its native library). */
    val available get() = env != null
    /** Any size was found too slow for the video (status line). */
    val anySlow get() = buckets.any { it.state == State.SLOW }

    private fun parallel(n: Int, body: (Int, Int, Int) -> Unit) {
        val step = (n + 3) / 4
        (0 until 4).map { j -> pool.submit(Runnable { val lo = j * step; val hi = Math.min(n, lo + step); if (lo < hi) body(j, lo, hi) }) }.forEach { it.get() }
    }

    /** ONNX Runtime is up, or it is known that it will not be ([prepare] ended). */
    @Volatile private var prepared = false
    override fun prepare() { loader.execute { initOrt(); prepared = true; loaded() } }
    /** Render thread, when [select] gave nothing: only because [prepare] has not ended yet, and a model may take this picture then. */
    fun undecided(dw: Float, dh: Float) = early && SrPolicy.pick(SrPolicy.SIZES, buckets.map { it.state }, dw, dh) >= 0
    /** [prepare] had not ended when [select] looked: it can end between the two questions about one frame. */
    private var early = true
    private fun loaded() { render.post { if (!closed) onLoaded() } }

    private fun initOrt() {
        try {
            // the saved device profile decides first: no NPU on this chip -> GPU path without loading ONNX Runtime at all
            val prof = DeviceProfiles.current(ctx)
            if (!prof.mayTryNpu()) { unavailableNote = NOTE_NO_NPU; log("[player] SR: no supported NPU on ${prof.soc}, GPU path"); return }
            Npu.prepare(ctx)
            if (!Npu.hasLibs(ctx)) { unavailableNote = NOTE_NO_PACK; log("[player] SR: NPU pack not installed (V${prof.htp}), GPU path"); return }
            // sizes this phone already measured too slow are not loaded again (the load test would drop them anyway)
            if (useProfile) SrPolicy.initialStates(SrPolicy.SIZES, prof).forEachIndexed { i, st ->
                val b = buckets[i]
                if (st == State.SLOW && b.state == State.IDLE) { b.state = State.SLOW; b.testMs = prof.bestMs(b.width, b.height)!!.toLong(); log("[player] SR ${b.width}x${b.height} skipped: device profile says ${b.testMs}ms per frame") }
            }
            // a model that killed the app in its native code the last time is not opened again ([load])
            for (f in ModelGuard.check(ctx)) log("[player] SR $f stopped: the app crashed in native code while it ran")
            env = OrtEnvironment.getEnvironment()
            if (closed) return
            // compiled copies made for another chip (restored from a backup of the other phone), before the chip was in the name,
            // and the separate .bin files of copies made before the graph was embedded (Npu.sessionOptions)
            ctx.filesDir.listFiles { f -> NpuCache.foreign(f.name, Npu.SOC) }?.forEach { it.delete() }
        } catch (x: Throwable) { log("[player] SR init error: ${x.message?.take(200)}") }
    }

    /** Render thread. Picks the model for this picture and starts loading it if needed. */
    override fun select(dw: Float, dh: Float): Bucket? {
        early = !prepared // (before [env]: once it is true, env does not change any more)
        val b = if (env != null && !closed) SrPolicy.pick(SrPolicy.SIZES, buckets.map { it.state }, dw, dh).let { if (it < 0) null else buckets[it] } else null
        if (b != null && b.state == State.IDLE) { b.state = State.LOADING; loader.execute { load(b); loaded() } }
        cur = b
        return b
    }
    /** AI switched off: nothing selected. */
    fun clearSelection() { cur = null }

    private fun load(b: Bucket) {
        val e = env ?: return
        // the self-test measures what a film start costs without a model kept from the last film
        if (!useProfile) NpuWarm.drop("the self-test measures a cold start")
        // a ladder student from the NPU pack first (SrPolicy.modelFiles), then x4v3: 8-bit QAT (no 4x4 squares, fastest: 25 ms at 360p
        // on the S25 Ultra), 16-bit activations / 8-bit weights, the float model on the NPU (fp16). No CPU: seconds per frame. The APK
        // ships only x4v3 640x360, and its float copy only when both quantized ones failed in CI (the other sizes and fp16 never passed
        // the 55 ms gate on the phone); a missing file is skipped.
        val tries = SrPolicy.modelFiles(b.width, b.height)
        for (m in tries) {
            val be = m.backend; val t = be.tag
            val bytes = modelBytes(m.file) ?: continue
            // and no other model of this size in its place: they run on the same NPU, and this film must play
            if (m.file in ModelGuard.stopped(ctx)) { log("[player] SR ${b.width}x${b.height} (${m.file}) not opened, it is stopped after a crash: GPU path"); b.state = State.STOPPED; return }
            // compiled for this chip only (Snapdragon 888 and 8 Elite differ); a ladder student has its own name next to x4v3's
            val tag = NpuCache.tag(t, b.width, b.height, Npu.SOC, m.cacheFamily)
            val ctxFile = java.io.File(ctx.filesDir, NpuCache.fileName(tag, bytes)) // named after the model's content: an update gets a new compiled copy
            // the same model kept open by the last film (plan 2.7): no 4 s open. It still runs the speed test, so an NPU that was reset
            // meanwhile shows there, and the model is then opened again below
            NpuWarm.take(ctxFile.name)?.let { k ->
                log("[player] SR ${b.width}x${b.height} session on $t (${m.file}) kept from the last film, ${memory()}")
                val mark = ModelGuard.begin(ctx, m.file, ctxFile.name)
                try { if (tryModel(b, k.session, k.inBuf, k.inTensor, k.quant, m, ctxFile.name, mark)) return }
                catch (x: InterruptedException) { return } catch (x: Throwable) { k.close(); ModelGuard.end(ctx, mark); log("[player] SR ${b.width}x${b.height} kept model failed: ${x.message?.take(160)}") }
            }
            var mark: String? = null
            try {
                // the few layers the NPU cannot run (seen on the phone: the float model) run on the CPU instead of failing the whole model
                // first run compiles the graph for the NPU (slow) and saves it; later runs load the saved one
                val room = android.os.StatFs(ctx.filesDir.path).availableBytes >= NpuCache.ROOM
                if (!room) log("[player] SR ${b.width}x${b.height}: under ${NpuCache.ROOM shr 20} MB free on the phone, the compiled model is not saved")
                fun opts(dump: Boolean) = Npu.sessionOptions(be, contextFile = if (dump && room) ctxFile else null)
                var openMs = 0L
                // one compile at a time in the app: a second player (surface recreated mid-compile: back to the app, PiP) or the frame
                // bridge probe would compile the same model next to this one, delete its fresh file and fail to write the same one;
                // after waiting it loads the saved copy
                val s = synchronized(compileLock) {
                    if (closed) return // this player closed while another one was compiling
                    // older compiled copies of this model, and the separate .bin files older app versions wrote
                    ctx.filesDir.listFiles { f -> NpuCache.stale(f.name, tag, ctxFile.name) }?.forEach { it.delete() }
                    mark = ModelGuard.begin(ctx, m.file, ctxFile.name)
                    val t0 = System.currentTimeMillis()
                    val made = if (ctxFile.exists() && ctxFile.length() > 0)
                        try { e.createSession(ctxFile.absolutePath, opts(false)) } catch (x: Exception) { ctxFile.delete(); e.createSession(bytes, opts(true)) }
                    else e.createSession(bytes, opts(true))
                    openMs = System.currentTimeMillis() - t0
                    made
                }
                log("[player] SR ${b.width}x${b.height} session on $t (${m.file}) in ${openMs}ms (kept model: ${NpuWarm.missWhy()}), ${memory()}")
                val quant = try { outQuant(s, bytes) } catch (x: Throwable) { s.close(); throw x }
                val ib = ByteBuffer.allocateDirect(3 * b.width * b.height * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
                val tin = try { OnnxTensor.createTensor(e, ib, longArrayOf(1, 3, b.height.toLong(), b.width.toLong())) } catch (x: Throwable) { s.close(); throw x }
                if (tryModel(b, s, ib, tin, quant, m, ctxFile.name, mark!!)) return
            } catch (x: InterruptedException) { return // player closing: keep the compiled copy
            } catch (x: Throwable) { mark?.let { ModelGuard.end(ctx, it) }; log("[player] SR ${b.width}x${b.height} on $t failed: ${x.message?.take(200)}"); ctxFile.delete() }
        }
        b.state = State.FAILED
    }

    /** The app's memory (PSS) for the log: the kept model must not make it grow film after film (plan 2.7). Loader thread. */
    private fun memory() = try { "memory ${android.os.Debug.getPss() / 1024} MB" } catch (x: Throwable) { "memory ?" }

    /**
     * Loader thread: the speed test of a loaded model (on the render thread), then the hand-over to [b] (there too). The model is closed
     * unless it is handed over. True: [b] is settled (READY or SLOW) or the player closed; false: the test run threw, so the next model
     * (A16W8, fp16), or a fresh open of a kept one, gets its turn. Throws InterruptedException when the player closes meanwhile.
     * [mark] ([ModelGuard]) ends with the model here, or goes to [b] with it.
     */
    private fun tryModel(b: Bucket, s: OrtSession, ib: FloatBuffer, tin: OnnxTensor, quant: Pair<Float, Int>?, m: SrPolicy.ModelFile, key: String, mark: String): Boolean {
        val t = m.backend.tag
        fun drop() { try { s.close() } catch (x: Exception) { }; try { tin.close() } catch (x: Exception) { }; ModelGuard.end(ctx, mark) }
        if (closed) { drop(); return true } // the player closed while the model was compiling (it used to stay open: NPU memory held until the app died)
        // speed test on the render thread (it owns the shared output buffers): two runs, the first warms the NPU up. Burst asked for
        // explicitly: a model kept from the last film was left on a low power vote (close), and the film's runs keep this one.
        // close() runs on that thread too and sets `closed` first, so a test that still sees it false can still make and use them
        val done = java.util.concurrent.CountDownLatch(1); var testMs = Long.MAX_VALUE
        val test = Runnable {
            try { if (!closed) OrtSession.RunOptions().use { ro ->
                ro.addRunConfigEntry(PERF, "burst"); val o = output(quant != null)
                for (k in 0 until 2) { val w0 = System.currentTimeMillis(); s.run(mapOf(s.inputNames.first() to tin), emptySet(), mapOf(s.outputNames.first() to o), ro).close(); testMs = System.currentTimeMillis() - w0 }
            } }
            catch (x: Throwable) { log("[player] SR ${b.width}x${b.height} test failed: ${x.message?.take(200)}") }
            done.countDown()
        }
        if (!render.post(test)) { drop(); return true } // render thread gone: player closed
        // only close() interrupts this thread (loader.shutdownNow), on the render thread: by then the test is over or will see
        // `closed` and never touch the session, so it is closed here (it used to stay open)
        val finished = try { done.await(TEST_TIMEOUT_S, java.util.concurrent.TimeUnit.SECONDS) } catch (x: InterruptedException) { drop(); throw x }
        if (!finished) {
            // NPU stuck: closing the session under the running test could crash it, so it is closed on the render thread
            // once the test lets go. SLOW, not IDLE: idle made the next frame load it again (another test queued behind
            // the stuck one, one more open session each time)
            log("[player] SR ${b.width}x${b.height} test on $t did not finish in ${TEST_TIMEOUT_S} s: not used")
            b.testMs = TEST_TIMEOUT_S * 1000; b.state = State.SLOW
            if (!render.post { drop() }) drop()
            return true
        }
        if (closed) { drop(); return true }
        // the run itself threw (logged above): that is not "too slow", so the next model (A16W8, fp16) still gets its turn
        if (testMs == Long.MAX_VALUE) { drop(); return false }
        log("[player] SR ${b.width}x${b.height} test run on $t (${m.file}): ${testMs}ms per frame" + (quant?.let { ", 8-bit output (scale ${it.first}, zero ${it.second})" } ?: ""))
        // remembered in the device profile (fastest time kept), unless the phone is already warm: a hot phone measures slow.
        // A ladder student under its own name (npu-w8a8-lite), so the profile shows which model ran
        if (ThermalWatch.now(ctx) < Governor.MODERATE)
            try { DeviceProfiles.recordNeural(ctx, b.width, b.height, if (m.cacheFamily.isEmpty()) t else "$t-${m.cacheFamily}", testMs.toDouble()) } catch (x: Exception) { log("[player] SR time not kept: $x") }
        if (testMs > SrPolicy.LOAD_TEST_MAX_MS) { // slower than a 24 fps movie needs: never stutter, a smaller model or the GPU path takes over
            drop(); b.testMs = testMs; b.state = State.SLOW; return true
        }
        // handed over on the render thread, where close() runs: stored from here, a session could land after close() and stay open
        val handed = render.post {
            if (closed) { drop(); return@post }
            b.session = s; b.inBuf = ib; b.inTensor = tin; b.backend = t; b.testMs = testMs; b.key = key; b.family = m.family; b.file = m.file; b.mark = mark
            b.outScale = quant?.first ?: 0f; b.outZero = quant?.second ?: -1
            b.outLut = quant?.let { (sc, z) -> IntArray(256) { q -> Enhancer.Planes.pixel(q, sc, z) } }
            b.state = State.READY
            // keep at most two compiled models in memory (ABR streams switch between two sizes); only READY ones are
            // unloaded (one that failed or went slow must not become IDLE, which loads it again)
            buckets.filter { it !== b && it.session != null }.sortedBy { it.lastUsed }.dropLast(1)
                .forEach { o -> if (cur !== o && o.state == State.READY) { o.close(); o.state = State.IDLE } }
        }
        if (!handed) drop()
        return true
    }

    /**
     * (scale, zero point) of a model whose output is 8-bit (tools/srq/u8_output.py), null for a float output. Read from the model file,
     * not from the session: the compiled copy the NPU loads is a file ONNX Runtime wrote, which need not keep them. Throws when they are
     * missing (that model is then skipped like one that failed to load).
     */
    private fun outQuant(s: OrtSession, bytes: ByteArray): Pair<Float, Int>? {
        if ((s.outputInfo.values.first().info as? TensorInfo)?.type != OnnxJavaType.UINT8) return null
        val m = ModelMeta.props(bytes)
        val scale = m["aib.out_scale"]?.toFloatOrNull(); val zero = m["aib.out_zero"]?.toIntOrNull()
        require(scale != null && scale > 0f && scale.isFinite() && zero != null && zero in 0..255) { "8-bit output without aib.out_scale / aib.out_zero" }
        return scale to zero
    }

    /** Render thread: the output tensor for an 8-bit or a float model, made the first time one runs. */
    private fun output(u8: Boolean): OnnxTensor {
        val e = env!!; val shape = longArrayOf(1, 3, OUT_H.toLong(), OUT_W.toLong())
        if (u8) return planeTensor ?: ByteBuffer.allocateDirect(3 * OUT_W * OUT_H).order(ByteOrder.nativeOrder()).let { pb ->
            OnnxTensor.createTensor(e, pb, shape, OnnxJavaType.UINT8).also { planeTensor = it; planeBuf = pb }
        }
        return outTensor ?: ByteBuffer.allocateDirect(3 * OUT_W * OUT_H * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().let { ob ->
            OnnxTensor.createTensor(e, ob, shape).also { outTensor = it; outBuf = ob }
        }
    }

    /**
     * Render thread. RGBA8 input (rows top-first) -> NCHW float planes -> NPU -> RGBA8 output in [out]'s buffer, or, for an 8-bit model when
     * [gpuPlanes] is on, its planes as they came out (the presenter converts them; valid until the next run).
     */
    override fun run(slot: Enhancer.Slot, rgba: ByteBuffer, out: () -> ByteBuffer): Enhancer.Planes? {
        val bk = slot as Bucket
        val s = bk.session!!
        bk.lastUsed = System.nanoTime()
        val t0 = System.nanoTime()
        // bulk copy into plain arrays first: per-pixel buffer calls cost ~10x more on every frame
        val inb = bk.inBuf!!; val px = bk.width * bk.height; rgba.rewind()
        if (this.rgba.size != px) { this.rgba = IntArray(px); planes = FloatArray(3 * px) }
        rgba.asIntBuffer().get(this.rgba, 0, px); rgba.rewind()
        val src = this.rgba; val pl = planes; val little = ByteOrder.nativeOrder() == ByteOrder.LITTLE_ENDIAN
        val t1 = System.nanoTime()
        parallel(px) { _, lo, hi ->
            for (i in lo until hi) {
                val c = src[i]
                val r = if (little) c and 255 else (c ushr 24) and 255
                val g = (if (little) c ushr 8 else c ushr 16) and 255
                val b = (if (little) c ushr 16 else c ushr 8) and 255
                pl[i] = LUT[r]; pl[px + i] = LUT[g]; pl[2 * px + i] = LUT[b]
            }
        }
        inb.position(0); inb.put(pl, 0, 3 * px); inb.position(0)
        // NPU inference into the pinned output buffer
        val t2 = System.nanoTime()
        val u8 = bk.outZero >= 0
        s.run(mapOf(s.inputNames.first() to bk.inTensor!!), mapOf(s.outputNames.first() to output(u8))).close()
        val t3 = System.nanoTime()
        var handed: Enhancer.Planes? = null
        when {
            !u8 -> floatsToRgba(out())
            gpuPlanes -> handed = Enhancer.Planes(planeBuf!!, bk.outScale, bk.outZero)
            else -> bytesToRgba(planeBuf!!, bk.outLut!!, out())
        }
        val t4 = System.nanoTime()
        if (bk.mark != null && ++bk.healthy >= ModelGuard.HEALTHY) bk.proven()
        lastStages[0] = (t1 - t0) / 1e6; lastStages[1] = (t2 - t1) / 1e6; lastStages[2] = (t3 - t2) / 1e6; lastStages[3] = (t4 - t3) / 1e6
        return handed
    }

    /** Render thread: planes [run] handed over, converted here after all (the presenter could not show them). */
    fun toRgba(p: Enhancer.Planes, out: ByteBuffer) = bytesToRgba(p.buf, IntArray(256) { Enhancer.Planes.pixel(it, p.scale, p.zero) }, out)

    /** Float planes -> RGBA8. */
    private fun floatsToRgba(out: ByteBuffer) = planesToRgba(out, tmp, { outBuf!!.duplicate() }, { sb, a, n -> sb.get(a, 0, n) }) { a, i -> (a[i] * 255f + 0.5f).toInt().coerceIn(0, 255) }

    /** 8-bit planes -> RGBA8 through the 256-entry table ([Enhancer.Planes.pixel]: the same values the float output gave). */
    private fun bytesToRgba(src: ByteBuffer, lut: IntArray, out: ByteBuffer) =
        planesToRgba(out, tmpB, { src.duplicate() }, { sb, a, n -> sb.get(a, 0, n) }) { a, i -> lut[a[i].toInt() and 255] }

    /**
     * Three planes -> RGBA8, 4 cores, 16 rows at a time. Inline: [value] (the 0..255 of sample i) runs 11 million times a frame, so each
     * caller gets this loop with its own arithmetic in it and no call.
     */
    private inline fun <S : Buffer, A> planesToRgba(out: ByteBuffer, tmp: Array<Array<A>>, crossinline view: () -> S, crossinline read: (S, A, Int) -> Unit, crossinline value: (A, Int) -> Int) {
        val n = OUT_W * OUT_H; val opx = out.asIntBuffer(); val little = ByteOrder.nativeOrder() == ByteOrder.LITTLE_ENDIAN
        parallel(OUT_H) { j, r0, r1 ->
            val sb = view(); val dst = opx.duplicate(); val rr = tmp[j][0]; val gg = tmp[j][1]; val bb = tmp[j][2]; val ti = tmpI[j]
            var row = r0
            while (row < r1) {
                val rows = Math.min(16, r1 - row); val off = row * OUT_W; val len = rows * OUT_W
                for (c in 0 until 3) { sb.position(c * n + off); read(sb, tmp[j][c], len) }
                for (i in 0 until len) {
                    val r = value(rr, i); val g = value(gg, i); val b = value(bb, i)
                    ti[i] = if (little) r or (g shl 8) or (b shl 16) or (255 shl 24) else (r shl 24) or (g shl 16) or (b shl 8) or 255
                }
                dst.position(off); dst.put(ti, 0, len)
                row += rows
            }
        }
    }

    override fun dropSlow(slot: Enhancer.Slot, emaMs: Double, budgetMs: Double) {
        val bk = slot as Bucket
        bk.dropped.drop(emaMs); bk.state = State.SLOW; bk.close(); log("[player] SR ${bk.width}x${bk.height} too slow (${emaMs.toInt()}ms > ${budgetMs.toInt()}ms)")
    }

    /** Render thread, before [select]: a size dropped under a faster frame rate is loaded again when its time fits now. */
    fun retryDropped(budgetMs: Double) {
        for (b in buckets) if (b.state == State.SLOW) {
            val was = b.dropped.ms
            if (!b.dropped.retry(budgetMs)) continue
            log("[player] SR ${b.width}x${b.height} tried again (${was.toInt()}ms fits ${budgetMs.toInt()}ms now)")
            b.state = State.IDLE
        }
    }

    /** Render thread. */
    override fun dropFailed(slot: Enhancer.Slot, error: Throwable) {
        val bk = slot as Bucket
        bk.state = State.FAILED; bk.close(); log("[player] SR ${bk.width}x${bk.height} NPU error while playing, GPU path from now: ${error.message?.take(160)}")
    }

    /** Render thread. Sets [closed] before anything else: see [load]. The model used last stays open for the next film ([NpuWarm]). */
    override fun close() {
        closed = true
        loader.shutdownNow()
        buckets.filter { it.ready && it.key.isNotEmpty() }.maxByOrNull { it.lastUsed }?.let { k ->
            // one last run that leaves the NPU on a low power vote: a kept model must not hold it at burst clocks while no film plays.
            // A model that fails it is not kept
            val s = k.session!!
            if (k.mark == null) k.mark = ModelGuard.begin(ctx, k.file, k.key) // this run is the NPU's native code too
            val idle = try { OrtSession.RunOptions().use { ro ->
                ro.addRunConfigEntry(PERF_AFTER, "low_power_saver")
                s.run(mapOf(s.inputNames.first() to k.inTensor!!), emptySet(), mapOf(s.outputNames.first() to output(k.outZero >= 0)), ro).close()
            }; true } catch (x: Throwable) { log("[player] SR ${k.width}x${k.height} not kept for the next film: ${x.message?.take(120)}"); false }
            if (idle) {
                NpuWarm.put(ctx, NpuWarm.Model(k.key, s, k.inBuf!!, k.inTensor!!, if (k.outZero >= 0) k.outScale to k.outZero else null))
                k.session = null; k.inTensor = null; k.inBuf = null
            }
        }
        buckets.forEach { it.close() }
        try { outTensor?.close() } catch (e: Exception) { }; try { planeTensor?.close() } catch (e: Exception) { }; pool.shutdown()
    }
}
