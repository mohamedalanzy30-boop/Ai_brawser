package com.aib.srbench

import ai.onnxruntime.OnnxJavaType
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import android.os.Build
import com.aib.media.HtpMap
import com.aib.media.Npu
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Two questions about compiling the video model for the phone's NPU, on the browser's 640x360 W8A8 model with 8-bit output:
 *
 * 1. Does a copy compiled ahead of time (tools/srq/precompile.py) open and give the same picture, without the compiler library
 *    libQnnHtpPrepare.so (39 of the browser's 76 MB)? It is opened first in this process, then /proc/self/maps says whether that library
 *    was loaded.
 * 2. Is the phone's own compile faster per frame when it is told the chip and its fast memory (VTCM)? The player names neither, and on the
 *    simulator the compiler then plans for 4 MB; the 8 Elite has 8. The compiled copy says what it was planned for ("vtcm_size=").
 *
 * Every way is timed twice, the second round in reverse order from the saved copies, so a phone that warms up does not favour one.
 */
class CompileTestActivity : ReportActivity("NPU compile test") {
    private companion object {
        const val W = 640; const val H = 360; const val OUT = 3 * 2560 * 1440
        const val RUNS = 20
        const val MODEL = "a8w8u8-640x360"
        /** HTP version -> Qualcomm SoC number and VTCM in MB, as in tools/srq/precompile.py. */
        val CHIPS = mapOf(79 to (69 to 8), 68 to (30 to 4))
    }

    /** One way to get the compiled model: [saved] is the copy the phone writes, null for the file compiled ahead of time. */
    private class Way(val name: String, val extra: Map<String, String> = emptyMap(), val saved: File? = null) {
        val medians = ArrayList<Double>(); var out: ByteArray? = null
    }

    private val env by lazy { OrtEnvironment.getEnvironment() }
    private val input by lazy {
        val rnd = java.util.Random(1)
        ByteBuffer.allocateDirect(3 * W * H * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
            .apply { repeat(3 * W * H) { put((0.5 + rnd.nextGaussian() * 0.1).coerceIn(0.0, 1.0).toFloat()) }; rewind() }
    }

    override fun test() {
        say("NPU model compiled ahead of time  ${java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())}")
        say("device ${Build.MODEL} android ${Build.VERSION.RELEASE} soc ${Npu.SOC} board ${Build.BOARD}")
        val htp = HtpMap.htpOf(Npu.SOC, Build.BOARD)
        val (soc, vtcm) = CHIPS[htp] ?: run { say("RESULT: no model compiled for this chip (HTP V$htp)"); return }
        say("HTP V$htp, SoC number $soc, VTCM $vtcm MB")
        Npu.prepare(this)
        val source: File; val made: File
        try { source = asset("$MODEL.onnx"); made = asset("$MODEL-v$htp.onnx") }
        catch (e: java.io.IOException) { say("RESULT: this build carries no compiled models (sr-bench-apk.yml puts them in): ${e.message}"); return }

        fun saved(n: String) = File(filesDir, "compiletest_$n.onnx").apply { delete() }
        val ahead = Way("ahead of time")
        val app = Way("phone, as the player", saved = saved("app"))
        val ways = listOf(ahead, app,
            Way("phone, $vtcm MB VTCM", mapOf("vtcm_mb" to "$vtcm"), saved("vtcm")),
            Way("phone, chip + $vtcm MB", mapOf("soc_model" to "$soc", "htp_arch" to "$htp", "vtcm_mb" to "$vtcm"), saved("chip")))

        say("\n== round 1: open (the phone compiles), then $RUNS frames ==")
        for (w in ways) {
            round(w, w.saved?.let { source } ?: made, compile = w.saved != null)
            if (w === ahead) say("   compiler library loaded: ${if (File("/proc/self/maps").readText().contains("libQnnHtpPrepare")) "YES" else "no"}")
        }
        say("\n== round 2: reverse order, opened from the compiled copies ==")
        for (w in ways.asReversed()) if (w.out != null) round(w, w.saved ?: made, compile = false)

        say("\n== result ==")
        for (w in ways) say("%-24s %s ms  %s".format(w.name, w.medians.joinToString(" / ") { "%.1f".format(it) }, when {
            w.out == null -> "FAILED"
            w === app || app.out == null -> ""
            else -> w.out!!.indices.count { w.out!![it] != app.out!![it] }.let { if (it == 0) "same picture" else "$it of $OUT values differ" }
        }))
        filesDir.listFiles { f -> f.name.startsWith("compiletest_") }?.forEach { it.delete() }
        say("\ndone. اكبس «نسخ» والصق التقرير بالمحادثة.")
    }

    /** A model of this APK (assets/ctx) as a file: ONNX Runtime opens and saves compiled copies by path. */
    private fun asset(name: String) = File(filesDir, "compiletest_$name").also { f -> assets.open("ctx/$name").use { i -> f.outputStream().use { i.copyTo(it, 1 shl 16) } } }

    /** Opens [model] as [w] says, times it like the player runs it (output into one kept buffer) and keeps the last picture. */
    private fun round(w: Way, model: File, compile: Boolean) {
        say("${w.name}…") // the last line of the report if this one crashes
        try {
            val t0 = System.nanoTime()
            Npu.sessionOptions(Npu.Backend.W8A8, contextFile = if (compile) w.saved else null, extra = w.extra).use { o ->
                env.createSession(model.absolutePath, o).use { s ->
                    val open = (System.nanoTime() - t0) / 1e6
                    val out = ByteBuffer.allocateDirect(OUT).order(ByteOrder.nativeOrder())
                    val ts = DoubleArray(RUNS)
                    OnnxTensor.createTensor(env, input, longArrayOf(1, 3, H.toLong(), W.toLong())).use { tin ->
                        OnnxTensor.createTensor(env, out, longArrayOf(1, 3, 1440, 2560), OnnxJavaType.UINT8).use { tout ->
                            for (r in 0..RUNS) {
                                val a = System.nanoTime()
                                s.run(mapOf(s.inputNames.first() to tin), emptySet(), mapOf(s.outputNames.first() to tout)).close()
                                if (r > 0) ts[r - 1] = (System.nanoTime() - a) / 1e6
                            }
                        }
                    }
                    ts.sort(); w.medians.add(ts[RUNS / 2])
                    w.out = ByteArray(OUT).also { out.rewind(); out.get(it) }
                    val copy = w.saved ?: model
                    say("%-24s open %7.0f ms  median %6.1f ms  min %6.1f  copy %.2f MB, planned for %s".format(w.name, open, ts[RUNS / 2], ts[0], copy.length() / 1e6, planned(copy)))
                }
            }
        } catch (e: Throwable) { say("%-24s FAILED: %s".format(w.name, e.message?.take(300))) }
    }

    /** The VTCM a compiled copy was planned for, from the chip description inside it. */
    private fun planned(f: File) = Regex("vtcm_size=(\\d+)").find(f.readText(Charsets.ISO_8859_1))?.let { "${it.groupValues[1].toLong() shr 20} MB VTCM" } ?: "? (no compiled copy)"
}
