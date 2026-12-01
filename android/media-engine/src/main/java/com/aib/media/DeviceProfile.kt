package com.aib.media

/**
 * What this phone can do, measured once (first run, and again after an app or system update) and saved.
 * The player picks its path from here instead of testing models for every movie; the runtime gates stay as a safety net.
 * Measuring and storage: [DeviceProfiles]. Pure (no Android): encoding and the decisions below are unit-tested.
 */
data class DeviceProfile(
    /** Chip name, e.g. SM8750 (see [Npu.SOC]). */
    val soc: String,
    /** Hexagon HTP version (68, 69, 73, 75, 79...), or 0 when there is no usable NPU. */
    val htp: Int,
    /** Neural ms per frame by model size ("640x360") and backend tag ("npu-w8a8"); absent = not measured / not available. */
    val neuralMs: Map<String, Map<String, Double>>,
    val webGpu: Boolean,
    val hdrDisplay: Boolean,
    /** Screen height in pixels in landscape (short side). */
    val screenHeight: Int,
    /** What this profile was measured on: app versionCode + Build.FINGERPRINT (+ NPU pack). A change means: measure again. */
    val measuredFor: String,
    val measuredAt: Long,
) {
    /** Fastest measured neural time for a model size, or null. */
    fun bestMs(w: Int, h: Int): Double? = neuralMs["${w}x$h"]?.values?.minOrNull()

    /** True only when a neural model of this size was measured within the 24 fps budget (41.7 ms + 15 %). */
    fun realtime(w: Int, h: Int, fps: Double = 24.0): Boolean = bestMs(w, h)?.let { it <= 1000.0 / fps * 1.15 } == true

    /** The phone has a known NPU (an NPU pack can be offered for it). */
    val npu: Boolean get() = htp > 0

    /**
     * The player may try the NPU: a known HTP chip, or a Qualcomm phone on Android 11 or older whose chip name is not
     * reported (Npu.SOC is then Build.HARDWARE = "qcom") and whose board name we do not know: tried as before, the load
     * test decides. Everything else (MediaTek, Exynos, Tensor, emulators, unknown Snapdragons) goes straight to the GPU path.
     */
    fun mayTryNpu(): Boolean = htp > 0 || soc.equals("qcom", ignoreCase = true)

    /**
     * The player's load test already found this size too slow on this phone (its best time is over [maxMs]): skip it
     * without loading the model again. Not measured = not known slow (the load test runs as before).
     */
    fun knownSlow(w: Int, h: Int, maxMs: Long = SrPolicy.LOAD_TEST_MAX_MS): Boolean = bestMs(w, h)?.let { it > maxMs } == true

    /** Same profile with one more measurement; a size + backend keeps its fastest time (a hot phone never makes it worse). */
    fun withNeural(w: Int, h: Int, backend: String, ms: Double): DeviceProfile {
        val k = "${w}x$h"
        val old = neuralMs[k].orEmpty()
        val v = old[backend]?.let { minOf(it, ms) } ?: ms
        return copy(neuralMs = neuralMs + (k to (old + (backend to v))))
    }

    /** One "key=value" per line; neural times as "neural.640x360.npu-w8a8=25.3". */
    fun encode(): String = buildString {
        append("v=1\n")
        append("soc=").append(soc).append('\n')
        append("htp=").append(htp).append('\n')
        append("webGpu=").append(webGpu).append('\n')
        append("hdrDisplay=").append(hdrDisplay).append('\n')
        append("screenHeight=").append(screenHeight).append('\n')
        append("measuredFor=").append(measuredFor.replace('\n', ' ')).append('\n')
        append("measuredAt=").append(measuredAt).append('\n')
        for ((size, m) in neuralMs.toSortedMap()) for ((be, ms) in m.toSortedMap()) append("neural.").append(size).append('.').append(be).append('=').append(ms).append('\n')
    }

    /** Short Arabic + numbers summary for Settings («قدرات الجهاز»). */
    fun summary(): String = buildString {
        append("المعالج: ").append(soc).append(if (htp > 0) "  (NPU V$htp)" else "  (بدون معالج عصبي مدعوم)").append('\n')
        append("WebGPU: ").append(if (webGpu) "متاح" else "غير متاح أو لم يُقس بعد").append('\n')
        append("شاشة HDR: ").append(if (hdrDisplay) "نعم" else "لا").append('\n')
        append("ارتفاع الشاشة: ").append(screenHeight).append('\n')
        if (neuralMs.isEmpty()) append("زمن العصبي: لم يُقس بعد (يُقاس أول مرة يُفتح فيها فيلم بهذا الحجم)")
        else {
            append("زمن العصبي لكل إطار:")
            for ((size, m) in neuralMs.toSortedMap(compareBy { it.substringBefore('x').toIntOrNull() ?: 0 }))
                for ((be, ms) in m) append("\n  ").append(size).append(' ').append(Npu.Backend.ofTag(be)?.label ?: be).append(": ").append("%.1f".format(java.util.Locale.US, ms)).append(" ms")
        }
    }

    companion object {
        /** Reads [encode]'s text; null when it is missing or broken (then the profile is measured again). */
        fun decode(text: String?): DeviceProfile? {
            if (text.isNullOrBlank()) return null
            val kv = HashMap<String, String>()
            val neural = LinkedHashMap<String, MutableMap<String, Double>>()
            for (line in text.lines()) {
                val i = line.indexOf('='); if (i <= 0) continue
                val k = line.substring(0, i); val v = line.substring(i + 1)
                if (k.startsWith("neural.")) {
                    val rest = k.removePrefix("neural."); val dot = rest.indexOf('.'); if (dot <= 0) continue
                    val ms = v.toDoubleOrNull() ?: continue
                    neural.getOrPut(rest.substring(0, dot)) { LinkedHashMap() }[rest.substring(dot + 1)] = ms
                } else kv[k] = v
            }
            if (kv["v"] != "1") return null
            return try {
                DeviceProfile(kv.getValue("soc"), kv.getValue("htp").toInt(), neural, kv["webGpu"] == "true", kv["hdrDisplay"] == "true",
                    kv.getValue("screenHeight").toInt(), kv.getValue("measuredFor"), kv.getValue("measuredAt").toLong())
            } catch (e: Exception) { null }
        }

        /** Measure again: nothing saved, or saved for another app version / system build / NPU pack. */
        fun stale(saved: DeviceProfile?, measuredFor: String) = saved == null || saved.measuredFor != measuredFor
    }
}
