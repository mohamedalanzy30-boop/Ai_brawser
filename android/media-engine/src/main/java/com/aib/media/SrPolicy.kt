package com.aib.media

/**
 * Pure decisions of the super-resolution path (no Android, no GL, no ONNX Runtime), so they can be unit-tested
 * and reused by every frame source. Moved unchanged from PlayerActivity.Renderer.
 */
object SrPolicy {
    /** Every SR model hands back the picture at the screen's height: the NPU itself scales the 4x result. */
    const val OUT_W = 2560; const val OUT_H = 1440

    /**
     * Fixed model input sizes (one compiled model each), smallest first. 1280x720 is the film x2 model: 2560x1440 is exactly twice
     * 720p. The APK carries 640x360 and 1280x720; the other sizes come from an NPU pack, and a size without a file fails at once, so
     * a 480p or 540p source ends at 1280x720.
     */
    val SIZES = listOf(640 to 360, 854 to 480, 960 to 540, 1174 to 660, 1280 to 720)
    const val MAX_IN_W = 1280; const val MAX_IN_H = 720
    /** Sources taller than this (1080p and up) are already sharp on this screen: GPU path. 20 lines over 720p, as 680 was for 660p. */
    const val NEURAL_MAX_H = 740

    /** A video model file tried for one size: [family] names it in the log, the per-film line and the device profile. */
    data class ModelFile(val family: String, val backend: Npu.Backend, val file: String) {
        /** Part of the compiled copy's name ([NpuCache.tag]): x4v3 keeps the names it had before the ladder (no compile again). */
        val cacheFamily get() = if (family == X4V3) "" else family
        /**
         * QNN options for this model alone. By default ONNX Runtime turns the float input into the model's 16-bit numbers on the CPU,
         * and the film x2 model that is left then does not compile for either chip (QNN_COMMON_ERROR_MEM_ALLOC on the HTP simulator,
         * 2026-12-29). With 0 the NPU does that step too, and the whole model compiles.
         */
        val npuOptions: Map<String, String> get() = if (family == FILM_2X) mapOf("offload_graph_io_quantization" to "0") else emptyMap()
    }
    const val X4V3 = "x4v3"
    /** The ladder's students that run at the 4x sizes (tools/srq/ladder), best first: lite, then the lighter lite_s. */
    val LADDER_4X = listOf("lite", "lite_s")
    /** The film x2 model (tools/srq/filmx2): 1280x720 only (its output is twice its input). */
    const val FILM_2X = "film_x2"

    /**
     * The files tried for one model size, in order; the first that passes the load test is used (a slow one ends the search, as
     * before). The ladder's students first: they are only on the phone when CI put them in its NPU pack after the phone measured them
     * (plan 3.4 / 3.6), so a student in the pack takes the place of x4v3. Then x4v3: W8A8 QAT, A16W8, fp16 (the APK: 640x360).
     * The ladder writes "a8w8qat" (its own name for the same W8A8 QAT models), x4v3 "w8a8qat".
     * 1280x720 has the film x2 model alone: A16W8 (W8A8 lost too much, 30 dB), then fp16, which the Snapdragon 888 does not have.
     */
    fun modelFiles(w: Int, h: Int): List<ModelFile> {
        val s = "${w}x$h"
        if (w * 2 == OUT_W && h * 2 == OUT_H) return listOf(
            ModelFile(FILM_2X, Npu.Backend.A16W8, "$FILM_2X-$s-a16w8.onnx"),
            ModelFile(FILM_2X, Npu.Backend.FP16, "$FILM_2X-$s.onnx"))
        return LADDER_4X.map { ModelFile(it, Npu.Backend.W8A8, "$it-$s-a8w8qat.onnx") } + listOf(
            ModelFile(X4V3, Npu.Backend.W8A8, "realesr-x4v3-$s-w8a8qat.onnx"),
            ModelFile(X4V3, Npu.Backend.A16W8, "realesr-x4v3-$s-a16w8.onnx"),
            ModelFile(X4V3, Npu.Backend.FP16, "realesr-x4v3-$s.onnx"))
    }

    /** Blank-frame test at load time: a model slower than this per frame is never used (24 fps movie = 41.7 ms + margin). */
    const val LOAD_TEST_MAX_MS = 55L

    /** States of one model size. */
    object State { const val IDLE = "idle"; const val LOADING = "loading"; const val READY = "ready"; const val SLOW = "slow"; const val FAILED = "failed" }

    /**
     * The smallest model that takes the picture without shrinking it; one that shrinks it at most 15 % if nothing fits.
     * Sources taller than [NEURAL_MAX_H] (1080p+) are already sharp on this screen: GPU path (returns -1).
     * @param sizes model input sizes in [SIZES] order, @param states their states, @param dw/dh the picture in display pixels
     * @return index into [sizes], or -1 for the GPU path
     */
    fun pick(sizes: List<Pair<Int, Int>>, states: List<String>, dw: Float, dh: Float): Int {
        if (dh > NEURAL_MAX_H) return -1
        fun scale(i: Int) = Math.min(sizes[i].first / dw, sizes[i].second / dh)
        val ok = sizes.indices.filter { states[it] != State.SLOW && states[it] != State.FAILED }
        return ok.firstOrNull { scale(it) >= 0.999f } ?: ok.lastOrNull()?.takeIf { scale(it) >= 0.85f } ?: -1
    }

    /** Largest rectangle of [aspect] centred in w x h: x, y, width, height. */
    fun fitRect(w: Int, hh: Int, aspect: Float): FloatArray {
        var cw = w.toFloat(); var ch = cw / aspect
        if (ch > hh) { ch = hh.toFloat(); cw = ch * aspect }
        return floatArrayOf((w - cw) / 2f, (hh - ch) / 2f, cw, ch)
    }

    /**
     * Frame rate from frame timestamps: the median of the last [WINDOW] intervals between 5 and 200 ms (the mean of their middle
     * half where the median sits between two paces), so a frame dropped now and then, a pulldown pattern or a variable frame rate
     * does not move it, and a pause, a seek (a jump either way) or the first frame
     * after them is not an interval at all. 30 until the first interval. Not thread-safe ([FilmRate] holds the lock).
     */
    class FpsMeter {
        private val dt = DoubleArray(WINDOW); private val sorted = DoubleArray(WINDOW)
        private var n = 0; private var next = 0; private var lastNs = 0L; private var has = false
        private var cached = 30.0; private var dirty = false
        /** Intervals behind [fps] (at most [WINDOW]). */
        val count get() = n
        val fps: Double get() {
            if (dirty) { System.arraycopy(dt, 0, sorted, 0, n); java.util.Arrays.sort(sorted, 0, n); cached = 1000 / middle(); dirty = false }
            return cached
        }
        /** The median interval; where it sits between two paces (3:2 pulldown gives 33 and 50 ms in turn, and the median would
         *  flip between 30 and 20 fps with every frame), the mean of the middle half instead. */
        private fun middle(): Double {
            if (n < 8 || sorted[Math.min(n - 1, n / 2 + 3)] <= sorted[Math.max(0, n / 2 - 3)] * 1.2) return sorted[n / 2]
            var s = 0.0; for (i in n / 4 until n - n / 4) s += sorted[i]
            return s / (n - 2 * (n / 4))
        }
        fun frame(nowNs: Long) {
            if (has) { val d = (nowNs - lastNs) / 1e6; if (d in 5.0..200.0) { dt[next] = d; next = (next + 1) % WINDOW; if (n < WINDOW) n++; dirty = true } }
            lastNs = nowNs; has = true
        }
        private companion object { const val WINDOW = 31 }
    }

    /**
     * The film's own frame rate and the frame budget from it, independent of how fast the pipeline draws: a model slower than the
     * film used to slow the measured rate down with it (the pipeline's render calls were the clock), so its budget grew and it was
     * never dropped. In order: the rate the stream declares ([declared], Format.frameRate) while it is sane (5 to 240 fps, and not
     * 10 % off the decoder's timestamps once there are enough of them: a 30 declared on a 25 fps film is 20 % off, and the other
     * way round would let a slow model stay); the presentation timestamps of the frames the decoder
     * releases ([mediaFrame]: every frame, the ones the pipeline never drew included); then the timestamps of the frames the
     * pipeline latched ([seenFrame], wall clock, so divided by [speed]); 30 until any of them is known.
     * Playback speed: faster than 1x keeps the 1x budget (the model is not marked slow for the rest of the film because of 2x;
     * the frames it cannot finish are replaced by newer ones), slower than 1x gets the longer budget.
     * The player's playback thread and the render thread both call in: every method holds the lock.
     */
    class FilmRate {
        private val media = FpsMeter(); private val seen = FpsMeter()
        private var declaredFps = 0.0
        @Volatile var speed = 1f
        /** Format.frameRate of the frame being shown (Format.NO_VALUE = -1 when the stream does not say). */
        @Synchronized fun declared(fps: Float) { declaredFps = fps.toDouble() }
        /** A frame the decoder is about to release, at its presentation time (media time: playback speed does not change it). */
        @Synchronized fun mediaFrame(presentationUs: Long) = media.frame(presentationUs * 1000)
        /** A frame the pipeline latched, at its SurfaceTexture timestamp (the decoder's release time, wall clock). */
        @Synchronized fun seenFrame(ns: Long) = seen.frame(ns)
        /** Frames per second of the film at 1x. */
        val fps: Double @Synchronized get() {
            val m = if (media.count >= MIN_INTERVALS) media.fps else 0.0
            val d = declaredFps
            if (d in 5.0..240.0 && (media.count < CHECK_INTERVALS || Math.abs(d / m - 1) <= 0.1)) return d
            if (m > 0) return m
            if (seen.count >= MIN_INTERVALS) return seen.fps / Math.max(speed, 0.1f)
            return 30.0
        }
        /** Time for one frame (ms): 1000 / fps, longer when the film plays slower than 1x, never shorter. */
        val budgetMs: Double get() = 1000.0 / (fps * Math.min(speed, 1f))
        private companion object { const val MIN_INTERVALS = 8; const val CHECK_INTERVALS = 16 }
    }

    /**
     * Runtime safety net: budget = 1000 / fps of the video. Average over budget +15 % for more than 5 frames and 1 s
     * (or one frame over 4x the budget once the clock runs) => this model size is too slow and is dropped.
     */
    /** Retries of a size dropped while playing, per player: a film that keeps switching frame rates settles on the GPU path. */
    const val DROP_RETRIES = 2

    /**
     * A model size dropped while playing for being slower than the film's frame budget. A slower part of the film (60 fps, then
     * 30) fits its time again: [retry] says to load it once more, at most [DROP_RETRIES] times in one player. A size slow in the
     * load test or the device profile, or one that failed, never comes here.
     */
    class Dropped {
        /** the frame time that got the size dropped; 0: not dropped (or taken back) */
        var ms = 0.0; private set
        private var retries = 0
        fun drop(frameMs: Double) { ms = frameMs }
        fun retry(budgetMs: Double): Boolean {
            if (ms <= 0 || ms > budgetMs || retries >= DROP_RETRIES) return false
            retries++; ms = 0.0
            return true
        }
    }

    class BudgetGate {
        var emaMs = 0.0; private set
        private var slowSince = 0L; private var slowFrames = 0
        fun reset() { emaMs = 0.0; slowSince = 0; slowFrames = 0 }
        /** @return true when the model must be dropped */
        fun feed(ms: Double, budgetMs: Double, nowNs: Long): Boolean {
            emaMs = if (emaMs == 0.0) ms else emaMs * 0.85 + ms * 0.15
            if (emaMs > budgetMs * 1.15 && ++slowFrames > 5) {
                if (slowSince == 0L) slowSince = nowNs else if (nowNs - slowSince > 1_000_000_000L || ms > budgetMs * 4) return true
            } else slowSince = 0L
            return false
        }
    }

    /** Default-behaviour switch: sizes the saved device profile already found too slow are not loaded again for every movie. */
    const val SKIP_KNOWN_SLOW = true

    /**
     * Starting state of each model size for a new player, from the saved [DeviceProfile]: a size whose measured time is over
     * the load-test limit starts as SLOW (it would fail the same test again); everything else starts IDLE as before.
     */
    fun initialStates(sizes: List<Pair<Int, Int>>, profile: DeviceProfile?, skipKnownSlow: Boolean = SKIP_KNOWN_SLOW): List<String> =
        sizes.map { (w, h) -> if (skipKnownSlow && profile?.knownSlow(w, h) == true) State.SLOW else State.IDLE }

    /**
     * Status line shown in the player (Arabic, as before).
     * @param note why the neural path is not used right now (heat / battery governor, no NPU, no pack), or null
     */
    fun statusText(vw: Int, vh: Int, aiWanted: Boolean, chosen: Pair<Int, Int>?, chosenState: String?, backendLabel: String, anySlow: Boolean, emaMs: Double, note: String? = null): String = when {
        !aiWanted -> "${vw}×${vh}  AI مطفأ"
        note != null && vh <= NEURAL_MAX_H -> "${vw}×${vh}  $note"
        chosen == null && anySlow && vh <= MAX_IN_H -> "${vw}×${vh}  العصبي أبطأ من الفيديو على هذا الحجم → تحسين GPU"
        chosen == null -> "${vw}×${vh}  مصدر عالي الدقة → تحسين GPU"
        chosenState == State.READY -> "✨ ${vw}×${vh} → 1440p عصبي ($backendLabel ${chosen.first}×${chosen.second})  ${emaMs.toInt()}ms"
        chosenState == State.LOADING || chosenState == State.IDLE -> "${vw}×${vh}  تجهيز النموذج العصبي ${chosen.first}×${chosen.second}…"
        else -> "${vw}×${vh}  العصبي غير متاح → تحسين GPU"
    }
}
