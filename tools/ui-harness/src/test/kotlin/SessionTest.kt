import android.webkit.WebView
import androidx.webkit.ProfileStub
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.PrivateTabs
import com.aib.browser.TabManager
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * What each tab shows after the browser was closed without leaving it the usual way. session.bin holds the page of the tab that
 * was on screen when the browser last went to the background; by the time it is closed another tab may be on screen.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SessionTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)
    private val one = "https://one.example/"; private val two = "https://two.example/"; private val later = "https://one.example/later"

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
        prefs.edit().clear().putBoolean("welcomed", true).commit()
        WebViewFeature.supported += WebViewFeature.MULTI_PROFILE; ProfileStub.reset(); PrivateTabs.loaded.clear()
    }
    @After fun done() { WebViewFeature.supported -= WebViewFeature.MULTI_PROFILE; ProfileStub.reset(); PrivateTabs.loaded.clear() }

    private fun tabs(a: MainActivity) = App.get<TabManager>(a, "tabs")
    /** the person opens [url] in the tab on screen, and it loads */
    private fun open(a: MainActivity, url: String) { App.call(a, "load", url, App.web(a), true); shadowOf(App.web(a)).webViewClient.onPageFinished(App.web(a), url); ShadowLooper.idleMainLooper() }
    /** saved files are compared by their times: on a phone minutes lie between them */
    private fun timePasses() = Thread.sleep(20)
    private fun shown(a: MainActivity) = App.web(a).let { w: WebView -> w.url ?: shadowOf(w).lastLoadedUrl }

    @Test fun closedAfterATabSwitchEveryTabKeepsItsOwnPage() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        open(a, one)
        ctl.pause().stop(); timePasses(); ctl.restart().resume() // another app and back
        App.call(a, "newTab", two, true, false); open(a, two)
        // the app dies while it is in use (a crash, no memory): no onStop
        val b = App.start(scripts = true).get()
        assertEquals("the tab on screen opens its own page", two, shown(b))
        assertEquals(listOf(one, two), tabs(b).list.tabs.map { it.url })
        App.call(b, "switchTab", tabs(b).list.tabs[0].id)
        assertEquals("and the first tab still has its page", one, shown(b))
    }

    @Test fun closedWithAPrivateTabOnScreenTheTabBeforeItKeepsItsLatestPage() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        open(a, one)
        ctl.pause().stop(); timePasses(); ctl.restart().resume()
        open(a, later)
        App.call(a, "newPrivateTab"); assertTrue(tabs(a).list.cur()!!.private)
        ctl.pause().stop().destroy()
        ProfileStub.newProcess(); PrivateTabs.loaded.clear()
        val b = App.start(scripts = true).get()
        assertEquals("the page it was on, not the one it had the time before", later, shown(b))
        assertEquals(listOf(later), tabs(b).list.tabs.map { it.url })
    }

    /** the usual way: nothing changes, the page comes back from session.bin */
    @Test fun leftTheUsualWayThePageComesBack() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        open(a, one); App.call(a, "newTab", two, true, false); open(a, two)
        ctl.pause().stop().destroy()
        val b = App.start(scripts = true).get()
        assertEquals(two, shown(b)); assertEquals(listOf(one, two), tabs(b).list.tabs.map { it.url })
    }
}
