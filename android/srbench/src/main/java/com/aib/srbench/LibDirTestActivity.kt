package com.aib.srbench

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.aib.media.HtpMap
import com.aib.media.Npu
import com.aib.media.PackCatalog
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Phase 2 experiment, before NPU packs can replace the libraries inside the APK: does ONNX Runtime's QNN EP run a model on
 * the NPU when the Qualcomm HTP libraries are loaded from the app's own data folder (filesDir/qnn) instead of
 * nativeLibraryDir, with targetSdk 36?
 *
 * Runs in its own process (":libtest", manifest) so nothing from the main bench screen (Npu.prepare, a session already
 * opened from nativeLibraryDir) is loaded yet; the process ends when the screen closes, so every run starts clean.
 * Steps: copy libQnnHtp / HtpPrepare / System / V<n>Stub / V<n>Skel from nativeLibraryDir to filesDir/qnn (read-only),
 * ADSP_LIBRARY_PATH = filesDir/qnn + the phone's DSP folders (NOT nativeLibraryDir, so the Skel can only come from the copy),
 * load the ARM-side libraries by full path, open the 640x360 W8A8 timing model of release sr-bench with
 * backend_path = full path, CPU fallback off, time 20 runs, then list where every libQnn*.so is mapped from (/proc/self/maps).
 */
class LibDirTestActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var logView: TextView
    private lateinit var scroll: ScrollView
    private val report = StringBuilder()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 48, 24, 24) }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun btn(t: String, f: () -> Unit) = Button(this).apply { text = t; setAllCaps(false); setOnClickListener { f() } }
            .also { row.addView(it, LinearLayout.LayoutParams(0, -2, 1f)) }
        btn("نسخ") {
            (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("NPU lib dir test", synchronized(report) { report.toString() }))
            say("(copied)")
        }
        btn("إغلاق") { finish() }
        logView = TextView(this).apply { textSize = 11f; setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = TextView.TEXT_DIRECTION_LTR }
        scroll = ScrollView(this).apply { addView(logView) }
        root.addView(row)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        root.setOnApplyWindowInsetsListener { v, ins ->
            if (Build.VERSION.SDK_INT >= 30) {
                val i = ins.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                v.setPadding(24 + i.left, 24 + i.top, 24 + i.right, 24 + i.bottom)
            } else @Suppress("DEPRECATION") v.setPadding(24, 24 + ins.systemWindowInsetTop, 24, 24 + ins.systemWindowInsetBottom)
            ins
        }
        setContentView(root)
        Thread { try { test() } catch (t: Throwable) { say("ERROR: $t") } }.start()
    }

    /** Fresh process for the next run (libraries and ADSP_LIBRARY_PATH cannot be unloaded / re-read inside one process). */
    override fun onDestroy() { super.onDestroy(); if (isFinishing) android.os.Process.killProcess(android.os.Process.myPid()) }

    private fun say(s: String) {
        synchronized(report) { report.append(s).append('\n') }
        ui.post { logView.append(s + "\n"); scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) } }
    }

    private fun test() {
        val t0 = System.currentTimeMillis()
        say("NPU libraries from the app data folder  ${java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())}")
        val target = applicationInfo.targetSdkVersion
        say("device ${Build.MODEL} android ${Build.VERSION.RELEASE} (sdk ${Build.VERSION.SDK_INT}) targetSdk $target soc ${Npu.SOC} board ${Build.BOARD}")
        val htp = HtpMap.htpOf(Npu.SOC, Build.BOARD)
        if (htp == 0) { say("RESULT: unknown chip (no HTP version): nothing to test"); return }
        say("HTP V$htp")
        // 1. copies in filesDir/qnn
        val src = File(applicationInfo.nativeLibraryDir)
        val dst = File(filesDir, "qnn").apply { deleteRecursively(); mkdirs() }
        for (n in PackCatalog.libsFor(htp)) {
            val f = File(src, n)
            if (!f.isFile) { say("RESULT: $n is not in nativeLibraryDir (this SR Bench build does not carry V$htp)"); return }
            val o = File(dst, n); f.inputStream().use { i -> o.outputStream().use { i.copyTo(it, 1 shl 16) } }
            val ro = o.setReadOnly()
            say("copied $n  ${o.length() / 1024} KB  read-only=$ro")
        }
        // 2. DSP search path: the copy first, then the phone's own folders; the APK's folder is left out on purpose
        val adsp = dst.absolutePath + ";" + Npu.VENDOR_DSP_PATHS
        android.system.Os.setenv("ADSP_LIBRARY_PATH", adsp, true)
        say("ADSP_LIBRARY_PATH=$adsp")
        // 3. ARM-side libraries by full path (dependencies first)
        val pre = Npu.preload(dst, htp)
        pre.forEach { (n, ok) -> say("System.load filesDir/qnn/$n: ${if (ok) "ok" else "FAILED"}") }
        if (pre.any { !it.second }) say("(a failed System.load usually prints the linker reason in logcat, tag 'linker' / 'nativeloader')")
        // 4. model
        val model = File(BenchFiles.fetch(this, ::say), "models/time/a8w8-640x360.onnx")
        if (!model.isFile) { say("RESULT: ${model.name} missing in release sr-bench"); return }
        val backend = File(dst, "libQnnHtp.so").absolutePath
        say("backend_path=$backend")
        val env = OrtEnvironment.getEnvironment()
        var allNpu = true; var why: String? = null
        val ts0 = System.currentTimeMillis()
        val s = try { env.createSession(model.absolutePath, Npu.sessionOptions(Npu.Backend.W8A8, allowCpuFallback = false, backendPath = backend)) } catch (e: Exception) {
            allNpu = false; why = e.message?.lines()?.firstOrNull()?.take(300)
            say("session with CPU fallback OFF failed: $why")
            try { env.createSession(model.absolutePath, Npu.sessionOptions(Npu.Backend.W8A8, allowCpuFallback = true, backendPath = backend)) }
            catch (e2: Exception) { say("RESULT: FAILED, no session even with CPU fallback: ${e2.message?.lines()?.firstOrNull()?.take(300)}"); maps(); logcat(t0); return }
        }
        say("session (compile) ${(System.currentTimeMillis() - ts0) / 1000.0} s")
        // 5. timing: 1 warm-up + 20 runs, output 2560x1440 as in the browser
        val w = 640; val h = 360; val rnd = java.util.Random(1)
        val inp = FloatArray(3 * w * h) { (0.5 + rnd.nextGaussian() * 0.1).coerceIn(0.0, 1.0).toFloat() }
        val buf = ByteBuffer.allocateDirect(inp.size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().put(inp).also { it.rewind() }
        val ts = DoubleArray(20)
        s.use { sess ->
            OnnxTensor.createTensor(env, buf, longArrayOf(1, 3, h.toLong(), w.toLong())).use { tin ->
                for (r in 0..20) { val a = System.nanoTime(); sess.run(mapOf(sess.inputNames.first() to tin)).close(); if (r > 0) ts[r - 1] = (System.nanoTime() - a) / 1e6 }
            }
        }
        ts.sort()
        val med = ts[10]
        // 6. where did the libraries really come from?
        val fromCopy = maps()
        logcat(t0)
        say("\nRESULT: ${if (allNpu) "all nodes on the NPU" else "PART (some nodes on the CPU)"}, median %.1f ms (min %.1f) for 640x360 -> 2560x1440".format(med, ts[0]))
        say("ARM libraries from filesDir/qnn: ${if (fromCopy) "yes" else "NO (see maps above)"}; DSP Skel: only filesDir/qnn or the phone's DSP folders were on the path")
        say(when {
            allNpu && fromCopy && med < 200 -> "=> loading the HTP libraries from the app's data folder WORKS on this phone (S25 Ultra reference: ~25 ms from the APK)"
            !allNpu && med > 1000 -> "=> the model ran on the CPU: the NPU did not open from the data folder"
            else -> "=> unclear: paste this report into the chat"
        })
        say("\ndone. اكبس «نسخ» والصق التقرير بالمحادثة.")
    }

    /** Lists where every libQnn*.so is mapped from; true when all of them come from filesDir/qnn. */
    private fun maps(): Boolean {
        val paths = try { File("/proc/self/maps").readLines().mapNotNull { l -> l.substringAfter('/', "").takeIf { it.contains("libQnn") }?.let { "/$it" } }.distinct() } catch (e: Exception) { emptyList() }
        say("mapped libQnn*.so:"); paths.forEach { say("  $it") }
        val mine = File(filesDir, "qnn").absolutePath
        return paths.isNotEmpty() && paths.all { it.startsWith(mine) || it.startsWith("/data/data/$packageName/files/qnn") }
    }

    /** Own log lines about the DSP side (fastrpc / Skel / QNN errors): an app may read its own logcat. */
    private fun logcat(since: Long) {
        try {
            val t = "%.3f".format(java.util.Locale.US, since / 1000.0)
            val p = Runtime.getRuntime().exec(arrayOf("logcat", "-d", "-v", "brief", "-T", t, "--pid", android.os.Process.myPid().toString()))
            val keep = p.inputStream.bufferedReader().readLines().filter { l -> listOf("Skel", "skel", "fastrpc", "ADSP", "QnnDsp", "linker", "nativeloader", "avc:", "Permission denied", "rror").any { l.contains(it) } }
                .map { it.take(220) }.distinct()
            say("log lines about the DSP / loader (${keep.size}):"); keep.take(40).forEach { say("  $it") }
        } catch (e: Throwable) { say("logcat read failed: ${e.message?.take(120)}") }
    }
}
