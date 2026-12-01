package com.aib.media

import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.File

/**
 * The one place that decides how an ONNX model is opened on the Snapdragon NPU (ONNX Runtime QNN EP, HTP backend).
 * The browser's player and SR Bench both open their models through here, so a time measured in SR Bench is a time
 * the browser would see with the same model.
 */
object Npu {
    /** How a model is run. [tag] is the name used in compiled-copy file names and in the status line. */
    enum class Backend(val tag: String, val label: String) {
        W8A8("npu-w8a8", "NPU 8bit"),   // 8-bit weights + 8-bit activations (QAT models)
        A16W8("npu-a16w8", "NPU"),      // 8-bit weights + 16-bit activations
        FP16("npu", "NPU fp16"),        // float model, run in fp16 on the HTP
        CPU("cpu", "CPU");              // reference only (seconds per frame at video sizes): SR Bench uses it for the float reference

        companion object { fun ofTag(t: String?): Backend? = entries.firstOrNull { it.tag == t } }
    }

    /** Chip name (e.g. SM8350 = Snapdragon 888, SM8750 = 8 Elite): an NPU-compiled model only runs on the chip it was compiled for. */
    val SOC: String by lazy {
        (if (android.os.Build.VERSION.SDK_INT >= 31) android.os.Build.SOC_MODEL else android.os.Build.HARDWARE)
            .replace(Regex("[^A-Za-z0-9]"), "").ifEmpty { "soc" }
    }

    /** The NPU (Hexagon HTP) user-space driver finds its DSP-side library through ADSP_LIBRARY_PATH. Call once before the first session. */
    fun prepare(ctx: Context) {
        android.system.Os.setenv("ADSP_LIBRARY_PATH", ctx.applicationInfo.nativeLibraryDir + ";/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp", true)
    }

    /** QNN HTP provider options used by the browser: burst clocks, highest graph optimisation, fp16 for float models. */
    fun qnnOptions(b: Backend): Map<String, String> =
        mapOf("backend_path" to "libQnnHtp.so", "htp_performance_mode" to "burst", "htp_graph_finalization_optimization_mode" to "3") +
            (if (b == Backend.FP16) mapOf("enable_htp_fp16_precision" to "1") else emptyMap())

    /**
     * Session options for [b].
     * @param contextFile when set, the compiled graph is saved there on the first run (later runs load it from that file instead)
     * @param allowCpuFallback the few layers the NPU cannot run go to the CPU instead of failing the whole model (browser default)
     * @param cpuThreads threads for [Backend.CPU]
     */
    fun sessionOptions(b: Backend, contextFile: File? = null, allowCpuFallback: Boolean = true, cpuThreads: Int = 4) = OrtSession.SessionOptions().apply {
        setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        if (b == Backend.CPU) { setIntraOpNumThreads(cpuThreads); return@apply }
        if (!allowCpuFallback) addConfigEntry("session.disable_cpu_ep_fallback", "1")
        if (contextFile != null) { addConfigEntry("ep.context_enable", "1"); addConfigEntry("ep.context_file_path", contextFile.absolutePath) }
        addQnn(qnnOptions(b))
    }
}
