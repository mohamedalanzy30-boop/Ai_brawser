package com.aib.media

/**
 * What this phone can do, measured once (first run, and again after an app or system update) and saved.
 * The player picks its path from here instead of testing models for every movie; the runtime gates stay as a safety net.
 * Phase 2 fills in measuring and storage; this is the shared contract other code reads.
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
    /** What this profile was measured on: app versionCode + Build.FINGERPRINT. A change means: measure again. */
    val measuredFor: String,
    val measuredAt: Long,
) {
    /** Fastest measured neural time for a model size, or null. */
    fun bestMs(w: Int, h: Int): Double? = neuralMs["${w}x$h"]?.values?.minOrNull()

    /** True only when a neural model of this size was measured within the 24 fps budget (41.7 ms + 15 %). */
    fun realtime(w: Int, h: Int, fps: Double = 24.0): Boolean = bestMs(w, h)?.let { it <= 1000.0 / fps * 1.15 } == true
}
