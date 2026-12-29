package com.aib.browser

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLContext
import android.opengl.EGLDisplay
import android.opengl.EGLSurface
import android.opengl.GLES20
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.view.View
import android.webkit.WebView
import android.widget.LinearLayout
import android.widget.Toast
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.ScriptHandler
import androidx.webkit.WebMessageCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.media.FrameBridgeStats
import com.aib.media.NpuEnhancer
import com.aib.media.SrPolicy
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Phase 3 step A: frame bridge MEASUREMENT ONLY (nothing is shown to the user from these frames, the page keeps playing as before).
 * Settings > التشخيص > «قياس جسر الإطارات (تجريبي)», or adb: am start -n com.aib.browser/.MainActivity --es aib_framebridge <url>.
 *
 * While it runs (and only then): a WebMessageListener object window.AIBFrameBridge and a document-start script (assets/framebridge.js)
 * are added, the page is reloaded, the script captures 120 frames of the playing video at 640x360 and posts each as an ArrayBuffer here.
 * Each frame is timed: capture (page), transfer (page -> native, clock-synced), neural (NpuEnhancer 640x360, the player's own class,
 * when the NPU model is ready; n/a otherwise), display proxy (GL texture upload + glFinish on an off-screen context).
 * A/V lag: the page compares video.currentTime when the "displayed" ack arrives with the frame's mediaTime.
 * At the end everything is removed again; the report is a copyable sheet, logcat tag AIBFrameBridge and files/framebridge.txt.
 *
 * Excluded from tools/ui-harness (needs ONNX Runtime through :media-engine): stand-in in tools/ui-harness/stubs/com/aib/browser/FrameBridgeStub.kt.
 */
class FrameBridgeProbe(private val act: Activity, val web: WebView, private val log: (String) -> Unit, private val load: (String) -> Unit) {
    companion object {
        const val TAG = "AIBFrameBridge"
        const val EXTRA = "aib_framebridge"
        const val JS_NAME = "AIBFrameBridge"
        const val FRAMES = 120
        const val W = 640; const val H = 360
        private const val HEADER = 96
        private const val MAGIC = 1717920817.0
        private val FMT = mapOf(1 to "RGBA", 2 to "I420", 3 to "NV12", 4 to "BGRA", 5 to "RGBX", 6 to "BGRX", 7 to "I420A")
        /** Same model size measured in SR Bench on the S25 Ultra (CLAUDE.md, 2026-11-30): used only as a labelled estimate when neural is n/a here. */
        private val SR_BENCH_360 = "SR Bench W8A8 640x360 on S25 Ultra" to 24.7
    }

    private val ui = Handler(Looper.getMainLooper())
    // one clock for every native timestamp: wall-clock epoch (to compare with the page's timeOrigin + now) with nanoTime resolution
    private val e0 = System.currentTimeMillis().toDouble(); private val n0 = System.nanoTime()
    private fun now() = e0 + (System.nanoTime() - n0) / 1e6
    private val started = System.currentTimeMillis()

    private val stats = FrameBridgeStats(warmupFrames = 10)
    private var thread: HandlerThread? = null
    private var work: Handler? = null
    private var npu: NpuEnhancer? = null
    @Volatile private var slot: NpuEnhancer.Bucket? = null
    private var npuOut: ByteBuffer? = null
    @Volatile private var neuralNa: String? = null
    @Volatile private var neuralLabel = "neural"
    @Volatile private var neuralSettled = false
    private var neuralStart = 0.0
    private var gl: GlProbe? = null
    @Volatile private var glError: String? = null
    private var script: ScriptHandler? = null
    private var listening = false
    private var ab = false
    private val token = (1 + (System.nanoTime() and 0xFFFFF)).toDouble()
    private var claimed: JavaScriptReplyProxy? = null
    private var claimInfo = ""
    private var sync: FrameBridgeStats.Companion.Sync? = null
    private var goPending = false
    private var b64Frames = 0
    private var badFrames = 0
    private val fmtSeen = HashSet<String>()
    private val neuralSkipped = intArrayOf(0)
    @Volatile private var finished = false
    private var auto = false
    private val noClaim = Runnable { finish("no playing video was found within 3 minutes (play the video after the page reloads)", null) }

    /** @param url null = this page (it is reloaded so the bridge object exists in it); else open this address first (adb / CI). */
    fun start(url: String?) {
        auto = url != null
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) { finish("this WebView has no WebMessageListener (WEB_MESSAGE_LISTENER): update Android System WebView", null); return }
        ab = WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_ARRAY_BUFFER)
        // any origin: the video may sit in a cross-origin iframe. Only during this measurement; removed in finish()
        WebViewCompat.addWebMessageListener(web, JS_NAME, setOf("*"), WebViewCompat.WebMessageListener { _, msg, origin, isMain, reply -> onMessage(msg, origin.toString(), isMain, reply) })
        listening = true
        val js = "window.__aibFbCfg={name:'$JS_NAME',frames:$FRAMES,w:$W,h:$H,autoplay:$auto};\n" + act.assets.open("framebridge.js").bufferedReader().use { it.readText() }
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) script = WebViewCompat.addDocumentStartJavaScript(web, js, setOf("*"))
        else pollInject(js, 0) // main frame only
        startWorker()
        log("[framebridge] started (${if (auto) "url" else "this page"}), ArrayBuffer messages: $ab")
        android.util.Log.i(TAG, "start url=${url ?: "(current page)"} arrayBuffer=$ab")
        if (url != null) load(url) else { web.reload(); Toast.makeText(act, "قياس جسر الإطارات: أُعيد تحميل الصفحة، شغّل الفيديو الآن ويبدأ القياس وحده", Toast.LENGTH_LONG).show() }
        ui.postDelayed(noClaim, 180_000)
    }

    /** Old WebView without document-start scripts: inject into the main frame once the bridge object exists there. */
    private fun pollInject(js: String, n: Int) {
        if (finished || n > 40) return
        ui.postDelayed({ web.evaluateJavascript("!!window.$JS_NAME") { r -> if (r == "true") web.evaluateJavascript(js, null) else pollInject(js, n + 1) } }, 750)
    }

    fun cancel() { if (!finished) finish("cancelled (page or app closed)", null, show = false) }

    /* ---------- worker thread: NPU model + GL display proxy ---------- */
    private fun startWorker() {
        val th = HandlerThread("aib-framebridge").apply { start() }; thread = th
        val h = Handler(th.looper); work = h
        h.post { try { gl = GlProbe() } catch (t: Throwable) { glError = "GL display proxy failed: ${t.message}" } }
        neuralStart = now()
        try { npu = NpuEnhancer(act.applicationContext, h, { s -> log(s) }).also { it.prepare() } }
        catch (t: Throwable) { settleNeural("n/a (NPU runtime not loadable: ${t.javaClass.simpleName})") ; return }
        h.post { pollNeural() }
    }

    private fun pollNeural() { // worker thread
        if (finished) return
        val e = npu ?: return settleNeural("n/a")
        val waited = now() - neuralStart
        if (!e.available) { if (waited > 15_000) settleNeural("n/a (no NPU runtime on this device: ONNX Runtime did not start)") else work?.postDelayed({ pollNeural() }, 500); return }
        val b = e.buckets.first { it.width == W && it.height == H }
        val models = try { act.assets.list("model")?.count { it.startsWith("realesr-x4v3-${W}x$H") } ?: 0 } catch (x: Exception) { 0 }
        when {
            models == 0 -> settleNeural("n/a (no ${W}x$H video model in this build: local builds ship without models, CI adds them)")
            b.ready -> { slot = b; npuOut = ByteBuffer.allocateDirect(e.outWidth * e.outHeight * 4).order(ByteOrder.nativeOrder())
                neuralLabel = "neural (${b.label} ${b.width}x${b.height} -> ${e.outWidth}x${e.outHeight}, load test ${b.testMs} ms)"; settleNeural(null) }
            b.state == SrPolicy.State.SLOW -> settleNeural("n/a (640x360 model slower than ${SrPolicy.LOAD_TEST_MAX_MS} ms at its load test: ${b.testMs} ms)")
            b.state == SrPolicy.State.FAILED -> settleNeural("n/a (640x360 model failed to load, see the error log)")
            b.state == SrPolicy.State.STOPPED -> settleNeural("n/a (640x360 model stopped after a crash: Settings allow it again)")
            waited > 600_000 -> settleNeural("n/a (model still compiling after 10 minutes: run the measurement again, the compiled model is kept)")
            else -> { e.select(W.toFloat(), H.toFloat()); work?.postDelayed({ pollNeural() }, 500) }
        }
    }

    private fun settleNeural(na: String?) {
        neuralNa = na; neuralSettled = true
        android.util.Log.i(TAG, "neural: ${na ?: neuralLabel}")
        ui.post { if (goPending) sendGo() }
    }

    private fun sendGo() { goPending = false; claimed?.postMessage("""{"t":"go"}""") }

    /* ---------- messages from the page (UI thread) ---------- */
    private fun onMessage(msg: WebMessageCompat, origin: String, isMain: Boolean, reply: JavaScriptReplyProxy) {
        val recv = now()
        if (finished) return
        try {
            if (msg.type == WebMessageCompat.TYPE_ARRAY_BUFFER) { onFrame(msg.arrayBuffer, recv, 0.0, reply); return }
            val s = msg.data ?: return
            if (s.startsWith("F")) { // base64 fallback (WebView without ArrayBuffer messages)
                val d0 = now(); val bytes = android.util.Base64.decode(s.substring(1), android.util.Base64.DEFAULT); b64Frames++
                onFrame(bytes, recv, now() - d0, reply); return
            }
            val m = JSONObject(s)
            // the session token (not the reply object: its identity per frame is not documented) marks the claimed frame
            val mine = claimed != null && m.optDouble("k") == token
            when (m.optString("t")) {
                "hello" -> reply.postMessage(JSONObject().put("t", "hello").put("ab", ab).toString())
                "claim" -> if (claimed == null) {
                    claimed = reply; ui.removeCallbacks(noClaim)
                    claimInfo = "video ${m.optInt("w")}x${m.optInt("h")}, ${if (m.optBoolean("chosen")) "chosen by the engine" else "largest playing (not chosen by the engine)"}, " +
                        "${if (m.optBoolean("muted")) "muted" else "with sound"}, frame ${if (isMain) "top" else "iframe " + android.net.Uri.parse(origin).host}"
                    android.util.Log.i(TAG, "claim: $claimInfo")
                    reply.postMessage(JSONObject().put("t", "accept").put("k", token).toString())
                } else reply.postMessage("""{"t":"stop","why":"another frame is measured"}""")
                "sync" -> if (mine) reply.postMessage(JSONObject().put("t", "sync").put("i", m.optInt("i")).put("tn", now()).toString())
                "syncres" -> if (mine) {
                    val a = m.optJSONArray("s") ?: JSONArray()
                    sync = FrameBridgeStats.clockOffset((0 until a.length()).map { i -> a.getJSONArray(i).let { doubleArrayOf(it.getDouble(0), it.getDouble(1), it.getDouble(2)) } })
                    android.util.Log.i(TAG, "clock sync: " + (sync?.let { "offset ${"%.2f".format(java.util.Locale.US, it.offsetMs)} ms, rtt ${"%.2f".format(java.util.Locale.US, it.rttMs)} ms" } ?: "failed"))
                    if (neuralSettled) sendGo() else { goPending = true; Toast.makeText(act, "قياس جسر الإطارات: تجهيز النموذج العصبي…", Toast.LENGTH_SHORT).show() }
                }
                "done" -> if (mine) work?.post { ui.post { finish(null, m) } } // after the worker queue drained
                // before a claim: DRM / unreadable from any frame; "no video" only from the top frame (an iframe may still have one)
                "error" -> if (mine || (claimed == null && (isMain || m.optString("code") != "novideo")))
                    finish(when (m.optString("code")) {
                        "notreadable" -> "frames not readable: cross-origin video without CORS (the page cannot read its pixels)"
                        "drm" -> "protected (DRM) video: frames are not readable, nothing measured"
                        "novideo" -> "no playing video in the page"
                        else -> m.optString("msg")
                    }, null)
            }
        } catch (t: Throwable) { log("[framebridge] message error: $t") }
    }

    private fun onFrame(bytes: ByteArray, recv: Double, decodeMs: Double, reply: JavaScriptReplyProxy) {
        if (claimed == null || bytes.size < HEADER) { badFrames++; return }
        val c0 = now()
        val hb = ByteBuffer.wrap(bytes, 0, HEADER).order(ByteOrder.LITTLE_ENDIAN)
        val hd = DoubleArray(12) { hb.getDouble(it * 8) }
        if (hd[0] != MAGIC || hd[1] != token) { badFrames++; return }
        val id = hd[2].toInt(); val w = hd[3].toInt(); val h = hd[4].toInt(); val fmt = hd[5].toInt()
        val tc0 = hd[6]; val tc1 = hd[7]; val ts = hd[8]
        val px = ByteBuffer.allocateDirect(bytes.size - HEADER).order(ByteOrder.nativeOrder())
        px.put(bytes, HEADER, bytes.size - HEADER); px.rewind()
        val copyMs = now() - c0
        reply.postMessage("""{"t":"r","id":$id}""")
        val s = sync
        val transfer = s?.let { FrameBridgeStats.oneWayMs(ts, recv, it) + decodeMs + copyMs }
        FMT[fmt]?.let { fmtSeen.add(it) }
        work?.post {
            var neural: Double? = null; var shown = px; var sw = w; var sh = h
            val b = slot; val e = npu; val out = npuOut
            if (b != null && e != null && out != null && fmt == 1 && w == b.width && h == b.height && b.ready) {
                val n0 = now()
                try { e.run(b, px) { out }; neural = now() - n0; shown = out; sw = e.outWidth; sh = e.outHeight } catch (t: Throwable) { neuralNa = "n/a (NPU run failed: ${t.message?.take(80)})"; slot = null }
            } else if (b != null) neuralSkipped[0]++
            val g = gl
            val display = if (g != null) try { g.upload(shown, sw, sh, fmt) } catch (t: Throwable) { glError = "GL upload failed: ${t.message}"; null } else null
            val doneAt = now()
            stats.add(FrameBridgeStats.Frame(id, tc1 - tc0, transfer, neural, display, s?.let { doneAt - it.offsetMs - tc0 }))
            ui.post { if (!finished) reply.postMessage("""{"t":"d","id":$id}""") }
        }
    }

    /* ---------- end: report, clean-up ---------- */
    private fun finish(problem: String?, done: JSONObject?, show: Boolean = true) {
        if (finished) return
        finished = true
        ui.removeCallbacks(noClaim)
        var fps = 0.0
        val notes = ArrayList<String>()
        if (done != null) {
            fps = done.optDouble("fps", 0.0)
            val fr = done.optJSONArray("frames") ?: JSONArray()
            val after = ArrayList<Double>(); val rtt = ArrayList<Double>()
            for (i in 0 until fr.length()) {
                val a = fr.getJSONArray(i)
                if (!a.isNull(3) && fps > 0) stats.setLag(a.getInt(0), a.getDouble(3), fps)
                if (!a.isNull(2)) rtt.add(a.getDouble(2))
                if (a.getDouble(4) >= 0) after.add(a.getDouble(4))
            }
            FrameBridgeStats.stat(after)?.let { notes.add("capture started after the frame was presented: avg ${f(it.avg)} ms, worst ${f(it.worst)} ms") }
            FrameBridgeStats.stat(rtt)?.let { notes.add("page -> native -> page round trip (receive ack): avg ${f(it.avg)} ms, worst ${f(it.worst)} ms") }
            notes.add("frames sent ${done.optInt("sent")}, skipped ${done.optInt("skipped")} (at most 2 in flight), video fps ${f(fps)}, playback rate ${done.optJSONObject("video")?.optDouble("rate") ?: 1.0}")
            done.optJSONArray("notes")?.let { n -> for (i in 0 until n.length()) notes.add("page: " + n.getString(i)) }
        }
        problem?.let { notes.add(0, "problem: $it") }
        if (badFrames > 0) notes.add("frames rejected (wrong frame / header): $badFrames")
        if (neuralSkipped[0] > 0) notes.add("frames without neural (model not ready or not RGBA 640x360): ${neuralSkipped[0]}")
        glError?.let { notes.add(it) }
        if (Target.other()) notes.add("NOT one of the two target phones (S25 Ultra SM8750 / Snapdragon 888 SM8350): numbers do not count for the decision")
        val wv = WebViewCompat.getCurrentWebViewPackage(act)
        val version = try { act.packageManager.getPackageInfo(act.packageName, 0).versionName } catch (e: Exception) { "?" }
        val s = sync
        val header = listOf(
            "AI Browser $version — frame bridge measurement (phase 3 step A)",
            "device: ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}, chip ${com.aib.media.Npu.SOC}, Android ${android.os.Build.VERSION.RELEASE}",
            "WebView: ${wv?.packageName ?: "?"} ${wv?.versionName ?: ""}",
            "page: ${android.net.Uri.parse(web.url ?: "").host ?: "?"}; ${claimInfo.ifEmpty { "no video claimed" }}",
            "capture: ${done?.optString("method") ?: "-"} at ${W}x$H, format ${fmtSeen.joinToString("/").ifEmpty { "-" }}, ${if (done?.optBoolean("rvfc") == false) "requestAnimationFrame (no requestVideoFrameCallback)" else "requestVideoFrameCallback"}",
            "transfer: WebMessageListener ${if (b64Frames > 0) "base64 text ($b64Frames frames; WebView without ArrayBuffer messages)" else "ArrayBuffer"}; " +
                (s?.let { "clock sync offset ${f(it.offsetMs)} ms, +-${f(it.rttMs / 2)} ms" } ?: "clock sync failed: transfer not timed"),
            "time: ${(System.currentTimeMillis() - started) / 1000} s")
        val labels = mapOf(
            "capture" to "capture (page: ${done?.optString("method") ?: "?"} -> ArrayBuffer)",
            "transfer" to "transfer (page postMessage -> native bytes -> direct buffer)",
            "neural" to neuralLabel,
            "display" to "display (proxy: GL texture upload + glFinish, off-screen; not composited)")
        val text = stats.report(header, labels, neuralNa ?: if (slot == null) "n/a" else null, if (stats.neural() == null) SR_BENCH_360 else null, notes)
        try { java.io.File(act.filesDir, "framebridge.txt").writeText(text) } catch (e: Exception) { android.util.Log.w("AIBFrameBridge", "report not kept: $e") }
        text.lines().forEach { android.util.Log.i(TAG, it) }
        android.util.Log.i(TAG, "FRAMEBRIDGE DONE")
        log("[framebridge] done: " + text.lines().firstOrNull { it.startsWith("verdict:") })
        cleanup()
        if (show && !act.isFinishing && !act.isDestroyed) showReport(text)
    }

    private fun cleanup() {
        try { script?.remove() } catch (e: Exception) { }
        script = null
        if (listening) try { WebViewCompat.removeWebMessageListener(web, JS_NAME) } catch (e: Exception) { }
        listening = false
        val h = work; val th = thread; work = null
        h?.post { try { npu?.close() } catch (t: Throwable) { }; try { gl?.release() } catch (t: Throwable) { }; th?.quitSafely() }
    }

    private fun showReport(text: String) {
        Ui.sheet(act, "قياس جسر الإطارات", full = true) { col, _ ->
            Ui.Group(act, col, null, "قياس فقط: لا يغيّر طريقة عرض الفيديو. الأرقام تُحسب على هذا الجهاز ولا تُرسل لأي جهة.").apply {
                action("نسخ") {
                    (act.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser frame bridge", text))
                    Toast.makeText(act, "تم النسخ", Toast.LENGTH_SHORT).show()
                }
            }
            col.addView(Ui.text(act, text, 11f, 0xFFD0D0D0.toInt()).apply { setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = View.TEXT_DIRECTION_LTR },
                LinearLayout.LayoutParams(-1, -2).apply { topMargin = Ui.dp(act, 16) })
        }.show()
    }

    private fun f(x: Double) = String.format(java.util.Locale.US, "%.1f", x)

    private object Target {
        /** True unless this is one of the two supported phones (Galaxy S25 Ultra SM8750, Snapdragon 888 SM8350). */
        fun other(): Boolean { val s = com.aib.media.Npu.SOC.uppercase(); return !(s.contains("SM8750") || s.contains("SM8350")) }
    }

    /** Off-screen GL context on the worker thread: the "display" proxy uploads each frame into a texture and waits for the GPU. */
    private class GlProbe {
        private val dpy: EGLDisplay = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
        private val ctx: EGLContext
        private val surf: EGLSurface
        private val tex: Int
        private var tw = 0; private var th = 0; private var tf = 0
        init {
            val v = IntArray(2); check(EGL14.eglInitialize(dpy, v, 0, v, 1)) { "eglInitialize" }
            val cfgs = arrayOfNulls<EGLConfig>(1); val n = IntArray(1)
            EGL14.eglChooseConfig(dpy, intArrayOf(EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT, EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_NONE), 0, cfgs, 0, 1, n, 0)
            check(n[0] > 0) { "no EGL config" }
            ctx = EGL14.eglCreateContext(dpy, cfgs[0], EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE), 0)
            surf = EGL14.eglCreatePbufferSurface(dpy, cfgs[0], intArrayOf(EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE), 0)
            check(EGL14.eglMakeCurrent(dpy, surf, surf, ctx)) { "eglMakeCurrent" }
            val t = IntArray(1); GLES20.glGenTextures(1, t, 0); tex = t[0]
            GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex)
            GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_LINEAR)
            GLES20.glPixelStorei(GLES20.GL_UNPACK_ALIGNMENT, 1)
        }
        /** @return ms for the upload + glFinish. RGBA-like formats as RGBA, planar YUV as one luminance image of all planes. */
        fun upload(px: ByteBuffer, w: Int, h: Int, fmt: Int): Double {
            val t0 = System.nanoTime()
            val rgba = fmt == 1 || fmt == 4 || fmt == 5 || fmt == 6
            val glf = if (rgba) GLES20.GL_RGBA else GLES20.GL_LUMINANCE
            val hh = if (rgba) h else px.capacity() / w
            GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex)
            px.rewind()
            if (w != tw || hh != th || glf != tf) { GLES20.glTexImage2D(GLES20.GL_TEXTURE_2D, 0, glf, w, hh, 0, glf, GLES20.GL_UNSIGNED_BYTE, px); tw = w; th = hh; tf = glf }
            else GLES20.glTexSubImage2D(GLES20.GL_TEXTURE_2D, 0, 0, 0, w, hh, glf, GLES20.GL_UNSIGNED_BYTE, px)
            GLES20.glFinish()
            val err = GLES20.glGetError(); check(err == GLES20.GL_NO_ERROR) { "GL error $err" }
            return (System.nanoTime() - t0) / 1e6
        }
        fun release() {
            GLES20.glDeleteTextures(1, intArrayOf(tex), 0)
            EGL14.eglMakeCurrent(dpy, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
            EGL14.eglDestroySurface(dpy, surf); EGL14.eglDestroyContext(dpy, ctx)
        }
    }
}
