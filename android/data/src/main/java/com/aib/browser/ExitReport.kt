package com.aib.browser

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build
import java.io.File

/**
 * Why the app's last process ended, reported once in the problems log on the next start.
 * The Java crash handler (ActionLog) cannot see a crash inside native code (ONNX Runtime / QNN on the NPU, GPU driver,
 * MediaCodec) or a kill for lack of memory: the process just disappears and the in-memory log goes with it.
 * Android keeps the reason (ApplicationExitInfo, Android 11+), for a native crash with its tombstone; the player's last
 * log lines are kept in a small file ([note]) so the report also says what the player was doing.
 */
object ExitReport {
    private const val MAX_LINES = 80
    private var dir: File? = null
    private val lines = ArrayDeque<String>()
    private val io by lazy { java.util.concurrent.Executors.newSingleThreadExecutor { r -> Thread(r, "exit-report").apply { isDaemon = true } } }
    private val clock = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US)

    fun init(c: Context) { if (dir == null) dir = c.applicationContext.filesDir }

    /** One player log line, kept on disk (last [MAX_LINES]) in case the process dies right after it. */
    fun note(line: String) {
        val d = dir ?: return
        val snapshot = synchronized(lines) {
            lines.addLast("${clock.format(java.util.Date())} $line"); while (lines.size > MAX_LINES) lines.removeFirst()
            lines.joinToString("\n")
        }
        io.execute { try { File(d, "player-last.txt").writeText(snapshot) } catch (e: Exception) { android.util.Log.w("AIB", "player log not kept: $e") } }
    }

    /** Memory events of the running process (onTrimMemory, tabs put to sleep), the last few kept on disk: a kill for lack of memory leaves no trace of its own, this says what the app held and whether Android had already asked it to give memory back. */
    private val memLines = ArrayDeque<String>()
    fun noteMemory(line: String) {
        val d = dir ?: return
        val at = clock.format(java.util.Date())
        io.execute { // the app's own figures are read here, off the main thread
            val snapshot = synchronized(memLines) {
                memLines.addLast("$at $line, ${ownMemory()}"); while (memLines.size > 8) memLines.removeFirst()
                memLines.joinToString("\n")
            }
            try { File(d, "mem-last.txt").writeText(snapshot) } catch (e: Exception) { android.util.Log.w("AIB", "memory log not kept: $e") }
        }
    }

    /** The app's own memory in MB: Java heap, native heap (ONNX Runtime / QNN, codecs, the page engine's share), graphics (GL textures, surfaces), total PSS. */
    private fun ownMemory(): String = try {
        val rt = Runtime.getRuntime(); val mi = android.os.Debug.MemoryInfo().also { android.os.Debug.getMemoryInfo(it) }
        val gfx = mi.getMemoryStat("summary.graphics")?.toLongOrNull()?.let { "${it shr 10}" } ?: "?"
        "app java ${(rt.totalMemory() - rt.freeMemory()) shr 20}, native ${android.os.Debug.getNativeHeapAllocatedSize() shr 20}, graphics $gfx, pss ${mi.totalPss shr 10} MB"
    } catch (e: Throwable) { "app memory ?" }

    /** Call once at start (after ActionLog.init): logs an abnormal end of the previous process, once. */
    fun check(c: Context) {
        if (Build.VERSION.SDK_INT < 30) return
        val app = c.applicationContext
        Thread({
            try {
                val prefs = app.getSharedPreferences("exit_report", Context.MODE_PRIVATE)
                val seen = prefs.getLong("seen", 0L)
                val am = app.getSystemService(ActivityManager::class.java) ?: return@Thread
                val infos = am.getHistoricalProcessExitReasons(null, 0, 5).filter { it.timestamp > seen }
                if (infos.isNotEmpty()) prefs.edit().putLong("seen", infos.maxOf { it.timestamp }).apply()
                // the newest end of each kind, oldest first: a crash is not hidden by a later close in the background
                val ends = infos.mapNotNull { i -> verdict(i.reason, i.importance)?.let { it to i } }
                    .groupBy({ it.first }, { it.second }).map { (k, l) -> k to l.maxBy { it.timestamp } }.sortedBy { it.second.timestamp }
                for ((kind, end) in ends) {
                    val player = try { File(app.filesDir, "player-last.txt").takeIf { it.lastModified() in (end.timestamp - 15 * 60_000L)..(end.timestamp + 60_000L) }?.readText() } catch (e: Exception) { null }
                    val inPlayer = player != null && !player.trimEnd().endsWith("[player] closed") // the player was open when the process died
                    ActionLog.problem(kind, if (inPlayer) "مشغّل الذكاء الاصطناعي" else "التطبيق", describe(end, kind, player))
                }
            } catch (e: Throwable) { android.util.Log.w("AIB", "the last end of the app not read: $e") }
        }, "exit-report-check").start()
    }

    /**
     * What an end of the process means for the person. CRASH: the app's own code broke (Java or native crash, ANR, failed start), or Android
     * closed it while it was on screen or heard (lack of memory...). INFO: Android closed it while it sat unseen in the background (cached),
     * which happens to every app: nothing broke and the tabs come back. null: a normal end (closed by the person, an update, a restart...).
     */
    @android.annotation.TargetApi(30)
    fun verdict(reason: Int, importance: Int): ActionLog.Kind? = when (reason) {
        ApplicationExitInfo.REASON_CRASH, ApplicationExitInfo.REASON_CRASH_NATIVE, ApplicationExitInfo.REASON_ANR,
        ApplicationExitInfo.REASON_INITIALIZATION_FAILURE -> ActionLog.Kind.CRASH
        ApplicationExitInfo.REASON_LOW_MEMORY, ApplicationExitInfo.REASON_SIGNALED, ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE ->
            if (importance >= ActivityManager.RunningAppProcessInfo.IMPORTANCE_CACHED) ActionLog.Kind.INFO else ActionLog.Kind.CRASH
        else -> null
    }

    @android.annotation.TargetApi(30)
    private fun reasonName(r: Int) = when (r) {
        ApplicationExitInfo.REASON_CRASH_NATIVE -> "CRASH_NATIVE (انهيار في كود أصلي: NPU / كرت الشاشة / فك الفيديو)"
        ApplicationExitInfo.REASON_CRASH -> "CRASH (Java)"
        ApplicationExitInfo.REASON_ANR -> "ANR (التطبيق لم يستجب)"
        ApplicationExitInfo.REASON_LOW_MEMORY -> "LOW_MEMORY (أغلقه أندرويد لنقص الذاكرة)"
        ApplicationExitInfo.REASON_SIGNALED -> "SIGNALED"
        ApplicationExitInfo.REASON_INITIALIZATION_FAILURE -> "INITIALIZATION_FAILURE"
        ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE -> "EXCESSIVE_RESOURCE_USAGE"
        else -> "reason $r"
    }

    /** What ActivityManager.RunningAppProcessInfo.importance said about the process when it ended: on screen, or a cached background process. */
    private fun importanceName(v: Int) = when {
        v <= 100 -> "في الواجهة (المستخدم يستعمله الآن)"
        v <= 200 -> "ظاهر على الشاشة"
        v <= 230 -> "محسوس (صوت أو تشغيل في الخلفية)"
        v <= 300 -> "خدمة"
        v < 1000 -> "خلفية مخزَّنة (cached): لم يكن على الشاشة"
        else -> "انتهى (gone)"
    } + " [$v]"

    private fun memoryTail(deathAt: Long): String? = try {
        dir?.let { File(it, "mem-last.txt") }?.takeIf { it.exists() && it.lastModified() <= deathAt + 60_000L && it.lastModified() > deathAt - 30 * 60_000L }?.readText()?.takeIf { it.isNotBlank() }
    } catch (e: Exception) { null }

    @android.annotation.TargetApi(30) // ApplicationExitInfo: check() returns early before Android 11
    private fun describe(i: ApplicationExitInfo, kind: ActionLog.Kind, player: String?): String {
        val sb = StringBuilder()
        if (kind == ActionLog.Kind.INFO) {
            sb.append("ليس عطلاً: أغلق أندرويد التطبيق وهو في الخلفية لا يظهر على الشاشة، وهذا يحدث لكل التطبيقات، وتعود تبويباتك حين تفتحه.")
            if (i.reason == ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE) sb.append(" لكن هذا السبب يعني أنه استهلك المعالج أو البطارية في الخلفية أكثر من المسموح.")
            sb.append('\n')
        }
        sb.append("سبب الإغلاق: ").append(reasonName(i.reason)).append('\n')
        sb.append("الوقت: ").append(java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US).format(java.util.Date(i.timestamp)))
        sb.append(" | status ").append(i.status).append(" | ").append(i.processName)
        sb.append(" | pss ").append(i.pss / 1024).append(" MB, rss ").append(i.rss / 1024).append(" MB\n")
        sb.append("حالة التطبيق عند الإغلاق: ").append(importanceName(i.importance)).append('\n')
        i.description?.takeIf { it.isNotBlank() }?.let { sb.append("الوصف: ").append(it.take(300)).append('\n') }
        return compose(sb.toString(), memoryTail(i.timestamp), trace(i), player)
    }

    /**
     * The report within [limit] characters (what the problems log keeps). The head first; a share is kept for the player's NEWEST lines
     * (cutting the whole text at its end dropped exactly the lines written just before the process died); the start of the trace and the
     * newest memory events take what is left of their own shares; then the player's lines fill the rest.
     */
    fun compose(head: String, memory: String?, trace: String?, player: String?, limit: Int = ActionLog.DETAIL_MAX): String {
        val h = head.trimEnd().take(limit * 2 / 5)
        val title = "\nآخر ما كتبه المشغّل:\n"
        val keep = if (player.isNullOrBlank()) 0 else limit / 4 + title.length
        var room = limit - h.length - keep
        val t = fit(trace, minOf(520, room - 8), newest = false)?.let { "\nالأثر:\n$it" } ?: ""
        room -= t.length
        val m = fit(memory, minOf(360, room - 28), newest = true)?.let { "\nآخر أحداث الذاكرة قبله:\n$it" } ?: ""
        room -= m.length
        val p = fit(player, room + keep - title.length, newest = true)?.let { title + it } ?: ""
        return (h + m + t + p).take(limit)
    }

    /** The whole lines of [text] (each at most 200 characters) that fit in [room]: the first ones, or with [newest] the last ones; "…" marks the lines left out. */
    private fun fit(text: String?, room: Int, newest: Boolean): String? {
        val all = text?.lines()?.filter { it.isNotBlank() }?.map { it.take(200) } ?: return null
        val kept = ArrayList<String>(); var used = 2 // the "…" line
        for (l in if (newest) all.asReversed() else all) { if (used + l.length + 1 > room) break; kept.add(l); used += l.length + 1 }
        if (kept.isEmpty()) return null
        if (newest) kept.reverse()
        val body = kept.joinToString("\n")
        return when { kept.size == all.size -> body; newest -> "…\n$body"; else -> "$body\n…" }
    }

    /** ANR: text traces (main thread part). Native crash: the tombstone is a protobuf; its readable strings hold the signal,
     *  the abort message and the backtrace (library + function names), which is what is needed to find the culprit. */
    @android.annotation.TargetApi(30)
    private fun trace(i: ApplicationExitInfo): String? = try {
        val bytes = i.traceInputStream?.use { s ->
            val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(16384); var total = 0
            while (total < (2 shl 20)) { val n = s.read(buf); if (n < 0) break; out.write(buf, 0, n); total += n }
            out.toByteArray()
        }
        when {
            bytes == null -> null
            i.reason == ApplicationExitInfo.REASON_ANR -> String(bytes, Charsets.UTF_8).lines().dropWhile { !it.contains("\"main\"") }.take(30).joinToString("\n").ifBlank { null }
            else -> readable(bytes).ifBlank { null }
        }
    } catch (e: Throwable) { null }

    /** Printable runs (>= 5 chars) of a binary tombstone, keeping the useful ones, first ~45. */
    fun readable(b: ByteArray): String {
        val runs = ArrayList<String>(); val cur = StringBuilder()
        fun flush() { if (cur.length >= 5) runs.add(cur.toString()); cur.setLength(0) }
        for (x in b) { val c = x.toInt() and 255; if (c in 32..126) cur.append(c.toChar()) else flush() }
        flush()
        val useful = Regex("(?i)\\.so|SIG[A-Z]{2,}|abort|fault|assert|fatal|error|onnx|qnn|htp|cdsp|fastrpc|libc|art::|java\\.|com\\.aib|Exception")
        return runs.filter { useful.containsMatchIn(it) }.distinct().take(45).joinToString("\n") { it.take(200) }
    }
}
