import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.widget.Switch
import android.widget.TextView
import com.aib.browser.EXIT_CLEARS
import com.aib.browser.History
import com.aib.browser.MainActivity
import com.aib.browser.Resume
import com.aib.browser.TabManager
import com.aib.browser.newTab
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * «مسح عند الخروج» (plan 5.7): site data, history, tabs and «أكمل المشاهدة», each its own switch. Cleared when the browser is
 * left (Back from its first page) or, when it was closed another way (swiped away, stopped in the background), at the next
 * start before anything loads. Going to another app and back clears nothing.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class ExitClearTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)
    private val cookies get() = CookieManager.getInstance()

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
        prefs.edit().clear().putBoolean("welcomed", true).putString("webViewWarned", "?").commit() // (no start notes in the way)
        app.getSharedPreferences("resume", 0).edit().clear().commit()
        History(app.filesDir) { }.clear()
        cookies.removeAllCookies(null)
    }
    @After fun done() = fresh()

    private fun choose(vararg keys: String) { val e = prefs.edit(); for (k in EXIT_CLEARS) e.putBoolean(k, k in keys); e.commit() }

    /** a browser in use: three tabs, two pages in the history, a film to continue, a cookie */
    private fun used(): ActivityController<MainActivity> {
        val c = App.start(); val a = c.get(); App.listsLoaded(a)
        a.newTab("https://one.example/", true, false); a.newTab("https://two.example/", true, false); ShadowLooper.idleMainLooper()
        a.hist.record("https://one.example/", "One") { false }; a.hist.record("https://two.example/", "Two") { false }
        Resume.save(a, "https://films.example/watch/1", "Film", 600_000, 3_600_000)
        cookies.setCookie("https://one.example", "k=v")
        assertEquals(3, tabs(a)); assertEquals(2, a.hist.size()); assertEquals(1, Resume.list(a).size); assertNotNull(cookies.getCookie("https://one.example"))
        return c
    }
    private fun tabs(a: MainActivity) = App.get<TabManager>(a, "tabs").list.size
    /** what is left, in the order of [EXIT_CLEARS]: cookies, history, tabs, films */
    private fun left(a: MainActivity) = listOf(cookies.getCookie("https://one.example") != null, a.hist.size() > 0, tabs(a) > 1, Resume.list(a).isNotEmpty())
    private fun leave(a: MainActivity) { App.call(a, "leaveApp", true); ShadowLooper.idleMainLooper() }

    @Test fun leavingClearsWhatWasChosenAndNothingElse() {
        // each switch alone: only its own goes (site data alone is what the one old switch did)
        for ((i, k) in EXIT_CLEARS.withIndex()) {
            fresh(); choose(k)
            val a = used().get(); leave(a)
            assertEquals(k, List(4) { it != i }, left(a))
            if (k == "clearTabsOnExit") assertEquals("a new start page is left in the background", "", App.get<TabManager>(a, "tabs").list.cur()!!.url)
        }
        fresh(); choose(*EXIT_CLEARS.toTypedArray())
        val a = used().get(); leave(a)
        assertEquals("all of them", List(4) { false }, left(a))
        assertTrue((App.call(a, "logText") as String).contains("[AIB] cleared on exit: الكوكيز, السجل, العلامات, أكمل المشاهدة"))
        fresh(); choose()
        val b = used().get(); leave(b)
        assertEquals("none chosen", List(4) { true }, left(b))
    }

    @Test fun aBrowserClosedAnotherWayIsClearedAtTheNextStartBeforeAnythingLoads() {
        for ((i, k) in EXIT_CLEARS.withIndex()) { // each switch alone
            fresh(); choose(k)
            used().pause().stop()
            assertEquals(k, List(4) { it != i }, left(App.start().get().also { ShadowLooper.idleMainLooper() }))
        }
        fresh(); choose(*EXIT_CLEARS.toTypedArray())
        used().pause().stop() // in the background (the tabs and the page on screen are saved), then swiped away or stopped by Android
        assertTrue(prefs.getBoolean("clearPending", false))
        val a = App.start().get(); ShadowLooper.idleMainLooper()
        assertEquals("tabs, history, films and cookies", List(4) { false }, left(a))
        assertEquals("the start page, not the last page", "https://appassets.min.local/start", org.robolectric.Shadows.shadowOf(App.web(a)).lastLoadedUrl)
        assertFalse(prefs.getBoolean("clearPending", true))
        assertNull(prefs.getString("sessUrl", null))

        // nothing chosen: the same way back keeps everything (the tabs come back)
        fresh(); choose()
        used().pause().stop()
        assertEquals(List(4) { true }, left(App.start().get().also { ShadowLooper.idleMainLooper() }))
    }

    @Test fun goingToAnotherAppAndBackClearsNothing() {
        choose(*EXIT_CLEARS.toTypedArray())
        val c = used(); c.pause().stop(); c.start().resume(); ShadowLooper.idleMainLooper()
        assertFalse(prefs.getBoolean("clearPending", true))
        assertEquals(List(4) { true }, left(c.get()))
        assertEquals("and a later start keeps it all", List(4) { true }, left(App.start().get().also { ShadowLooper.idleMainLooper() }))
    }

    @Test fun theSettingsRowOpensOneSwitchForEachChoice() {
        val a = App.start().get()
        fun row(): View {
            App.call(a, "showSettings"); ShadowLooper.idleMainLooper()
            fun find(v: View): View? = if (v.isClickable && v is ViewGroup && App.texts(v).firstOrNull() == "مسح عند الخروج") v
                else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
            return find(ShadowDialog.getLatestDialog().window!!.decorView)!!
        }
        assertEquals(listOf("مسح عند الخروج", "إيقاف"), App.texts(row()))
        row().performClick(); ShadowLooper.idleMainLooper()
        val sheet = ShadowDialog.getLatestDialog().window!!.decorView
        val switches = ArrayList<Switch>(); fun walk(v: View) { if (v is Switch) switches += v; if (v is ViewGroup) for (i in 0 until v.childCount) walk(v.getChildAt(i)) }; walk(sheet)
        assertEquals(4, switches.size); assertTrue(switches.none { it.isChecked })
        assertTrue("what leaving means", App.texts(sheet).any { it.contains("الانتقال إلى تطبيق آخر والعودة ليس خروجاً") })
        // the switches sit in rows whose titles name them (the order of EXIT_CLEARS)
        val titles = App.texts(sheet).filter { t -> listOf("الكوكيز", "السجل", "علامات", "أكمل").any { t.contains(it) } && !t.contains("الخروج:") }
        assertEquals(listOf("الكوكيز وبيانات المواقع (تخرج من حساباتك)", "السجل وصور الصفحات", "علامات التبويب (تبدأ بصفحة جديدة)", "«أكمل المشاهدة»"), titles)
        (switches[0].parent as View).performClick(); (switches[1].parent as View).performClick()
        assertTrue(prefs.getBoolean("clearOnExit", false) && prefs.getBoolean("clearHistoryOnExit", false))
        assertFalse(prefs.getBoolean("clearTabsOnExit", false) || prefs.getBoolean("clearResumeOnExit", false))
        ShadowDialog.getLatestDialog().dismiss()
        assertEquals(listOf("مسح عند الخروج", "الكوكيز، السجل"), App.texts(row()))
        choose(*EXIT_CLEARS.toTypedArray()); ShadowDialog.getLatestDialog().dismiss()
        assertEquals(listOf("مسح عند الخروج", "4 من 4"), App.texts(row()))
    }
}
