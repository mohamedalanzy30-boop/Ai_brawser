package com.aib.media

import java.io.File
import java.util.Locale

/**
 * One player run in one line, written when the player closes (the phone report shows the last [KEEP]): for the neural frames
 * the mean and 95th percentile of each stage (read, in, NPU, out) and of the whole frame, the same for the GPU frames, the
 * share of neural frames, the frames over the budget (1000/fps + 15%, the limit the player itself uses) and the hottest
 * thermal status seen, and how long it ran (and played: pauses left out) with the battery at its start and end ([battery]: percent per hour from the phone report).
 * A film sent to the background and opened again is two runs (each window surface has its own pipeline).
 * Plain JVM; per frame a few additions into fixed histograms, nothing allocated.
 */
class FilmStats {
    /** Times of one kind, rounded to 0.1 ms, up to 250 ms (longer ones count in a last bucket; their percentile is then the largest). */
    class Series {
        var n = 0; private set
        var max = 0.0; private set
        private var sum = 0.0
        private val hist = IntArray(BUCKETS + 1)
        fun add(ms: Double) {
            val v = if (ms.isFinite() && ms > 0) ms else 0.0
            n++; sum += v; if (v > max) max = v
            hist[minOf(BUCKETS.toLong(), Math.round(v / STEP)).toInt()]++
        }
        val mean: Double get() = if (n == 0) 0.0 else sum / n
        /** The smallest time that 95% of the frames stay within, to 0.1 ms. */
        fun p95(): Double {
            if (n == 0) return 0.0
            val need = Math.ceil(n * 0.95).toInt(); var c = 0
            for (i in hist.indices) { c += hist[i]; if (c >= need) return if (i == BUCKETS) max else i * STEP }
            return max
        }
        fun text() = String.format(Locale.US, "%.1f/%.1f", mean, p95())
    }

    val read = Series(); val input = Series(); val npu = Series(); val out = Series()
    val neural = Series(); val gpu = Series()
    var over = 0; private set
    var hottest = 0; private set
    private var model = ""

    /** A frame drawn from the model's picture: its four stages and the whole frame (ms), the budget (1000/fps), the model that drew it. */
    fun neuralFrame(read: Double, input: Double, npu: Double, out: Double, total: Double, budgetMs: Double, model: String) {
        this.read.add(read); this.input.add(input); this.npu.add(npu); this.out.add(out); neural.add(total)
        if (total > budgetMs * OVER) over++
        if (this.model != model) this.model = model
    }
    /** A frame the GPU shader drew (no model, a model still loading, or one dropped as slow or failed). */
    fun gpuFrame(total: Double, budgetMs: Double) { gpu.add(total); if (total > budgetMs * OVER) over++ }
    /** PowerManager thermal status (0 none ... 6 shutdown). */
    fun heat(status: Int) { if (status > hottest) hottest = status }

    val frames: Int get() = neural.n + gpu.n

    /** The run in one line, or null when under a second of frames was drawn (nothing worth keeping). */
    fun summary(video: String, fps: Double, extra: String = ""): String? {
        val n = frames
        if (n < MIN_FRAMES) return null
        val pct = { k: Int -> String.format(Locale.US, "%.1f%%", 100.0 * k / n) }
        val sb = StringBuilder()
        sb.append(video).append(String.format(Locale.US, " @%.1ffps, ", fps)).append(n).append(" frames: neural ").append(pct(neural.n))
        if (neural.n > 0) sb.append(" (").append(model).append(')')
        sb.append(", over budget ").append(pct(over)).append(", heat ").append(hottest)
        if (extra.isNotEmpty()) sb.append(", ").append(extra)
        if (neural.n > 0) sb.append(" | neural ms mean/p95: read ").append(read.text()).append(" in ").append(input.text())
            .append(" NPU ").append(npu.text()).append(" out ").append(out.text()).append(" frame ").append(neural.text())
        if (gpu.n > 0) sb.append(" | GPU frame ").append(gpu.text())
        return sb.toString()
    }

    /**
     * Time the film was actually playing: the gaps between drawn frames, each counted up to [MAX_GAP_NS] (a pause, a seek or the
     * player in the background draws nothing, and its gap counts no more than one slow frame). Render thread only.
     */
    class PlayClock {
        private var last = 0L; private var has = false; private var ns = 0L
        fun frame(nowNs: Long) { if (has) ns += (nowNs - last).coerceIn(0L, MAX_GAP_NS); last = nowNs; has = true }
        val minutes: Double get() = ns / 60e9
        companion object { const val MAX_GAP_NS = 250_000_000L }
    }

    /** The battery at one moment: its level in percent (null: unreadable) and whether power was connected (null: unknown). */
    data class Battery(val percent: Int?, val plugged: Boolean?) {
        companion object {
            val UNKNOWN = Battery(null, null)
            /** From the extras of the battery broadcast (BatteryManager.EXTRA_LEVEL / EXTRA_SCALE / EXTRA_PLUGGED, -1 when missing). */
            fun of(level: Int, scale: Int, plugged: Int) = Battery(
                if (level >= 0 && scale > 0) Math.round(100.0 * level / scale).toInt().coerceIn(0, 100) else null,
                if (plugged >= 0) plugged != 0 else null)
        }
    }

    companion object {
        /**
         * How long the run took, how much of it the film played ([playing], pauses left out: percent per hour is of this) and the
         * battery at its start and end, e.g. "31.4 min, playing 28.0 min, battery 83->71% (on battery)". "(charging)" when
         * power was connected at the start, at the end or in between ([chargedBetween]): those percent say nothing of the film's
         * cost; "(power ?)" when that could not be read.
         */
        fun battery(minutes: Double, playing: Double, start: Battery, end: Battery, chargedBetween: Boolean): String {
            val pct = { b: Battery -> b.percent?.toString() ?: "?" }
            val power = when {
                chargedBetween || start.plugged == true || end.plugged == true -> "charging"
                start.plugged == false && end.plugged == false -> "on battery"
                else -> "power ?"
            }
            val m = { v: Double -> if (v.isFinite() && v > 0) v else 0.0 }
            return String.format(Locale.US, "%.1f min, playing %.1f min, battery %s->%s%% (%s)", m(minutes), m(playing), pct(start), pct(end), power)
        }

        const val STEP = 0.1
        const val BUCKETS = 2500
        const val OVER = 1.15
        const val MIN_FRAMES = 24
        const val KEEP = 50

        /** Adds [line] (with the time in front) to [file], keeping its last [keep] lines. Two films can end at once (one closing as the next opens). */
        @Synchronized fun append(file: File, line: String, at: Long = System.currentTimeMillis(), keep: Int = KEEP) {
            val stamp = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(java.util.Date(at))
            val old = if (file.exists()) file.readLines() else emptyList()
            val all = (old + "$stamp $line").takeLast(keep)
            val tmp = File(file.parentFile, file.name + ".tmp")
            tmp.writeText(all.joinToString("\n", postfix = "\n"))
            java.nio.file.Files.move(tmp.toPath(), file.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING)
        }
    }
}
