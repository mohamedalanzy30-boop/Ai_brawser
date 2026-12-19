package com.aib.media

/**
 * Pure decisions of the super-resolution path (no Android, no GL, no ONNX Runtime), so they can be unit-tested
 * and reused by every frame source. Moved unchanged from PlayerActivity.Renderer.
 */
object SrPolicy {
    /** Every SR model hands back the picture at the screen's height: the NPU itself scales the 4x result. */
    const val OUT_W = 2560; const val OUT_H = 1440

    /**
     * Fixed model input sizes (one compiled model each), smallest first. 1280x720 is the ladder's 2x model (plan 3.5): 2560x1440 is
     * exactly twice 720p. The APK carries 640x360 only; the other sizes come from an NPU pack, and a size without a file fails at once.
     */
    val SIZES = listOf(640 to 360, 854 to 480, 960 to 540, 1174 to 660, 1280 to 720)
    const val MAX_IN_W = 1280; const val MAX_IN_H = 720
    /** Sources taller than this (1080p and up) are already sharp on this screen: GPU path. 20 lines over 720p, as 680 was for 660p. */
    const val NEURAL_MAX_H = 740

    /** A video model file tried for one size: [family] names it in the log, the per-film line and the device profile. */
    data class ModelFile(val family: String, val backend: Npu.Backend, val file: String) {
        /** Part of the compiled copy's name ([NpuCache.tag]): x4v3 keeps the names it had before the ladder (no compile again). */
        val cacheFamily get() = if (family == X4V3) "" else family
    }
    const val X4V3 = "x4v3"
    /** The ladder's students that run at the 4x sizes (tools/srq/ladder), best first: lite, then the lighter lite_s. */
    val LADDER_4X = listOf("lite", "lite_s")
    /** The ladder's 2x student: 1280x720 only (its output is twice its input). */
    const val LADDER_2X = "unshuf720"

    /**
     * The files tried for one model size, in order; the first that passes the load test is used (a slow one ends the search, as
     * before). The ladder's students first: they are only on the phone when CI put them in its NPU pack after the phone measured them
     * (plan 3.4 / 3.6), so a student in the pack takes the place of x4v3. Then x4v3: W8A8 QAT, A16W8, fp16 (the APK: 640x360).
     * The ladder writes "a8w8qat" (its own name for the same W8A8 QAT models), x4v3 "w8a8qat".
     */
    fun modelFiles(w: Int, h: Int): List<ModelFile> {
        val s = "${w}x$h"
        if (w * 2 == OUT_W && h * 2 == OUT_H) return listOf(ModelFile(LADDER_2X, Npu.Backend.W8A8, "$LADDER_2X-$s-a8w8qat.onnx"))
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

    /** Frame rate of the video as it arrives (exponential average of frame intervals between 5 and 200 ms). */
    class FpsMeter {
        var fps = 30.0; private set
        private var lastNs = 0L
        fun frame(nowNs: Long) {
            if (lastNs > 0) { val dt = (nowNs - lastNs) / 1e6; if (dt in 5.0..200.0) fps = fps * 0.9 + (1000 / dt) * 0.1 }
            lastNs = nowNs
        }
    }

    /**
     * Runtime safety net: budget = 1000 / fps of the video. Average over budget +15 % for more than 5 frames and 1 s
     * (or one frame over 4x the budget once the clock runs) => this model size is too slow and is dropped.
     */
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
