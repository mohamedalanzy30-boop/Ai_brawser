import android.app.Activity
import android.app.Dialog
import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import com.aib.browser.MainActivity
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

@RunWith(org.robolectric.RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(shadows = [ShadowAppImageView::class], sdk = [34], qualifiers = "w412dp-h892dp-port-xxhdpi", manifest = "../../android/app/src/main/AndroidManifest.xml")
class Shots {
    private val out = File(System.getProperty("shots")).apply { mkdirs() }
    private val tag = System.getenv("TAG") ?: "after"

    private fun call(a: Activity, name: String, vararg args: Any?) {
        val m = a.javaClass.declaredMethods.first { it.name == name && it.parameterCount == args.size }
        m.isAccessible = true; m.invoke(a, *args)
        ShadowLooper.idleMainLooper()
    }

    private fun render(v: View, w: Int, h: Int): Bitmap {
        v.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY))
        v.layout(0, 0, w, h)
        val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        v.draw(Canvas(b)); return b
    }

    private fun save(b: Bitmap, name: String) {
        File(out, "${tag}_$name.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
        println("SHOT ${tag}_$name")
    }

    private fun shot(a: Activity, name: String, dlg: Dialog? = null) {
        val dm = a.resources.displayMetrics
        val w = dm.widthPixels; val h = dm.heightPixels
        val base = render(a.window.decorView, w, h)
        if (dlg != null) {
            val c = Canvas(base)
            c.drawColor((0.45f * 255).toInt() shl 24)
            val lp = dlg.window!!.attributes
            val dv = dlg.window!!.decorView
            val dh = if (lp.height > 0) lp.height else { dv.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.AT_MOST)); dv.measuredHeight }
            val d = render(dv, w, dh)
            c.drawBitmap(d, 0f, (h - dh).toFloat(), null)
        }
        save(base, name)
    }

    private fun seed() {
        val app = RuntimeEnvironment.getApplication()
        if (System.getenv("SEED") == null) return
        val now = System.currentTimeMillis()
        val h = org.json.JSONArray()
        listOf("https://en.wikipedia.org/wiki/Video_super-resolution" to "Video super-resolution - Wikipedia",
               "https://www.youtube.com/watch?v=abc" to "مراجعة جالكسي S25 الترا: هل يستحق الترقية؟ تجربة كاملة بعد شهر من الاستخدام اليومي",
               "https://www.google.com/search?q=x" to "", "https://github.com/" to "GitHub").forEachIndexed { i, (u, t) -> h.put(org.json.JSONObject().put("u", u).put("t", t).put("d", now - i * 3_600_000L)) }
        // what the phone showed (2026-11-30): the same search saved many times a minute apart, plus older days
        for (i in 0 until 6) h.put(org.json.JSONObject().put("u", "https://www.google.com/search?q=youtube&ei=$i").put("t", "youtube - بحث Google").put("d", now - 60_000L * i))
        h.put(org.json.JSONObject().put("u", "https://m.youtube.com/").put("t", "YouTube").put("d", now - 26 * 3_600_000L))
        h.put(org.json.JSONObject().put("u", "https://ar.wikipedia.org/wiki/x").put("t", "تحسين دقة الفيديو - ويكيبيديا").put("d", now - 75 * 3_600_000L))
        java.io.File(app.filesDir, "history.json").writeText(h.toString())
        // page thumbnails (the history grid): coloured stand-ins with stripes, as the phone's screen copies would be
        val td = java.io.File(app.filesDir, "thumbs").apply { mkdirs() }
        listOf("https://en.wikipedia.org/wiki/Video_super-resolution" to 0xFFF2F2F2.toInt(), "https://www.youtube.com/watch?v=abc" to 0xFF0F0F0F.toInt(), "https://github.com/" to 0xFF0D1117.toInt()).forEach { (u, bg) ->
            val b = Bitmap.createBitmap(360, 432, Bitmap.Config.ARGB_8888); val c = Canvas(b); c.drawColor(bg)
            val p = android.graphics.Paint().apply { color = if (bg == 0xFFF2F2F2.toInt()) 0xFF9AA0A6.toInt() else 0xFF5F6368.toInt() }
            for (y in 0 until 12) c.drawRect(24f, 40f + y * 32, 24f + (200 + (y * 53) % 110), 52f + y * 32, p)
            p.color = 0xFFE53935.toInt(); if (u.contains("youtube")) c.drawRect(0f, 60f, 360f, 262f, p)
            val md = java.security.MessageDigest.getInstance("MD5").digest(u.toByteArray()).joinToString("") { "%02x".format(it) }
            java.io.File(td, "$md.jpg").outputStream().use { b.compress(Bitmap.CompressFormat.JPEG, 80, it) }
        }
        com.aib.browser.Resume.save(app, "https://example.com/movie1", "فيلم الرحلة الطويلة", 40 * 60_000L, 120 * 60_000L)
        com.aib.browser.Resume.save(app, "https://example.com/ep2", "", 10 * 60_000L, 45 * 60_000L)
        java.io.File(app.filesDir, "saved").mkdirs(); java.io.File(app.filesDir, "saved/مقالة محفوظة عن رفع الدقة_1700000000000.mht").writeText("x")
        // tabs (the page on screen + three sleeping ones, one never opened) and bookmarks
        java.io.File(app.filesDir, "tabs.json").writeText("""{"cur":0,"tabs":[""" +
            """{"id":1,"u":"https://en.wikipedia.org/wiki/Video_super-resolution","t":"Video super-resolution - Wikipedia","d":$now},""" +
            """{"id":2,"u":"https://www.youtube.com/watch?v=abc","t":"مراجعة جالكسي S25 الترا: هل يستحق الترقية؟","d":${now - 1000}},""" +
            """{"id":3,"u":"https://github.com/","t":"GitHub","d":${now - 2000}},{"id":4,"u":"https://ar.wikipedia.org/wiki/x","t":"","d":${now - 3000}}]}""")
        com.aib.browser.Bookmarks.save(app, com.aib.browser.BookmarkList()
            .add("https://github.com/", "GitHub", now - 3000).add("https://ar.wikipedia.org/wiki/x", "تحسين دقة الفيديو - ويكيبيديا", now - 2000)
            .add("https://en.wikipedia.org/wiki/Video_super-resolution", "Video super-resolution - Wikipedia", now - 1000))
        com.aib.browser.ActionLog.init(app)
        if (com.aib.browser.ActionLog.count() == 0) {
            val K = com.aib.browser.ActionLog.Kind::class.java.enumConstants
            fun k(n: String) = K.first { it.name == n }
            com.aib.browser.ActionLog.problem(k("FALLBACK"), "رفع الدقة بالمعالج العصبي", "المعالج العصبي أبطأ من الفيلم، انتقل لحجم أصغر أو كرت الشاشة\n[player] SR 854x480 too slow (51ms > 41ms)")
            com.aib.browser.ActionLog.problem(k("NOOP"), "حفظ هذه الصفحة", "لا توجد صفحة ويب مفتوحة للحفظ (about)")
            com.aib.browser.ActionLog.problem(k("FAIL"), "تحميل الفيديو الحالي", "SecurityException: Unsupported path /storage/emulated/0/Download/movie.mp4\n  at MainActivity.download (MainActivity.kt:712)")
            com.aib.browser.ActionLog.problem(k("FAIL"), "تحميل الفيديو الحالي", "SecurityException: Unsupported path /storage/emulated/0/Download/movie.mp4\n  at MainActivity.download (MainActivity.kt:712)")
            com.aib.browser.ActionLog.problem(k("ERROR"), "إخفاء نوافذ الكوكيز", "IllegalStateException: WebView was destroyed\n  at MainActivity.registerScript (MainActivity.kt:290)\n  at MainActivity.showSettings (MainActivity.kt:795)")
            com.aib.browser.ActionLog.problem(k("SLOW"), "فتح العنوان", "الصفحة لم تكتمل خلال 45 ثانية (62%)\nexample.com")
        }
    }
    private fun run(lang: String) {
        seed()
        if (lang == "ar") RuntimeEnvironment.setQualifiers("+ar-rSA-ldrtl")
        val ctl = Robolectric.buildActivity(MainActivity::class.java)
        ctl.get().setTheme(android.R.style.Theme_DeviceDefault_NoActionBar)
        ctl.get().applicationInfo.flags = ctl.get().applicationInfo.flags or android.content.pm.ApplicationInfo.FLAG_SUPPORTS_RTL
        ctl.setup()
        println("LAYOUTDIR $lang " + ctl.get().resources.configuration.layoutDirection)
        val a = ctl.get()
        // WebView draws nothing here: PAGE_BG=<png> paints a stand-in page behind the bars (shows how glass sits on content)
        System.getenv("PAGE_BG")?.let { path ->
            fun field(n: String) = a.javaClass.getDeclaredField(n).let { it.isAccessible = true; it.get(a) as View }
            field("web").setBackgroundColor(0)
            field("refresher").background = android.graphics.drawable.BitmapDrawable(a.resources, android.graphics.BitmapFactory.decodeFile(path))
        }
        call(a, "showAddress", "https://en.wikipedia.org/wiki/Video_super-resolution")
        shot(a, "${lang}_01_page")
        call(a, "startEdit")
        shot(a, "${lang}_02_edit")
        call(a, "endEdit")
        if (a.javaClass.declaredMethods.any { it.name == "setBarCollapsed" }) {
            call(a, "setBarCollapsed", true); org.robolectric.shadows.ShadowLooper.idleMainLooper(1, java.util.concurrent.TimeUnit.SECONDS)
            shot(a, "${lang}_02b_collapsed")
            call(a, "setBarCollapsed", false); org.robolectric.shadows.ShadowLooper.idleMainLooper(1, java.util.concurrent.TimeUnit.SECONDS)
        }
        for ((i, s) in listOf("showSettings", "showHistory", "showDownloads", "showSaved", "showContinue", "showLog").withIndex()) {
            call(a, s)
            if (s == "showHistory") { Thread.sleep(800); ShadowLooper.idleMainLooper() } // thumbnails decode off the main thread
            val d = ShadowDialog.getLatestDialog()
            shot(a, "${lang}_0${i + 3}_$s", d)
            // the whole sheet content, unclipped (to read every row)
            val sv = findScroll(d.window!!.decorView)
            if (sv != null) { val col = sv.getChildAt(0); val w = a.resources.displayMetrics.widthPixels - sv.paddingLeft
                col.measure(View.MeasureSpec.makeMeasureSpec(sv.width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED))
                val full = Bitmap.createBitmap(sv.width.coerceAtLeast(1), col.measuredHeight.coerceAtLeast(1), Bitmap.Config.ARGB_8888)
                col.layout(0, 0, col.measuredWidth, col.measuredHeight); val c = Canvas(full); c.drawColor(0xFF1C1C1E.toInt()); col.draw(c)
                save(full, "${lang}_0${i + 3}_${s}_full") }
            d.dismiss(); ShadowLooper.idleMainLooper()
        }
        // phase 5: tabs, bookmarks, site settings, permission prompt, long press on a link
        val web = a.javaClass.getDeclaredField("web").let { it.isAccessible = true; it.get(a) as android.webkit.WebView }
        call(a, "load", "https://en.wikipedia.org/wiki/Video_super-resolution", web, true)
        call(a, "showAddress", "https://en.wikipedia.org/wiki/Video_super-resolution")
        shot(a, "${lang}_11_page_tabs")
        val cb: (Int) -> Unit = { }
        val five = listOf<Pair<String, () -> Unit>>(
            "showTabs" to { call(a, "showTabs"); Thread.sleep(800); ShadowLooper.idleMainLooper() },
            "showBookmarks" to { call(a, "showBookmarks") },
            "showSiteSettings" to { call(a, "showSiteSettings") },
            "showPermissionPrompt" to { call(a, "showPermissionPrompt", "meet.google.com", "الكاميرا والميكروفون", cb) },
            "showLinkMenu" to { call(a, "showLinkMenu", "https://www.youtube.com/watch?v=abc") })
        for ((i, p) in five.withIndex()) {
            p.second()
            val d = ShadowDialog.getLatestDialog()
            shot(a, "${lang}_${12 + i}_${p.first}", d)
            d.dismiss(); ShadowLooper.idleMainLooper()
        }
        call(a, "showProblems")
        ShadowDialog.getLatestDialog().let { d -> shot(a, "${lang}_10_showProblems", d); d.dismiss(); ShadowLooper.idleMainLooper() }
        ux(a, lang, web)
    }

    /** 2026-12: ✨ menu, address suggestions, find in page, welcome, snackbar; the start / error pages go to HTML files for Chromium. */
    private fun ux(a: Activity, lang: String, web: android.webkit.WebView) {
        fun field(n: String) = a.javaClass.getDeclaredField(n).let { it.isAccessible = true; it.get(a) }
        fun sheet(name: String, open: () -> Unit) { open(); val d = ShadowDialog.getLatestDialog(); shot(a, "${lang}_$name", d); d.dismiss(); ShadowLooper.idleMainLooper() }
        sheet("20_menu_page") { call(a, "showMenu") }
        call(a, "startEdit"); shot(a, "${lang}_21_edit_page_row")
        (field("urlEdit") as android.widget.EditText).setText("wiki"); ShadowLooper.idleMainLooper()
        shot(a, "${lang}_22_suggest"); call(a, "endEdit")
        call(a, "showFind"); ShadowLooper.idleMainLooper(1, java.util.concurrent.TimeUnit.SECONDS); shot(a, "${lang}_23_find"); call(a, "hideFind")
        sheet("24_welcome") { call(a, "showWelcome") }
        val noop: () -> Unit = { }
        call(a, "snack", "حُفظت الصفحة، تفتحها بدون إنترنت", "عرض", null, noop)
        ShadowLooper.idleMainLooper(400, java.util.concurrent.TimeUnit.MILLISECONDS); shot(a, "${lang}_25_snack")
        call(a, "load", com.aib.browser.StartPage.URL, web, true); call(a, "showAddress", com.aib.browser.StartPage.URL)
        shot(a, "${lang}_26_start_bar")
        sheet("27_menu_start") { call(a, "showMenu") }
        if (lang == "ar") {
            File(out, "start.html").writeText(com.aib.browser.StartPage.html(a, com.aib.browser.History(a.filesDir) { }, 18_432L, "DuckDuckGo"))
            val (t, d) = com.aib.browser.ErrorPage.reason(android.webkit.WebViewClient.ERROR_HOST_LOOKUP, true)
            File(out, "error.html").writeText(com.aib.browser.ErrorPage.html("https://example.invalid/page", t, d, "net::ERR_NAME_NOT_RESOLVED (-2)"))
            File(out, "thumbs").mkdirs(); a.filesDir.resolve("thumbs").listFiles()?.forEach { it.copyTo(File(out, "thumbs/${it.name}"), overwrite = true) }
        }
    }
    private fun findScroll(v: View): android.widget.ScrollView? {
        if (v is android.widget.ScrollView) return v
        if (v is android.view.ViewGroup) for (i in 0 until v.childCount) findScroll(v.getChildAt(i))?.let { return it }
        return null
    }

    @Test fun en() = run("en")
    @Test fun ar() = run("ar")
}
