package com.aib.srbench

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** A screen of SR Bench: a row of buttons above a log that can be copied. */
abstract class LogActivity(private val label: String) : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var logView: TextView
    private lateinit var scroll: ScrollView
    protected val report = StringBuilder()

    protected fun button(t: String, f: () -> Unit) = Button(this).apply { text = t; setAllCaps(false); setOnClickListener { f() } }

    /** Builds the screen; [below] sits between the buttons and the log. */
    protected fun show(buttons: List<Button>, vararg below: View) {
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 48, 24, 24) }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        for (b in buttons) row.addView(b, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        logView = TextView(this).apply { textSize = 11f; setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = TextView.TEXT_DIRECTION_LTR }
        scroll = ScrollView(this).apply { addView(logView) }
        root.addView(row)
        for (v in below) root.addView(v)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        // targetSdk 35+ draws edge to edge: keep the buttons below the status bar / camera cutout and above the navigation bar
        root.setOnApplyWindowInsetsListener { v, ins ->
            if (Build.VERSION.SDK_INT >= 30) {
                val i = ins.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                v.setPadding(24 + i.left, 24 + i.top, 24 + i.right, 24 + i.bottom)
            } else @Suppress("DEPRECATION") v.setPadding(24, 24 + ins.systemWindowInsetTop, 24, 24 + ins.systemWindowInsetBottom)
            ins
        }
        setContentView(root)
    }

    protected open fun say(s: String) = log(s)

    protected fun log(s: String) {
        synchronized(report) { report.append(s).append('\n') }
        ui.post { logView.append(s + "\n"); scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) } }
    }

    protected fun copy(done: String = "(copied)") {
        (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText(label, synchronized(report) { report.toString() }))
        log(done)
    }
}
