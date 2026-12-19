package com.aib.media

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtSession
import android.content.ComponentCallbacks2
import android.content.Context
import android.content.res.Configuration
import android.os.Handler
import android.os.Looper
import java.nio.FloatBuffer

/**
 * One NPU model kept open between films (plan 2.7): opening the compiled copy took 4 s on the S25 Ultra at every film start.
 * The player that closes hands its model over ([put]) and the next one takes it back ([take]) when it wants the same file on the same
 * chip: the key is the compiled copy's name (chip, model kind, size, SHA-256 of the model). At most one model is kept, for [KEEP_MS]
 * after it was put back; memory pressure (onTrimMemory from the background level up, onLowMemory) closes it sooner. A model has one
 * owner at a time: [take] removes it from here. The player leaves it on a low NPU power vote before handing it over (NpuEnhancer.close).
 */
object NpuWarm {
    class Model(val key: String, val session: OrtSession, val inBuf: FloatBuffer, val inTensor: OnnxTensor, val quant: Pair<Float, Int>?) {
        fun close() { try { session.close() } catch (e: Exception) { }; try { inTensor.close() } catch (e: Exception) { } }
    }
    const val KEEP_MS = 10 * 60_000L
    private val keep = KeepOne<Model> { it.close() }
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var watching = false

    /** The kept model if it is [key] (then it is the caller's to use and close), else null. */
    fun take(key: String): Model? = keep.take(key)

    /** Why [take] gave nothing, for the log line of a cold start. */
    fun missWhy(): String = keep.missWhy()

    /** Keeps [m] for the next film, closing one kept before. */
    fun put(ctx: Context, m: Model) {
        val g = keep.put(m.key, m)
        watch(ctx)
        main.postDelayed({ off { drop(g, "not used for ${KEEP_MS / 60_000} min") } }, KEEP_MS)
    }

    /** Closes the kept model, if any, on this thread (the self-test measures a cold start: closed before it opens one). */
    fun drop(why: String) = drop(-1, why)

    // releasing an NPU context can take a while: not on the main thread, where the timer and the memory callbacks arrive
    private fun off(r: () -> Unit) = Thread(r, "aib-npu-keep").start()

    // the next film's log line says why nothing was kept ([missWhy]); the player that kept it may be long gone, so only logcat here
    private fun drop(g: Int, why: String) {
        if (keep.drop(g, why)) android.util.Log.i("AIB", "[player] NPU model kept between films closed: $why")
    }

    private fun watch(ctx: Context) {
        if (watching) return
        watching = true
        ctx.applicationContext.registerComponentCallbacks(object : ComponentCallbacks2 {
            // from Android 14 only the background level (and the UI-hidden one, which keeps the model) arrives here
            @Suppress("DEPRECATION")
            override fun onTrimMemory(level: Int) {
                if (level >= ComponentCallbacks2.TRIM_MEMORY_BACKGROUND || level == ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW ||
                    level == ComponentCallbacks2.TRIM_MEMORY_RUNNING_CRITICAL) off { drop("memory is short (level $level)") }
            }
            override fun onConfigurationChanged(newConfig: Configuration) { }
            @Deprecated("Deprecated in Java")
            override fun onLowMemory() { off { drop("memory is short") } }
        })
    }
}

/** One value kept under a key until it is taken or dropped: [NpuWarm]'s bookkeeping, pure JVM (unit-tested). */
class KeepOne<T : Any>(private val close: (T) -> Unit) {
    private var key: String? = null
    private var value: T? = null
    private var gen = 0
    private var lastDrop: String? = null

    /** The kept value if it is under [k] (no longer kept then), else null. */
    @Synchronized fun take(k: String): T? {
        if (key != k) return null
        val v = value; key = null; value = null; gen++
        return v
    }

    /** Keeps [v] under [k], closing the value kept before; returns the generation a later [drop] names. */
    fun put(k: String, v: T): Int {
        val old: T?; val g: Int
        synchronized(this) { old = value; key = k; value = v; g = ++gen; lastDrop = null }
        old?.let(close)
        return g
    }

    /** Closes the kept value if it is still the one [put] gave generation [g] (-1: whatever is kept). True if one was closed. */
    fun drop(g: Int, why: String): Boolean {
        val v: T
        synchronized(this) {
            if (g != -1 && g != gen) return false // taken or replaced since
            v = value ?: return false
            key = null; value = null; gen++; lastDrop = "closed: $why"
        }
        close(v)
        return true
    }

    @Synchronized fun missWhy(): String = if (value != null) "another model kept" else lastDrop ?: "none kept yet"
}
