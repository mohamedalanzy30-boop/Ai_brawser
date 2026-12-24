package com.aib.browser

import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.net.Uri
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar

/* The bottom bar: drops of liquid glass over the page (the address, ✨, back, tabs), swallowed into one small drop while a page
 * scrolls or a film plays; snackbars, address suggestions and find in page. The glass itself: LiquidGlass.kt (ui). */

internal fun MainActivity.buildBottomBar(): LinearLayout {
    // only the writing: the glass under each of these is a drop of [glass]
    val bar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; clipChildren = false; clipToPadding = false }

    // address pill: lock + domain (centered, like Safari); tap = edit; swipe toward the back button = back, the other way = forward
    addressPill = FrameLayout(this).apply {
        clipToOutline = true // the loading line follows the rounded ends of the glass
        outlineProvider = object : android.view.ViewOutlineProvider() { override fun getOutline(v: View, o: android.graphics.Outline) = o.setRoundRect(0, 0, v.width, v.height, v.height / 2f) }
        contentDescription = "شريط العنوان"; isClickable = true
        setOnClickListener { startEdit() } // TalkBack double-tap; touches are handled below
    }
    val shown = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(dp(42), 0, dp(42), 0) }
    lock = Ui.icon(this, R.drawable.ic_lock, barInk2, "اتصال آمن").apply { scaleType = ImageView.ScaleType.FIT_CENTER }
    addressText = Ui.text(this, "", 15f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textDirection = View.TEXT_DIRECTION_FIRST_STRONG
        hint = "ابحث أو اكتب عنواناً"; setHintTextColor(barInk2) }
    // «وسيط N» while the person's proxy is wanted (violet = in force, red = not working and pages are stopped); hidden otherwise.
    // Start/end margins only, so the order follows the screen direction; a tap opens the proxy sheet.
    val tag = Ui.text(this, "", 11f, Ui.AI, bold = true).apply {
        visibility = View.GONE; setSingleLine(); setPaddingRelative(dp(8), dp(2), dp(8), dp(2)); isClickable = true
        background = Ui.round(this@buildBottomBar, Ui.CARD, 10, 0x33FFFFFF)
        setOnClickListener { ActionLog.run("الوسيط") { showProxy() } }
    }
    proxyTag = tag
    shown.addView(tag, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
    shown.addView(lock, LinearLayout.LayoutParams(dp(12), dp(12)).apply { marginEnd = dp(4) })
    shown.addView(addressText)
    urlEdit = EditText(this).apply {
        setSingleLine(); hint = "ابحث أو اكتب عنواناً"; setHintTextColor(barInk2); setTextColor(Ui.LABEL); textSize = 16f
        background = null; setPaddingRelative(dp(16), 0, dp(44), 0); visibility = View.GONE
        // direction follows what is typed: addresses run left-to-right, Arabic searches (and the empty field) right-to-left
        imeOptions = EditorInfo.IME_ACTION_GO; textDirection = View.TEXT_DIRECTION_FIRST_STRONG
        inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI
        setOnEditorActionListener { _, _, _ -> ActionLog.run("فتح العنوان") { go(text.toString()); endEdit() }; true }
        setOnFocusChangeListener { _, f -> if (!f) endEdit() }
        addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(e: android.text.Editable?) {
                if (visibility != View.VISIBLE) return
                clearBtn.visibility = if (e.isNullOrEmpty()) View.GONE else View.VISIBLE
                updateSuggestions(e?.toString() ?: "")
            }
            override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
        })
    }
    clearBtn = Ui.icon(this, R.drawable.ic_clear, barInk2, "مسح النص") { urlEdit.setText("") }.apply { visibility = View.GONE }
    progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
        max = 100; visibility = View.GONE
        // the loading line in the logo's colours (blue -> violet), clipped to the progress
        progressDrawable = android.graphics.drawable.LayerDrawable(arrayOf(android.graphics.drawable.ColorDrawable(Color.TRANSPARENT),
            android.graphics.drawable.ClipDrawable(android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND),
                Gravity.START, android.graphics.drawable.ClipDrawable.HORIZONTAL))).apply { setId(0, android.R.id.background); setId(1, android.R.id.progress) }
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }
    addressPill.addView(shown, FrameLayout.LayoutParams(-1, -1))
    addressPill.addView(urlEdit, FrameLayout.LayoutParams(-1, -1))
    addressPill.addView(clearBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.END or Gravity.CENTER_VERTICAL))
    addressPill.addView(progress, FrameLayout.LayoutParams(-1, dp(3), Gravity.BOTTOM))
    var x0 = 0f; var swiped = false
    addressPill.setOnTouchListener { v, e ->
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> { x0 = e.x; swiped = false; glass.press(pillDrop, true) }
            MotionEvent.ACTION_MOVE -> if (!swiped && Math.abs(e.x - x0) <= dp(60)) glass.pull(pillDrop, e.x - x0) // the glass leans after the finger
            else if (!swiped) {
                swiped = true
                // the back button sits on the left in English and on the right in Arabic: swiping toward it goes back
                val towardBack = (e.x > x0) != (v.layoutDirection == View.LAYOUT_DIRECTION_RTL)
                if (towardBack) goBackOnce() else historyGo(1)
            }
            MotionEvent.ACTION_UP -> { glass.press(pillDrop, false); glass.pull(pillDrop, 0f); if (!swiped) v.performClick() }
            MotionEvent.ACTION_CANCEL -> { glass.press(pillDrop, false); glass.pull(pillDrop, 0f) }
        }
        true
    }

    // in the pill: this site's settings (start) and reload (end); hidden while typing. Everything else is in the ✨ menu; a swipe
    // over the address goes back and forward
    siteBtn = barIcon(R.drawable.ic_shield, barInk2, "إعدادات هذا الموقع") { showSiteSettings() }
    reloadBtn = barIcon(R.drawable.ic_reload, barInk2, "إعادة التحميل") { reloadPage() }
    addressPill.addView(siteBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.START or Gravity.CENTER_VERTICAL))
    addressPill.addView(reloadBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.END or Gravity.CENTER_VERTICAL))
    // the other drops: ✨ menu (long press: settings), back (long press: history; only while there is a page to go back to), tabs
    aiBtn = barIcon(R.drawable.ic_sparkle, barInk, "القائمة") { showMenu() }.apply { setOnLongClickListener { showSettings(); true } }
    backBtn = barIcon(R.drawable.ic_back, barInk, "رجوع") { goBackOnce() }.apply { setOnLongClickListener { showHistory(); true }; visibility = View.GONE }
    // tab count in a rounded square; tap = the tabs, long press = new tab
    tabBtn = Ui.text(this, "1", 12f, barInk, bold = true).apply {
        gravity = Gravity.CENTER; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = dp(6).toFloat(); setStroke(dp(2), barInk) }
    }
    tabsBox = FrameLayout(this).apply {
        contentDescription = "علامات التبويب"; tooltipText = "علامات التبويب"
        setOnClickListener { ActionLog.run("علامات التبويب") { showTabs() } }
        setOnLongClickListener { ActionLog.run("علامة تبويب جديدة") { newTab(null, true, false) }; true }
        addView(tabBtn, FrameLayout.LayoutParams(dp(22), dp(22), Gravity.CENTER))
    }
    for (v in listOf(aiBtn, backBtn)) bar.addView(v, LinearLayout.LayoutParams(dp(BAR), dp(BAR)).apply { marginEnd = dp(6) })
    bar.addView(addressPill, LinearLayout.LayoutParams(0, dp(BAR), 1f))
    bar.addView(tabsBox, LinearLayout.LayoutParams(dp(BAR), dp(BAR)).apply { marginStart = dp(6) })
    return bar
}
private const val BAR = 52 // dp: one height for every drop

/** a button written on the bar's glass: no surface of its own, the drop under it answers the finger (attachBar) */
private fun MainActivity.barIcon(res: Int, tint: Int, desc: String, onClick: () -> Unit) = Ui.icon(this, res, tint, desc).apply { setOnClickListener { ActionLog.run(desc) { onClick() } } }

/** The writing on the bar: white on navy glass, dark on the light glass over a white page (at least 4.5:1 over any page, LiquidGlassTest). */
internal val MainActivity.barInk get() = if (barLite) Ui.INK else Ui.LABEL
internal val MainActivity.barInk2 get() = if (barLite) Ui.INK2 else Ui.GLASS_SECONDARY
internal val MainActivity.barAi get() = if (barLite) Ui.INK_AI else Ui.GLASS_AI
internal val MainActivity.barRed get() = if (barLite) Ui.INK_RED else Ui.GLASS_RED

/** The glass, the bar on it and the small address capsule the drops run together into while the bar is tucked away. */
internal fun MainActivity.attachBar() {
    // right above the page (a fullscreen video added later still covers it)
    val at = content.indexOfChild(stage) + 1
    glass = GlassLayer(this, stage)
    content.addView(glass, at, FrameLayout.LayoutParams(-1, -1))
    content.addView(bottomBar, at + 1, FrameLayout.LayoutParams(-1, dp(BAR), Gravity.BOTTOM))
    miniBar = Ui.text(this, "", 13f, barInk).apply {
        setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; maxWidth = dp(220); gravity = Gravity.CENTER
        textDirection = View.TEXT_DIRECTION_FIRST_STRONG; setPadding(dp(18), 0, dp(18), 0); minWidth = dp(120)
        visibility = View.INVISIBLE // laid out all the time: the drop knows where to go
        contentDescription = "إظهار شريط العنوان"; setOnClickListener { setBarCollapsed(false) }
    }
    content.addView(miniBar, at + 2, FrameLayout.LayoutParams(-2, dp(48), Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL))
    pillDrop = glass.bind(addressPill)
    aiDrop = glass.bind(aiBtn, pillDrop); val back = glass.bind(backBtn, pillDrop); val tabs = glass.bind(tabsBox, pillDrop)
    sideDrops = listOf(aiDrop, back, tabs)
    glass.pressable(aiBtn, aiDrop); glass.pressable(backBtn, back); glass.pressable(tabsBox, tabs); glass.pressable(miniBar!!, pillDrop)
    val laid = View.OnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> glass.sync() }
    bottomBar.addOnLayoutChangeListener(laid); miniBar!!.addOnLayoutChangeListener(laid)
    placeBar(); updateGlass()
}

/**
 * Live glass (the page bends behind the drops) only where it costs nothing that matters: never while a film plays on the page
 * or full screen (the layer would be redrawn for every frame of it), in picture in picture, in battery saver, or after two
 * crashes in a row at start (StartGuard). Otherwise the same drops as tinted glass.
 */
internal fun MainActivity.updateGlass() {
    val saver = (getSystemService(Context.POWER_SERVICE) as android.os.PowerManager).isPowerSaveMode
    stage.live = on("liveGlass") && !videoPlaying && customView == null && !isInPictureInPictureMode && !saver && !StartGuard.safeMode
}

internal fun MainActivity.placeBar() {
    (bottomBar.layoutParams as? FrameLayout.LayoutParams)?.let { it.setMargins(dp(8), 0, dp(8), insetBottom + dp(8)); bottomBar.layoutParams = it }
    miniBar?.let { m -> (m.layoutParams as FrameLayout.LayoutParams).let { it.bottomMargin = insetBottom + dp(2); m.layoutParams = it } }
    placeSuggestions()
}

/**
 * Scrolling down, the address swallows the drops beside it and shrinks to a small capsule (more page, nothing over a film's
 * controls); scrolling up, a new page or a tap on the capsule lets them out again.
 */
internal fun MainActivity.setBarCollapsed(c: Boolean) {
    val mini = miniBar ?: return
    if (c == barCollapsed || (c && (urlEdit.visibility == View.VISIBLE || isInPictureInPictureMode))) return
    barCollapsed = c
    for (d in sideDrops) d.away = c
    pillDrop.view = if (c) mini else addressPill
    pillDrop.slim = if (c) 5f else 0f // the capsule's glass is lower than the 48dp a finger gets
    addressPill.animate().cancel(); mini.animate().cancel(); ui.removeCallbacks(barGone)
    if (c) { mini.visibility = View.VISIBLE; addressPill.animate().alpha(0f).setDuration(90).start(); ui.postDelayed(barGone, 260) }
    else { bottomBar.visibility = View.VISIBLE; mini.animate().alpha(0f).setDuration(90).withEndAction { if (!barCollapsed) mini.visibility = View.INVISIBLE }.start() }
    glass.flow(); glass.sync(); lookAtPage()
}

/**
 * What is behind the bar decides its glass: over a white page it turns light with dark writing. Looked at once, when the page
 * has come to rest: a few pixels of the strip right above the bar.
 */
internal fun MainActivity.lookAtPage() { ui.removeCallbacks(pageLook); ui.postDelayed(pageLook, 180) }
internal fun MainActivity.readPageBehindBar() {
    if (!resumed || customView != null || isInPictureInPictureMode || bottomBar.width == 0) return
    val at = IntArray(2).also { bottomBar.getLocationInWindow(it) }
    val strip = android.graphics.Rect(at[0] + dp(12), at[1] - dp(22), at[0] + bottomBar.width - dp(12), at[1] - dp(12))
    if (strip.top < 0 || strip.width() < 16) return
    val few = android.graphics.Bitmap.createBitmap(16, 2, android.graphics.Bitmap.Config.ARGB_8888)
    try {
        android.view.PixelCopy.request(window, strip, few, { r ->
            if (r == android.view.PixelCopy.SUCCESS) {
                var y = 0f
                for (i in 0 until 32) y += few.getPixel(i % 16, i / 16).let { Color.red(it) * 0.3f + Color.green(it) * 0.59f + Color.blue(it) * 0.11f }
                setBarLite(y / 32 / 255 > if (barLite) 0.5f else 0.58f)
            }
        }, ui)
    } catch (e: IllegalArgumentException) { } // the window has no picture yet: the glass stays as it is
}
/** The page has a film the player can take: ✨ lights up for a moment (its menu has «فتح الفيديو في المشغّل الأصلي»). */
internal fun MainActivity.filmFound() {
    if (barCollapsed || videoPlaying) return
    aiDrop.glow.t = 1f; glass.wake()
    ui.postDelayed({ aiDrop.glow.t = 0f; glass.wake() }, 2400)
}
internal fun MainActivity.setBarLite(on: Boolean) {
    if (on == barLite) return
    barLite = on
    for (d in sideDrops + pillDrop) d.lite.t = if (on) 1f else 0f
    fun tint(c: Int, vararg v: ImageView) = v.forEach { it.imageTintList = ColorStateList.valueOf(c) }
    tint(barInk, aiBtn, backBtn); tint(barInk2, siteBtn, reloadBtn, lock, clearBtn)
    addressText.setTextColor(barInk); addressText.setHintTextColor(barInk2); urlEdit.setTextColor(barInk); urlEdit.setHintTextColor(barInk2); miniBar?.setTextColor(barInk)
    updateTabButton(); proxy.updateIndicator(); glass.wake()
}

internal fun MainActivity.startEdit() {
    urlEdit.setText(web.url?.takeUnless { isAppPage(it) || it == errorPageFor } ?: ""); urlEdit.visibility = View.VISIBLE; addressText.parent.let { (it as View).visibility = View.INVISIBLE }
    siteBtn.visibility = View.GONE; reloadBtn.visibility = View.GONE
    aiBtn.visibility = View.GONE; backBtn.visibility = View.GONE; tabsBox.visibility = View.GONE; glass.flow() // the address takes the whole bar
    clearBtn.visibility = if (urlEdit.text.isEmpty()) View.GONE else View.VISIBLE
    urlEdit.requestFocus(); urlEdit.selectAll()
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(urlEdit, 0)
    hideFind(); editStart = urlEdit.text.toString(); updateSuggestions(editStart)
}

internal fun MainActivity.endEdit() {
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(urlEdit.windowToken, 0)
    urlEdit.visibility = View.GONE; clearBtn.visibility = View.GONE; (addressText.parent as View).visibility = View.VISIBLE; urlEdit.clearFocus()
    aiBtn.visibility = View.VISIBLE; tabsBox.visibility = View.VISIBLE; glass.flow() // (back: showAddress)
    hideSuggestions()
    showAddress(web.url) // a redirect may have landed while the field was open
}

private val googleHost = Regex("^(www\\.)?google\\.com$") // other country domains show their host: not every google.xx is Google's

internal fun MainActivity.showAddress(url: String?) {
    val u = Uri.parse(url ?: "")
    // too long for the pill: a site keeps its end (the name that says whose page it is), search words their beginning
    addressText.ellipsize = if (googleHost.matches(u.host ?: "") || isAppPage(url)) android.text.TextUtils.TruncateAt.END else android.text.TextUtils.TruncateAt.START
    addressText.text = when {
        StartPage.isStart(url) -> "" // the hint shows instead: «ابحث أو اكتب عنواناً»
        Reader.isReader(url) -> "وضع القراءة" + (Reader.siteOf(url)?.let { " · $it" } ?: "")
        u.host == null -> url ?: ""
        // Google's own results show the search words; any other host (evilgoogle.example) always shows its real name
        googleHost.matches(u.host!!) && u.path == "/search" -> (u.getQueryParameter("q") ?: u.host!!).take(80)
        else -> u.host!!.removePrefix("www.")
    }
    lock.visibility = if (u.scheme == "https" && !isAppPage(url)) View.VISIBLE else View.GONE
    val priv = isPrivate(web) // a private tab says so where the address is typed
    (if (priv) "علامة خاصة · ابحث أو اكتب عنواناً" else "ابحث أو اكتب عنواناً").let { if (addressText.hint != it) { addressText.hint = it; urlEdit.hint = it } }
    val page = urlEdit.visibility != View.VISIBLE && (u.scheme == "https" || u.scheme == "http") && u.host != null && !isAppPage(url)
    siteBtn.visibility = if (page) View.VISIBLE else View.INVISIBLE
    if (urlEdit.visibility != View.VISIBLE) reloadBtn.visibility = if (StartPage.isStart(url)) View.INVISIBLE else View.VISIBLE
    miniBar?.text = if (StartPage.isStart(url)) (if (priv) "علامة خاصة" else "صفحة جديدة") else addressText.text
    val back = (web.canGoBack() || customView != null) && urlEdit.visibility != View.VISIBLE
    // on a narrow phone the address takes the shield's place while the back drop is out (✨ has «إعدادات هذا الموقع» too)
    val tight = back && resources.configuration.screenWidthDp < 400
    if (tight) siteBtn.visibility = View.INVISIBLE
    (addressText.parent as View).setPaddingRelative(dp(if (tight) 14 else 42), 0, dp(42), 0)
    if (back != (backBtn.visibility == View.VISIBLE)) { backBtn.visibility = if (back) View.VISIBLE else View.GONE; glass.flow() } // the drop parts from the address
    lookAtPage()
}

/* ======================= snackbar, address suggestions, find in page ======================= */
/**
 * A short message that rises above the bar, with an optional action («فتح», «تراجع»...). With [over] (an open sheet)
 * it shows on that sheet instead, where it can be seen and tapped.
 */
internal fun MainActivity.snack(msg: String, action: String? = null, over: Dialog? = null, onAction: (() -> Unit)? = null) {
    val decor = over?.takeIf { it.isShowing }?.window?.decorView as? FrameLayout
    if (decor != null) { Ui.snack(this, decor, msg, action, onAction = onAction); return }
    val bar = if (bottomBar.visibility == View.VISIBLE && !barCollapsed) bottomBar.height + dp(8) else dp(54)
    Ui.snack(this, content, msg, action, bottomPx = bar + insetBottom, ms = if (action != null) 5_000 else 3_000, onAction = onAction)
}

/** A snackbar with two actions (a block with «فتح» and «السماح لهذا الموقع»); [action2] null = only the first. */
internal fun MainActivity.snackTwo(msg: String, action: String, onAction: () -> Unit, action2: String?, onAction2: () -> Unit) {
    val bar = if (bottomBar.visibility == View.VISIBLE && !barCollapsed) bottomBar.height + dp(8) else dp(54)
    Ui.snack(this, content, msg, action, bottomPx = bar + insetBottom, ms = 6_000, onAction = onAction, action2 = action2, onAction2 = if (action2 != null) onAction2 else null)
}

internal fun MainActivity.hideSuggestions() { suggestBox?.let { content.removeView(it) }; suggestBox = null }

internal fun MainActivity.placeSuggestions() {
    val box = suggestBox ?: return
    (box.layoutParams as? FrameLayout.LayoutParams)?.let { it.setMargins(dp(10), 0, dp(10), insetBottom + dp(8) + bottomBar.height + dp(8)); box.layoutParams = it }
}

/**
 * While typing in the address bar: open the address / search for the words, then pages from the history and bookmarks that
 * contain every typed word (most visited first). Untouched address of a page: copy or share it. All on the phone.
 */
internal fun MainActivity.updateSuggestions(typed: String) {
    val q = typed.trim()
    val page = web.url?.takeIf { isWebPage(it) }
    if (q.isEmpty() && page == null) { hideSuggestions(); return }
    val box = suggestBox ?: LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; background = Ui.glass(this@updateSuggestions, 26, Ui.PANE)
        setPadding(dp(6), dp(6), dp(6), dp(6)); elevation = dp(6).toFloat()
    }.also { suggestBox = it; content.addView(it, content.indexOfChild(bottomBar) + 1, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); placeSuggestions(); Ui.rise(it, dp(28).toFloat()) }
    box.removeAllViews()
    // as many rows as fit above the bar and the keyboard (landscape leaves little room)
    val room = content.height - content.paddingTop - insetBottom - bottomBar.height - dp(40)
    val maxRows = if (content.height == 0) 6 else (room / dp(56)).coerceIn(1, 6)
    fun row(icon: View, title: String, sub: String?, desc: String, onClick: () -> Unit): LinearLayout {
        val r = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(52); setPaddingRelative(dp(10), dp(4), dp(6), dp(4))
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@updateSuggestions, Color.WHITE, 16))
            isClickable = true; contentDescription = desc
            setOnClickListener { ActionLog.run(desc) { onClick() } }
        }
        r.addView(icon, LinearLayout.LayoutParams(dp(32), dp(32)).apply { marginEnd = dp(12) })
        val t = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
        t.addView(Ui.text(this, title, 15f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_FIRST_STRONG })
        if (!sub.isNullOrEmpty()) t.addView(Ui.text(this, sub, 12f, Ui.SECONDARY).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_LOCALE })
        r.addView(t, LinearLayout.LayoutParams(0, -2, 1f))
        box.addView(r, LinearLayout.LayoutParams(-1, -2))
        return r
    }
    fun glyph(res: Int, tint: Int = Ui.SECONDARY) = Ui.icon(this, res, tint).apply { background = Ui.round(this@updateSuggestions, Ui.CARD, 10) }
    if (q.isEmpty() || typed == editStart) {
        // the page's own address: copy / share (the field is selected, typing replaces it)
        val p = page ?: run { hideSuggestions(); return }
        val host = Uri.parse(p).host?.removePrefix("www.") ?: p
        val r = row(Ui.badge(this, host), web.title?.takeIf { it.isNotBlank() } ?: host, p, "الصفحة الحالية") { endEdit() }
        r.addView(Ui.icon(this, R.drawable.ic_copy, Ui.ACTION, "نسخ الرابط") {
            (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("link", p))
            endEdit(); snack("تم نسخ الرابط")
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        r.addView(Ui.icon(this, R.drawable.ic_share, Ui.ACTION, "مشاركة الرابط") { endEdit(); shareText(web.title ?: host, p) }, LinearLayout.LayoutParams(dp(44), dp(44)))
        return
    }
    val looksUrl = (q.contains(".") || q.startsWith("localhost")) && !q.contains(" ")
    if (looksUrl) {
        val host = Uri.parse(if (q.contains("://")) q else "https://$q").host ?: q
        row(Ui.badge(this, host), q, "فتح الموقع", "فتح $q") { go(q); endEdit() }
    } else row(glyph(R.drawable.ic_find, Ui.LABEL), q, "بحث في ${engineLabels[engine()]}", "بحث عن $q") { go(q); endEdit() }
    val words = q.lowercase().split(' ').filter { it.isNotBlank() }
    val seen = HashSet<String>()
    val marks = Bookmarks.load(this).items.filter { b -> words.all { b.url.lowercase().contains(it) || b.title.lowercase().contains(it) } }.take(2)
    for (b in marks) {
        if (box.childCount >= maxRows || !seen.add(hist.pageKey(b.url))) continue
        val host = Uri.parse(b.url).host?.removePrefix("www.") ?: ""
        row(glyph(R.drawable.ic_star_fill, Ui.LINK), b.title.ifBlank { host }, host, "إشارة مرجعية: ${b.title.ifBlank { host }}") { load(b.url); endEdit() }
    }
    for (p in hist.suggest(q, 6)) {
        if (box.childCount >= maxRows) break
        if (!seen.add(hist.pageKey(p.url))) continue
        row(Ui.badge(this, p.host), p.title, p.host, "من السجل: ${p.title}") { load(p.url); endEdit() }
    }
}

internal fun MainActivity.showFind() {
    if (findBar != null) return
    if (!isWebPage(web.url) && !(web.url ?: "").startsWith("file")) { snack("افتح صفحة أولاً"); return }
    val count = Ui.text(this, "", 13f, Ui.SECONDARY).apply { textDirection = View.TEXT_DIRECTION_LTR; setPadding(dp(6), 0, dp(6), 0); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES }
    val field = EditText(this).apply {
        setSingleLine(); hint = "بحث في الصفحة"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; background = null
        textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH
        setOnEditorActionListener { _, _, _ -> web.findNext(true); true }
        addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(e: android.text.Editable?) { val t = e?.toString() ?: ""; if (t.isEmpty()) { web.clearMatches(); count.text = "" } else web.findAllAsync(t) }
            override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
        })
    }
    web.setFindListener { active, total, done -> if (done) { count.text = if (total == 0) "0/0" else "${active + 1}/$total"; count.contentDescription = if (total == 0) "لا نتائج" else "${active + 1} من $total" } }
    val bar = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; background = Ui.glass(this@showFind, 26, Ui.PANE); elevation = dp(6).toFloat()
        setPaddingRelative(dp(12), 0, dp(4), 0)
    }
    bar.addView(Ui.icon(this, R.drawable.ic_find, Ui.SECONDARY).apply { scaleType = ImageView.ScaleType.FIT_CENTER }, LinearLayout.LayoutParams(dp(20), dp(20)).apply { marginEnd = dp(8) })
    bar.addView(field, LinearLayout.LayoutParams(0, -1, 1f))
    bar.addView(count)
    bar.addView(Ui.icon(this, R.drawable.ic_up, Ui.ACTION, "النتيجة السابقة") { web.findNext(false) }, LinearLayout.LayoutParams(dp(44), dp(44)))
    bar.addView(Ui.icon(this, R.drawable.ic_down, Ui.ACTION, "النتيجة التالية") { web.findNext(true) }, LinearLayout.LayoutParams(dp(44), dp(44)))
    bar.addView(Ui.icon(this, R.drawable.ic_clear, Ui.ACTION, "إغلاق البحث") { hideFind() }, LinearLayout.LayoutParams(dp(44), dp(44)))
    content.addView(bar, FrameLayout.LayoutParams(-1, dp(52), Gravity.TOP).apply { setMargins(dp(10), dp(8), dp(10), 0) })
    findBar = bar
    Ui.rise(bar, -dp(28).toFloat())
    field.requestFocus()
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(field, 0)
}

internal fun MainActivity.hideFind() {
    val b = findBar ?: return
    findBar = null
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(b.windowToken, 0)
    web.clearMatches(); web.setFindListener(null)
    content.removeView(b)
}
