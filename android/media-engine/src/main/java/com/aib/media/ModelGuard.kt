package com.aib.media

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build
import android.os.Process
import java.io.File
import java.util.concurrent.atomic.AtomicInteger

/**
 * A crash inside the NPU's native code (ONNX Runtime, QNN, the phone's DSP driver) ends the whole app: nothing can catch it, and the next
 * film would open the same model and crash again. So a mark is on the disk while a model is opened, tested, draws its first [HEALTHY]
 * frames, and is put to rest for the next film. A mark whose process ended in a native crash stops that model file for this version of
 * the app and deletes its compiled copy (reading that file may be what crashed). Any other end (no memory, closed by the person, a Java
 * crash) stops nothing. The person can allow the model again in Settings ([allow]).
 */
object ModelGuard {
    /** A model that drew this many frames is not one that kills the app at its start (2 s of a 24 fps film). */
    const val HEALTHY = 48
    /** Android writes the reason of an end down a moment after it; one it still does not have after this long never comes. */
    const val WAIT_MS = 24 * 3600_000L
    private const val PREFS = "npu_guard"
    private const val MARK = "mark."
    private const val OFF = "off"
    /** signals of a crash (SIGILL, SIGTRAP, SIGABRT, SIGBUS, SIGFPE, SIGSEGV, SIGSYS); SIGKILL and SIGTERM come from outside */
    private val CRASH_SIGNALS = setOf(4, 5, 6, 7, 8, 11, 31)
    private val opened = AtomicInteger()

    /** Process [pid] opened model [file] (compiled copy [copy]) at [at] (wall clock). */
    class Mark(val pid: Int, val at: Long, val file: String, val copy: String) {
        override fun toString() = "$pid|$at|$file|$copy"
        companion object {
            fun of(s: String): Mark? = s.split("|").takeIf { it.size == 4 }?.let { (p, t, f, c) -> Mark(p.toIntOrNull() ?: return null, t.toLongOrNull() ?: return null, f, c) }
        }
    }
    /** How a process ended: when, and whether in a crash of native code ([crash]). */
    class End(val at: Long, val crash: Boolean)
    /** ApplicationExitInfo's REASON_CRASH_NATIVE, or REASON_SIGNALED and its [status], the signal */
    fun crash(native: Boolean, signaled: Boolean, status: Int) = native || signaled && status in CRASH_SIGNALS
    enum class Verdict { STOP, CLEAR, WAIT }

    /** What [m] means, from the ends Android remembers for its process id. [known] false: this Android version does not keep them (before 11). */
    fun verdict(m: Mark, ends: List<End>, now: Long, known: Boolean): Verdict {
        val end = ends.filter { it.at >= m.at }.minByOrNull { it.at } ?: return if (known && now - m.at <= WAIT_MS) Verdict.WAIT else Verdict.CLEAR
        return if (end.crash) Verdict.STOP else Verdict.CLEAR
    }

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private fun version(ctx: Context) = "${DeviceProfiles.appVersion(ctx)}|"

    /** Before native code gets model [file]: the mark is on the disk when this returns. Its key, for [end]. */
    fun begin(ctx: Context, file: String, copy: String): String {
        val key = "$MARK${Process.myPid()}.${opened.incrementAndGet()}"
        // commit: the process may end in the next call
        if (!prefs(ctx).edit().putString(key, Mark(Process.myPid(), System.currentTimeMillis(), file, copy).toString()).commit()) android.util.Log.w("AIB", "[player] no mark on the disk for $file: a crash in it would not be noticed")
        return key
    }

    /** The model ran well, was refused, or was closed: the process lived through it. */
    fun end(ctx: Context, key: String) = prefs(ctx).edit().remove(key).apply()

    /** Marks of processes that are gone: the model files stopped because of them just now. */
    @Synchronized fun check(ctx: Context): List<String> {
        val p = prefs(ctx); val me = Process.myPid(); val now = System.currentTimeMillis(); val v = version(ctx)
        val stop = ArrayList<Mark>(); val e = p.edit(); var changed = false
        for ((key, text) in p.all) {
            if (!key.startsWith(MARK)) continue
            val m = Mark.of(text.toString())
            if (m?.pid == me) continue
            when (if (m == null) Verdict.CLEAR else verdict(m, ends(ctx, m.pid), now, Build.VERSION.SDK_INT >= 30)) {
                Verdict.WAIT -> continue
                Verdict.STOP -> stop.add(m!!)
                Verdict.CLEAR -> {}
            }
            e.remove(key); changed = true
        }
        if (!changed) return emptyList()
        for (m in stop) if (m.copy.startsWith(NpuCache.PREFIX)) File(ctx.filesDir, m.copy).delete()
        val files = stop.map { it.file }.distinct()
        if (files.isNotEmpty()) e.putStringSet(OFF, (p.getStringSet(OFF, null).orEmpty().filter { it.startsWith(v) } + files.map { v + it }).toSet())
        if (!e.commit()) android.util.Log.w("AIB", "[player] models stopped after a crash not saved: $files") // commit: there before the next model opens
        return files
    }

    private fun ends(ctx: Context, pid: Int): List<End> = if (Build.VERSION.SDK_INT < 30) emptyList() else
        try { ctx.getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, pid, 0).map { End(it.timestamp, crash(it.reason == ApplicationExitInfo.REASON_CRASH_NATIVE, it.reason == ApplicationExitInfo.REASON_SIGNALED, it.status)) } }
        catch (e: RuntimeException) { android.util.Log.w("AIB", "[player] why process $pid ended: $e"); emptyList() } // asked again at the next film

    /** Model files this version of the app does not open. */
    fun stopped(ctx: Context): List<String> { val v = version(ctx); return prefs(ctx).getStringSet(OFF, null).orEmpty().filter { it.startsWith(v) }.map { it.removePrefix(v) }.sorted() }

    /** Settings: the person allows the stopped models again. */
    fun allow(ctx: Context) = prefs(ctx).edit().remove(OFF).apply()
}
