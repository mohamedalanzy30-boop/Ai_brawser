package com.aib.media

/**
 * Frame times of the AI self-test (Settings > التشخيص > «اختبار الذكاء الاصطناعي»), and its copyable report.
 * Pure Kotlin: the player feeds it one call per shown frame.
 */
class SelfTestStats(private val warmupFrames: Int = 24, val targetFrames: Int = 240) {
    private val times = HashMap<String, MutableList<Double>>()
    private val order = ArrayList<String>()
    private var settledSeen = 0
    var unsettledFrames = 0; private set
    var modelSize: String? = null; private set

    /** @param settled false while a neural model is still being prepared for this picture (those frames are not counted) */
    @Synchronized fun add(path: String, ms: Double, settled: Boolean, slotSize: String? = null) {
        if (!settled) { unsettledFrames++; return }
        if (++settledSeen <= warmupFrames) return
        times.getOrPut(path) { order.add(path); ArrayList() }.add(ms)
        if (slotSize != null && path != "GPU") modelSize = slotSize
    }

    @get:Synchronized val measured get() = times.values.sumOf { it.size }
    val done get() = measured >= targetFrames

    /** The path most measured frames went through (GPU, NPU 8bit, NPU, NPU fp16), or null if nothing was measured. */
    @get:Synchronized val mainPath get() = order.maxByOrNull { times[it]!!.size }

    @Synchronized fun report(header: List<String>, notes: List<String> = emptyList()): String {
        val sb = StringBuilder()
        header.forEach { sb.append(it).append('\n') }
        val main = mainPath
        if (main == null) {
            sb.append("path: none\n").append("no frame measured (the clip did not play, or the model was still being prepared)\n")
        } else {
            val t = times[main]!!.sorted()
            val avg = t.average(); val worst = t.last(); val p95 = t[Math.min(t.size - 1, (t.size * 0.95).toInt())]
            sb.append("path: ").append(main).append('\n')
            modelSize?.takeIf { main != "GPU" }?.let { sb.append("model: ").append(it).append('\n') }
            sb.append("frames measured: ${t.size} (after $warmupFrames warm-up frames)\n")
            sb.append("frame time: average ${f(avg)} ms, worst ${f(worst)} ms, 95% under ${f(p95)} ms\n")
            for ((fps, budget) in listOf(24 to 1000.0 / 24, 30 to 1000.0 / 30)) {
                val verdict = when {
                    worst <= budget -> "yes, every frame"
                    avg <= budget -> "yes on average, ${t.count { it > budget }} frames over"
                    avg <= budget * 1.15 -> "no, but within the player's +15% margin (${f(budget * 1.15)} ms)"
                    else -> "no"
                }
                sb.append("within $fps fps budget (${f(budget)} ms): $verdict\n")
            }
            if (order.size > 1) sb.append("path changed during the test: " + order.joinToString(", ") { "$it ${times[it]!!.size} frames" } + "\n")
        }
        if (unsettledFrames > 0) sb.append("frames shown while the model was being prepared (not counted): $unsettledFrames\n")
        notes.forEach { sb.append(it).append('\n') }
        return sb.toString().trimEnd()
    }

    private fun f(x: Double) = String.format(java.util.Locale.US, "%.1f", x)
}
