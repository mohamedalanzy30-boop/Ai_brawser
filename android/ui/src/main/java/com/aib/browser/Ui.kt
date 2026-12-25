package com.aib.browser

import android.app.Activity
import android.app.Dialog
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import com.aib.ui.R

/** Small iOS-style UI kit (dark appearance): grouped lists, segmented controls, floating liquid-glass bars, sheets. */
object Ui {
    /**
     * Liquid glass: translucent tinted glass with a light rim and a sheen, floating bars. Text colours are checked
     * (WCAG AA) on the worst case: a white page dimmed behind a sheet, seen through the glass card.
     */
    /** Brand navy of the logo (icon background, splash screen, window): the app's own background. */
    const val BG = 0xFF0F1525.toInt()
    /** Opaque raised surface on BG (pop-up windows, the pull-to-refresh disc). */
    const val SURFACE = 0xFF182035.toInt()
    const val SHEET = 0xF2141B2E.toInt()         // 95%: frosted navy, a busy page behind never shows through the text
    /** Sheets and dialogs: over a white page dimmed behind them white text keeps 9:1 and more (the page is blurred too, not needed for that). */
    const val PANE = 0xEB141B2E.toInt()
    /** Glass bars: dark navy tint that keeps white text readable on white pages (about 6.5:1 over white). */
    const val GLASS = 0xB8141B2E.toInt()
    const val CARD = 0x1AFFFFFF
    const val SEPARATOR = 0x24FFFFFF
    const val LABEL = 0xFFFFFFFF.toInt()
    const val SECONDARY = 0xFFAEAEB2.toInt()     // 4.8:1 on CARD
    /** quieter writing on clear glass, which has less behind it than a card */
    const val GLASS_SECONDARY = 0xFFDDE0E8.toInt()
    /** writing on light glass (the bar over a white page) */
    const val INK = BG
    const val INK2 = 0xFF3E4760.toInt()
    /** violet writing (private tabs, the proxy) on dark and on light glass */
    const val GLASS_AI = 0xFFE9DFFF.toInt()
    const val INK_AI = 0xFF5527BE.toInt()
    /** the proxy is down: red writing on dark and on light glass */
    const val GLASS_RED = 0xFFFFDAD6.toInt()
    const val INK_RED = 0xFF8C1D18.toInt()
    const val CHEVRON = 0xFF98989D.toInt()       // graphics need 3:1
    const val LINK = 0xFF6CB4FF.toInt()          // 4.9:1 on CARD
    /** Logo cyan-blue: accents, progress, the selected tab. */
    const val BLUE = 0xFF3DA5F0.toInt()
    /** Toolbar icons: white, as on tinted glass bars. */
    const val ACTION = LABEL
    const val RED = 0xFFFF8A80.toInt()           // 4.8:1 on CARD
    const val RIPPLE = 0x33FFFFFF
    const val AI = 0xFFA27BF5.toInt()            // logo violet, used for the AI features
    /** The logo's sweep, cyan to violet (progress line, start page, highlights). */
    val BRAND = intArrayOf(0xFF4FC3F7.toInt(), 0xFF5B7CF0.toInt(), 0xFF9B6BF2.toInt())
    /** a main button: light enough for dark writing ([INK], 7:1 and more), as on the app's pages (PageLook) */
    val BRAND_LIGHT = intArrayOf(0xFF7FDCFF.toInt(), 0xFF5DB9F8.toInt(), 0xFFB79BFF.toInt())
    val MEDIUM: Typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)

    fun dp(a: Activity, v: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), a.resources.displayMetrics).toInt()
    fun round(a: Activity, color: Int, r: Int, stroke: Int = 0) = GradientDrawable().apply {
        setColor(color); cornerRadius = dp(a, r).toFloat(); if (stroke != 0) setStroke(1, stroke)
    }

    /**
     * Liquid glass surface, drawn once into the view's display list (no live blur: only the browser's bar has that, and only
     * while no film plays, see GlassStage). Android 13+: the shader of the bar as a still pane. Before: four cheap layers,
     * a dark tint, a vertical sheen with a brighter lower lip (light bending through a thick edge), a soft glint in
     * the top corner on the start side, and a rim that is bright where light hits (top, start) and fades on the
     * sides, with a 1px dark outline so the glass still separates from white pages.
     */
    class GlassDrawable(private val density: Float, private var tint: Int, private val radii: FloatArray, private val rtl: Boolean = false) : android.graphics.drawable.Drawable() {
        /** for a drop that moves (GlassLayer): its box and radius of this frame */
        fun shape(l: Int, t: Int, r: Int, b: Int, radius: Float) { radii.fill(radius); if (bounds.left == l && bounds.top == t && bounds.right == r && bounds.bottom == b) onBoundsChange(bounds) else setBounds(l, t, r, b) }
        fun tint(c: Int) { tint = c; fill.color = c }
        private val fill = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = tint }
        private val sheen = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
        private val glint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
        private val rim = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { style = android.graphics.Paint.Style.STROKE; strokeWidth = density }
        private val edge = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { style = android.graphics.Paint.Style.STROKE; strokeWidth = 1f; color = 0x4D000000 }
        private val body = android.graphics.Path(); private val rimPath = android.graphics.Path(); private val edgePath = android.graphics.Path()
        override fun onBoundsChange(b: android.graphics.Rect) {
            val r = android.graphics.RectF(b)
            body.reset(); body.addRoundRect(r, radii, android.graphics.Path.Direction.CW)
            edgePath.reset(); edgePath.addRoundRect(android.graphics.RectF(r).apply { inset(0.5f, 0.5f) }, radii, android.graphics.Path.Direction.CW)
            val i = 1f + density / 2
            rimPath.reset(); rimPath.addRoundRect(android.graphics.RectF(r).apply { inset(i, i) }, FloatArray(8) { (radii[it] - i).coerceAtLeast(0f) }, android.graphics.Path.Direction.CW)
            val clamp = android.graphics.Shader.TileMode.CLAMP
            sheen.shader = android.graphics.LinearGradient(0f, r.top, 0f, r.bottom, intArrayOf(0x29FFFFFF, 0x0AFFFFFF, 0x00FFFFFF, 0x12FFFFFF), floatArrayOf(0f, 0.38f, 0.72f, 1f), clamp)
            val gx = if (rtl) r.right - r.width() * 0.18f else r.left + r.width() * 0.18f
            glint.shader = android.graphics.RadialGradient(gx, r.top, (r.height() * 1.1f).coerceAtLeast(1f), intArrayOf(0x1FFFFFFF, 0x00FFFFFF), null, clamp)
            val (x0, x1) = if (rtl) r.right to r.left else r.left to r.right
            rim.shader = android.graphics.LinearGradient(x0, r.top, x1, r.bottom, intArrayOf(0x8CFFFFFF.toInt(), 0x1AFFFFFF, 0x14FFFFFF, 0x4DFFFFFF), floatArrayOf(0f, 0.35f, 0.65f, 1f), clamp)
        }
        override fun draw(c: android.graphics.Canvas) {
            if (Build.VERSION.SDK_INT >= 33 && GlassShader.usable && c.isHardwareAccelerated) { // the real thing: rim and lens edge from the shader (LiquidGlass.kt)
                val box = android.graphics.RectF(bounds)
                if (radii[4] == 0f) box.bottom += radii[0] // round at the top only: the lower corners are out of the picture
                GlassShader.pane(c, bounds, box, radii[0], fill.color, density); return
            }
            c.drawPath(body, fill); c.drawPath(body, sheen); c.drawPath(body, glint); c.drawPath(edgePath, edge); c.drawPath(rimPath, rim)
        }
        override fun getOutline(o: android.graphics.Outline) { o.setRoundRect(bounds, radii[0]); o.alpha = 0f }
        override fun setAlpha(alpha: Int) { fill.alpha = alpha }
        override fun setColorFilter(cf: android.graphics.ColorFilter?) { fill.colorFilter = cf }
        @Deprecated("Deprecated in Java") override fun getOpacity() = android.graphics.PixelFormat.TRANSLUCENT
    }
    /** Glass with the same radius on every corner (bars, pills, cards). Tint: dark glass that keeps white text readable on white pages. */
    fun glass(a: Activity, r: Int, tint: Int = GLASS) =
        GlassDrawable(a.resources.displayMetrics.density, tint, FloatArray(8) { dp(a, r).toFloat() }, a.resources.configuration.layoutDirection == View.LAYOUT_DIRECTION_RTL)

    private val touch = android.graphics.PointF(); private var touchAt = 0L
    /** the last place a finger touched (screen px): a sheet pours out of it. Fed by the browser window and by every sheet. */
    fun touched(e: android.view.MotionEvent) { if (e.actionMasked != android.view.MotionEvent.ACTION_MOVE) { touch.set(e.rawX, e.rawY); touchAt = android.os.SystemClock.uptimeMillis() } }
    fun lastTouch() = touch.takeIf { touchAt > 0 && android.os.SystemClock.uptimeMillis() - touchAt < 1_500 }

    /** A message or a choice in the middle of the screen, on glass (Android's own dialog, dressed). */
    class Alert(private val a: Activity) : android.app.AlertDialog.Builder(a, android.R.style.Theme_DeviceDefault_Dialog_Alert) {
        override fun create(): android.app.AlertDialog = super.create().also { d ->
            d.window?.apply {
                setBackgroundDrawable(android.graphics.drawable.InsetDrawable(glass(a, 28, PANE), dp(a, 16)))
                if (Build.VERSION.SDK_INT >= 31) { addFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND); attributes = attributes.also { it.blurBehindRadius = dp(a, 14) } }
            }
        }
    }

    /** Glass press: the control swells a little with a springy overshoot and settles back, like a drop of liquid. */
    @android.annotation.SuppressLint("ClickableViewAccessibility")
    fun liquidPress(v: View) {
        v.setOnTouchListener { view, e ->
            when (e.actionMasked) {
                android.view.MotionEvent.ACTION_DOWN -> view.animate().scaleX(1.09f).scaleY(1.09f).setDuration(120).setInterpolator(android.view.animation.DecelerateInterpolator()).start()
                android.view.MotionEvent.ACTION_UP, android.view.MotionEvent.ACTION_CANCEL -> view.animate().scaleX(1f).scaleY(1f).setDuration(380).setInterpolator(Spring.interpolator(0.45f)).start()
            }
            false // the click still happens
        }
    }

    /**
     * Full screen for video: status and navigation bars hidden, a swipe from the edge shows them for a moment.
     * [layoutBehind]: the window also draws under the bars (native player); the browser keeps its own insets.
     */
    fun immersive(w: android.view.Window, on: Boolean, layoutBehind: Boolean = false) {
        if (Build.VERSION.SDK_INT >= 30) {
            @Suppress("DEPRECATION") // Android 15+ always draws edge to edge; 11-14 need it
            if (layoutBehind && Build.VERSION.SDK_INT < 35) w.setDecorFitsSystemWindows(false)
            // getInsetsController() dereferences the DecorView, which does not exist yet before setContentView
            // (the native player calls this first thing in onCreate: NullPointerException, seen on the CI emulator); decorView creates it
            w.decorView
            val c = w.insetsController ?: return
            if (on) { c.hide(android.view.WindowInsets.Type.systemBars()); c.systemBarsBehavior = android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE }
            else c.show(android.view.WindowInsets.Type.systemBars())
        } else {
            @Suppress("DEPRECATION")
            val flags = if (!on) 0 else View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or
                (if (layoutBehind) View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE else 0)
            @Suppress("DEPRECATION")
            w.decorView.systemUiVisibility = flags
        }
    }

    /**
     * System bars + keyboard (+ camera cutout) of [i] as a Rect, on every Android version the app installs on:
     * getInsets(Type) is Android 11+, older versions report the same through the system-window insets.
     */
    fun bars(i: android.view.WindowInsets, cutout: Boolean = false): android.graphics.Rect {
        if (Build.VERSION.SDK_INT >= 30) {
            val t = android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.ime() or (if (cutout) android.view.WindowInsets.Type.displayCutout() else 0)
            return i.getInsets(t).let { android.graphics.Rect(it.left, it.top, it.right, it.bottom) }
        }
        @Suppress("DEPRECATION") val r = android.graphics.Rect(i.systemWindowInsetLeft, i.systemWindowInsetTop, i.systemWindowInsetRight, i.systemWindowInsetBottom)
        if (cutout && Build.VERSION.SDK_INT >= 28) i.displayCutout?.let { c ->
            r.set(maxOf(r.left, c.safeInsetLeft), maxOf(r.top, c.safeInsetTop), maxOf(r.right, c.safeInsetRight), maxOf(r.bottom, c.safeInsetBottom))
        }
        return r
    }
    /** The insets are used up (children do not pad again). */
    fun consumed(i: android.view.WindowInsets): android.view.WindowInsets =
        if (Build.VERSION.SDK_INT >= 30) android.view.WindowInsets.CONSUMED else @Suppress("DEPRECATION") i.consumeSystemWindowInsets()

    /** [run] gets the field's text after every change */
    fun onText(f: EditText, run: (String) -> Unit) = f.addTextChangedListener(object : android.text.TextWatcher {
        override fun afterTextChanged(e: android.text.Editable?) = run(e?.toString() ?: "")
        override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
        override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
    })

    /** Icon (button when [onClick] is set). [desc] is what TalkBack reads and what a long press shows. */
    fun icon(a: Activity, res: Int, tint: Int = LABEL, desc: String? = null, onClick: (() -> Unit)? = null) = ImageView(a).apply {
        setImageResource(res); imageTintList = ColorStateList.valueOf(tint); scaleType = ImageView.ScaleType.CENTER
        if (desc != null) { contentDescription = desc; tooltipText = desc }
        else importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        if (onClick != null) {
            setOnClickListener { ActionLog.run(desc ?: "زر") { onClick() } } // only problems are logged, not taps
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(RIPPLE), null, round(a, Color.WHITE, 24))
            liquidPress(this)
        }
    }

    fun text(a: Activity, t: String, size: Float = 17f, color: Int = LABEL, bold: Boolean = false) = TextView(a).apply {
        text = t; textSize = size; setTextColor(color); if (bold) typeface = MEDIUM
    }

    /**
     * TalkBack "checked" state. Android 16 added a tri-state setter and deprecated the boolean one, which still works there
     * (it maps to checked / unchecked); one call for every version, and it compiles against older SDKs (UI harness).
     */
    @Suppress("DEPRECATION")
    fun checked(info: android.view.accessibility.AccessibilityNodeInfo, on: Boolean) { info.isChecked = on }

    /** iOS switch look: white thumb, brand-blue track when on. */
    fun switch(a: Activity, on: Boolean, onChange: (Boolean) -> Unit) = Switch(a).apply {
        isChecked = on
        thumbTintList = ColorStateList.valueOf(Color.WHITE)
        trackTintList = ColorStateList(arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()), intArrayOf(BLUE, 0x40FFFFFF))
        trackTintMode = android.graphics.PorterDuff.Mode.SRC
        setOnCheckedChangeListener { _, c -> onChange(c) }
    }

    /** Grouped inset list ("Settings" style). */
    class Group(private val a: Activity, parent: LinearLayout, header: String?, footer: String? = null) {
        // glass cards: a lighter pane with a hairline rim, larger corners (the glass look is rounder)
        val card = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; background = round(a, CARD, 20, 0x1FFFFFFF); clipToOutline = true }
        private var rows = 0
        init {
            // header/footer: start-aligned (right in Arabic), relative padding so both directions get the same inset
            if (header != null) parent.addView(text(a, header, 13f, SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(a, 16), dp(a, 24), dp(a, 16), dp(a, 8)) })
            // a group without a header still keeps 16dp from whatever is above it (no cards touching)
            parent.addView(card, LinearLayout.LayoutParams(-1, -2).apply { if (header == null && parent.childCount > 0) topMargin = dp(a, 16) })
            if (footer != null) parent.addView(text(a, footer, 13f, SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(a, 16), dp(a, 8), dp(a, 16), 0) })
        }
        /** Every row is at least 48dp tall (minimum touch target) and keeps the iOS 16dp leading inset. */
        private fun row(inset: Int = 16): LinearLayout {
            if (rows++ > 0) card.addView(View(a).apply { setBackgroundColor(SEPARATOR) }, LinearLayout.LayoutParams(-1, 1).apply { marginStart = dp(a, inset) })
            val r = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(a, 48); setPaddingRelative(dp(a, 16), dp(a, 6), dp(a, 12), dp(a, 6)) }
            card.addView(r, LinearLayout.LayoutParams(-1, -2)); return r
        }
        private fun pressable(r: LinearLayout, title: String, onClick: () -> Unit) {
            r.setOnClickListener { ActionLog.run(title) { onClick() } }
            r.background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(RIPPLE), null, null)
        }
        /** The whole row toggles (not only the small switch), and TalkBack reads it as one switch with its title. */
        fun toggle(title: String, on: Boolean, onChange: (Boolean) -> Unit) {
            val r = row()
            r.addView(text(a, title, 16f).apply { maxLines = 2; textAlignment = View.TEXT_ALIGNMENT_VIEW_START }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(a, 12) })
            val sw = switch(a, on) { v -> ActionLog.run(title) { onChange(v) } }
            sw.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            r.addView(sw)
            pressable(r, title) { sw.toggle() }
            r.accessibilityDelegate = object : View.AccessibilityDelegate() {
                override fun onInitializeAccessibilityNodeInfo(host: View, info: android.view.accessibility.AccessibilityNodeInfo) {
                    super.onInitializeAccessibilityNodeInfo(host, info)
                    info.className = Switch::class.java.name; info.isCheckable = true; checked(info, sw.isChecked); info.text = title
                }
            }
        }
        /** Row that opens something: title, optional value, chevron (mirrored in Arabic). Returns the row (for long press). */
        fun link(title: String, value: String = "", color: Int = LABEL, onClick: () -> Unit): View {
            val r = row()
            r.addView(text(a, title, 16f, color).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START }, LinearLayout.LayoutParams(0, -2, 1f))
            if (value.isNotEmpty()) r.addView(text(a, value, 15f, SECONDARY).apply { setSingleLine(); setPaddingRelative(dp(a, 12), 0, dp(a, 4), 0) })
            r.addView(icon(a, R.drawable.ic_chevron, CHEVRON), LinearLayout.LayoutParams(dp(a, 16), dp(a, 16)))
            pressable(r, title, onClick)
            return r
        }
        /**
         * Page row (history, saved pages...): a coloured initial badge for the site, title on one line, the site
         * underneath, and a short time at the end. No chevron: tapping opens the page, as in a browser history.
         */
        fun entry(title: String, site: String, meta: String, onClick: () -> Unit): View {
            val r = row(60) // separator starts under the text, not under the badge
            r.addView(badge(a, site.ifEmpty { title }), LinearLayout.LayoutParams(dp(a, 32), dp(a, 32)).apply { marginEnd = dp(a, 12) })
            val texts = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
            texts.addView(text(a, title, 16f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
            if (site.isNotEmpty()) texts.addView(text(a, site, 13f, SECONDARY).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.MIDDLE; textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
            r.addView(texts, LinearLayout.LayoutParams(0, -2, 1f))
            if (meta.isNotEmpty()) r.addView(text(a, meta, 13f, SECONDARY).apply { setSingleLine(); setPaddingRelative(dp(a, 8), 0, 0, 0) })
            r.minimumHeight = dp(a, 56)
            pressable(r, title, onClick)
            return r
        }
        /** Row that does something right away (copy, clear...): centred coloured title, no chevron, as in iOS. */
        fun action(title: String, color: Int = LINK, onClick: () -> Unit): View {
            val r = row()
            r.gravity = Gravity.CENTER
            r.addView(text(a, title, 16f, color).apply { gravity = Gravity.CENTER })
            pressable(r, title, onClick)
            return r
        }
        /**
         * A typed value: title at the start, the field after it. Addresses and names run left-to-right whatever the screen
         * direction. [secret] hides the characters; every field keeps the keyboard from suggesting, learning or autofilling it
         * (used for the proxy's address and password). Returns the field; its text is read when the sheet's button is pressed.
         */
        fun field(title: String, value: String = "", hint: String = "", secret: Boolean = false, number: Boolean = false): EditText {
            val r = row()
            r.addView(text(a, title, 16f).apply { maxLines = 2; textAlignment = View.TEXT_ALIGNMENT_VIEW_START }, LinearLayout.LayoutParams(0, -2, 0.8f).apply { marginEnd = dp(a, 12) })
            val e = EditText(a).apply {
                setText(value); this.hint = hint; setHintTextColor(SECONDARY); setTextColor(LABEL); textSize = 16f; setSingleLine()
                background = null; minHeight = dp(a, 44); contentDescription = title
                textDirection = View.TEXT_DIRECTION_LTR; textAlignment = View.TEXT_ALIGNMENT_VIEW_END
                inputType = when {
                    number -> android.text.InputType.TYPE_CLASS_NUMBER
                    secret -> android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
                    else -> android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                }
                imeOptions = EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING or EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_ACTION_NEXT
                importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            }
            r.addView(e, LinearLayout.LayoutParams(0, -2, 1.2f))
            return e
        }
        private val header = header // names the choice in the problems log
        fun segmented(labels: Array<String>, selected: Int, onPick: (Int) -> Unit) {
            val r = row()
            r.addView(segmentedControl(a, labels, selected) { i -> ActionLog.run(listOfNotNull(header, labels[i]).joinToString(": ")) { onPick(i) } }, LinearLayout.LayoutParams(-1, dp(a, 36)))
        }
    }

    /** One button of [actionGrid]: icon, short label, [on] = a switch that is on (filled in brand blue), [desc] = what TalkBack reads. */
    class Action(val icon: Int, val label: String, val on: Boolean = false, val desc: String = label + if (on) "، مفعّل" else "", val onClick: () -> Unit)

    /**
     * Page actions as a grid of round glass buttons (4 per row) with their names underneath, like the share sheets of
     * iOS / One UI: big targets, one glance. Each tap runs through the problems log like every other button.
     */
    fun actionGrid(a: Activity, parent: LinearLayout, items: List<Action>) {
        val grid = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(a, 12), 0, 0) }
        for (rowItems in items.chunked(4)) {
            val row = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL }
            for (it in rowItems) {
                val cell = LinearLayout(a).apply {
                    orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(0, dp(a, 6), 0, dp(a, 6))
                    contentDescription = it.desc; isClickable = true
                    setOnClickListener { _ -> ActionLog.run(it.label) { it.onClick() } }
                    background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(RIPPLE), null, round(a, Color.WHITE, 16))
                }
                val circle = android.widget.FrameLayout(a).apply {
                    background = if (it.on) round(a, BLUE, 26) else glass(a, 26, 0x33FFFFFF); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                    addView(icon(a, it.icon, LABEL), android.widget.FrameLayout.LayoutParams(dp(a, 24), dp(a, 24), Gravity.CENTER))
                }
                liquidPress(cell)
                cell.addView(circle, LinearLayout.LayoutParams(dp(a, 52), dp(a, 52)))
                cell.addView(text(a, it.label, 12f, if (it.on) LINK else LABEL).apply {
                    gravity = Gravity.CENTER; maxLines = 2; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO; setPadding(dp(a, 2), dp(a, 6), dp(a, 2), 0)
                }, LinearLayout.LayoutParams(-1, -2))
                row.addView(cell, LinearLayout.LayoutParams(0, -2, 1f))
            }
            repeat(4 - rowItems.size) { row.addView(View(a), LinearLayout.LayoutParams(0, 1, 1f)) }
            grid.addView(row, LinearLayout.LayoutParams(-1, -2))
        }
        parent.addView(grid, LinearLayout.LayoutParams(-1, -2))
    }

    /** Frame whose height follows its width (page thumbnails keep the shape of the captured page). */
    class Ratio(a: Activity, private val ratio: Float) : android.widget.FrameLayout(a) {
        override fun onMeasure(w: Int, h: Int) {
            val width = View.MeasureSpec.getSize(w)
            super.onMeasure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec((width * ratio).toInt(), View.MeasureSpec.EXACTLY))
        }
    }

    /** Site badge: the site's first letter on a colour picked from its name (same site, same colour), no network needed. */
    fun badge(a: Activity, site: String): TextView {
        val name = site.removePrefix("www.").removePrefix("m.")
        val colors = intArrayOf(0xFF5E5CE6.toInt(), 0xFF0A6CD6.toInt(), 0xFF1F7F93.toInt(), 0xFFB5651D.toInt(), 0xFFC2334D.toInt(), 0xFF2E8540.toInt(), 0xFF8E44AD.toInt(), 0xFF7D6B55.toInt())
        return text(a, name.firstOrNull { it.isLetterOrDigit() }?.uppercase() ?: "•", 15f, LABEL, bold = true).apply {
            gravity = Gravity.CENTER; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            background = round(a, colors[Math.floorMod(name.hashCode(), colors.size)], 10, 0x33FFFFFF)
        }
    }

    /**
     * Snackbar: a glass capsule that rises from the bottom of [host] for [ms], with an optional action (open, undo...).
     * One at a time: a new one replaces the one on screen. TalkBack reads it out.
     */
    fun snack(a: Activity, host: android.widget.FrameLayout, msg: String, action: String? = null, bottomPx: Int = 0, ms: Long = 4_000, onAction: (() -> Unit)? = null,
              action2: String? = null, onAction2: (() -> Unit)? = null) {
        host.findViewWithTag<View>("aib-snack")?.let { host.removeView(it) }
        val bar = LinearLayout(a).apply {
            tag = "aib-snack"; orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            background = glass(a, 24, 0xE6141B2E.toInt()); setPaddingRelative(dp(a, 18), 0, dp(a, if (action != null) 6 else 18), 0)
            minimumHeight = dp(a, 48); elevation = dp(a, 6).toFloat(); isClickable = true
        }
        // a polite live region: TalkBack reads the message when its text is set, after the bar is on screen
        val label = text(a, "", 15f).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        bar.addView(label, LinearLayout.LayoutParams(0, -2, 1f))
        val hide = Runnable { bar.animate().alpha(0f).translationY(dp(a, 24).toFloat()).setDuration(180).withEndAction { host.removeView(bar) }.start() }
        for ((label2, go) in listOf(action to onAction, action2 to onAction2)) if (label2 != null && go != null) bar.addView(text(a, label2, 15f, LINK, bold = true).apply {
            gravity = Gravity.CENTER; setPadding(dp(a, 14), 0, dp(a, 14), 0)
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(RIPPLE), null, round(a, Color.WHITE, 18))
            setOnClickListener { bar.removeCallbacks(hide); hide.run(); ActionLog.run(label2) { go() } }
        }, LinearLayout.LayoutParams(-2, dp(a, 44)))
        host.addView(bar, android.widget.FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM).apply { setMargins(dp(a, 16), 0, dp(a, 16), bottomPx + dp(a, 12)) })
        rise(bar, dp(a, 24).toFloat())
        label.text = msg
        bar.postDelayed(hide, ms)
    }

    /** [v] comes up out of the glass below it ([by] px, negative: down from the top) and settles like a drop. */
    fun rise(v: View, by: Float) {
        v.alpha = 0f; v.translationY = by; v.scaleX = 0.94f; v.scaleY = 0.94f
        v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setDuration(420).setInterpolator(Spring.interpolator()).start()
    }

    /** Empty-list message, centred in the sheet (instead of an empty card). */
    fun empty(a: Activity, parent: LinearLayout, message: String) {
        parent.addView(text(a, message, 15f, SECONDARY).apply { gravity = Gravity.CENTER; setPadding(dp(a, 24), dp(a, 32), dp(a, 24), dp(a, 32)) }, LinearLayout.LayoutParams(-1, -2))
    }

    private class Segments(a: Activity) : LinearLayout(a) {
        private val lens = GlassDrawable(a.resources.displayMetrics.density, 0x38FFFFFF, FloatArray(8), false)
        private val x = Spring(0f, 300f, 0.7f); private val w = Spring(0f, 300f, 0.7f)
        private var chosen: View? = null; private var last = 0L
        private val step = Runnable { step() }
        init { orientation = HORIZONTAL; setWillNotDraw(false) }
        fun choose(v: View?) { chosen = v; aim(); last = 0L; removeCallbacks(step); postOnAnimation(step) }
        private fun aim() { val v = chosen ?: return; if (v.width == 0) return
            if (w.t == 0f || !android.animation.ValueAnimator.areAnimatorsEnabled()) { x.set(v.left.toFloat()); w.set(v.width.toFloat()) } else { x.t = v.left.toFloat(); w.t = v.width.toFloat() } }
        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) { super.onLayout(changed, l, t, r, b); if (changed) w.t = 0f; aim() } // a new width: in place at once
        private fun step() {
            val now = android.view.animation.AnimationUtils.currentAnimationTimeMillis(); val dt = if (last == 0L) 1 / 60f else minOf((now - last) / 1000f, 0.05f); last = now
            val m = x.step(dt) or w.step(dt); invalidate(); if (m) postOnAnimation(step)
        }
        override fun onDraw(c: android.graphics.Canvas) { if (chosen == null || w.v < 1f) return; lens.shape(x.v.toInt(), paddingTop, (x.v + w.v).toInt(), height - paddingBottom, (height - paddingTop - paddingBottom) / 2f); lens.draw(c) }
    }
    fun segmentedControl(a: Activity, labels: Array<String>, selected: Int, onPick: (Int) -> Unit): LinearLayout {
        // glass: a recessed capsule track; the chosen option lies under a raised glass lens that slides to the next one
        val bar = Segments(a).apply { background = round(a, 0x33000000, 18); setPadding(dp(a, 2), dp(a, 2), dp(a, 2), dp(a, 2)) }
        val views = ArrayList<TextView>()
        fun paint(sel: Int) { views.forEachIndexed { i, v -> v.typeface = if (i == sel) MEDIUM else Typeface.DEFAULT; v.isSelected = i == sel }; bar.choose(views.getOrNull(sel)) }
        labels.forEachIndexed { i, l ->
            val v = text(a, l, 13f).apply {
                gravity = Gravity.CENTER; setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END
                setOnClickListener { if (!isSelected) { paint(i); onPick(i) } } // tapping the chosen option again does nothing
                liquidPress(this)
                accessibilityDelegate = object : View.AccessibilityDelegate() {
                    override fun onInitializeAccessibilityNodeInfo(host: View, info: android.view.accessibility.AccessibilityNodeInfo) {
                        super.onInitializeAccessibilityNodeInfo(host, info); info.className = android.widget.RadioButton::class.java.name; info.isCheckable = true; checked(info, host.isSelected)
                    }
                }
            }
            views.add(v); bar.addView(v, LinearLayout.LayoutParams(0, -1, 1f))
        }
        paint(selected)
        return bar
    }

    /** ScrollView that grows with its content up to [max] px, so short sheets are short and long ones scroll. It never takes more room
     *  than its parent offers: a sheet's window is only as tall as the space above the keyboard when a field is open, and what a list
     *  measures below that is cut off and cannot be scrolled to (the proxy editor's buttons stayed under the keyboard). */
    private class MaxScroll(a: Activity, private val max: Int) : ScrollView(a) {
        override fun onMeasure(w: Int, h: Int) {
            val room = if (View.MeasureSpec.getMode(h) == View.MeasureSpec.UNSPECIFIED) max else minOf(max, View.MeasureSpec.getSize(h))
            super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(room, View.MeasureSpec.AT_MOST))
        }
    }

    /**
     * Bottom sheet with a grabber, a title and a "Done" button; content is scrollable.
     * [full] keeps it at full height (lists that change while open, e.g. search); otherwise it fits its content.
     * [build] may be called again through the returned [Sheet.refresh] to redraw the content in place (no flicker).
     */
    class Sheet(val dialog: Dialog, private val col: LinearLayout, private val build: (LinearLayout, Dialog) -> Unit) {
        fun show() = apply { dialog.show() }
        fun refresh() { col.removeAllViews(); build(col, dialog) }
    }
    fun sheet(a: Activity, title: String, full: Boolean = false, build: (LinearLayout, Dialog) -> Unit): Sheet {
        val dlg = Dialog(a)
        dlg.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE)
        val outer = Pour(a, PANE, dp(a, 32).toFloat()).apply { setPadding(dp(a, 16), dp(a, 8), dp(a, 16), dp(a, 24)) }
        outer.addView(View(a).apply { background = round(a, 0x59FFFFFF, 3); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO },
            LinearLayout.LayoutParams(dp(a, 36), dp(a, 5)).apply { gravity = Gravity.CENTER_HORIZONTAL; bottomMargin = dp(a, 8) })
        // title stays centred: same-width boxes on both sides ("Done" on the end side, as in iOS)
        val head = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        head.addView(View(a), LinearLayout.LayoutParams(dp(a, 64), 1))
        head.addView(text(a, title, 17f, bold = true).apply { gravity = Gravity.CENTER; setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; isFocusable = true
            if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true }, LinearLayout.LayoutParams(0, -2, 1f))
        head.addView(text(a, "تم", 17f, LINK, bold = true).apply {
            gravity = Gravity.CENTER; setOnClickListener { dlg.dismiss() }
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(RIPPLE), null, round(a, Color.WHITE, 12))
        }, LinearLayout.LayoutParams(dp(a, 64), dp(a, 48)))
        outer.addView(head)
        val col = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        build(col, dlg)
        val maxH = (a.resources.displayMetrics.heightPixels * 0.86).toInt()
        // space above the scrolling part: grabber 5 + 8, header 48, top padding 8, bottom 24 (dp)
        col.setPadding(0, 0, 0, dp(a, 12)) // the last card never sits on the sheet's edge
        outer.addView(MaxScroll(a, maxH - dp(a, 93)).apply { addView(col); isVerticalScrollBarEnabled = false; overScrollMode = View.OVER_SCROLL_NEVER
            isVerticalFadingEdgeEnabled = true; setFadingEdgeLength(dp(a, 28)) }, // a cut list fades out instead of ending on a hard line
            LinearLayout.LayoutParams(-1, if (full) 0 else -2, if (full) 1f else 0f))
        dlg.setContentView(outer)
        dlg.window?.apply {
            // the pane is the sheet's own (Pour): the window is see-through and floats clear of the edges, no wider than a phone
            setBackgroundDrawable(android.graphics.drawable.ColorDrawable(Color.TRANSPARENT))
            setGravity(Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL)
            setLayout(minOf(a.resources.displayMetrics.widthPixels - dp(a, 16), dp(a, 600)), if (full) maxH else ViewGroup.LayoutParams.WRAP_CONTENT)
            attributes = attributes.also { it.y = dp(a, 8) }
            setWindowAnimations(R.style.AibSheet)
            setDimAmount(0.4f)
            if (Build.VERSION.SDK_INT >= 31) { addFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND); attributes = attributes.also { it.blurBehindRadius = dp(a, 18) } }
        }
        return Sheet(dlg, col, build)
    }
}
