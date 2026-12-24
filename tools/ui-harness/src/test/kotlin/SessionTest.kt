import android.webkit.RenderProcessGoneDetail
import android.webkit.WebView
import androidx.webkit.ProfileStub
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.PrivateTabs
import com.aib.browser.TabManager
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * Coming back after the browser was closed: session.bin holds the pages of the one tab that was on screen when it was last
 * written, and tabs.json may name another one (a private tab was on screen since, or the app died after a tab switch).
 * That other tab must come back as itself.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SessionTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)

    @Before fun fresh() {
        WebViewFeature.supported += WebViewFeature.MULTI_PROFILE
        ProfileStub.reset(); PrivateTabs.loaded.clear()
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
        prefs.edit().clear().putBoolean("welcomed", true).commit()
    }
    @After fun done() { WebViewFeature.supported -= listOf(WebViewFeature.MULTI_PROFILE); ProfileStub.reset(); PrivateTabs.loaded.clear() }

    private fun tabs(a: MainActivity) = App.get<TabManager>(a, "tabs")
    /** [url] is loaded in the tab on screen */
    private fun visit(a: MainActivity, url: String) {
        val w = App.web(a)
        shadowOf(w).pushEntryToHistory(url); shadowOf(w).webViewClient.onPageFinished(w, url); ShadowLooper.idleMainLooper()
    }
    private fun shown(w: WebView) = shadowOf(w).lastLoadedUrl ?: w.copyBackForwardList().currentItem?.url
    /** tab A was on screen when the app last went to the background; tab B is the one used since */
    private fun aThenB(): org.robolectric.android.controller.ActivityController<MainActivity> {
        val ctl = App.start(scripts = true); val a = ctl.get()
        visit(a, "https://a.example/")
        ctl.pause().stop().start().resume() // away and back: session.bin is tab A
        App.call(a, "newTab", "https://b.example/", true); visit(a, "https://b.example/")
        return ctl
    }

    @Test fun theTabLeftBehindAPrivateOneComesBackAsItself() {
        val ctl = aThenB()
        App.call(ctl.get(), "newPrivateTab")
        ctl.pause().stop().destroy()
        val again = App.start(scripts = true).get()
        assertEquals("https://b.example/", tabs(again).list.cur()!!.url)
        assertEquals("tab B shows its own page, not tab A's", "https://b.example/", shown(App.web(again)))
    }

    /** the app died on tab B (a crash, «إيقاف إجباري»): nothing was written for B's pages */
    @Test fun afterACrashTheTabOnScreenDoesNotTakeAnotherTabsPages() {
        aThenB() // (never stopped)
        val again = App.start(scripts = true).get()
        assertEquals("https://b.example/", tabs(again).list.cur()!!.url)
        assertEquals("https://b.example/", shown(App.web(again)))
    }

    /** a link from another app opens the browser after that crash: the old tab keeps its own page, not tab A's */
    @Test fun aLinkAfterThatCrashDoesNotHandTabAsPagesToTabB() {
        aThenB()
        val link = android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("https://news.example/story"))
        val again = App.start(link, scripts = true).get()
        val tabs = tabs(again)
        val b = tabs.list.tabs.single { it.url == "https://b.example/" }
        App.call(again, "switchTab", b.id)
        assertEquals("https://b.example/", shown(App.web(again)))
    }

    /** a private tab's page engine dies: the screen is made again, and the ordinary tab it lands on keeps its page */
    @Test fun aPrivateRendererCrashLeavesTheOrdinaryTabsPage() {
        val ctl = aThenB(); val a = ctl.get()
        App.call(a, "newPrivateTab")
        val w = App.web(a)
        val detail = object : RenderProcessGoneDetail() { override fun didCrash() = true; override fun rendererPriorityAtExit() = 0 }
        shadowOf(w).webViewClient.onRenderProcessGone(w, detail)
        ctl.pause().stop().destroy() // (recreate())
        val again = App.start(scripts = true).get()
        assertEquals("https://b.example/", tabs(again).list.cur()!!.url)
        assertEquals("https://b.example/", shown(App.web(again)))
    }

    /** the page engine died on a saved page: it opens again as that file, not as words searched for */
    @Test fun aSavedPageComesBackAsItsFileAfterARendererCrash() {
        val f = File(app.filesDir, "saved/page.mht").apply { parentFile!!.mkdirs(); writeText("x") }
        val url = android.net.Uri.fromFile(f).toString()
        prefs.edit().putString("restoreUrl", url).commit()
        val a = App.start(scripts = true).get()
        assertEquals(url, shadowOf(App.web(a)).lastLoadedUrl)
    }
}
