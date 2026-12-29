package com.aib.browser

import android.content.Context
import android.content.res.ColorStateList
import android.net.Uri
import android.view.Gravity
import android.view.View
import android.webkit.WebView
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.Toast
import androidx.webkit.WebSettingsCompat
import androidx.webkit.WebViewFeature

/* The sheets of the ✨ menu and settings: start notices and welcome, the page menu, print, settings, offline pages
 * and «أكمل المشاهدة». */

/**
 * Once the first page is on its way: the welcome sheet on the very first start, otherwise a short note when the last run
 * ended badly (crash, freeze, crash loop, page engine died), with «التفاصيل» opening the problems log; else, once for each
 * WebView version, what does not work with an old WebView (OldWebView.kt).
 */
internal fun MainActivity.startNotices(safe: Boolean, pageRestarted: Boolean) {
    val seen = prefs.getLong("crashSeen", 0L)
    val severe = ActionLog.severeSince(seen)
    prefs.edit().putLong("crashSeen", System.currentTimeMillis()).apply()
    when {
        !prefs.getBoolean("welcomed", false) -> showWelcome()
        safe -> snack("أُغلق المتصفح مرتين بعد فتحه مباشرة، ففتحته بصفحة جديدة. صفحتك السابقة باقية في علامات التبويب.", "التفاصيل") { showProblems() }
        pageRestarted -> snack("توقفت الصفحة عن العمل فأعدت فتحها", "التفاصيل") { showProblems() }
        seen > 0 && severe.isNotEmpty() -> snack(
            if (severe.last().kind == ActionLog.Kind.FREEZE) "علِق المتصفح في المرة السابقة، وسُجّل السبب" else "أُغلق المتصفح بشكل غير متوقع في المرة السابقة، وسُجّل السبب",
            "التفاصيل") { showProblems() }
        oldWebViewDue() -> oldWebViewNotice()
    }
}

/** First start: what the browser does, in four lines, and where everything is. */
internal fun MainActivity.showWelcome() {
    prefs.edit().putBoolean("welcomed", true).apply()
    Ui.sheet(this, "") { col, dlg ->
        col.addView(ImageView(this).apply { setImageBitmap(brandLogo); scaleType = ImageView.ScaleType.FIT_CENTER; contentDescription = "شعار AI Browser" },
            LinearLayout.LayoutParams(dp(84), dp(84)).apply { gravity = Gravity.CENTER_HORIZONTAL })
        col.addView(Ui.text(this, "أهلاً بك في AI Browser", 24f, bold = true).apply { gravity = Gravity.CENTER; setPadding(0, dp(12), 0, dp(4)) }, LinearLayout.LayoutParams(-1, -2))
        col.addView(Ui.text(this, "متصفح خفيف يحمي خصوصيتك ويحسّن الفيديو على جوالك.", 15f, Ui.SECONDARY).apply { gravity = Gravity.CENTER; setPadding(dp(12), 0, dp(12), dp(16)) }, LinearLayout.LayoutParams(-1, -2))
        fun feature(icon: Int, tint: Int, title: String, body: String) {
            val r = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPaddingRelative(dp(4), dp(10), dp(4), dp(10)) }
            r.addView(FrameLayout(this).apply { background = Ui.round(this@showWelcome, Ui.CARD, 14); addView(Ui.icon(this@showWelcome, icon, tint), FrameLayout.LayoutParams(-1, -1)) },
                LinearLayout.LayoutParams(dp(44), dp(44)).apply { marginEnd = dp(14) })
            val t = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            t.addView(Ui.text(this, title, 16f, bold = true).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
            t.addView(Ui.text(this, body, 13f, Ui.SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
            r.addView(t, LinearLayout.LayoutParams(0, -2, 1f))
            col.addView(r, LinearLayout.LayoutParams(-1, -2))
        }
        feature(R.drawable.ic_sparkle, Ui.AI, "فيديو أوضح بالذكاء الاصطناعي", "يرفع دقة الأفلام والصور على معالج جوالك، دون رفعها لأي خادم.")
        feature(R.drawable.ic_shield, Ui.BLUE, "بدون إعلانات ولا متتبعات", "يحظر الإعلانات والنوافذ المنبثقة والتحويلات على جهازك.")
        feature(R.drawable.ic_lock, Ui.LINK, "خصوصيتك لك", "لا إحصاءات ولا تقارير ولا معرّف. السجل والصور المصغّرة على جوالك فقط.")
        feature(R.drawable.ic_play, Ui.LABEL, "أكمل من حيث توقفت", "علامات التبويب والأفلام تعود كما تركتها، حتى لو أغلق Android التطبيق.")
        col.addView(Ui.text(this, "كل الأدوات في زر ✨ أسفل الشاشة، والضغط عليه مطوّلاً يفتح الإعدادات.", 13f, Ui.SECONDARY).apply { gravity = Gravity.CENTER; setPadding(dp(12), dp(14), dp(12), dp(14)) }, LinearLayout.LayoutParams(-1, -2))
        col.addView(Ui.text(this, "ابدأ التصفح", 17f, Ui.INK, bold = true).apply {
            gravity = Gravity.CENTER; isClickable = true; contentDescription = "ابدأ التصفح"
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE),
                android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND_LIGHT).apply { cornerRadius = dp(26).toFloat() }, null)
            setOnClickListener { dlg.dismiss() }
            Ui.liquidPress(this)
        }, LinearLayout.LayoutParams(-1, dp(52)))
        // asked once, here, and only on a tap (Settings > عام has it too)
        if (!isDefaultBrowser()) col.addView(Ui.text(this, "اجعله المتصفح الافتراضي", 15f, Ui.LINK).apply {
            gravity = Gravity.CENTER; isClickable = true; contentDescription = "اجعل AI Browser المتصفح الافتراضي"
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@showWelcome, android.graphics.Color.WHITE, 22))
            setOnClickListener { dlg.dismiss(); ActionLog.run("المتصفح الافتراضي") { askDefaultBrowser() } }
        }, LinearLayout.LayoutParams(-1, dp(48)).apply { topMargin = dp(6) })
    }.show()
}

internal fun MainActivity.showMenu() {
    val url = web.url ?: ""
    val page = isWebPage(url)
    val host = if (page) Uri.parse(url).host else null
    Ui.sheet(this, host?.removePrefix("www.") ?: "AI Browser") { col, dlg ->
        fun then(block: () -> Unit): () -> Unit = { dlg.dismiss(); block() }
        if (page) {
            val g = Ui.Group(this, col, null, when {
                media.isNotEmpty() -> "في الصفحة فيديو؛ المشغّل الأصلي يحسّنه على المعالج العصبي."
                else -> "يعمل التحسين عندما تشغّل فيديو أو تفتح صوراً."
            })
            g.toggle("تحسين الفيديو والصور في هذا الموقع", enhanceFor(host)) { v ->
                setPolicy(host, policy(host).copy(enhance = if (v == on("enabled")) null else v)); applyConfig()
            }
            if (media.isNotEmpty()) g.link("فتح الفيديو في المشغّل الأصلي") { dlg.dismiss(); if (playerOpen()) playerBusy() else openNative("", 0.0) }
        }
        val marked = page && Bookmarks.load(this).contains(url)
        Ui.actionGrid(this, col, if (page) listOf(
            Ui.Action(R.drawable.ic_share, "مشاركة", onClick = then { shareText(web.title ?: url, url) }),
            Ui.Action(R.drawable.ic_find, "بحث في الصفحة", onClick = then { showFind() }),
            Ui.Action(R.drawable.ic_desktop, "نسخة سطح المكتب", on = policy(host).desktop == true, onClick = then { toggleDesktop() }),
            Ui.Action(if (marked) R.drawable.ic_star_fill else R.drawable.ic_star, if (marked) "في الإشارات" else "إشارة مرجعية", on = marked,
                desc = if (marked) "إزالة من الإشارات المرجعية" else "إضافة إلى الإشارات المرجعية", onClick = then { toggleBookmark() }),
            Ui.Action(R.drawable.ic_save, "حفظ الصفحة", onClick = then { savePage() }),
            Ui.Action(R.drawable.ic_print, "طباعة / PDF", onClick = then { printPage() }),
            Ui.Action(R.drawable.ic_download, "التحميلات", onClick = then { showDownloads() }),
            Ui.Action(R.drawable.ic_history, "السجل", onClick = then { showHistory() }),
        ) else listOf(
            Ui.Action(R.drawable.ic_tab_new, "علامة جديدة", onClick = then { newTab(null, true, false) }),
            Ui.Action(R.drawable.ic_bookmarks, "الإشارات", onClick = then { showBookmarks() }),
            Ui.Action(R.drawable.ic_download, "التحميلات", onClick = then { showDownloads() }),
            Ui.Action(R.drawable.ic_history, "السجل", onClick = then { showHistory() }),
        ))
        Ui.Group(this, col, null).apply {
            if (web.canGoForward()) link("تقدّم") { dlg.dismiss(); historyGo(1) } // (also a swipe over the address)
            if (page) link("وضع القراءة") { dlg.dismiss(); openReader() }
            if (page) link("إعدادات هذا الموقع") { dlg.dismiss(); showSiteSettings() }
            if (page) link("الإشارات المرجعية", Bookmarks.load(this@showMenu).items.size.let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showBookmarks() }
            link("علامة خاصة جديدة") { dlg.dismiss(); newPrivateTab() }
            Resume.list(this@showMenu).size.let { n -> if (n > 0) link("أكمل المشاهدة", "$n") { dlg.dismiss(); showContinue() } }
            (savedDir.listFiles()?.size ?: 0).let { n -> if (n > 0) link("الصفحات المحفوظة", "$n") { dlg.dismiss(); showSaved() } }
            ActionLog.count().let { n -> if (n > 0) link("سجل المشاكل", "$n", Ui.RED) { dlg.dismiss(); showProblems() } }
            link("الوسيط (Proxy)", proxy.statusLabel()) { dlg.dismiss(); showProxy() } // also the indicator while it is on
            link("الإعدادات") { dlg.dismiss(); showSettings() }
        }
    }.show()
}

/** Print or save as PDF: Android's print screen («حفظ بتنسيق PDF» is one of its printers). */
internal fun MainActivity.printPage() {
    val url = web.url
    if (url == null || !isWebPage(url)) { snack("افتح صفحة أولاً"); return }
    val name = (web.title?.takeIf { it.isNotBlank() } ?: Uri.parse(url).host ?: "page").replace(Regex("[\\/:*?\"<>|\n]"), " ").trim().take(60)
    try {
        (getSystemService(Context.PRINT_SERVICE) as android.print.PrintManager).print(name, web.createPrintDocumentAdapter(name), android.print.PrintAttributes.Builder().build())
    } catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, "طباعة / PDF", ActionLog.describe(e)); snack("تعذّرت الطباعة") }
}

/* ======================= settings sheet ======================= */
internal fun MainActivity.showSettings() {
    Ui.sheet(this, "الإعدادات", full = true) { col, dlg ->
        fun set(k: String, v: Boolean) { prefs.edit().putBoolean(k, v).apply() }
        Ui.Group(this, col, "تحسين الفيديو والصور بالذكاء الاصطناعي", "يعمل على جهازك بدون إنترنت إضافي. الأفلام تُحسَّن في المشغّل الأصلي، والصفحة تحسّن صورها.").apply {
            toggle("تفعيل التحسين على كل المواقع", on("enabled")) { set("enabled", it); applyConfig() }
            toggle("رفع الدقة العصبي في المشغّل (Real-ESRGAN)", on("neural")) { set("neural", it); applyConfig() }
            toggle("HDR ديناميكي لكل مشهد في المشغّل (فكرة HDR10+)", on("tone")) { set("tone", it); applyConfig() }
            toggle("تحسين الصور", on("images")) { set("images", it); applyConfig() }
        }
        Ui.Group(this, col, "الدقة المستهدفة (للصور)").segmented(targetLabels, targets.indexOf(prefs.getInt("target", 0)).coerceAtLeast(0)) { i -> prefs.edit().putInt("target", targets[i]).apply(); applyConfig() }
        Ui.Group(this, col, "إزالة الضوضاء وتكسّر الضغط (في المشغّل)").segmented(denoiseLabels, denoise.indexOfFirst { it == prefs.getFloat("denoise", 0.35f) }.let { if (it < 0) 2 else it }) { i -> prefs.edit().putFloat("denoise", denoise[i]).apply(); applyConfig() }
        Ui.Group(this, col, "المشغّل", "المشغّل الأصلي يرفع الدقة على المعالج العصبي في جوالك، وفيه دائماً السرعة والقفل والنافذة المصغّرة والإيماءات.").apply {
            toggle("فتح الأفلام تلقائياً في المشغّل الأصلي", on("autoNative")) { set("autoNative", it); applyConfig() }
            toggle("أدوات إضافية فوق مشغّل الموقع (سرعة، قفل، إيماءات)", on("gestures")) { set("gestures", it); applyConfig() }
            toggle("سطوع أعلى في ملء الشاشة", on("brightness")) { set("brightness", it) }
            link("أكمل المشاهدة", "${Resume.list(this@showSettings).size}") { dlg.dismiss(); showContinue() }
        }
        MediaGlue.settings(this, col) // player mode (heat / battery), device profile, NPU pack
        Ui.Group(this, col, "توفير الباقة", "يختار المشغّل الأصلي 360p تلقائياً، فقط إذا أثبت قياس جوالك أنه يحسّن 360p بالذكاء الاصطناعي في الوقت الحقيقي" +
            (if (MediaGlue.realtime360(this)) " (جوالك يستطيع)." else ". لم يثبت ذلك بعد على هذا الجوال، فيبقى المشغّل على الجودة التلقائية.")).apply {
            toggle("توفير الباقة", on("dataSaver")) { set("dataSaver", it) }
        }
        Ui.Group(this, col, "الخصوصية والحماية", if (proxy.wanted) "الوسيط يعمل: التصفح الآمن من Google متوقف لأنه لا يمرّ عبر الوسيط، ومدير التنزيلات في أندرويد متوقف للسبب نفسه." +
            (proxy.appNote()?.let { " وكذلك قوائم الحظر والمشغّل الأصلي وحزم المعالج العصبي والبحث عن نسخة أحدث: $it." } ?: "") else null).apply {
            link("الوسيط (Proxy)", proxy.statusLabel()) { dlg.dismiss(); showProxy() }
            toggle("حظر الإعلانات والمتتبعات", on("adblock")) { set("adblock", it); adblockOn = it; registerScript() }
            toggle("منع النوافذ المنبثقة والتحويلات", on("popups")) { set("popups", it); registerScript() }
            toggle("إشعار عند حجب انتقال أو نافذة (مع زر «فتح»)", on("blockNotice")) { set("blockNotice", it) }
            toggle("حماية متقدمة: تصفح آمن، HTTPS، إزالة روابط التتبع", on("protect")) { set("protect", it); for (w in liveViews()) applySafeBrowsing(w) }
            toggle("حجب المحتوى غير اللائق", on("adult")) { set("adult", it); adultOn = it; if (it && adultHosts.isEmpty()) Thread { adultHosts = loadList("adulthosts.txt") }.start() }
            web.url?.takeIf { isWebPage(it) }?.let { Uri.parse(it).host }?.let { h ->
                link("إعدادات هذا الموقع", h.removePrefix("www.")) { dlg.dismiss(); showSiteSettings() }
            }
        }
        Ui.Group(this, col, "بياناتك", "التطبيق نفسه لا يرسل عنك أي شيء: لا إحصاءات ولا تقارير أعطال ولا معرّف للتطبيق. الحظر يعمل على جهازك بقوائم مدمجة.").apply {
            toggle("طلب «لا تبيعوا بياناتي» من المواقع (GPC)", on("gpc")) { set("gpc", it); registerScript() }
            toggle("إخفاء بصمة الجهاز عن المواقع", on("antiFp")) { set("antiFp", it); registerScript() }
            link("مسح عند الخروج", exitClearSummary()) { dlg.dismiss(); showExitClear() }
            val at = prefs.getLong("listsAt", 0)
            link("تحديث قوائم الحظر الآن", if (at > 0) java.text.SimpleDateFormat("d/M", java.util.Locale.US).format(java.util.Date(at)) else "${adHosts.size}") { updateLists(true) }
            action("مسح الكوكيز وبيانات المواقع الآن", Ui.RED) {
                Ui.Alert(this@showSettings)
                    .setTitle("مسح بيانات المواقع؟").setMessage("ستخرج من حساباتك في المواقع، وتُحذف الكوكيز والبيانات المخزنة. السجل يبقى.")
                    .setNegativeButton("إلغاء", null)
                    .setPositiveButton("مسح") { _, _ -> clearSiteData { Toast.makeText(this@showSettings, "تم مسح بيانات المواقع", Toast.LENGTH_SHORT).show() } }
                    .show()
            }
            link("تصدير بياناتك إلى ملف") { dlg.dismiss(); exportData() }
            link("استيراد بياناتك من ملف") { dlg.dismiss(); importData() }
            link("استيراد إشارات من متصفح آخر") { dlg.dismiss(); importBookmarks() }
        }
        Ui.Group(this, col, "محرك البحث", "محرّكا DuckDuckGo و Startpage لا يبنيان ملفاً عن عمليات بحثك.").segmented(engineLabels, engine()) { i -> prefs.edit().putInt("engine", i).apply() }
        Ui.Group(this, col, "بدون إنترنت").apply {
            link("حفظ هذه الصفحة") { dlg.dismiss(); savePage() }
            pageMedia().lastOrNull { !it.hls }?.let { m -> link("تحميل الفيديو الحالي") { dlg.dismiss(); download(m.url, web.settings.userAgentString, null, "video/mp4") } }
            link("التحميلات") { dlg.dismiss(); showDownloads() }
            link("الصفحات المحفوظة", "${savedDir.listFiles()?.size ?: 0}") { dlg.dismiss(); showSaved() }
        }
        Ui.Group(this, col, "حجم النص في المواقع").segmented(zoomLabels, zooms.indexOf(prefs.getInt("textZoom", 0)).coerceAtLeast(0)) { i ->
            prefs.edit().putInt("textZoom", zooms[i]).apply(); for (w in liveViews()) w.settings.textZoom = textZoomNow()
        }
        Ui.Group(this, col, "عام").apply {
            link("المتصفح الافتراضي", if (isDefaultBrowser()) "AI Browser" else "متصفح آخر") { dlg.dismiss(); askDefaultBrowser() }
            toggle("الزجاج السائل: الصفحة تنكسر خلف أزرار المتصفح", on("liveGlass")) { set("liveGlass", it); updateGlass() }
            toggle("الوضع الداكن لكل المواقع", on("dark")) { set("dark", it); applyDark(); web.reload() }
            toggle("إخفاء نوافذ الكوكيز", on("cookies")) { set("cookies", it); registerScript(); web.reload() }
            toggle("لا تشغّل الفيديو تلقائياً (توفير البيانات)", on("noAutoplay")) { set("noAutoplay", it); for (w in liveViews()) w.settings.mediaPlaybackRequiresUserGesture = it }
            link("الإشارات المرجعية", Bookmarks.load(this@showSettings).items.size.let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showBookmarks() }
            link("السجل") { dlg.dismiss(); showHistory() }
        }
        Ui.Group(this, col, "التشخيص", "كل ما هنا محفوظ على جوالك فقط، وأنت من يقرر نسخه أو مشاركته.").apply {
            link("مشاركة تقرير الهاتف") { dlg.dismiss(); sharePhoneReport() }
            link("سجل المشاكل", ActionLog.count().let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showProblems() }
            link("سجل الأخطاء (للنسخ)") { dlg.dismiss(); showLog() }
            link("اختبار الذكاء الاصطناعي") { dlg.dismiss(); openSelfTest() }
            link("فحص تسريب WebRTC") { dlg.dismiss(); newTab(RTCLEAK_URL, true, false) }
            link("قياس جسر الإطارات (تجريبي)") { dlg.dismiss(); startFrameBridge(null) }
        }
        Ui.Group(this, col, "حول").apply {
            val version = try { packageManager.getPackageInfo(packageName, 0).versionName ?: "" } catch (e: Exception) { "" }
            link("AI Browser", version) { dlg.dismiss(); showWelcome() }
            // which build is on the phone (run number, channel, commit): a tap copies it, to paste into a report
            link("البناء", buildLine()) {
                (getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
                    .setPrimaryClip(android.content.ClipData.newPlainText("AI Browser build", "AI Browser $version (${buildTag()})"))
                snack("نُسخ رقم البناء", over = dlg)
            }
            link("تراخيص المصادر المفتوحة") { dlg.dismiss(); newTab(Licenses.URL, true, false) }
            // the phone download only (UpdateCheck.kt): one request a day to GitHub, nothing about you in it
            if (UpdateCheck.eligible()) {
                newerRun().takeIf { it > 0 }?.let { n -> link("نسخة أحدث متاحة", "البناء $n") { dlg.dismiss(); openUpdatePage() } }
                toggle("البحث عن نسخة أحدث مرة في اليوم", on("updateCheck")) { set("updateCheck", it) }
            }
        }
    }.show()
}

/** Dark mode for every site: sites with their own dark style use it, white sites are darkened by WebView. */
internal fun MainActivity.applyDark() { for (w in liveViews()) applySite(w, tabHost(w)) } // a site's own dark switch still wins

/** Google Safe Browsing (a warning page before known phishing / malware sites) is part of "advanced protection": it was
 *  switched on for every page whatever that switch said. With a proxy wanted it is off: its lookups go out from Google Play
 *  services, outside the proxy (the settings sheet says so). */
internal fun MainActivity.applySafeBrowsing(w: WebView) {
    if (WebViewFeature.isFeatureSupported(WebViewFeature.SAFE_BROWSING_ENABLE)) WebSettingsCompat.setSafeBrowsingEnabled(w.settings, on("protect") && !proxy.wanted)
}

internal fun MainActivity.savePage() {
    val url = web.url
    if (url == null || !isWebPage(url)) {
        ActionLog.problem(ActionLog.Kind.NOOP, "حفظ هذه الصفحة", "لا توجد صفحة ويب مفتوحة للحفظ (${url?.substringBefore(':') ?: "فارغة"})")
        snack("لا توجد صفحة لحفظها"); return
    }
    val name = (web.title ?: Uri.parse(url).host ?: "page").replace(Regex("[\\/:*?\"<>|\n]"), " ").trim().take(60) + "_" + System.currentTimeMillis() + ".mht"
    web.saveWebArchive(java.io.File(savedDir, name).absolutePath, false) { path ->
        if (path == null) ActionLog.problem(ActionLog.Kind.FAIL, "حفظ هذه الصفحة", "WebView لم يحفظ الصفحة\n${Uri.parse(url).host}")
        if (path != null) snack("حُفظت الصفحة، تفتحها بدون إنترنت", "عرض") { showSaved() } else snack("تعذّر حفظ الصفحة")
    }
}

internal fun MainActivity.showSaved() {
    var sheet: Ui.Sheet? = null
    sheet = Ui.sheet(this, "الصفحات المحفوظة") { col, dlg ->
        val files = savedDir.listFiles()?.sortedByDescending { it.lastModified() } ?: emptyList()
        if (files.isEmpty()) { Ui.empty(this, col, "احفظ أي صفحة من ✨ ← حفظ الصفحة، وتفتحها بعدها بدون إنترنت."); return@sheet }
        val g = Ui.Group(this, col, null, "اضغط مطولاً للحذف.")
        val when_ = java.text.SimpleDateFormat("d MMMM", java.util.Locale.forLanguageTag("ar-u-nu-latn")) // Arabic month names, same digits as the times
        for (f in files) {
            val title = f.name.substringBeforeLast('_')
            g.entry(title, "", when_.format(java.util.Date(f.lastModified()))) {
                dlg.dismiss()
                openAddress(Uri.fromFile(f).toString()) // (file access for this page only: fileAccessFor)
            }.setOnLongClickListener { ActionLog.run("حذف صفحة محفوظة") { if (!f.delete()) ActionLog.problem(ActionLog.Kind.FAIL, "حذف صفحة محفوظة", "تعذّر حذف الملف ${f.name}"); sheet?.refresh() }; true } // long press = delete
        }
    }
    sheet.show()
}

/** A file inside the app's own saved-pages folder (its real path: no "..", no link out of it); nothing else is a saved page. */
internal fun MainActivity.isSavedPage(url: String?): Boolean {
    if (url == null || !url.startsWith("file:", true)) return false
    val u = Uri.parse(url)
    if (!u.authority.isNullOrEmpty()) return false
    val path = u.path ?: return false
    return try { java.io.File(path).canonicalPath.startsWith(savedDir.canonicalPath + java.io.File.separator) } catch (e: Exception) { false }
}

/** WebView may read files only while [w] shows a saved page, set before every load that does not ask shouldOverrideUrlLoading
 *  (back and forward, a tab or session put back) and again when each page starts (PageClient). */
internal fun MainActivity.fileAccessFor(w: WebView, url: String?) { w.settings.allowFileAccess = isSavedPage(url) }

/** An address to load again in the page on screen: a saved page opens as a file, a web page as ever. Any other (a file elsewhere,
 *  blob:, data:, about:) can not be opened again and is not something to search for: the start page. */
internal fun MainActivity.openAddress(url: String) {
    fileAccessFor(web, url)
    when {
        isSavedPage(url) -> web.loadUrl(url)
        url.startsWith("http://", true) || url.startsWith("https://", true) -> go(url)
        else -> go(StartPage.URL)
    }
}

/* ======================= continue watching ======================= */
internal fun MainActivity.showContinue() {
    Ui.sheet(this, "أكمل المشاهدة") { col, dlg ->
        val items = Resume.list(this)
        if (items.isEmpty()) { Ui.empty(this, col, "الأفلام التي لم تكملها تظهر هنا، في مشغّل الموقع أو في المشغّل الأصلي."); return@sheet }
        val g = Ui.Group(this, col, null, "افتح الفيلم وسيكمل من حيث توقفت.")
        for (it in items) {
            val left = (it.durMs - it.posMs) / 60000
            val host = (Uri.parse(it.page).host ?: "").removePrefix("www.")
            // the site's own player is put back at that spot once the page has loaded (the native player reads it itself)
            g.entry(it.title.ifBlank { host.ifEmpty { it.page } }, host, "باقي $left د") { dlg.dismiss(); pendingSeek = it.page to it.posMs / 1000.0; load(it.page) }
        }
    }.show()
}
