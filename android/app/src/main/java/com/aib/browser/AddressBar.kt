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

/* The bottom bar: address field, buttons, tucking away while a film plays, snackbars, address suggestions and
 * find in page. */

internal fun MainActivity.buildBottomBar(): LinearLayout {
    val bar = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        // one floating glass slab over the page
        background = Ui.glass(this@buildBottomBar, 30); setPadding(dp(8), dp(8), dp(8), dp(4)) // same as placeBar(), so the first frame is already right
    }

    // address pill: lock + domain (centered, like Safari); tap = edit; swipe toward the back button = back, the other way = forward
    addressPill = FrameLayout(this).apply {
        background = Ui.round(this@buildBottomBar, Ui.FIELD, 24, 0x1AFFFFFF); clipToOutline = true // the loading line follows the rounded corners
        contentDescription = "شريط العنوان"; isClickable = true
        setOnClickListener { startEdit() } // TalkBack double-tap; touches are handled below
    }
    val shown = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(dp(44), 0, dp(44), 0) }
    lock = Ui.icon(this, R.drawable.ic_lock, Ui.SECONDARY, "اتصال آمن")
    addressText = Ui.text(this, "", 16f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textDirection = View.TEXT_DIRECTION_FIRST_STRONG
        hint = "ابحث أو اكتب عنواناً"; setHintTextColor(Ui.SECONDARY) }
    // «وسيط N» while the person's proxy is wanted (violet = in force, red = not working and pages are stopped); hidden otherwise.
    // Start/end margins only, so the order follows the screen direction; a tap opens the proxy sheet.
    val tag = Ui.text(this, "", 11f, Ui.AI, bold = true).apply {
        visibility = View.GONE; setSingleLine(); setPaddingRelative(dp(8), dp(2), dp(8), dp(2)); isClickable = true
        background = Ui.round(this@buildBottomBar, Ui.CARD, 10, 0x33FFFFFF)
        setOnClickListener { ActionLog.run("الوسيط") { showProxy() } }
    }
    proxyTag = tag
    shown.addView(tag, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
    shown.addView(lock, LinearLayout.LayoutParams(dp(14), dp(14)).apply { marginEnd = dp(6) })
    shown.addView(addressText)
    urlEdit = EditText(this).apply {
        setSingleLine(); hint = "ابحث أو اكتب عنواناً"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f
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
    clearBtn = Ui.icon(this, R.drawable.ic_clear, Ui.SECONDARY, "مسح النص") { urlEdit.setText("") }.apply { visibility = View.GONE }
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
            MotionEvent.ACTION_DOWN -> { x0 = e.x; swiped = false }
            MotionEvent.ACTION_MOVE -> if (!swiped && Math.abs(e.x - x0) > dp(60)) {
                swiped = true
                // the back button sits on the left in English and on the right in Arabic: swiping toward it goes back
                val towardBack = (e.x > x0) != (v.layoutDirection == View.LAYOUT_DIRECTION_RTL)
                if (towardBack) goBackOnce() else historyGo(1)
            }
            MotionEvent.ACTION_UP -> if (!swiped) v.performClick()
        }
        true
    }
    bar.addView(addressPill, LinearLayout.LayoutParams(-1, dp(48)))

    // site settings (start of the pill) and bookmark star (end); hidden while typing
    siteBtn = Ui.icon(this, R.drawable.ic_shield, Ui.SECONDARY, "إعدادات هذا الموقع") { showSiteSettings() }
    starBtn = Ui.icon(this, R.drawable.ic_star, Ui.SECONDARY, "إضافة إلى الإشارات المرجعية") { toggleBookmark() }.apply { setOnLongClickListener { showBookmarks(); true } }
    addressPill.addView(siteBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.START or Gravity.CENTER_VERTICAL))
    addressPill.addView(starBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.END or Gravity.CENTER_VERTICAL))
    // toolbar: back · forward · ✨ menu (long press: settings) · history · reload · tabs (48dp touch targets)
    val tools = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
    backBtn = Ui.icon(this, R.drawable.ic_back, Ui.ACTION, "رجوع") { goBackOnce() }.apply { setOnLongClickListener { showHistory(); true } }
    fwdBtn = Ui.icon(this, R.drawable.ic_forward, Ui.ACTION, "تقدّم") { historyGo(1) }
    aiBtn = Ui.icon(this, R.drawable.ic_sparkle, Ui.ACTION, "القائمة") { showMenu() }.apply { setOnLongClickListener { showSettings(); true } }
    val hist = Ui.icon(this, R.drawable.ic_history, Ui.ACTION, "السجل") { showHistory() }
    val reload = Ui.icon(this, R.drawable.ic_reload, Ui.ACTION, "إعادة التحميل") { reloadPage() }
    // tab count in a rounded square; tap = the tabs, long press = new tab
    tabBtn = Ui.text(this, "1", 12f, Ui.ACTION, bold = true).apply {
        gravity = Gravity.CENTER; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = dp(6).toFloat(); setStroke(dp(2), Ui.ACTION) }
    }
    val tabsBox = FrameLayout(this).apply {
        contentDescription = "علامات التبويب"; tooltipText = "علامات التبويب"
        setOnClickListener { ActionLog.run("علامات التبويب") { showTabs() } }
        setOnLongClickListener { ActionLog.run("علامة تبويب جديدة") { newTab(null, true, false) }; true }
        background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@buildBottomBar, Color.WHITE, 24))
        Ui.liquidPress(this)
        addView(tabBtn, FrameLayout.LayoutParams(dp(22), dp(22), Gravity.CENTER))
    }
    for (v in listOf(backBtn, fwdBtn, aiBtn, hist, reload, tabsBox)) tools.addView(v, LinearLayout.LayoutParams(0, dp(48), 1f))
    bar.addView(tools, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(4) })
    return bar
}

/** The bar floats over the page; the small address capsule takes its place while it is tucked away. */
internal fun MainActivity.attachBar() {
    // right above the page (a fullscreen video added later still covers it)
    val at = content.indexOfChild(column) + 1
    content.addView(bottomBar, at, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
    miniBar = Ui.text(this, "", 13f).apply {
        setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; maxWidth = dp(220); gravity = Gravity.CENTER
        textDirection = View.TEXT_DIRECTION_FIRST_STRONG; setPadding(dp(18), 0, dp(18), 0); minWidth = dp(96)
        background = Ui.glass(this@attachBar, 18); visibility = View.GONE
        contentDescription = "إظهار شريط العنوان"; setOnClickListener { setBarCollapsed(false) }
        Ui.liquidPress(this)
    }
    content.addView(miniBar, at + 1, FrameLayout.LayoutParams(-2, dp(36), Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL))
    placeBar()
}

internal fun MainActivity.placeBar() {
    (bottomBar.layoutParams as? FrameLayout.LayoutParams)?.let { it.setMargins(dp(10), 0, dp(10), insetBottom + dp(8)); bottomBar.layoutParams = it }
    miniBar?.let { m -> (m.layoutParams as FrameLayout.LayoutParams).let { it.bottomMargin = insetBottom + dp(6); m.layoutParams = it } }
    placeSuggestions()
}

/**
 * Scrolling down tucks the bar away and leaves a small address capsule (more page, nothing over a
 * film's controls); scrolling up, a new page or a tap on the capsule brings it back. One short property
 * animation (translation/alpha on the GPU), so it costs nothing while video plays.
 */
internal fun MainActivity.setBarCollapsed(c: Boolean) {
    val mini = miniBar ?: return
    if (c == barCollapsed || (c && (urlEdit.visibility == View.VISIBLE || isInPictureInPictureMode))) return
    barCollapsed = c
    bottomBar.animate().cancel(); mini.animate().cancel()
    if (c) {
        bottomBar.animate().translationY((bottomBar.height + dp(24)).toFloat()).alpha(0f).setDuration(240)
            .setInterpolator(android.view.animation.AccelerateInterpolator()).withEndAction { if (barCollapsed) bottomBar.visibility = View.GONE }.start()
        mini.visibility = View.VISIBLE; mini.alpha = 0f; mini.scaleX = 0.6f; mini.scaleY = 0.6f
        mini.animate().alpha(1f).scaleX(1f).scaleY(1f).setStartDelay(90).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(2f)).start()
    } else {
        bottomBar.visibility = View.VISIBLE
        bottomBar.animate().translationY(0f).alpha(1f).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(1.2f)).withEndAction(null).start()
        mini.animate().alpha(0f).scaleX(0.6f).scaleY(0.6f).setStartDelay(0).setDuration(160).withEndAction { if (!barCollapsed) mini.visibility = View.GONE }.start()
    }
}

internal fun MainActivity.startEdit() {
    urlEdit.setText(web.url?.takeUnless { isAppPage(it) || it == errorPageFor } ?: ""); urlEdit.visibility = View.VISIBLE; addressText.parent.let { (it as View).visibility = View.INVISIBLE }
    siteBtn.visibility = View.GONE; starBtn.visibility = View.GONE
    clearBtn.visibility = if (urlEdit.text.isEmpty()) View.GONE else View.VISIBLE
    urlEdit.requestFocus(); urlEdit.selectAll()
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(urlEdit, 0)
    hideFind(); editStart = urlEdit.text.toString(); updateSuggestions(editStart)
}

internal fun MainActivity.endEdit() {
    (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(urlEdit.windowToken, 0)
    urlEdit.visibility = View.GONE; clearBtn.visibility = View.GONE; (addressText.parent as View).visibility = View.VISIBLE; urlEdit.clearFocus()
    hideSuggestions()
    showAddress(web.url) // a redirect may have landed while the field was open
}

private val googleHost = Regex("^(www\\.)?google\\.com$") // other country domains show their host: not every google.xx is Google's

internal fun MainActivity.showAddress(url: String?) {
    val u = Uri.parse(url ?: "")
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
    siteBtn.visibility = if (page) View.VISIBLE else View.INVISIBLE; starBtn.visibility = if (page) View.VISIBLE else View.INVISIBLE
    if (page) updateStar()
    miniBar?.text = if (StartPage.isStart(url)) (if (priv) "علامة خاصة" else "صفحة جديدة") else addressText.text
    backBtn.alpha = if (web.canGoBack()) 1f else 0.35f; backBtn.isEnabled = web.canGoBack() || customView != null
    fwdBtn.alpha = if (web.canGoForward()) 1f else 0.35f; fwdBtn.isEnabled = web.canGoForward()
}

/* ======================= snackbar, address suggestions, find in page ======================= */
/**
 * A short message that rises above the bar, with an optional action («فتح», «تراجع»...). With [over] (an open sheet)
 * it shows on that sheet instead, where it can be seen and tapped.
 */
internal fun MainActivity.snack(msg: String, action: String? = null, over: Dialog? = null, onAction: (() -> Unit)? = null) {
    val decor = over?.takeIf { it.isShowing }?.window?.decorView as? FrameLayout
    if (decor != null) { Ui.snack(this, decor, msg, action, onAction = onAction); return }
    val bar = if (bottomBar.visibility == View.VISIBLE && !barCollapsed) bottomBar.height + dp(8) else dp(46)
    Ui.snack(this, content, msg, action, bottomPx = bar + insetBottom, ms = if (action != null) 5_000 else 3_000, onAction = onAction)
}

/** A snackbar with two actions (a block with «فتح» and «السماح لهذا الموقع»); [action2] null = only the first. */
internal fun MainActivity.snackTwo(msg: String, action: String, onAction: () -> Unit, action2: String?, onAction2: () -> Unit) {
    val bar = if (bottomBar.visibility == View.VISIBLE && !barCollapsed) bottomBar.height + dp(8) else dp(46)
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
        orientation = LinearLayout.VERTICAL; background = Ui.glass(this@updateSuggestions, 22, 0xF2141B2E.toInt())
        setPadding(dp(6), dp(6), dp(6), dp(6)); elevation = dp(6).toFloat()
    }.also { suggestBox = it; content.addView(it, content.indexOfChild(bottomBar) + 1, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); placeSuggestions() }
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
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; background = Ui.glass(this@showFind, 24); elevation = dp(6).toFloat()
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
    bar.alpha = 0f; bar.translationY = -dp(20).toFloat(); bar.animate().alpha(1f).translationY(0f).setDuration(220).start()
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
