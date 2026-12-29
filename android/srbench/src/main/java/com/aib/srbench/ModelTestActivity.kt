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
import java.util.concurrent.locks.LockSupport
import kotlin.math.abs
import kotlin.math.log10

/**
 * Speed and battery use of every candidate video model in assets/models (tools/srq/candidates.py), opened like the browser's player.
 *
 * Speed: the time of a frame with the NPU left to run as fast as it can. Battery: each model makes [FPS] frames a second for [windowS]
 * seconds, as in a film, and the battery's own current and voltage are read meanwhile. What the phone draws with no model (screen, system) is
 * measured before, between and after and taken off. Two rounds, the second in reverse order, so a phone that warms up does not favour one.
 * Only on battery: with a charger the current says nothing about the model.
 * Between the two, the time of each kind of layer (QNN's own profile): where a slow model loses it.
 *
 * File names: <order>-<name>.<a8w8|a16w8|fp16>.onnx, or .v79.onnx at the end for one compiled ahead of time (tools/srq/precompile.py);
 * <name>_player is one that leaves the step from float to 8-bit input to the processor, as in the player.
 * in-<W>x<H>.png is the film frame for that input size, and <name>.png the centre of the picture the model gives on a computer: the NPU has to give the same one.
 */
class ModelTestActivity : ReportActivity("NPU models: speed and battery") {
    private companion object {
        const val FPS = 24; const val RUNS = 20; const val LAYER_RUNS = 4
        const val SETTLE_S = 10 // the battery gauge follows a change of load only after some seconds
        const val DIR = "models"
        /** The models worth a battery test (80 s each); the others are there for their time. */
        val BATTERY = setOf("today", "film_x2", "lsdir", "efrlfn", "lsdir540_1080")
    }

    private class Model(val file: String) {
        val name = file.substringAfter('-').substringBefore('.')
        val ahead = ".v79." in file; val player = name.endsWith("_player"); val onBattery = ahead || name in BATTERY
        val backend = when { ".a8w8." in file -> Npu.Backend.W8A8; ".a16w8." in file -> Npu.Backend.A16W8; else -> Npu.Backend.FP16 }
        var ms = 0.0; var psnr = 0.0; var fps = 0.0; val watts = ArrayList<Double>(); var failed: String? = null
    }

    /** Seconds of one battery measurement: longer when only two models share the time. */
    private var windowS = 40
    private val env by lazy { OrtEnvironment.getEnvironment() }
    private val inputs = HashMap<String, ByteBuffer>()
    /** Names the model being opened or run; still there at the next start if it took the app down, and then that model is left out. */
    private val running by lazy { File(filesDir, "modeltest_running.txt") }
    /** Set when the screen is left: another app's work would be measured as the model's. */
    @Volatile private var left = false; @Volatile private var shown = false
    private val battery by lazy { getSystemService(BATTERY_SERVICE) as BatteryManager }

    override fun onCreate(b: Bundle?) {
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.attributes = window.attributes.apply { screenBrightness = 0.3f } // the same screen power for every model
        super.onCreate(b)
    }

    override fun onStart() { super.onStart(); shown = true }
    override fun onStop() { super.onStop(); shown = false; left = true }

    override fun test() {
        say("NPU models: speed and battery  ${java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(java.util.Date())}")
        say("device ${Build.MODEL} android ${Build.VERSION.RELEASE} soc ${Npu.SOC} board ${Build.BOARD}")
        val models = assets.list(DIR).orEmpty().filter { it.endsWith(".onnx") }.sorted().map { Model(it) }
        if (models.isEmpty()) { say("RESULT: this build carries no candidate models (sr-bench-apk.yml puts them in)"); return }
        if (models.count { it.onBattery } <= 2) windowS = 60
        exits().forEach { say("closed earlier: $it") }
        // left out only if it took the app down: closing the app while a model runs leaves the same file
        val crashed = if (running.isFile && exits().lastOrNull { it.time >= running.lastModified() }?.crash != false) running.readText() else ""
        // model files and compiled copies of a test that did not end: an older version of this app left its own under the same names
        filesDir.listFiles { f -> f.name.startsWith("modeltest_") && f != running }?.forEach { it.delete() }
        Npu.prepare(this)
        holdCopy("لم ينتهِ: نحو ${minutes(models.count { it.onBattery }) + 1} دقيقة")

        say("\n== speed: $RUNS frames each ==")
        for (m in models) {
            if (m.name == crashed) { m.failed = "took the app down last time, left out"; say("%-22s %s".format(m.name, m.failed)); continue }
            say("${m.name}…")
            try { open(m).use { speed(it) } } catch (e: Throwable) { m.failed = e.message?.take(300) ?: "$e"; say("%-22s FAILED: %s".format(m.name, m.failed)) }
        }
        if (models.any { !it.ahead }) say("\n== where the time goes: kinds of layers, over 4 % ==")
        for (m in models) if (m.failed == null && !m.ahead) try { layers(m) } catch (e: Throwable) { say("%-22s no layer times: %s".format(m.name, e.message?.take(200))) }

        // a model slower than a film's frame cannot play the film, so its battery use says nothing
        val good = models.filter { it.failed == null && it.onBattery && it.ms <= 1000.0 / FPS }
        models.filter { it.failed == null && it.onBattery && it !in good }.forEach { say("${it.name}: over ${1000 / FPS} ms, no battery test") }

        say("\n== battery: $FPS frames a second, $windowS s each, two rounds (about ${minutes(good.size)} minutes) ==")
        say("هذا هو القياس الأهم، ولم ينتهِ الاختبار بعد. اترك الهاتف على هذه الشاشة ولا تلمسه حتى تظهر كلمة done. يظهر سطر جديد كل $windowS ثانية.")
        if (plugged()) { say("افصل الشاحن ليبدأ قياس الطاقة…"); while (plugged()) Thread.sleep(1000); Thread.sleep(5000) }
        val idle = ArrayList<Double>(); var windows = good.size * 2 + 3
        fun measure(o: Opened?): Reading? { holdCopy("لم ينتهِ: نحو ${(windows-- * windowS + 59) / 60} دقيقة"); return measureHere(o) }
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
        val today = good.firstOrNull { it.name == "today" && it.watts.isNotEmpty() }?.let { it.watts.average() - base }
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

    private fun minutes(models: Int) = (models * 2 + 3) * windowS / 60 + 1

    /** One opened model with its film frame and one kept output buffer. */
    private inner class Opened(val m: Model, source: File, compiled: File, extra: Map<String, String>) : AutoCloseable {
        private val options = Npu.sessionOptions(m.backend, contextFile = if (m.ahead || compiled.isFile) null else compiled, allowCpuFallback = m.player, extra = extra)
        private val session = try { env.createSession((if (compiled.isFile) compiled else source).absolutePath, options) } catch (e: Throwable) { options.close(); throw e }
        private val inInfo = session.inputInfo.values.first().info as TensorInfo
        private val inShape = inInfo.shape
        private val outInfo = session.outputInfo.values.first().info as TensorInfo
        val h = outInfo.shape[2].toInt(); val w = outInfo.shape[3].toInt()
        val bytes = outInfo.type == OnnxJavaType.UINT8
        val out: ByteBuffer = ByteBuffer.allocateDirect(3 * w * h * if (bytes) 1 else 4).order(ByteOrder.nativeOrder())
        private val tin = input(inShape[3].toInt(), inShape[2].toInt(), inInfo.type == OnnxJavaType.UINT8).let { if (inInfo.type == OnnxJavaType.UINT8) OnnxTensor.createTensor(env, it, inShape, OnnxJavaType.UINT8) else OnnxTensor.createTensor(env, it.asFloatBuffer(), inShape) }
        private val tout = if (bytes) OnnxTensor.createTensor(env, out, outInfo.shape, OnnxJavaType.UINT8) else OnnxTensor.createTensor(env, out.asFloatBuffer(), outInfo.shape)
        private val feed = mapOf(session.inputNames.first() to tin); private val into = mapOf(session.outputNames.first() to tout)
        val size = "${inShape[3]}x${inShape[2]} to ${w}x$h"

        fun frame() = session.run(feed, emptySet(), into).close()
        override fun close() { tin.close(); tout.close(); session.close(); options.close(); running.delete() }
    }

    private fun open(m: Model, extra: Map<String, String> = emptyMap()): Opened {
        running.writeText(m.name)
        val source = File(filesDir, "modeltest_${m.file}")
        if (!source.isFile) assets.open("$DIR/${m.file}").use { i -> source.outputStream().use { i.copyTo(it, 1 shl 16) } }
        return try { Opened(m, source, File(filesDir, "modeltest_${m.name}.compiled.onnx"), extra) } catch (e: Throwable) { running.delete(); throw e }
    }

    private fun speed(o: Opened) {
        o.frame()
        val ts = DoubleArray(RUNS) { val a = System.nanoTime(); o.frame(); (System.nanoTime() - a) / 1e6 }.apply { sort() }
        o.m.ms = ts[RUNS / 2]; o.m.psnr = psnr(o)
        say("%-22s median %6.1f ms  min %6.1f  max %6.1f  %s  %s  picture %.1f dB".format(o.m.name, ts[RUNS / 2], ts[0], ts[RUNS - 1], o.size, o.m.backend.tag, o.m.psnr))
    }

    /** The model's time spread over its kinds of layers by the cycles the NPU counted; numbers in layer names are left out, so equal layers add up. */
    private fun layers(m: Model) {
        val csv = File(filesDir, "modeltest_layers.csv"); csv.delete()
        open(m, mapOf("profiling_level" to "detailed", "profiling_file_path" to csv.absolutePath)).use { o -> repeat(LAYER_RUNS) { o.frame() } }
        val kinds = csv.readLines().layerCycles(LAYER_RUNS); val all = kinds.sumOf { it.cycles }
        if (all == 0.0) { say("%-22s no layer times in the profile".format(m.name)); return }
        say("%-22s %.1f ms: %s".format(m.name, m.ms, kinds.filter { it.cycles > all * 0.04 }.sortedByDescending { it.cycles }.joinToString("; ") { "${it.name} x${it.count} %.1f".format(m.ms * it.cycles / all) }))
    }

    private fun picture(name: String): Bitmap = assets.open("$DIR/$name").use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inScaled = false }) } ?: error("$name does not open")

    private fun pixels(b: Bitmap) = IntArray(b.width * b.height).also { b.getPixels(it, 0, b.width, 0, 0, b.width, b.height) }

    /** The film frame as the model takes it: its own 0..255 ([bytes]), or 0..1. */
    private fun input(w: Int, h: Int, bytes: Boolean) = inputs.getOrPut("${w}x$h $bytes") {
        val px = pixels(picture("in-${w}x$h.png"))
        ByteBuffer.allocateDirect(3 * w * h * if (bytes) 1 else 4).order(ByteOrder.nativeOrder()).apply { for (s in intArrayOf(16, 8, 0)) for (p in px) (p shr s and 255).let { if (bytes) put(it.toByte()) else putFloat(it / 255f) }; rewind() }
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

    /** [measure], again when the screen was left meanwhile. */
    private fun measureHere(o: Opened?): Reading? {
        while (true) {
            while (!shown) Thread.sleep(500)
            left = false
            val r = measure(o)
            if (!left) return r
            say("the screen was left: measured again")
        }
    }

    /** What the phone draws while [o] makes [FPS] frames a second (null: nothing runs). Null when it cannot be told. */
    private fun measure(o: Opened?): Reading? {
        val amps = ArrayList<Long>(); val volts = ArrayList<Double>()
        val t0 = System.nanoTime(); val end = t0 + windowS * 1_000_000_000L
        var stop = false; val lock = Object()
        val sampler = Thread {
            while (synchronized(lock) { !stop }) {
                if (System.nanoTime() - t0 > SETTLE_S * 1_000_000_000L) { amps.add(battery.getLongProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW)); volts.add(extra(BatteryManager.EXTRA_VOLTAGE) / 1000.0) }
                Thread.sleep(250)
            }
        }.apply { start() }
        var frames = 0
        try {
            if (o == null) Thread.sleep(windowS * 1000L)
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

/** One kind of layer in a QNN profile: [cycles] of all its layers in one frame, [count] of them that took any time. */
internal class LayerKind(val name: String, val cycles: Double, val count: Int)

/** The layers of a QNN profile (ONNX Runtime's CSV, profiling_level detailed) that holds [runs] frames. */
internal fun List<String>.layerCycles(runs: Int): List<LayerKind> =
    map { it.split(",", limit = 7) }.filter { it.size == 7 && it[1] == "NODE" && it[3] == "CYCLES" }
        .groupBy({ it[6].substringBefore(" (").substringBefore(":OpId").substringBefore("_token_").replace(Regex("\\d+"), "#") }, { it[2].toDouble() })
        .map { (name, c) -> LayerKind(name, c.sum() / runs, c.count { it > 0 } / runs) }
