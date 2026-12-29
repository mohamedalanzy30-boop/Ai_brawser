package com.aib.srbench

import android.app.Activity
import android.app.ActivityManager
import android.app.ApplicationExitInfo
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
import java.io.File

/**
 * A test screen that starts [test] at once on its own thread and shows its report with copy and close buttons.
 * Declared in the manifest with a process of its own, which ends with the screen: libraries and ADSP_LIBRARY_PATH cannot be unloaded or
 * read again inside one process, so every run starts clean.
 * A crash in Qualcomm's code takes the screen with it, so the report is also kept in a file until [test] ends: the next time the screen
 * opens it shows that report instead of starting the test, and the time after that it tests again.
 */
abstract class ReportActivity(private val title: String) : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var logView: TextView
    private lateinit var scroll: ScrollView
    private lateinit var copy: Button
    private val report = StringBuilder()
    private val unfinished by lazy { File(filesDir, "unfinished_${javaClass.simpleName}.txt") }

    private companion object { const val COPY = "نسخ" }

    protected abstract fun test()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 48, 24, 24) }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun btn(t: String, f: () -> Unit) = Button(this).apply { text = t; setAllCaps(false); setOnClickListener { f() } }
            .also { row.addView(it, LinearLayout.LayoutParams(0, -2, 1f)) }
        copy = btn(COPY) {
            (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText(title, synchronized(report) { report.toString() }))
            show(if (unfinished.isFile) "(نُسخ، لكن الاختبار لم ينتهِ بعد: انتظر كلمة done ثم انسخ مرة ثانية)" else "(copied)")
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
        if (unfinished.isFile) {
            val last = unfinished.readText(); unfinished.delete()
            show("آخر اختبار توقف قبل أن ينتهي. اكبس «نسخ» والصق هذا التقرير بالمحادثة، ثم أغلق وافتح لإعادة الاختبار.\n\n$last" + exits().joinToString("") { "\nclosed: $it" })
        } else Thread { try { test() } catch (t: Throwable) { say("ERROR: $t") }; unfinished.delete(); ui.post { copy.isEnabled = true; copy.text = COPY } }.start()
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
    protected fun holdCopy(text: String) { ui.post { copy.isEnabled = false; copy.text = text } }

    protected fun say(s: String) { unfinished.appendText(s + "\n"); show(s) }

    private fun show(s: String) {
        synchronized(report) { report.append(s).append('\n') }
        ui.post { logView.append(s + "\n"); scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) } }
    }
}
