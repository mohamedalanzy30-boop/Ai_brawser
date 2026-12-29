package com.aib.browser

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONObject
import java.io.File

/**
 * Problems log for buttons and actions. Only problems are kept, never ordinary taps:
 *  - ERROR    a button's code threw (the app keeps running and says so instead of closing)
 *  - CRASH    the app closed on an error (written before Android ends the process), or the page engine died
 *  - FAIL     the action ran but did not succeed (download refused, page did not load, no app opens the file...)
 *  - NOOP     the button was pressed and nothing could happen (nothing to save, empty address...)
 *  - SLOW     the button froze the screen for longer than [SLOW_MS], or what it started never finished
 *  - FALLBACK the AI part gave up and a weaker path took over (NPU model rejected or too slow...)
 *  - FREEZE   the screen stopped responding for 5 s or more while the app was open (Watchdog), with what it was stuck in
 *  - INFO     not a fault, worth knowing: Android closed the app while it sat unseen in the background (ExitReport)
 *
 * Cost of a normal tap: one clock read before and after and a field write; nothing is allocated or written to disk.
 * Kept on the phone only (files/action-log.jsonl, last [MAX] problems); nothing is ever sent anywhere.
 */
object ActionLog {
    enum class Kind(val ar: String, val color: Int) {
        CRASH("انهيار", 0xFFFF8A80.toInt()), ERROR("خطأ", 0xFFFF8A80.toInt()), FAIL("فشل", 0xFFFFB340.toInt()),
        NOOP("بدون نتيجة", 0xFFFFD60A.toInt()), SLOW("بطيء", 0xFFFFD60A.toInt()), FALLBACK("تراجع الذكاء", 0xFFA27BF5.toInt()),
        FREEZE("تجمّد", 0xFFFF8A80.toInt()), INFO("معلومة", 0xFF3DA5F0.toInt());
        /** Kinds that mean the app itself broke (shown as a notice on the next start). */
        val severe get() = this == CRASH || this == FREEZE
    }
    class Entry(val time: Long, val kind: Kind, val action: String, val detail: String, var count: Int = 1, var last: Long = time) {
        fun json() = JSONObject().put("t", time).put("k", kind.name).put("a", action).put("d", detail).put("n", count).put("l", last).toString()
    }

    const val MAX = 300
    const val SLOW_MS = 700L        // a tap that blocks the screen this long is felt as a freeze (Android's own limit is 5 s)
    const val DETAIL_MAX = 1500     // characters kept of a problem's detail
    private const val REPEAT_MS = 10 * 60_000L

    private var file: File? = null
    private var app: Context? = null
    private var depth = 0 // a row that flips its switch runs two handlers, one inside the other: only the outer one is timed
    private val entries = ArrayList<Entry>()
    private var loaded = false
    private val io by lazy { java.util.concurrent.Executors.newSingleThreadExecutor { r -> Thread(r, "action-log").apply { isDaemon = true; priority = Thread.MIN_PRIORITY } } }
    private val main = Handler(Looper.getMainLooper())
    private val listeners = ArrayList<() -> Unit>()

    /** Name and time of the last button pressed: a crash or a failed load right after it is tied to it. */
    @Volatile var lastAction: String? = null; private set
    @Volatile var lastActionAt = 0L; private set

    fun init(c: Context) {
        if (file != null) return
        app = c.applicationContext
        file = File(c.applicationContext.filesDir, "action-log.jsonl")
        val prev = Thread.getDefaultUncaughtExceptionHandler()
        if (prev !is CrashHandler) Thread.setDefaultUncaughtExceptionHandler(CrashHandler(prev))
    }

    /** Runs a button's code: a throw is caught and logged, a long freeze is logged. Returns false if it failed. */
    fun run(action: String, block: () -> Unit): Boolean {
        val t0 = SystemClock.uptimeMillis()
        lastAction = action; lastActionAt = t0
        depth++
        try { block() } catch (e: Throwable) {
            if (e is VirtualMachineError && e !is OutOfMemoryError) throw e
            problem(Kind.ERROR, action, describe(e))
            app?.let { android.widget.Toast.makeText(it, "تعذّر تنفيذ «$action»، سُجّل في سجل المشاكل", android.widget.Toast.LENGTH_SHORT).show() }
            return false
        } finally { depth-- }
        val ms = SystemClock.uptimeMillis() - t0
        if (depth == 0 && ms > SLOW_MS) problem(Kind.SLOW, action, "توقفت الشاشة ${ms} ms أثناء تنفيذ الزر")
        return true
    }

    /** The action pressed within [withinMs] (for problems that show up a moment after the tap), or null. */
    fun recentAction(withinMs: Long): String? = lastAction?.takeIf { SystemClock.uptimeMillis() - lastActionAt <= withinMs }

    /** Records a problem. Thread-safe; the same problem repeated within 10 minutes only raises its count. */
    fun problem(kind: Kind, action: String, detail: String) {
        val now = System.currentTimeMillis()
        val d = detail.take(DETAIL_MAX)
        synchronized(entries) {
            load()
            val same = entries.lastOrNull { it.kind == kind && it.action == action && it.detail == d }
            if (same != null && now - same.last < REPEAT_MS) { same.count++; same.last = now }
            else { entries.add(Entry(now, kind, action, d)); while (entries.size > MAX) entries.removeAt(0) }
        }
        android.util.Log.w("AIB-actions", "${kind.name} [$action] $d")
        if (kind == Kind.CRASH) save() else io.execute { save() }
        main.post { listeners.toList().forEach { it() } }
    }

    fun list(): List<Entry> = synchronized(entries) { load(); entries.toList() }
    /** Crashes and freezes logged after [since] (ms), newest last: the next-start notice. */
    fun severeSince(since: Long): List<Entry> = list().filter { it.kind.severe && it.last > since }
    fun count(): Int = synchronized(entries) { load(); entries.size }
    fun clear() { synchronized(entries) { load(); entries.clear() }; io.execute { save() }; listeners.toList().forEach { it() } }
    fun listen(l: () -> Unit) { listeners.add(l) }
    fun unlisten(l: () -> Unit) { listeners.remove(l) }

    /** Plain text of [items] for copying or sharing (one problem per paragraph). */
    fun text(items: List<Entry>, header: String = ""): String {
        val fmt = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
        val sb = StringBuilder(header)
        for (e in items.asReversed()) {
            sb.append(fmt.format(java.util.Date(e.last))).append("  ").append(e.kind.name).append("  ").append(e.action)
            if (e.count > 1) sb.append("  ×").append(e.count).append(" (since ").append(fmt.format(java.util.Date(e.time))).append(")")
            sb.append('\n').append(e.detail).append("\n\n")
        }
        return sb.toString().trimEnd()
    }

    fun describe(e: Throwable): String {
        val root = generateSequence(e) { it.cause?.takeIf { c -> c !== it } }.last()
        val frames = (root.stackTrace.filter { it.className.startsWith("com.aib.") && !it.className.contains("ActionLog") }.ifEmpty { root.stackTrace.toList() }).take(4)
        return buildString {
            append(e.javaClass.simpleName); e.message?.let { append(": ").append(it.take(300)) }
            if (root !== e) { append("\ncaused by ").append(root.javaClass.simpleName); root.message?.let { append(": ").append(it.take(300)) } }
            for (f in frames) append("\n  at ").append(f.className.substringAfterLast('.')).append('.').append(f.methodName).append(" (").append(f.fileName).append(':').append(f.lineNumber).append(')')
        }
    }

    private fun load() { // under the lock
        if (loaded) return
        loaded = true
        val f = file ?: return
        try {
            if (!f.exists()) return
            f.forEachLine { l ->
                try {
                    val o = JSONObject(l)
                    entries.add(Entry(o.getLong("t"), Kind.valueOf(o.getString("k")), o.getString("a"), o.getString("d"), o.optInt("n", 1), o.optLong("l", o.getLong("t"))))
                } catch (e: Exception) { } // a broken line (power cut while writing) is skipped
            }
            while (entries.size > MAX) entries.removeAt(0)
        } catch (e: Exception) { android.util.Log.w("AIB-actions", "problems log not read: $e") }
    }
    private val saving = Any()
    /** One at a time: a crash is written by the thread that crashed, while [io] may be writing the same file. */
    private fun save() {
        val f = file ?: return
        synchronized(saving) {
            val txt = synchronized(entries) { entries.joinToString("\n") { it.json() } }
            try { WholeFile.write(f, txt) } catch (e: Exception) { android.util.Log.w("AIB-actions", "problems log not saved: $e") }
        }
    }

    private class CrashHandler(private val prev: Thread.UncaughtExceptionHandler?) : Thread.UncaughtExceptionHandler {
        override fun uncaughtException(t: Thread, e: Throwable) {
            try {
                val by = recentAction(5_000)
                problem(Kind.CRASH, by ?: "التطبيق", (if (by != null) "بعد الضغط على «$by»\n" else "") + "thread ${t.name}\n" + describe(e))
            } catch (x: Throwable) { android.util.Log.w("AIB-actions", "crash not logged: $x") }
            app?.let { StartGuard.markCrash(it) }
            prev?.uncaughtException(t, e)
        }
    }
}
