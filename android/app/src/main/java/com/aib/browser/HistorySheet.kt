package com.aib.browser

import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout

/* Browsing history and page thumbnails (on the phone only, see History) and their sheet. */

/** Pages that are not visits: the start page, error pages, ad hosts, the adult-blocked page, pages that only got the "proxy not ready" explanation, and private tabs' pages. */
internal fun MainActivity.recordHistory(view: android.webkit.WebView, url: String, title: String?) {
    if (!isPrivate(view) && !isAppPage(url) && url != errorPageFor && !ProxyNet.gate.blocksWeb && !isAdult(Uri.parse(url).host)) hist.record(url, title, ::isAd)
}

/**
 * Copies the top of the page as it is on screen (PixelCopy: the GPU scales it, nothing is re-drawn, so it costs about
 * a millisecond and does not touch the video upscaler). Pages still loading, video in full screen, PiP, the native player, private tabs and
 * a page with the find bar open (it sits over the top of the page, where the picture is taken, and would be in it) are skipped.
 */
internal fun MainActivity.captureThumb() {
    val url = web.url ?: return
    if (!isWebPage(url) || customView != null || nativeOpen || findBar != null || web.progress < 100 || web.width == 0 || web.height == 0) return
    if (isInPictureInPictureMode || isAd(Uri.parse(url).host) || isPrivate(web)) return
    val loc = IntArray(2); web.getLocationInWindow(loc)
    var w = web.width; var h = (w * History.THUMB_RATIO).toInt()
    if (h > web.height) { h = web.height; w = (h / History.THUMB_RATIO).toInt() } // landscape: the middle of the page
    val x = loc[0] + (web.width - w) / 2; val y = loc[1]
    val bmp = try { Bitmap.createBitmap(History.THUMB_W, (History.THUMB_W * History.THUMB_RATIO).toInt(), Bitmap.Config.ARGB_8888) } catch (e: Throwable) { return }
    try {
        android.view.PixelCopy.request(window, android.graphics.Rect(x, y, x + w, y + h), bmp, { r ->
            if (r == android.view.PixelCopy.SUCCESS) hist.saveThumb(url, bmp) else bmp.recycle()
        }, ui)
    } catch (e: Exception) { bmp.recycle() }
}

internal fun MainActivity.dayLabel(t: Long): String {
    val c = java.util.Calendar.getInstance()
    fun day(x: Long) = c.apply { timeInMillis = x }.let { it.get(java.util.Calendar.YEAR) * 400 + it.get(java.util.Calendar.DAY_OF_YEAR) }
    val today = day(System.currentTimeMillis()); val d = day(t)
    val yesterday = day(System.currentTimeMillis() - 86_400_000L)
    return when (d) {
        today -> "اليوم"
        yesterday -> "أمس"
        else -> java.text.SimpleDateFormat("EEEE d/M", java.util.Locale.forLanguageTag("ar")).format(java.util.Date(t)).replace(Regex("[٠-٩]")) { (it.value[0] - '٠').toString() }
    }
}

/** One small page: its picture (or the site's first letter until there is one), title, site and time; × removes it. */
internal fun MainActivity.pageCard(url: String, title: String, sub: String, gen: Int, onOpen: () -> Unit, onRemove: () -> Unit,
                     removeDesc: String = "إزالة من السجل", openDesc: String = "فتح صفحة من السجل"): View {
    val card = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        background = Ui.round(this@pageCard, Ui.CARD, 18, 0x1FFFFFFF)
        clipToOutline = true
        foreground = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@pageCard, Color.WHITE, 18))
        setOnClickListener { ActionLog.run(openDesc) { onOpen() } }
        contentDescription = "$title، $sub"
    }
    val shot = Ui.Ratio(this, History.THUMB_RATIO).apply { setBackgroundColor(0x14FFFFFF) }
    val start = StartPage.isStart(url)
    val host = Uri.parse(url).host?.removePrefix("www.") ?: ""
    val letter = if (start) ImageView(this).apply { setImageBitmap(brandLogo); scaleType = ImageView.ScaleType.FIT_CENTER; setPadding(dp(28), dp(28), dp(28), dp(28)) }
        else Ui.text(this, host.take(1).uppercase(), 34f, Ui.SECONDARY, bold = true).apply { gravity = Gravity.CENTER }
    shot.addView(letter, FrameLayout.LayoutParams(-1, -1))
    val img = ImageView(this).apply { scaleType = ImageView.ScaleType.CENTER_CROP; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
    shot.addView(img, FrameLayout.LayoutParams(-1, -1))
    val close = ImageView(this).apply {
        setImageResource(R.drawable.ic_clear); imageTintList = ColorStateList.valueOf(Ui.LABEL)
        scaleType = ImageView.ScaleType.FIT_CENTER; setPadding(dp(6), dp(6), dp(6), dp(6))
        background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), Ui.round(this@pageCard, 0x99000000.toInt(), 14), null)
        contentDescription = removeDesc; tooltipText = contentDescription
        setOnClickListener { ActionLog.run(removeDesc) { onRemove() } }
    }
    shot.addView(close, FrameLayout.LayoutParams(dp(28), dp(28), Gravity.TOP or Gravity.END).apply { setMargins(dp(6), dp(6), dp(6), dp(6)) })
    card.addView(shot, LinearLayout.LayoutParams(-1, -2))
    val txt = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPaddingRelative(dp(10), dp(8), dp(10), dp(10)) }
    txt.addView(Ui.text(this, title, 14f, bold = true).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
    txt.addView(Ui.text(this, sub, 12f, Ui.SECONDARY).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_LOCALE })
    card.addView(txt)
    if (!start) hist.loadThumb(url, ui, wanted = { gen == histGen }) { b -> if (b != null && gen == histGen) { img.setImageBitmap(b); letter.visibility = View.GONE } }
    return card
}

internal fun MainActivity.showHistory() {
    captureThumb() // the page under the sheet gets its current picture
    Ui.sheet(this, "السجل", full = true) { col, dlg ->
        dlg.setOnDismissListener { histGen++ }
        val search = EditText(this).apply {
            hint = "بحث في السجل"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; setSingleLine()
            textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH
            background = Ui.round(this@showHistory, Ui.CARD, 20); setPaddingRelative(dp(16), 0, dp(16), 0)
        }
        col.addView(search, LinearLayout.LayoutParams(-1, dp(44)))
        val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(list)
        val time = java.text.SimpleDateFormat("HH:mm", java.util.Locale.US)
        var limit = 40
        fun fill(q: String) {
            val gen = ++histGen
            list.removeAllViews()
            // each page once (its latest visit), newest first, grouped by day, two small pages per row
            val pages = hist.pages(q, limit + 1)
            var day = ""; var row: LinearLayout? = null
            fun closeRow() { row?.let { if (it.childCount == 1) it.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f)) }; row = null }
            for (p in pages.take(limit)) {
                val label = dayLabel(p.time)
                if (label != day) {
                    closeRow(); day = label
                    list.addView(Ui.text(this, label, 13f, Ui.SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(4), dp(20), dp(4), dp(8)) })
                }
                val r = row ?: LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }.also { row = it; list.addView(it, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) }) }
                r.addView(pageCard(p.url, p.title, "${p.host} · ${time.format(java.util.Date(p.time))}", gen,
                    onOpen = { dlg.dismiss(); load(p.url) },
                    onRemove = { hist.remove(p.url); fill(q) }), LinearLayout.LayoutParams(0, -2, 1f).apply { if (r.childCount == 0) marginEnd = dp(12) })
                if (r.childCount == 2) row = null
            }
            closeRow()
            if (pages.isEmpty()) Ui.empty(this, list, if (q.isEmpty()) "لم تزر أي صفحة بعد." else "لا نتائج لـ «$q».")
            if (pages.size > limit) Ui.Group(this, list, null).action("عرض المزيد") { limit += 40; fill(q) }
            if (hist.size() > 0) Ui.Group(this, list, null).action("مسح السجل", Ui.RED) {
                // a one-tap wipe of 1,500 entries needs a confirmation
                android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("مسح السجل؟").setMessage("ستُحذف كل الصفحات المحفوظة في السجل وصورها المصغّرة من هذا الجوال.")
                    .setNegativeButton("إلغاء", null)
                    .setPositiveButton("مسح") { _, _ -> ActionLog.run("مسح السجل") { hist.clear(); fill("") } }
                    .show()
            }
        }
        search.addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(e: android.text.Editable?) { limit = 40; fill(e?.toString()?.trim() ?: "") }
            override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
        })
        fill("")
    }.show()
}
