package com.aib.srbench

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import com.aib.media.Npu
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.util.zip.ZipInputStream
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * SR Bench (thread "إزالة مربعات ٤×٤"): runs the candidate x4v3 models of release `sr-bench` on the NPU exactly as the
 * browser does (ONNX Runtime 1.29 QNN EP, libQnnHtp.so, burst, graph optimisation 3) and the float model on the CPU,
 * then reports the 4x4 pattern amplitude (tools/srq/metrics.py), PSNR vs float, and NPU time per frame.
 * Termux cannot open /dev/fastrpc-cdsp (SELinux), an app can: that is why this exists.
 */
class BenchActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var logView: TextView
    private lateinit var scroll: ScrollView
    private val report = StringBuilder()
    private val photos = ArrayList<Uri>()
    @Volatile private var running = false

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Npu.prepare(this) // ADSP_LIBRARY_PATH for the HTP driver, exactly as the browser's player sets it
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 48, 24, 24) }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun btn(t: String, f: () -> Unit) = Button(this).apply { text = t; setAllCaps(false); setOnClickListener { f() } }
            .also { row.addView(it, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)) }
        btn("١. صور سما/حيط") { pickPhotos() }
        btn("٢. ابدأ") { start() }
        btn("نسخ") { copy() }
        btn("مشاركة") { share() }
        logView = TextView(this).apply { textSize = 11f; setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = TextView.TEXT_DIRECTION_LTR }
        scroll = ScrollView(this).apply { addView(logView) }
        root.addView(row)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        // targetSdk 35 draws edge to edge: keep the buttons below the status bar / camera cutout and above the navigation bar
        root.setOnApplyWindowInsetsListener { v, ins ->
            if (Build.VERSION.SDK_INT >= 30) {
                val i = ins.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                v.setPadding(24 + i.left, 24 + i.top, 24 + i.right, 24 + i.bottom)
            } else @Suppress("DEPRECATION") v.setPadding(24, 24 + ins.systemWindowInsetTop, 24, 24 + ins.systemWindowInsetBottom)
            ins
        }
        setContentView(root)
        say("SR Bench. اختر صور سما صافية وحيط أبيض من الكاميرا (اختياري)، بعدين اكبس ابدأ. القياس بياخد 5-15 دقيقة.")
        say("device ${Build.MODEL} soc ${if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else "?"} android ${Build.VERSION.RELEASE} npu-soc ${Npu.SOC}")
    }

    private fun say(s: String) {
        synchronized(report) { report.append(s).append('\n') }
        ui.post { logView.append(s + "\n"); scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) } }
    }

    private fun pickPhotos() {
        val i = if (Build.VERSION.SDK_INT >= 33) Intent(android.provider.MediaStore.ACTION_PICK_IMAGES).putExtra(android.provider.MediaStore.EXTRA_PICK_IMAGES_MAX, 10)
        else Intent(Intent.ACTION_GET_CONTENT).setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        startActivityForResult(i, 1)
    }

    @Deprecated("simple one-screen tool")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        if (req != 1 || res != RESULT_OK || data == null) return
        photos.clear()
        data.clipData?.let { c -> for (k in 0 until c.itemCount) photos.add(c.getItemAt(k).uri) } ?: data.data?.let { photos.add(it) }
        say("photos picked: ${photos.size}")
    }

    private fun copy() {
        (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("SR bench", synchronized(report) { report.toString() }))
        say("(copied)")
    }

    private fun share() {
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, synchronized(report) { report.toString() }), "SR bench"))
    }

    private fun start() {
        if (running) return
        running = true
        Thread {
            try { bench() } catch (t: Throwable) { say("ERROR: $t") }
            running = false
        }.start()
    }

    // ---------------------------------------------------------------- package
    private fun fetchBench(): File {
        val dir = File(filesDir, "bench")
        val zip = File(filesDir, "srq-bench.zip")
        say("downloading models (release sr-bench)…")
        var url = URL("https://github.com/mohamedalanzy30-boop/Ai_brawser/releases/download/sr-bench/srq-bench.zip")
        var c: HttpURLConnection
        var hops = 0
        while (true) { // GitHub redirects to its object store
            c = url.openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false; c.connectTimeout = 20000; c.readTimeout = 60000
            val code = c.responseCode
            if (code in 300..399 && hops++ < 5) { url = URL(url, c.getHeaderField("Location")); c.disconnect(); continue }
            if (code != 200) throw IllegalStateException("download HTTP $code")
            break
        }
        val len = c.contentLengthLong
        if (zip.length() != len || !File(dir, "manifest.json").exists()) {
            c.inputStream.use { inp -> zip.outputStream().use { inp.copyTo(it, 1 shl 16) } }
            dir.deleteRecursively(); dir.mkdirs()
            ZipInputStream(zip.inputStream().buffered()).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    val f = File(dir, e.name)
                    if (!f.canonicalPath.startsWith(dir.canonicalPath)) continue
                    if (e.isDirectory) f.mkdirs() else { f.parentFile?.mkdirs(); f.outputStream().use { z.copyTo(it) } }
                }
            }
            say("models: ${len / 1048576} MB")
        } else { c.disconnect(); say("models already here (${len / 1048576} MB)") }
        return dir
    }

    // ---------------------------------------------------------------- inputs (tools/srq/testset.py)
    /** HxWx3 float 0..1 stored as planar CHW for the model. */
    class Img(val w: Int, val h: Int, val chw: FloatArray)

    private fun synthetic(): LinkedHashMap<String, Img> {
        val rnd = java.util.Random(0) // same recipe as testset.py (noise sigma 2/255, 8-bit), its own random numbers
        val n = 64
        fun make(f: (Int, Int, Int) -> Double): Img {
            val a = FloatArray(3 * n * n)
            for (c in 0 until 3) for (y in 0 until n) for (x in 0 until n) {
                val v = (f(c, y, x) + rnd.nextGaussian() * 2.0 / 255).coerceIn(0.0, 1.0)
                a[c * n * n + y * n + x] = (Math.round(v * 255) / 255.0).toFloat()
            }
            return Img(n, n, a)
        }
        val col = doubleArrayOf(0.1, 0.2, 0.4)
        return linkedMapOf(
            "grey25" to make { _, _, _ -> 0.25 }, "grey50" to make { _, _, _ -> 0.5 }, "grey75" to make { _, _, _ -> 0.75 },
            "colour" to make { c, _, _ -> col[c] }, "ramp" to make { _, _, x -> 0.2 + 0.6 * x / (n - 1) })
    }

    /** The 4 flattest 64x64 crops of each photo after a 4x downscale (name carries their luma std in grey levels). */
    private fun cameraCrops(): LinkedHashMap<String, Img> {
        val out = LinkedHashMap<String, Img>()
        for ((pi, u) in photos.withIndex()) {
            val bm = contentResolver.openInputStream(u)?.use { BitmapFactory.decodeStream(it) } ?: continue
            val small = Bitmap.createScaledBitmap(bm, bm.width / 4, bm.height / 4, true); bm.recycle()
            val w = small.width; val h = small.height
            val px = IntArray(w * h); small.getPixels(px, 0, w, 0, 0, w, h); small.recycle()
            val cands = ArrayList<Triple<Double, Int, Int>>()
            var y = 0
            while (y + 64 < h) {
                var x = 0
                while (x + 64 < w) {
                    var s = 0.0; var s2 = 0.0
                    for (yy in y until y + 64) for (xx in x until x + 64) {
                        val p = px[yy * w + xx]
                        val l = 0.299 * (p shr 16 and 255) + 0.587 * (p shr 8 and 255) + 0.114 * (p and 255)
                        s += l; s2 += l * l
                    }
                    val m = s / 4096; val sd = sqrt(max(0.0, s2 / 4096 - m * m))
                    cands.add(Triple(sd, y, x))
                    x += 32
                }
                y += 32
            }
            cands.sortBy { it.first }
            val taken = ArrayList<Pair<Int, Int>>()
            for ((_, cy, cx) in cands) {
                if (taken.all { kotlin.math.abs(cy - it.first) >= 64 || kotlin.math.abs(cx - it.second) >= 64 }) {
                    taken.add(cy to cx)
                    val a = FloatArray(3 * 4096)
                    for (yy in 0 until 64) for (xx in 0 until 64) {
                        val p = px[(cy + yy) * w + cx + xx]
                        a[yy * 64 + xx] = (p shr 16 and 255) / 255f; a[4096 + yy * 64 + xx] = (p shr 8 and 255) / 255f; a[8192 + yy * 64 + xx] = (p and 255) / 255f
                    }
                    out["cam${pi + 1}_sd%.1f".format(cands.first { it.second == cy && it.third == cx }.first)] = Img(64, 64, a)
                }
                if (taken.size >= 4) break
            }
        }
        return out
    }

    // ---------------------------------------------------------------- metrics (tools/srq/metrics.py)
    /** Luma 0..255 of a CHW output (values clipped to 0..1 like a displayed frame). */
    private fun luma(o: FloatArray, w: Int, h: Int): DoubleArray {
        val n = w * h; val l = DoubleArray(n)
        for (i in 0 until n) l[i] = 255.0 * (0.299 * o[i].coerceIn(0f, 1f) + 0.587 * o[n + i].coerceIn(0f, 1f) + 0.114 * o[2 * n + i].coerceIn(0f, 1f))
        return l
    }

    private fun reflect(i: Int, n: Int): Int { var j = i; if (j < 0) j = -j; if (j >= n) j = 2 * n - 2 - j; return j }

    fun amplitude(o: FloatArray, w: Int, h: Int): Double {
        val full = luma(o, w, h)
        val W = w - 32; val H = h - 32
        val L = DoubleArray(W * H) { full[(it / W + 16) * w + it % W + 16] }
        // 8x8 mean with numpy 'reflect' padding (4 before, 3 after), then the 8-pixel border is dropped
        val phase = DoubleArray(16); val cnt = IntArray(16)
        val rw = W - 16; val rh = H - 16
        val rw4 = rw / 4 * 4; val rh4 = rh / 4 * 4
        for (y in 8 until 8 + rh4) for (x in 8 until 8 + rw4) {
            var s = 0.0
            for (dy in -4..3) for (dx in -4..3) s += L[reflect(y + dy, H) * W + reflect(x + dx, W)]
            val r = L[y * W + x] - s / 64
            val k = ((y - 8) % 4) * 4 + (x - 8) % 4
            phase[k] += r; cnt[k]++
        }
        var lo = Double.MAX_VALUE; var hi = -Double.MAX_VALUE
        for (k in 0 until 16) { val m = phase[k] / cnt[k]; lo = min(lo, m); hi = max(hi, m) }
        return hi - lo
    }

    fun psnr(a: FloatArray, b: FloatArray): Double {
        var se = 0.0
        for (i in a.indices) { val d = 255.0 * (a[i].coerceIn(0f, 1f) - b[i].coerceIn(0f, 1f)); se += d * d }
        val mse = se / a.size
        return if (mse == 0.0) Double.POSITIVE_INFINITY else 10 * log10(255.0 * 255.0 / mse)
    }

    // ---------------------------------------------------------------- runtime (same options as the browser: com.aib.media.Npu)
    private val env by lazy { OrtEnvironment.getEnvironment() }

    class Run(val out: FloatArray?, val loadMs: Long, val firstMs: Double, val medianMs: Double, val minMs: Double, val allNpu: Boolean, val why: String?)

    /** Bench backend names (manifest.json of release sr-bench) -> the browser's backends. "htp" = quantized model on the HTP:
     *  A16W8 and W8A8 get the same QNN options, so either works. */
    private fun npuBackend(backend: String) = when (backend) {
        "cpu" -> Npu.Backend.CPU
        "htp16" -> Npu.Backend.FP16
        else -> Npu.Backend.A16W8
    }

    /** Same options as the browser's player (com.aib.media.Npu); noFallback = fail if any node would leave the NPU. */
    private fun opts(backend: String, noFallback: Boolean) = Npu.sessionOptions(npuBackend(backend), allowCpuFallback = !noFallback)

    private fun run(model: File, backend: String, input: FloatArray, shape: LongArray, runs: Int, keep: Boolean): Run {
        val t0 = System.currentTimeMillis()
        var why: String? = null
        var all = true
        val s = try { env.createSession(model.absolutePath, opts(backend, backend != "cpu")) } catch (e: Exception) {
            if (backend == "cpu") throw e
            why = e.message?.lines()?.firstOrNull()?.take(240); all = false
            env.createSession(model.absolutePath, opts(backend, false))
        }
        val load = System.currentTimeMillis() - t0
        s.use { sess ->
            val buf = ByteBuffer.allocateDirect(input.size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().put(input).also { it.rewind() } as FloatBuffer
            OnnxTensor.createTensor(env, buf, shape).use { tin ->
                val name = sess.inputNames.first()
                val ts = DoubleArray(runs); var first = 0.0; var out: FloatArray? = null
                for (r in 0..runs) {
                    val a = System.nanoTime()
                    sess.run(mapOf(name to tin)).use { res ->
                        val d = (System.nanoTime() - a) / 1e6
                        if (r == 0) first = d else ts[r - 1] = d
                        if (keep && r == runs) {
                            val fb = (res.get(0) as OnnxTensor).floatBuffer
                            out = FloatArray(fb.remaining()).also { fb.get(it) }
                        }
                    }
                }
                ts.sort()
                return Run(out, load, first, ts[runs / 2], ts[0], all, why)
            }
        }
    }

    /** Which nodes leave the NPU, and why: ORT logs placements at VERBOSE to logcat; an app may read its own log. */
    private fun placement(model: File, backend: String) {
        try {
            val since = "%.3f".format(java.util.Locale.US, System.currentTimeMillis() / 1000.0)
            val o = opts(backend, false).apply { setSessionLogLevel(ai.onnxruntime.OrtLoggingLevel.ORT_LOGGING_LEVEL_VERBOSE) }
            env.createSession(model.absolutePath, o).close()
            Thread.sleep(300)
            val p = Runtime.getRuntime().exec(arrayOf("logcat", "-d", "-v", "brief", "-T", since, "--pid", android.os.Process.myPid().toString()))
            val lines = p.inputStream.bufferedReader().readLines()
            val keep = lines.filter { l -> listOf("placed on", "CPUExecutionProvider", "nsupported", "Validation", "not supported", "fail", "Fail").any { l.contains(it) } }
                .map { it.substringAfter("): ").take(200) }.distinct()
            say("   placement ${model.name}: " + if (keep.isEmpty()) "(no placement lines in log, ${lines.size} lines read)" else "")
            keep.take(30).forEach { say("     $it") }
        } catch (e: Throwable) { say("   placement check failed: ${e.message?.take(160)}") }
    }

    // ---------------------------------------------------------------- bench
    private fun f(x: Double, d: Int = 2) = if (x.isInfinite()) "inf" else "%.${d}f".format(x)

    private fun bench() {
        synchronized(report) { report.setLength(0) }
        say("SR 4x4 pattern bench (in app)  ${java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())}")
        say("device ${Build.MODEL} soc ${if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else "?"} android ${Build.VERSION.RELEASE} npu-soc ${Npu.SOC}")
        val dir = fetchBench()
        val man = JSONObject(File(dir, "manifest.json").readText())
        say("models build ${man.optString("build")}")
        val inputs = synthetic()
        if (photos.isNotEmpty()) { val cam = cameraCrops(); say("camera photos ${photos.size}, flat 64x64 crops ${cam.size}"); inputs.putAll(cam) }
        val shape64 = longArrayOf(1, 3, 64, 64)
        val acc = File(dir, "models/acc")
        val ref = LinkedHashMap<String, FloatArray>()
        for ((k, v) in inputs) ref[k] = run(File(acc, "float.onnx"), "cpu", v.chw, shape64, 1, true).out!!
        say("float (CPU fp32) amplitude: " + ref.entries.joinToString(", ") { "${it.key} ${f(amplitude(it.value, 256, 256))}" })

        say("\n== Which nodes run on the CPU instead of the NPU ==")
        placement(File(acc, "a16w8_mm.onnx"), "htp")
        placement(File(acc, "float.onnx"), "htp16")
        placement(File(dir, "models/time/a8w8-854x480.onnx"), "htp")
        say("\n== Accuracy on the NPU (64x64 inputs, same encodings as the video models) ==")
        say("candidate              max-amp min-PSNR NPU   per input amp/PSNR")
        val cands = man.getJSONArray("candidates")
        for (i in 0 until cands.length()) {
            val c = cands.getJSONObject(i); val id = c.getString("id"); val be = c.optString("backend", "htp")
            try {
                var amax = 0.0; var pmin = Double.POSITIVE_INFINITY; var all = true; var why: String? = null
                val parts = StringBuilder()
                // phase 4 ladder students (tools/srq/ladder): their own float model is the reference, output size from the manifest
                val ow = c.optJSONArray("out")?.getInt(0) ?: 256; val oh = c.optJSONArray("out")?.getInt(1) ?: 256
                val ownRef = c.optString("ref", "").takeIf { it.isNotEmpty() }
                for ((k, v) in inputs) {
                    val r = run(File(acc, "$id.onnx"), be, v.chw, shape64, 1, true)
                    all = all && r.allNpu; if (why == null) why = r.why
                    val rf = if (ownRef == null) ref[k]!! else run(File(acc, ownRef), "cpu", v.chw, shape64, 1, true).out!!
                    val a = amplitude(r.out!!, ow, oh); val p = psnr(r.out, rf)
                    amax = max(amax, a); pmin = min(pmin, p); parts.append(" $k:${f(a)}/${f(p, 1)}")
                }
                say("%-22s %7s %8s %-5s%s".format(id, f(amax), f(pmin), if (all) "all" else "PART", parts))
                if (!all) say("   not all on the NPU: $why")
            } catch (e: Throwable) { say("%-22s FAILED: %s".format(id, e.message?.take(240))) }
        }

        say("\n== NPU time per frame (video models as in the browser, output 2560x1440; median of 20 runs after 1 warm-up) ==")
        say("budget = 1000/fps per video: 24 fps 41.7 ms, 30 fps 33.3 ms for the whole frame (the browser adds read/in/out, see its log)")
        val tim = man.getJSONArray("timing")
        val rnd = java.util.Random(1)
        for (i in 0 until tim.length()) {
            val t = tim.getJSONObject(i); val file = t.getString("file"); val sz = t.getJSONArray("size"); val w = sz.getInt(0); val h = sz.getInt(1)
            try {
                val inp = FloatArray(3 * w * h) { (0.5 + rnd.nextGaussian() * 0.1).coerceIn(0.0, 1.0).toFloat() }
                val r = run(File(dir, "models/time/$file"), t.getString("backend"), inp, longArrayOf(1, 3, h.toLong(), w.toLong()), 20, false)
                val fit = when { r.medianMs <= 33.3 -> "fits 30+24 fps"; r.medianMs <= 41.7 -> "fits 24 fps"; else -> "too slow" }
                say("%-22s median %7.1f ms  min %7.1f  first %8.1f  compile %5.1f s  %s  %s".format(file, r.medianMs, r.minMs, r.firstMs, r.loadMs / 1000.0, if (r.allNpu) "all NPU" else "PART CPU", fit))
                if (!r.allNpu) say("   not all on the NPU: ${r.why}")
            } catch (e: Throwable) { say("%-22s FAILED: %s".format(file, e.message?.take(240))) }
        }
        say("\ndone. اكبس «نسخ» والصق التقرير بالمحادثة.")
    }
}
