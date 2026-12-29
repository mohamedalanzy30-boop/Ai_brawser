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

    /**
     * The ONNX Runtime and QNN versions in build.gradle.kts (NpuCacheTest compares them), part of a compiled copy's name: a graph compiled
     * by other versions is compiled again instead of being loaded by libraries that did not make it.
     */
    const val RUNTIME = "ort1.29.0-qnn2.52.0"

    /** Chip name (e.g. SM8350 = Snapdragon 888, SM8750 = 8 Elite): an NPU-compiled model only runs on the chip it was compiled for. */
    val SOC: String by lazy {
        (if (android.os.Build.VERSION.SDK_INT >= 31) android.os.Build.SOC_MODEL else android.os.Build.HARDWARE)
            .replace(Regex("[^A-Za-z0-9]"), "").ifEmpty { "soc" }
    }

    /** Folder of the HTP libraries when they come from a downloaded NPU pack (builds with -Ppacks=true); null = APK, as before. */
    @Volatile var packLibDir: File? = null; private set

    /**
     * The NPU (Hexagon HTP) user-space driver finds its DSP-side library (libQnnHtpV<n>Skel.so) through ADSP_LIBRARY_PATH.
     * Call once before the first session. With an installed pack, its lib folder goes first and its ARM-side libraries
     * are loaded here by full path, so ONNX Runtime's later loads by name find them already loaded.
     */
    fun prepare(ctx: Context) {
        val pack = Packs.active(ctx)
        val dir = pack?.let { Packs.libDir(ctx, it.htp) }?.takeIf { File(it, "libQnnHtp.so").isFile }
        if (pack != null && dir != null) packLibDir = if (preload(dir, pack.htp).all { it.second }) dir else null
        android.system.Os.setenv("ADSP_LIBRARY_PATH", (packLibDir?.let { it.absolutePath + ";" } ?: "") + ctx.applicationInfo.nativeLibraryDir + ";" + VENDOR_DSP_PATHS, true)
    }

    /** DSP library folders of the phone's own firmware (searched after the app's folders). */
    const val VENDOR_DSP_PATHS = "/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp"

    /**
     * Loads the ARM-side HTP libraries of [dir] by full path, dependencies first. Returns (file name, loaded) per library;
     * a missing file counts as not loaded. The Skel is not loaded here: the DSP reads it through ADSP_LIBRARY_PATH.
     */
    fun preload(dir: File, htp: Int): List<Pair<String, Boolean>> =
        PackCatalog.libsFor(htp).filter { !it.contains("Skel") }.map { n ->
            val f = File(dir, n)
            n to (f.isFile && try { System.load(f.absolutePath); true } catch (e: Throwable) { android.util.Log.w("AIB", "[player] pack library $n not loaded: $e"); false })
        }

    /** The NPU can be tried at all: HTP libraries in the APK (normal build) or in an installed pack. */
    fun hasLibs(ctx: Context) = packLibDir != null || File(ctx.applicationInfo.nativeLibraryDir, "libQnnHtp.so").isFile

    /** backend_path for ONNX Runtime: the pack's libQnnHtp.so by full path, or the APK's by name (as before). */
    fun backendPath(): String = packLibDir?.let { File(it, "libQnnHtp.so").absolutePath } ?: "libQnnHtp.so"

    /** QNN HTP provider options used by the browser: burst clocks, highest graph optimisation, fp16 for float models. */
    fun qnnOptions(b: Backend, backendPath: String = backendPath()): Map<String, String> =
        mapOf("backend_path" to backendPath, "htp_performance_mode" to "burst", "htp_graph_finalization_optimization_mode" to "3") +
            (if (b == Backend.FP16) mapOf("enable_htp_fp16_precision" to "1") else emptyMap())

    /**
     * Session options for [b].
     * @param contextFile when set, the compiled graph is saved there on the first run (later runs load it from that file instead),
     *   embedded in that one file (ep.context_embed_mode 1): ONNX Runtime 1.29 writes it to a separate .bin by default, which the
     *   player's cache cleanup deleted as a stale file, so the saved copy never loaded and every film compiled the model again
     * @param allowCpuFallback the few layers the NPU cannot run go to the CPU instead of failing the whole model (browser default)
     * @param cpuThreads threads for [Backend.CPU]
     * @param backendPath libQnnHtp.so to open (SR Bench's library-folder test passes a full path)
     * @param extra more QNN provider options (SR Bench's compile test: the chip and its fast memory, which the player does not name)
     */
    fun sessionOptions(b: Backend, contextFile: File? = null, allowCpuFallback: Boolean = true, cpuThreads: Int = 4, backendPath: String = backendPath(), extra: Map<String, String> = emptyMap()) = OrtSession.SessionOptions().apply {
        setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        if (b == Backend.CPU) { setIntraOpNumThreads(cpuThreads); return@apply }
        if (!allowCpuFallback) addConfigEntry("session.disable_cpu_ep_fallback", "1")
        if (contextFile != null) { addConfigEntry("ep.context_enable", "1"); addConfigEntry("ep.context_file_path", contextFile.absolutePath); addConfigEntry("ep.context_embed_mode", "1") }
        addQnn(qnnOptions(b, backendPath) + extra)
    }
}
