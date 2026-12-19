import android.app.Activity
import android.app.Dialog
import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import android.view.ViewGroup
import android.webkit.WebView
import android.widget.CompoundButton
import android.widget.EditText
import android.widget.SeekBar
import android.widget.Switch
import android.widget.TextView
import com.aib.browser.MainActivity
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Accessibility (plan 4): every control on every screen has a name TalkBack can read. That is its own description or text
 * (a field: its hint), or the texts of the row it is, as TalkBack reads a row. A name of symbols only (✕, ⋮, ✨) is no name.
 * A control hidden from TalkBack is allowed only inside a control that does the same thing (the switch of a settings row).
 * The screens: the page and its bars, editing the address, find in page, every sheet, and every sheet the settings open.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class A11yTest {
    private val app get() = RuntimeEnvironment.getApplication()

    @Before fun seed() {
        val now = System.currentTimeMillis()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
        val h = org.json.JSONArray()
        listOf("https://en.wikipedia.org/wiki/Video_super-resolution" to "Video super-resolution - Wikipedia", "https://www.youtube.com/watch?v=abc" to "مراجعة",
            "https://www.google.com/search?q=x" to "", "https://github.com/" to "GitHub")
            .forEachIndexed { i, (u, t) -> h.put(org.json.JSONObject().put("u", u).put("t", t).put("d", now - i * 3_600_000L)) }
        File(app.filesDir, "history.json").writeText(h.toString())
        // page pictures: the history sheet shows them as a grid of cards
        val td = File(app.filesDir, "thumbs").apply { mkdirs() }
        for (u in listOf("https://en.wikipedia.org/wiki/Video_super-resolution", "https://github.com/")) {
            val b = Bitmap.createBitmap(90, 108, Bitmap.Config.ARGB_8888); Canvas(b).drawColor(0xFF808080.toInt())
            val md = java.security.MessageDigest.getInstance("MD5").digest(u.toByteArray()).joinToString("") { "%02x".format(it) }
            File(td, "$md.jpg").outputStream().use { b.compress(Bitmap.CompressFormat.JPEG, 80, it) }
        }
        com.aib.browser.Resume.save(app, "https://example.com/movie1", "فيلم", 40 * 60_000L, 120 * 60_000L)
        File(app.filesDir, "saved").mkdirs(); File(app.filesDir, "saved/مقالة_1700000000000.mht").writeText("x")
        File(app.filesDir, "tabs.json").writeText("""{"cur":0,"tabs":[{"id":1,"u":"https://en.wikipedia.org/wiki/Video_super-resolution","t":"Video","d":$now},""" +
            """{"id":2,"u":"https://github.com/","t":"GitHub","d":${now - 1000}}]}""")
        com.aib.browser.Bookmarks.save(app, com.aib.browser.BookmarkList().add("https://github.com/", "GitHub", now - 3000)
            .add("https://ar.wikipedia.org/wiki/x", "ويكيبيديا", now - 2000, "قراءة"))
        // in memory only: ActionLog.init here would keep this test's folder for every later test (see AibAppStub)
        com.aib.browser.ActionLog.problem(com.aib.browser.ActionLog.Kind.FAIL, "تحميل الفيديو الحالي", "SecurityException: x")
        val dm = app.getSystemService(android.app.DownloadManager::class.java)
        dm.enqueue(android.app.DownloadManager.Request(android.net.Uri.parse("https://example.com/movie.mp4")).setTitle("movie.mp4"))
    }

    @After fun forget() = com.aib.browser.ActionLog.clear()

    // ---- what TalkBack reads ----

    private fun hidden(v: View): Boolean {
        if (v.importantForAccessibility == View.IMPORTANT_FOR_ACCESSIBILITY_NO) return true
        var p: View? = v
        while (p != null) { if (p.importantForAccessibility == View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS) return true; p = p.parent as? View }
        return false
    }
    private fun insideControl(v: View): Boolean { var p = v.parent as? View; while (p != null) { if (p.isClickable && !hidden(p)) return true; p = p.parent as? View }; return false }
    private fun isControl(v: View) = v.isClickable || v.isLongClickable || v is EditText || v is SeekBar || v is CompoundButton

    /** texts of a row's children that are not controls themselves (TalkBack joins them into the row's name) */
    private fun inner(g: ViewGroup): List<String> = (0 until g.childCount).map { g.getChildAt(it) }
        .filter { it.visibility == View.VISIBLE && !isControl(it) && it.importantForAccessibility != View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS }
        .flatMap { c ->
            val own = if (c.importantForAccessibility == View.IMPORTANT_FOR_ACCESSIBILITY_NO) null
                else c.contentDescription?.toString()?.takeIf { it.isNotBlank() } ?: (c as? TextView)?.text?.toString()?.takeIf { it.isNotBlank() }
            if (own != null) listOf(own) else if (c is ViewGroup) inner(c) else emptyList()
        }

    private fun name(v: View): String? {
        val info = v.createAccessibilityNodeInfo()
        listOfNotNull(info.contentDescription, info.text, (v as? TextView)?.hint).map { it.toString() }.firstOrNull { it.isNotBlank() }?.let { return it }
        return (v as? ViewGroup)?.let { inner(it).joinToString(" ") }?.takeIf { it.isNotBlank() }
    }

    private fun describe(v: View): String {
        val id = if (v.id != View.NO_ID) try { v.resources.getResourceEntryName(v.id) } catch (e: Exception) { "#${v.id}" } else ""
        val t = (v as? TextView)?.text?.toString()?.take(20) ?: ""
        return "${v.javaClass.simpleName}${if (id.isNotEmpty()) " $id" else ""}${if (t.isNotEmpty()) " \"$t\"" else ""} under ${(v.parent as? View)?.javaClass?.simpleName}"
    }

    /** controls checked on each screen: a screen with none was not looked at (not shown, or not laid out) */
    private val checked = LinkedHashMap<String, Int>()

    /** every control in [root] that TalkBack cannot name (or cannot reach) */
    private fun problems(root: View, screen: String): List<String> {
        val out = ArrayList<String>()
        checked.putIfAbsent(screen, 0)
        fun walk(v: View) {
            if (!v.isShown || v is WebView) return
            if (isControl(v)) {
                checked[screen] = (checked[screen] ?: 0) + 1
                val n = name(v)
                when {
                    hidden(v) -> if (!insideControl(v)) out.add("$screen: ${describe(v)} is hidden from TalkBack and nothing around it does the same")
                    n == null -> out.add("$screen: ${describe(v)} has no name")
                    n.none { it.isLetterOrDigit() } -> out.add("$screen: ${describe(v)} is called only \"$n\"")
                }
            }
            if (v is ViewGroup) for (i in 0 until v.childCount) walk(v.getChildAt(i))
        }
        walk(root)
        return out
    }

    private fun idle() { ShadowLooper.idleMainLooper(500, TimeUnit.MILLISECONDS) }
    private fun latest(): Dialog? = ShadowDialog.getLatestDialog()?.takeIf { it.isShowing }
    private fun closeAll() { for (d in ShadowDialog.getShownDialogs()) if (d.isShowing) d.dismiss(); idle() }

    /** opens a sheet, checks it, closes it; returns its problems */
    private fun sheet(a: Activity, screen: String, open: () -> Unit): List<String> {
        open(); idle()
        val d = latest() ?: return listOf("$screen: did not open")
        return problems(d.window!!.decorView, screen).also { closeAll() }
    }

    @Test fun everyControlHasANameTalkBackCanRead() {
        val a = App.start(scripts = true).get()
        val found = ArrayList<String>()
        App.call(a, "load", "https://en.wikipedia.org/wiki/Video_super-resolution", App.web(a), true)
        App.call(a, "showAddress", "https://en.wikipedia.org/wiki/Video_super-resolution")
        found += problems(a.window.decorView, "page")
        App.call(a, "startEdit"); (App.get<EditText>(a, "urlEdit")).setText("wiki"); idle()
        found += problems(a.window.decorView, "editing the address"); App.call(a, "endEdit")
        App.call(a, "showFind"); idle(); found += problems(a.window.decorView, "find in page"); App.call(a, "hideFind")
        val noop: () -> Unit = { }
        App.call(a, "snack", "حُفظت الصفحة", "عرض", null, noop); idle(); found += problems(a.window.decorView, "snackbar")
        val decide: (Int) -> Unit = { }
        for ((screen, open) in listOf<Pair<String, () -> Unit>>(
            "menu" to { App.call(a, "showMenu") }, "history" to { App.call(a, "showHistory"); Thread.sleep(500) },
            "downloads" to { App.call(a, "showDownloads") }, "saved pages" to { App.call(a, "showSaved") },
            "continue watching" to { App.call(a, "showContinue") }, "tech log" to { App.call(a, "showLog") },
            "problems" to { App.call(a, "showProblems") }, "tabs" to { App.call(a, "showTabs"); Thread.sleep(500) },
            "bookmarks" to { App.call(a, "showBookmarks") }, "bookmark folder" to { App.call(a, "showBookmarkFolder", "قراءة") },
            "site settings" to { App.call(a, "showSiteSettings") },
            "permission" to { App.call(a, "showPermissionPrompt", "meet.google.com", "الكاميرا", true, decide) },
            "permission, private tab" to { App.call(a, "showPermissionPrompt", "meet.google.com", "الكاميرا", false, decide) },
            "link menu" to { App.call(a, "showLinkMenu", "https://www.youtube.com/watch?v=abc") },
            "welcome" to { App.call(a, "showWelcome") }, "proxy" to { App.call(a, "showProxy") },
            "no private tabs" to { App.call(a, "noPrivateTabs") }, "settings" to { App.call(a, "showSettings") })) found += sheet(a, screen, open)
        // the start page has its own ✨ menu
        App.call(a, "load", com.aib.browser.StartPage.URL, App.web(a), true); App.call(a, "showAddress", com.aib.browser.StartPage.URL)
        found += sheet(a, "menu on the start page") { App.call(a, "showMenu") }
        println("A11Y controls $checked")
        assertTrue("screens without a control: $checked", checked.size == 23 && checked.values.all { it > 0 })
        assertTrue(found.distinct().joinToString("\n"), found.isEmpty())
    }

    /** every row of the settings that opens something (not a switch): what it opens is checked too */
    @Test fun everySheetTheSettingsOpenHasNamedControls() {
        val a = App.start(scripts = true).get()
        App.call(a, "showAddress", "https://en.wikipedia.org/wiki/Video_super-resolution")
        fun rows(): List<View> {
            App.call(a, "showSettings"); idle()
            val root = latest()!!.window!!.decorView
            val all = ArrayList<View>()
            fun walk(v: View) { if (v.isClickable && v is ViewGroup && (0 until v.childCount).none { v.getChildAt(it) is Switch }) all.add(v); if (v is ViewGroup) for (i in 0 until v.childCount) walk(v.getChildAt(i)) }
            walk(root); return all
        }
        val count = rows().size; closeAll()
        assertTrue("settings rows: $count", count >= 10)
        val found = ArrayList<String>(); var opened = 0
        for (i in 0 until count) {
            val r = rows()[i]
            val title = name(r) ?: "row $i"
            val settings = latest()
            r.performClick(); idle()
            val d = latest()
            if (d != null && d !== settings) { opened++; found += problems(d.window!!.decorView, "settings > $title") }
            closeAll()
            if (a.isFinishing) break
        }
        println("A11Y settings rows $count, sheets opened $opened, controls $checked")
        assertTrue("no sheet opened from the settings", opened > 0)
        assertTrue(found.distinct().joinToString("\n"), found.isEmpty())
    }
}
