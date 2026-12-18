package com.aib.browser

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.net.Uri
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.webkit.WebSettings
import android.webkit.WebView
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Toast
import androidx.webkit.WebViewCompat

/* Diagnostics: the technical log (with the phone and WebView details), the problems log of buttons and actions
 * that failed, and the repair of a stale page whose files come back as HTML. */

internal fun MainActivity.logText(): String {
    val pl = synchronized(PlayerActivity.log) { PlayerActivity.log.joinToString("\n") }
    return deviceText() + "config=${config()}\n" + browserText() + "url=${web.url}\n" +
        synchronized(logLines) { logLines.joinToString("\n") } + (if (pl.isNotEmpty()) "\n--- native player ---\n$pl" else "")
}

/** The screen, the app, the phone and the WebView: the head of the technical log and of the phone report. */
internal fun MainActivity.deviceText(): String {
    val wv = WebViewCompat.getCurrentWebViewPackage(this)
    @Suppress("DEPRECATION") val d = (if (android.os.Build.VERSION.SDK_INT >= 30) try { display } catch (e: Exception) { null } else null) ?: windowManager.defaultDisplay
    @Suppress("DEPRECATION") val hdrTypes = if (android.os.Build.VERSION.SDK_INT >= 34) d.mode.supportedHdrTypes else d.hdrCapabilities?.supportedHdrTypes
    val hdr = hdrTypes?.takeIf { it.isNotEmpty() }?.joinToString { when (it) { 1 -> "DolbyVision"; 2 -> "HDR10"; 3 -> "HLG"; 4 -> "HDR10+"; else -> "$it" } } ?: "none"
    val size = if (android.os.Build.VERSION.SDK_INT >= 30) windowManager.maximumWindowMetrics.bounds.let { "${it.width()}x${it.height()}" }
        else @Suppress("DEPRECATION") android.util.DisplayMetrics().also { d.getRealMetrics(it) }.let { "${it.widthPixels}x${it.heightPixels}" }
    return "display=$size dpi=${resources.displayMetrics.densityDpi} refresh=${Math.round(d.refreshRate)}Hz hdr=$hdr\n" +
        "AI Browser ${packageManager.getPackageInfo(packageName, 0).versionName} (${buildTag()}) | ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} | Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT}) | WebView ${wv?.versionName}\n" +
        WEBVIEW_NEEDS.filterNot(androidx.webkit.WebViewFeature::isFeatureSupported).let { if (it.isEmpty()) "" else "webview missing=${it.joinToString()}\n" }
}

/** This build, as CI wrote it into BuildConfig (build.gradle.kts): the channel (latest = the phone download, built from main;
 *  preview = a manual run from another branch; ci = a check build; local = built on a computer), then the commit. */
internal fun buildTag() = BuildConfig.CHANNEL + BuildConfig.COMMIT.take(12).let { if (it.isEmpty()) "" else " $it" }

/** Settings > About: run number · channel · short commit. */
internal fun buildLine() = "${BuildConfig.RUN} · ${BuildConfig.CHANNEL}" + BuildConfig.COMMIT.take(7).let { if (it.isEmpty()) "" else " · $it" }

/** Blocking counters and tabs (no addresses). */
internal fun MainActivity.browserText() = "adblock=${if (adblockOn) "on" else "off"} hosts=${adHosts.size} adult=${adultHosts.size} blocked=$blocked popups=$popupsBlocked workers=$workerSeen/$workerBlocked\n" +
    "tabs=${tabs.list.size} live=${tabs.liveViews().size}/${tabs.limit} sites=${policies.map.size}\n"

/** The text of the phone report ([PhoneReport]): read when the person taps share; the files are a few KB each. */
internal fun MainActivity.phoneReport(): String {
    val fmt = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
    fun file(name: String): String? = try {
        java.io.File(filesDir, name).takeIf { it.exists() }?.let { "(${fmt.format(java.util.Date(it.lastModified()))})\n${it.readText()}" }
    } catch (e: Exception) { null }
    val pi = try { packageManager.getPackageInfo(packageName, 0) } catch (e: Exception) { null }
    val code = pi?.let { if (android.os.Build.VERSION.SDK_INT >= 28) it.longVersionCode else @Suppress("DEPRECATION") it.versionCode.toLong() }
    val soc = if (android.os.Build.VERSION.SDK_INT >= 31) "${android.os.Build.SOC_MANUFACTURER} ${android.os.Build.SOC_MODEL}" else android.os.Build.HARDWARE
    val player = synchronized(PlayerActivity.log) { PlayerActivity.log.joinToString("\n") }.ifEmpty { null }
    return PhoneReport.compose(listOf(
        PhoneReport.Section("الجهاز", "report ${fmt.format(java.util.Date())} | build $code | soc=$soc board=${android.os.Build.BOARD}\n" + deviceText()),
        PhoneReport.Section("الذكاء الاصطناعي", MediaGlue.profileText(this) + "\nconfig=${config()}"),
        PhoneReport.Section("المتصفح", browserText() + "الوسيط: " + proxy.statusLabel() + (proxy.problemText()?.let { "\n$it" } ?: "")),
        PhoneReport.Section("آخر اختبار ذاتي", file("selftest.txt")),
        PhoneReport.Section("سجل المشاكل (الأحدث أولاً)", ActionLog.text(ActionLog.list()), newestFirst = true),
        PhoneReport.Section(if (player != null) "المشغّل (هذه الجلسة)" else "المشغّل (آخر تشغيل)", player ?: file("player-last.txt")),
        PhoneReport.Section("آخر التشغيلات (الأحدث آخراً)", file("films.txt")),
        PhoneReport.Section("الذاكرة", file("mem-last.txt")),
        PhoneReport.Section("السجل التقني", synchronized(logLines) { logLines.joinToString("\n") }),
    ))
}

/** One tap: the share sheet with the phone report (the person picks where it goes; "Copy" is in the sheet). */
internal fun MainActivity.sharePhoneReport() {
    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, "AI Browser: تقرير الهاتف")
        .putExtra(Intent.EXTRA_TEXT, phoneReport()), "مشاركة تقرير الهاتف"))
}

internal fun MainActivity.showLog() {
    Ui.sheet(this, "سجل الأخطاء", full = true) { col, _ ->
        val txt = Ui.text(this, logText(), 11f, 0xFFD0D0D0.toInt()).apply { setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = View.TEXT_DIRECTION_LTR }
        Ui.Group(this, col, null).apply {
            action("نسخ الكل") {
                (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser log", logText()))
                Toast.makeText(this@showLog, "تم النسخ", Toast.LENGTH_SHORT).show()
            }
            action("مسح", Ui.RED) { synchronized(logLines) { logLines.clear() }; txt.text = logText() }
        }
        col.addView(txt, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
    }.show()
}

/* ======================= problems log (buttons and actions that failed; never ordinary taps) ======================= */
private val problemFilters = arrayOf("الكل", "أخطاء", "فشل", "لم يستجب")

internal fun MainActivity.problemMatch(f: Int, k: ActionLog.Kind) = when (f) {
    1 -> k == ActionLog.Kind.ERROR || k == ActionLog.Kind.CRASH || k == ActionLog.Kind.FREEZE
    2 -> k == ActionLog.Kind.FAIL || k == ActionLog.Kind.FALLBACK
    3 -> k == ActionLog.Kind.NOOP || k == ActionLog.Kind.SLOW
    else -> true
}

internal fun MainActivity.problemsHeader() = "AI Browser ${try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "?" }} | " +
    "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} | Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT})\n\n"

internal fun MainActivity.showProblems() {
    var filter = 0; var query = ""
    var sheet: Ui.Sheet? = null
    val fmt = java.text.SimpleDateFormat("d/M  HH:mm:ss", java.util.Locale.US)
    val refresh: () -> Unit = { if (sheet?.dialog?.isShowing == true) sheet?.refresh() } // a problem logged while the sheet is open shows at once
    sheet = Ui.sheet(this, "سجل المشاكل", full = true) { col, _ ->
        val all = ActionLog.list()
        val items = all.filter { problemMatch(filter, it.kind) && (query.isEmpty() || it.action.contains(query, true) || it.detail.contains(query, true)) }
        Ui.Group(this, col, null, "يُسجَّل هنا فقط ما فشل أو لم يستجب أو أغلق التطبيق، لا كل ضغطة. محفوظ على جوالك فقط ولا يُرسل لأي جهة (آخر ${ActionLog.MAX} مشكلة).")
            .segmented(problemFilters.mapIndexed { i, l -> val n = all.count { problemMatch(i, it.kind) }; if (n > 0) "$l $n" else l }.toTypedArray(), filter) { i -> filter = i; ui.post(refresh) }
        if (all.isEmpty()) { Ui.empty(this, col, "لا توجد مشاكل مسجّلة.\nإذا ضغطت زراً ولم يعمل، يظهر هنا سببه."); return@sheet }
        val search = EditText(this).apply {
            hint = "بحث باسم الزر أو الخطأ"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; setSingleLine()
            textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH; setText(query)
            background = Ui.round(this@showProblems, Ui.CARD, 12); setPaddingRelative(dp(16), 0, dp(16), 0)
            setOnEditorActionListener { v, _, _ -> query = v.text.toString().trim(); ui.post(refresh); true }
        }
        col.addView(search, LinearLayout.LayoutParams(-1, dp(44)).apply { topMargin = dp(16) })
        Ui.Group(this, col, null).apply {
            action("نسخ ${if (filter == 0 && query.isEmpty()) "الكل" else "المعروض"}") {
                (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser problems", ActionLog.text(items, problemsHeader())))
                Toast.makeText(this@showProblems, "تم النسخ", Toast.LENGTH_SHORT).show()
            }
            action("مشاركة") {
                // the person picks where it goes; the app itself never sends it
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, "AI Browser: سجل المشاكل")
                    .putExtra(Intent.EXTRA_TEXT, ActionLog.text(items, problemsHeader())), "مشاركة سجل المشاكل"))
            }
            action("مسح السجل", Ui.RED) {
                android.app.AlertDialog.Builder(this@showProblems, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("مسح سجل المشاكل؟").setMessage("ستُحذف كل المشاكل المسجّلة من هذا الجوال.")
                    .setNegativeButton("إلغاء", null)
                    .setPositiveButton("مسح") { _, _ -> ActionLog.run("مسح سجل المشاكل") { ActionLog.clear() } }
                    .show()
            }
        }
        if (items.isEmpty()) { Ui.empty(this, col, "لا نتائج لهذا الاختيار."); return@sheet }
        for (e in items.asReversed()) {
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; setPaddingRelative(dp(16), dp(10), dp(16), dp(12))
                isClickable = true
                background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), Ui.round(this@showProblems, Ui.CARD, 12), null)
                setOnClickListener { // tap = copy this one problem
                    (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser problem", ActionLog.text(listOf(e), problemsHeader())))
                    Toast.makeText(this@showProblems, "نُسخت المشكلة", Toast.LENGTH_SHORT).show()
                }
            }
            val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            top.addView(Ui.text(this, e.kind.ar, 12f, Color.BLACK, bold = true).apply {
                background = Ui.round(this@showProblems, e.kind.color, 6); setPadding(dp(8), dp(2), dp(8), dp(2))
            })
            top.addView(Ui.text(this, e.action, 16f, bold = true).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(10), 0, dp(8), 0) },
                LinearLayout.LayoutParams(0, -2, 1f))
            top.addView(Ui.text(this, (if (e.count > 1) "×${e.count}  " else "") + fmt.format(java.util.Date(e.last)), 12f, Ui.SECONDARY).apply { textDirection = View.TEXT_DIRECTION_LTR })
            card.addView(top)
            // the reason in Arabic stays right-to-left; technical lines (exception, stack) read left-to-right
            card.addView(Ui.text(this, e.detail, 13f, 0xFFD0D0D0.toInt()).apply {
                textDirection = View.TEXT_DIRECTION_FIRST_STRONG; textAlignment = View.TEXT_ALIGNMENT_TEXT_START; setPadding(0, dp(6), 0, 0)
                if (e.detail.contains("\n  at ")) typeface = android.graphics.Typeface.MONOSPACE
            })
            card.contentDescription = "${e.kind.ar}: ${e.action}. ${e.detail.substringBefore('\n')}. ${if (e.count > 1) "تكرر ${e.count} مرات" else ""}"
            col.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
        }
    }
    ActionLog.listen(refresh)
    sheet.dialog.setOnDismissListener { ActionLog.unlisten(refresh) }
    sheet.show()
}

private val htmlAsFile = Regex("^Refused to (?:apply style|execute script) from '([^']+)' because its MIME type \\('text/html'\\)")

internal fun MainActivity.htmlInsteadOfFile(msg: String) {
    val f = htmlAsFile.find(msg)?.groupValues?.get(1) ?: return
    ui.post {
        val page = web.url ?: return@post
        if (site(Uri.parse(f).host) != site(Uri.parse(page).host) || ++htmlAsFiles < 2 || healedUrl == page) return@post
        healedUrl = page
        addLog("[AIB] the site sent HTML instead of its own files (expired page / session): reloading fresh from the network")
        web.settings.cacheMode = WebSettings.LOAD_NO_CACHE
        web.reload()
    }
}
