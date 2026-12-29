package com.aib.srbench

import ai.onnxruntime.OnnxJavaType
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.TensorInfo
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.BatteryManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import com.aib.media.Npu
import com.aib.media.ThermalWatch
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.util.concurrent.locks.LockSupport
import kotlin.math.abs
import kotlin.math.log10

/**
 * Speed and battery use of every candidate video model in assets/models (tools/srq/candidates.py), opened like the browser's player.
 *
 * Speed: the time of a frame with the NPU left to run as fast as it can. Battery: each model makes [FPS] frames a second for [WINDOW_S]
 * seconds, as in a film, and the battery's own current and voltage are read meanwhile. What the phone draws with no model (screen, system) is
 * measured before, between and after and taken off. Two rounds, the second in reverse order, so a phone that warms up does not favour one.
 * Only on battery: with a charger the current says nothing about the model.
 *
 * File names: <order>-<name>.<a8w8|a16w8|fp16>.onnx. in-<W>x<H>.png is the film frame for that input size, and <name>.png the centre of the
 * picture the model gives on a computer: the NPU has to give the same one.
 */
class ModelTestActivity : ReportActivity("NPU models: speed and battery") {
    private companion object {
        const val FPS = 24; const val RUNS = 20
        const val WINDOW_S = 40; const val SETTLE_S = 10 // the battery gauge follows a change of load only after some seconds
        const val DIR = "models"
    }

    private class Model(val file: String) {
        val name = file.substringAfter('-').substringBefore('.')
        val backend = when { ".a8w8." in file -> Npu.Backend.W8A8; ".a16w8." in file -> Npu.Backend.A16W8; else -> Npu.Backend.FP16 }
        var ms = 0.0; var psnr = 0.0; var fps = 0.0; val watts = ArrayList<Double>(); var failed: String? = null
    }

    private val env by lazy { OrtEnvironment.getEnvironment() }
    private val inputs = HashMap<String, FloatBuffer>()
    /** Names the model being opened or run; still there at the next start if it took the app down, and then that model is left out. */
    private val running by lazy { File(filesDir, "modeltest_running.txt") }
    private val battery by lazy { getSystemService(BATTERY_SERVICE) as BatteryManager }

    override fun onCreate(b: Bundle?) {
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.attributes = window.attributes.apply { screenBrightness = 0.3f } // the same screen power for every model
        super.onCreate(b)
    }

    override fun test() {
        say("NPU models: speed and battery  ${java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())}")
        say("device ${Build.MODEL} android ${Build.VERSION.RELEASE} soc ${Npu.SOC} board ${Build.BOARD}")
        val models = assets.list(DIR).orEmpty().filter { it.endsWith(".onnx") }.sorted().map { Model(it) }
        if (models.isEmpty()) { say("RESULT: this build carries no candidate models (sr-bench-apk.yml puts them in)"); return }
        val crashed = if (running.isFile) running.readText() else ""
        Npu.prepare(this)

        say("\n== speed: $RUNS frames each ==")
        for (m in models) {
            if (m.name == crashed) { m.failed = "took the app down last time, left out"; say("%-22s %s".format(m.name, m.failed)); continue }
            say("${m.name}…")
            try { open(m).use { speed(it) } } catch (e: Throwable) { m.failed = e.message?.take(300) ?: "$e"; say("%-22s FAILED: %s".format(m.name, m.failed)) }
        }
        // a model slower than a film's frame cannot play the film, so its battery use says nothing
        val good = models.filter { it.failed == null && it.ms <= 1000.0 / FPS }
        (models - good.toSet()).filter { it.failed == null }.forEach { say("${it.name}: over ${1000 / FPS} ms, no battery test") }

        say("\n== battery: $FPS frames a second, $WINDOW_S s each, two rounds (about ${(good.size * 2 + 3) * WINDOW_S / 60 + 1} minutes) ==")
        say("هذا هو القياس الأهم، ولم ينتهِ الاختبار بعد. اترك الهاتف على هذه الشاشة ولا تلمسه حتى تظهر كلمة done. يظهر سطر جديد كل $WINDOW_S ثانية.")
        if (plugged()) { say("افصل الشاحن ليبدأ قياس الطاقة…"); while (plugged()) Thread.sleep(1000); Thread.sleep(5000) }
        val idle = ArrayList<Double>()
        fun rest() = measure(null)?.let { idle.add(it.watts); say("%-22s %.2f W  (%d readings, %d different)".format("no model", it.watts, it.n, it.distinct)) }
        rest()
        for ((i, round) in listOf(good, good.asReversed()).withIndex()) {
            say("round ${i + 1}")
            for (m in round) try {
                val r = open(m).use { measure(it) } ?: continue
                m.watts.add(r.watts); m.fps = r.fps
                say("%-22s %.2f W at %.1f frames/s  (%d different readings, battery %.1f C, heat status %d)".format(m.name, r.watts, r.fps, r.distinct, extra(BatteryManager.EXTRA_TEMPERATURE) / 10.0, ThermalWatch.now(this)))
            } catch (e: Throwable) { say("%-22s FAILED: %s".format(m.name, e.message?.take(300))) }
            rest()
        }

        say("\n== result ==")
        val base = if (idle.isEmpty()) 0.0 else idle.average()
        val today = good.firstOrNull()?.takeIf { it.watts.isNotEmpty() }?.let { it.watts.average() - base }
        say("%-22s %8s %10s %12s %9s  %s".format("model", "ms/frame", "above idle", "mJ/frame", "vs today", "same picture as on a computer"))
        for (m in models) say(if (m.failed != null) "%-22s FAILED".format(m.name) else {
            val w = if (m.watts.isEmpty() || idle.isEmpty()) null else m.watts.average() - base
            "%-22s %8.1f %10s %12s %9s  %.1f dB%s".format(m.name, m.ms, w?.let { "%.2f W".format(it) } ?: "?", w?.let { "%.1f".format(it / m.fps * 1000) } ?: "?",
                if (w == null || today == null || today <= 0) "?" else "%+.0f%%".format((w / today - 1) * 100), m.psnr,
                if (m.fps > 0 && m.fps < FPS - 0.5) "  (only %.1f frames/s)".format(m.fps) else "")
        })
        say("rounds: " + good.joinToString("; ") { m -> "${m.name} ${m.watts.joinToString("/") { "%.2f".format(it) }}" } + "; idle ${idle.joinToString("/") { "%.2f".format(it) }}")
        filesDir.listFiles { f -> f.name.startsWith("modeltest_") }?.forEach { it.delete() }
        say("\ndone. اكبس «نسخ» والصق التقرير بالمحادثة.")
    }

    /** One opened model with its film frame and one kept output buffer. */
    private inner class Opened(val m: Model, source: File, compiled: File) : AutoCloseable {
        private val options = Npu.sessionOptions(m.backend, contextFile = if (compiled.isFile) null else compiled, allowCpuFallback = false)
        private val session = try { env.createSession((if (compiled.isFile) compiled else source).absolutePath, options) } catch (e: Throwable) { options.close(); throw e }
        private val inShape = (session.inputInfo.values.first().info as TensorInfo).shape
        private val outInfo = session.outputInfo.values.first().info as TensorInfo
        val h = outInfo.shape[2].toInt(); val w = outInfo.shape[3].toInt()
        val bytes = outInfo.type == OnnxJavaType.UINT8
        val out: ByteBuffer = ByteBuffer.allocateDirect(3 * w * h * if (bytes) 1 else 4).order(ByteOrder.nativeOrder())
        private val tin = OnnxTensor.createTensor(env, input(inShape[3].toInt(), inShape[2].toInt()), inShape)
        private val tout = if (bytes) OnnxTensor.createTensor(env, out, outInfo.shape, OnnxJavaType.UINT8) else OnnxTensor.createTensor(env, out.asFloatBuffer(), outInfo.shape)
        private val feed = mapOf(session.inputNames.first() to tin); private val into = mapOf(session.outputNames.first() to tout)
        val size = "${inShape[3]}x${inShape[2]} to ${w}x$h"

        fun frame() = session.run(feed, emptySet(), into).close()
        override fun close() { tin.close(); tout.close(); session.close(); options.close(); running.delete() }
    }

    private fun open(m: Model): Opened {
        running.writeText(m.name)
        val source = File(filesDir, "modeltest_${m.file}")
        if (!source.isFile) assets.open("$DIR/${m.file}").use { i -> source.outputStream().use { i.copyTo(it, 1 shl 16) } }
        return try { Opened(m, source, File(filesDir, "modeltest_${m.name}.compiled.onnx")) } catch (e: Throwable) { running.delete(); throw e }
    }

    private fun speed(o: Opened) {
        o.frame()
        val ts = DoubleArray(RUNS) { val a = System.nanoTime(); o.frame(); (System.nanoTime() - a) / 1e6 }.apply { sort() }
        o.m.ms = ts[RUNS / 2]; o.m.psnr = psnr(o)
        say("%-22s median %6.1f ms  min %6.1f  max %6.1f  %s  %s  picture %.1f dB".format(o.m.name, ts[RUNS / 2], ts[0], ts[RUNS - 1], o.size, o.m.backend.tag, o.m.psnr))
    }

    private fun picture(name: String): Bitmap = assets.open("$DIR/$name").use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inScaled = false }) } ?: error("$name does not open")

    private fun pixels(b: Bitmap) = IntArray(b.width * b.height).also { b.getPixels(it, 0, b.width, 0, 0, b.width, b.height) }

    private fun input(w: Int, h: Int) = inputs.getOrPut("${w}x$h") {
        val px = pixels(picture("in-${w}x$h.png"))
        ByteBuffer.allocateDirect(3 * w * h * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().apply { for (s in intArrayOf(16, 8, 0)) for (p in px) put((p shr s and 255) / 255f); rewind() }
    }

    /** The centre of the picture against the same model's on a computer. */
    private fun psnr(o: Opened): Double {
        val b = picture("${o.m.name}.png"); val px = pixels(b)
        val x0 = (o.w - b.width) / 2; val y0 = (o.h - b.height) / 2; val floats = o.out.asFloatBuffer(); var sum = 0.0
        for (c in 0..2) for (y in 0 until b.height) for (x in 0 until b.width) {
            val i = (c * o.h + y0 + y) * o.w + x0 + x
            val v = if (o.bytes) o.out.get(i).toInt() and 255 else (floats.get(i).coerceIn(0f, 1f) * 255 + 0.5f).toInt()
            val d = v - (px[y * b.width + x] shr (16 - 8 * c) and 255); sum += d * d
        }
        return if (sum == 0.0) 99.0 else 10 * log10(255.0 * 255.0 * 3 * b.width * b.height / sum)
    }

    private class Reading(val watts: Double, val fps: Double, val n: Int, val distinct: Int)

    /** What the phone draws while [o] makes [FPS] frames a second (null: nothing runs). Null when it cannot be told. */
    private fun measure(o: Opened?): Reading? {
        val amps = ArrayList<Long>(); val volts = ArrayList<Double>()
        val t0 = System.nanoTime(); val end = t0 + WINDOW_S * 1_000_000_000L
        var stop = false; val lock = Object()
        val sampler = Thread {
            while (synchronized(lock) { !stop }) {
                if (System.nanoTime() - t0 > SETTLE_S * 1_000_000_000L) { amps.add(battery.getLongProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW)); volts.add(extra(BatteryManager.EXTRA_VOLTAGE) / 1000.0) }
                Thread.sleep(250)
            }
        }.apply { start() }
        var frames = 0
        try {
            if (o == null) Thread.sleep(WINDOW_S * 1000L)
            else { var next = t0; while (System.nanoTime() < end) { o.frame(); frames++; next = maxOf(next + 1_000_000_000L / FPS, System.nanoTime()); LockSupport.parkNanos(next - System.nanoTime()) } }
        } finally { synchronized(lock) { stop = true }; sampler.join() }
        if (plugged()) { say("the charger was connected: this measurement does not count"); return null }
        if (amps.isEmpty() || amps.any { it == Long.MIN_VALUE } || amps.all { it == 0L }) { say("this phone does not tell its battery current"); return null }
        // Android says microamperes; some Samsung phones give milliamperes. A phone with its screen on never draws under 20 mA
        val unit = if (amps.maxOf { abs(it) } < 20_000) 1e3 else 1e6
        return Reading(amps.indices.sumOf { abs(amps[it]) / unit * volts[it] } / amps.size, frames / ((System.nanoTime() - t0) / 1e9), amps.size, amps.distinct().size)
    }

    private fun extra(key: String) = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))?.getIntExtra(key, 0) ?: 0
    private fun plugged() = extra(BatteryManager.EXTRA_PLUGGED) != 0
}
