import android.content.Intent
import android.net.Uri
import android.net.http.SslCertificate
import android.net.http.SslError
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.view.View
import android.webkit.SslErrorHandler
import android.webkit.WebResourceResponse
import android.webkit.WebView
import com.aib.browser.ActionLog
import com.aib.browser.MainActivity
import com.aib.browser.TabManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowWebView
import java.util.concurrent.TimeUnit

/** Back, links from other apps (LinkActivity -> onNewIntent), protection on every route, and links that open a new window. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
@Suppress("DEPRECATION") // onBackPressed: the Android 12 path; 13+ calls the same onBack() from the back dispatcher
class NavTests {
    private fun later() = ShadowLooper.idleMainLooper(500, TimeUnit.MILLISECONDS) // past the 450 ms double-back guard

    @Test fun backAtFirstPageLeavesTheBrowser() {
        val a = App.start().get()
        assertEquals("nothing to go back to", false, App.call(a, "goBackOnce"))
        later()
        a.onBackPressed() // the browser's own task: to the background with its tabs (not finished)
        assertFalse(a.isFinishing)
        later()
        shadowOf(a).setIsTaskRoot(false) // a copy another app started inside its own task: it closes, that app shows again
        a.onBackPressed()
        assertTrue(a.isFinishing)
    }

    @Test fun eachBackDoesOneThing() {
        val a = App.start().get()
        shadowOf(a).setIsTaskRoot(false)
        App.call(a, "startEdit")
        val edit: View = App.get(a, "urlEdit")
        assertEquals(View.VISIBLE, edit.visibility)
        a.onBackPressed() // closes the address field, nothing else
        assertEquals(View.GONE, edit.visibility); assertFalse(a.isFinishing)
        a.onBackPressed() // the same back delivered twice (some phones): ignored
        assertFalse("a second back within 450 ms is ignored", a.isFinishing)
        later()
        a.onBackPressed()
        assertTrue(a.isFinishing)
    }

    @Test fun backSkipsCopiesOfThePageAndAds() {
        val a = App.start().get(); App.listsLoaded(a)
        App.set(a, "adHosts", setOf("ads.example"))
        val w = App.web(a); val sw: ShadowWebView = shadowOf(w)
        for (u in listOf("https://a.example/", "https://ads.example/click", "https://b.example/p", "https://b.example/p#comments")) sw.pushEntryToHistory(u)
        later()
        assertEquals(true, App.call(a, "goBackOnce"))
        assertEquals("https://a.example/", w.copyBackForwardList().currentItem!!.url)
        // only redirects to itself behind the page: this press leaves (stepping onto a copy looked like a press that did nothing)
        val b = App.start().get(); val wb = App.web(b)
        wb.clearHistory()
        for (u in listOf("https://r.example/", "https://r.example/#top")) shadowOf(wb).pushEntryToHistory(u)
        later()
        assertEquals(false, App.call(b, "goBackOnce"))
    }

    /** a site without https leaves its failed https try behind it in the history: Back goes over it to the page before */
    @Test fun backSkipsTheHttpsTryOfASiteThatHasNone() {
        val a = App.start().get(); val w = App.web(a)
        App.get<HashSet<String>>(a, "noHttps").add("old.example")
        for (u in listOf("https://a.example/", "https://old.example/p", "http://old.example/p")) shadowOf(w).pushEntryToHistory(u)
        later()
        assertEquals(true, App.call(a, "goBackOnce"))
        assertEquals("https://a.example/", w.copyBackForwardList().currentItem!!.url)
    }

    @Test fun launcherIconOnTopOfALinkTaskStepsAside() {
        val ctl = Robolectric.buildActivity(MainActivity::class.java, Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER))
        shadowOf(ctl.get()).setIsTaskRoot(false)
        ctl.create()
        assertTrue(ctl.get().isFinishing)
        ctl.destroy() // nothing was built: must not touch the page
    }

    @Test fun linkFromAnotherAppOpensANewProtectedTab() {
        val ctl = App.start(); val a = ctl.get()
        val tabs: TabManager = App.get(a, "tabs"); val n = tabs.list.size; val first = App.web(a)
        ctl.newIntent(Intent(Intent.ACTION_VIEW, Uri.parse("http://example.com/a?utm_source=x&id=1")))
        ShadowLooper.idleMainLooper()
        assertEquals(n + 1, tabs.list.size)
        assertNotSame(first, App.web(a))
        assertEquals("tracking removed, upgraded to https", "https://example.com/a?id=1", shadowOf(App.web(a)).lastLoadedUrl)
        val before = shadowOf(App.web(a)).lastLoadedUrl
        ctl.newIntent(Intent(Intent.ACTION_MAIN)); ShadowLooper.idleMainLooper() // the launcher: no navigation
        assertEquals(n + 1, tabs.list.size); assertEquals(before, shadowOf(App.web(a)).lastLoadedUrl)
    }

    @Test fun typedAddressIsUpgradedAndFallsBackToHttpOnlyThere() {
        val a = App.start().get(); val w = App.web(a)
        App.call(a, "go", "neverssl.example")
        assertEquals("https://neverssl.example", shadowOf(w).lastLoadedUrl)
        val handler = object : SslErrorHandler() { override fun cancel() {}; override fun proceed() {} }
        val cert = SslCertificate("x", "y", "2020-01-01", "2030-01-01")
        val client = shadowOf(w).webViewClient
        client.onReceivedSslError(w, handler, SslError(SslError.SSL_UNTRUSTED, cert, "https://neverssl.example/other"))
        assertEquals("another address of the site: no fallback", "https://neverssl.example", shadowOf(w).lastLoadedUrl)
        client.onReceivedSslError(w, handler, SslError(SslError.SSL_UNTRUSTED, cert, "https://neverssl.example/"))
        assertEquals("http://neverssl.example/", shadowOf(w).lastLoadedUrl)
        App.call(a, "go", "http://neverssl.example/x") // that site is remembered: no upgrade (and no loop)
        assertEquals("http://neverssl.example/x", shadowOf(w).lastLoadedUrl)
    }

    @Test fun adultFilterOnEveryMainFrameLoad() {
        val a = App.start().get(); App.listsLoaded(a)
        App.set(a, "adultHosts", setOf("bad.example")); App.set(a, "adultOn", true)
        val w = App.web(a); val client = shadowOf(w).webViewClient
        val r = client.shouldInterceptRequest(w, App.req("https://www.bad.example/x"))!!
        assertEquals("text/html", r.mimeType)
        assertTrue(r.data.readBytes().toString(Charsets.UTF_8).contains("www.bad.example"))
        assertNull(client.shouldInterceptRequest(w, App.req("https://good.example/")))
    }

    /** opens a window from the page as WebView does; returns the hidden window after it asked for [url] */
    private fun window(a: MainActivity, url: String, tapped: String?): WebView {
        val w = App.web(a)
        shadowOf(w).setHitTestResult(ShadowWebView.createHitTestResult(if (tapped != null) WebView.HitTestResult.SRC_ANCHOR_TYPE else WebView.HitTestResult.UNKNOWN_TYPE, tapped))
        val t = w.WebViewTransport()
        val msg = Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }
        assertTrue(shadowOf(w).webChromeClient.onCreateWindow(w, false, true, msg))
        val pw = t.webView
        assertTrue(shadowOf(pw).webViewClient.shouldOverrideUrlLoading(pw, App.req(url)))
        ShadowLooper.idleMainLooper()
        return pw
    }

    @Test fun tappedLinksOpenAndPopUndersStayBlocked() {
        val a = App.start().get(); App.listsLoaded(a)
        a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("blockNotice", true).commit() // (the notice is off by default)
        val tabs: TabManager = App.get(a, "tabs")
        App.set(a, "adHosts", setOf("ads.example"))
        tabs.setHost(App.web(a), "www.news.example")
        val page = App.web(a)
        // a script's window to another site: blocked, «فتح» offered
        window(a, "https://other.example/x", tapped = null)
        assertSame(page, App.web(a)); assertEquals(1, App.get<Int>(a, "popupsBlocked"))
        assertTrue(App.texts(a.window.decorView).contains("فتح"))
        // the tapped target=_blank link: a new tab (the #fragment of the tapped address does not matter)
        val n = tabs.list.size
        window(a, "https://other.example/story", tapped = "https://other.example/story#top")
        assertEquals(n + 1, tabs.list.size); assertEquals("https://other.example/story", shadowOf(App.web(a)).lastLoadedUrl)
        // a page with a video: a tapped link to another site is the transparent ad over the player
        val film = App.web(a); tabs.setHost(film, "www.films.example"); App.set(a, "videoPlaying", true)
        window(a, "https://other.example/win", tapped = "https://other.example/win")
        assertSame(film, App.web(a)); assertEquals(n + 1, tabs.list.size); assertEquals(2, App.get<Int>(a, "popupsBlocked"))
        // ...but a link within the same site still opens
        window(a, "https://www.films.example/next", tapped = "https://www.films.example/next")
        assertEquals(n + 2, tabs.list.size)
        // ad hosts never open, tapped or not
        window(a, "https://ads.example/c", tapped = "https://ads.example/c")
        assertEquals(n + 2, tabs.list.size); assertEquals(3, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun windowsWithOtherSchemesNeverReachThePage() {
        val a = App.start().get()
        val before = shadowOf(App.web(a)).lastLoadedUrl
        window(a, "javascript:alert(1)", tapped = null)
        assertEquals(before, shadowOf(App.web(a)).lastLoadedUrl); assertNull(shadowOf(a).nextStartedActivity)
        // a tapped mailto: link opens its app
        window(a, "mailto:someone@example.com", tapped = "mailto:someone@example.com")
        assertEquals("mailto:someone@example.com", shadowOf(a).nextStartedActivity?.dataString)
        assertEquals(before, shadowOf(App.web(a)).lastLoadedUrl)
    }

    /** a site's error is logged under the site (www. dropped), the button pressed just before is in the detail; a page failing on its own still is not logged */
    @Test fun aSitesErrorIsLoggedUnderTheSite() {
        val a = App.start().get(); ActionLog.clear() // no init: the log is one object for every test, init would point ActionLogTest's file at this test's folder
        val w = App.web(a); val client = shadowOf(w).webViewClient
        fun error(url: String, status: Int) = client.onReceivedHttpError(w, App.req(url), WebResourceResponse("text/html", "utf-8", status, "x", emptyMap(), "".byteInputStream()))
        ActionLog.run("إغلاق التبويب") { }
        error("https://www.Example.com/watch?v=1", 403)
        val e = ActionLog.list().last()
        assertEquals("example.com", e.action)
        assertTrue(e.detail, e.detail.contains("403") && e.detail.contains("بعد «إغلاق التبويب»"))
        ShadowLooper.idleMainLooper(11, TimeUnit.SECONDS)
        error("https://other.example/", 500)
        assertEquals("no button within 10 s: not logged", 1, ActionLog.count())
    }
}
