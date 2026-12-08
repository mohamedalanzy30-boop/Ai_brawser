package com.aib.media

/**
 * Phase 3 step A, "frame bridge" measurement (Settings > التشخيص > «قياس جسر الإطارات (تجريبي)»): frames of a page's video are
 * captured by a page script, posted to native code through a WebMessageListener, optionally run through the NPU, then uploaded
 * to a GL texture. This class holds the numbers and the continue / stop verdict. Pure Kotlin (unit-tested); the app feeds it.
 *
 * Continue condition (Basil): capture + transfer + neural + display within the 24 fps budget (41.7 ms + 15 %),
 * and the picture no more than two frames behind the audio.
 */
class FrameBridgeStats(private val warmupFrames: Int = 10) {
    /** One frame. Times in ms; null = not measured for this frame. */
    class Frame(
        val id: Int,
        val captureMs: Double,
        val transferMs: Double?,
        val neuralMs: Double?,
        val displayMs: Double?,
        /** JS capture start -> native display done, on the synced clock (includes waiting in queues). */
        val endToEndMs: Double?,
    ) {
        /** Picture behind audio when this frame's processing was done, in video frames (filled in from the page's ack). */
        var lagFrames: Double? = null
    }

    class Stat(val n: Int, val avg: Double, val worst: Double, val p95: Double)

    enum class Verdict { PASS, FAIL, INCOMPLETE }

    private val frames = LinkedHashMap<Int, Frame>()
    private var seen = 0

    @Synchronized fun add(f: Frame) { if (++seen > warmupFrames) frames[f.id] = f }

    /** @param lagSec video.currentTime (page, when the native "done" ack arrived) minus the frame's mediaTime */
    @Synchronized fun setLag(id: Int, lagSec: Double, fps: Double) { frames[id]?.lagFrames = lagFrames(lagSec, fps) }

    @get:Synchronized val measured get() = frames.size

    @Synchronized fun capture() = stat(frames.values.map { it.captureMs })
    @Synchronized fun transfer() = stat(frames.values.mapNotNull { it.transferMs })
    @Synchronized fun neural() = stat(frames.values.mapNotNull { it.neuralMs })
    @Synchronized fun display() = stat(frames.values.mapNotNull { it.displayMs })
    @Synchronized fun endToEnd() = stat(frames.values.mapNotNull { it.endToEndMs })
    @Synchronized fun lag() = stat(frames.values.mapNotNull { it.lagFrames })

    /** Per-frame sum of the four stages; frames that lack a stage that other frames have are left out. */
    @Synchronized fun sum(includeNeural: Boolean): Stat? = stat(frames.values.mapNotNull { f ->
        val t = f.transferMs ?: return@mapNotNull null
        val d = f.displayMs ?: return@mapNotNull null
        val n = if (includeNeural) f.neuralMs ?: return@mapNotNull null else 0.0
        f.captureMs + t + n + d
    })

    /**
     * PASS: average sum (with neural) <= [LIMIT_MS] and 95 % of frames no more than [MAX_LAG_FRAMES] behind the audio.
     * FAIL: either is over. INCOMPLETE: neural, transfer or lag not measured.
     */
    @Synchronized fun verdict(): Pair<Verdict, String> {
        val s = sum(true); val l = lag()
        val over = ArrayList<String>()
        val s0 = sum(false)
        if (s != null && s.avg > LIMIT_MS) over.add("sum ${f(s.avg)} ms > ${f(LIMIT_MS)} ms")
        else if (s == null && s0 != null && s0.avg > LIMIT_MS) over.add("sum without neural already ${f(s0.avg)} ms > ${f(LIMIT_MS)} ms")
        if (l != null && l.p95 > MAX_LAG_FRAMES) over.add("picture ${f(l.p95)} frames behind audio (95%) > ${f(MAX_LAG_FRAMES)}")
        if (over.isNotEmpty()) return Verdict.FAIL to over.joinToString("; ")
        val missing = ArrayList<String>()
        if (neural() == null) missing.add("neural")
        if (transfer() == null) missing.add("transfer")
        if (display() == null) missing.add("display")
        if (l == null) missing.add("A/V lag")
        if (missing.isNotEmpty()) return Verdict.INCOMPLETE to "not measured: " + missing.joinToString(", ")
        return Verdict.PASS to "sum ${f(s!!.avg)} ms <= ${f(LIMIT_MS)} ms, picture ${f(l!!.p95)} frames behind audio (95%) <= ${f(MAX_LAG_FRAMES)}"
    }

    /**
     * Copyable report in the style of the AI self-test.
     * @param labels names of what was timed, e.g. "transfer" -> "transfer (ArrayBuffer, clock-synced one-way +-0.4 ms)"
     * @param neuralNa reason shown when neural was not measured, e.g. "n/a (no NPU runtime on this device)"
     * @param knownNeuralMs a neural time measured elsewhere (SR Bench) to estimate the sum when neural is n/a here
     */
    @Synchronized fun report(header: List<String>, labels: Map<String, String> = emptyMap(), neuralNa: String? = null,
                             knownNeuralMs: Pair<String, Double>? = null, notes: List<String> = emptyList()): String {
        val sb = StringBuilder()
        header.forEach { sb.append(it).append('\n') }
        sb.append("frames measured: $measured (after $warmupFrames warm-up frames)\n")
        fun line(key: String, s: Stat?, unit: String = "ms", na: String = "n/a") {
            sb.append(labels[key] ?: key).append(": ")
            if (s == null) sb.append(na) else sb.append("avg ${f(s.avg)} $unit, worst ${f(s.worst)} $unit, 95% under ${f(s.p95)} $unit")
            sb.append('\n')
        }
        line("capture", capture())
        line("transfer", transfer())
        line("neural", neural(), na = neuralNa ?: "n/a")
        line("display", display())
        val withN = sum(true); val noN = sum(false)
        if (withN != null) line("sum capture+transfer+neural+display", withN)
        else {
            line("sum capture+transfer+display (no neural)", noN)
            if (noN != null && knownNeuralMs != null)
                sb.append("estimate with ${knownNeuralMs.first} ${f(knownNeuralMs.second)} ms: ${f(noN.avg + knownNeuralMs.second)} ms average (NOT measured together)\n")
        }
        line("end-to-end capture start -> display done", endToEnd())
        line("picture behind audio", lag(), unit = "frames")
        sb.append("budget 24 fps: ${f(BUDGET_24_MS)} ms + 15% = ${f(LIMIT_MS)} ms; max lag ${f(MAX_LAG_FRAMES)} frames\n")
        val (v, why) = verdict()
        sb.append("verdict: ").append(when (v) { Verdict.PASS -> "PASS, continue to step B"; Verdict.FAIL -> "FAIL, do not build step B"; Verdict.INCOMPLETE -> "INCOMPLETE" })
            .append(" ($why)\n")
        notes.forEach { sb.append(it).append('\n') }
        return sb.toString().trimEnd()
    }

    companion object {
        const val BUDGET_24_MS = 1000.0 / 24
        const val LIMIT_MS = BUDGET_24_MS * 1.15
        const val MAX_LAG_FRAMES = 2.0

        fun lagFrames(lagSec: Double, fps: Double) = lagSec * fps

        fun stat(v: List<Double>): Stat? {
            if (v.isEmpty()) return null
            val t = v.sorted()
            return Stat(t.size, t.average(), t.last(), t[Math.min(t.size - 1, (t.size * 0.95).toInt())])
        }

        /** Result of the clock handshake: native clock = page clock + [offsetMs], to within +-[rttMs]/2. */
        class Sync(val offsetMs: Double, val rttMs: Double)

        /**
         * NTP-style handshake. Each sample: page sends at t0 (page clock), native stamps tn (native clock),
         * page receives the answer at t1 (page clock). offset = tn - (t0 + t1) / 2; the sample with the shortest round trip wins.
         */
        fun clockOffset(samples: List<DoubleArray>): Sync? = samples.filter { it.size >= 3 && it[2] >= it[0] }
            .minByOrNull { it[2] - it[0] }?.let { Sync(it[1] - (it[0] + it[2]) / 2, it[2] - it[0]) }

        /** One-way time page -> native on the synced clock (never below 0: clock error). */
        fun oneWayMs(pageSendMs: Double, nativeRecvMs: Double, sync: Sync) = Math.max(0.0, nativeRecvMs - sync.offsetMs - pageSendMs)

        /** Frame rate from consecutive media times of presented frames (median interval, 5..120 fps), or null. */
        fun fpsFromMediaTimes(times: List<Double>): Double? {
            val d = times.zipWithNext { a, b -> b - a }.filter { it > 1.0 / 120 && it < 0.2 }.sorted()
            if (d.isEmpty()) return null
            return 1.0 / d[d.size / 2]
        }

        private fun f(x: Double) = String.format(java.util.Locale.US, "%.1f", x)
    }
}
