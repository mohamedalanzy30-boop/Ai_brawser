package com.aib.srbench

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.os.Build
import android.os.Bundle
import android.widget.Button
import java.io.File

/**
 * A test screen that starts [test] at once on its own thread and shows its report with copy and close buttons.
 * Declared in the manifest with a process of its own, which ends with the screen: libraries and ADSP_LIBRARY_PATH cannot be unloaded or
 * read again inside one process, so every run starts clean.
 * A crash in Qualcomm's code takes the screen with it, so the report is also kept in a file until [test] ends: the next time the screen
 * opens it shows that report instead of starting the test, and the time after that it tests again.
 */
abstract class ReportActivity(title: String) : LogActivity(title) {
    private lateinit var copy: Button
    private val unfinished by lazy { File(filesDir, "unfinished_${javaClass.simpleName}.txt") }

    private companion object { const val COPY = "نسخ" }

    protected abstract fun test()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        copy = button(COPY) { copy(if (unfinished.isFile) "(نُسخ، لكن الاختبار لم ينتهِ بعد: انتظر كلمة done ثم انسخ مرة ثانية)" else "(copied)") }
        show(listOf(copy, button("إغلاق") { finish() }))
        if (unfinished.isFile) {
            val last = unfinished.readText(); unfinished.delete()
            log("آخر اختبار توقف قبل أن ينتهي. اكبس «نسخ» والصق هذا التقرير بالمحادثة، ثم أغلق وافتح لإعادة الاختبار.\n\n$last" + exits().joinToString("") { "\nclosed: $it" })
        } else Thread { try { test() } catch (t: Throwable) { say("ERROR: $t") }; unfinished.delete(); runOnUiThread { copy.isEnabled = true; copy.text = COPY } }.start()
    }

    override fun onDestroy() { super.onDestroy(); if (isFinishing) android.os.Process.killProcess(android.os.Process.myPid()) }

    /** One end of this screen's process, as Android wrote it down. [crash]: the process broke down by itself; closing it by hand or by Android is not that. */
    protected class Exit(val time: Long, val crash: Boolean, private val text: String) { override fun toString() = text }

    /** The last ends of this screen's process, newest first; empty before Android 11. */
    protected fun exits(): List<Exit> = if (Build.VERSION.SDK_INT < 30) emptyList() else
        getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, 0).filter { it.processName == android.app.Application.getProcessName() }.take(5).map {
            val crash = it.reason in setOf(ApplicationExitInfo.REASON_CRASH, ApplicationExitInfo.REASON_CRASH_NATIVE, ApplicationExitInfo.REASON_ANR)
            // Android's own record of a native crash is binary; its readable parts name the signal and the libraries
            val trace = if (!crash) "" else try { it.traceInputStream?.use { s -> Regex("[ -~]{5,}").findAll(s.readBytes().toString(Charsets.ISO_8859_1)).map { m -> m.value }
                .filter { t -> t.startsWith("SIG") || "abort" in t.lowercase() || ".so" in t }.distinct().take(12).joinToString(" | ") }.orEmpty() } catch (e: java.io.IOException) { "$e" }
            Exit(it.timestamp, crash, "${java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date(it.timestamp))} reason ${it.reason} status ${it.status} ${it.description.orEmpty()} $trace".take(1500))
        }

    /** A long test: no copying of half a report, the button tells how long it still takes instead. */
    protected fun holdCopy(text: String) { runOnUiThread { copy.isEnabled = false; copy.text = text } }

    override fun say(s: String) { unfinished.appendText(s + "\n"); log(s) }
}
