import android.os.Handler
import android.os.Looper
import android.os.Message
import android.webkit.WebResourceResponse
import android.webkit.WebView
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.TabManager
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowWebView
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * Click hijack, the pieces around the decisions: what the pages' script may tell the app (Bridge.tapBlocked / tapForm), the pop-up window path,
 * the first-load race with the ad list, and the script reaching every frame with the switches. (The decisions: TapGuardTest, AdClickTest.)
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class AdClickBridgeTest {
    private val AD = "https://rotating-ads-4821.example/click?id=7"
    private val HOST = "www.news.example"

    private fun start(): MainActivity {
        val a = App.start().get(); App.listsLoaded(a)
        a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("blockNotice", true).commit() // (the notice is off by default: these tests are about what it says)
        App.call(a, "setPolicy", HOST, SitePolicy()) // (the site rules are in a static cache: a test must not inherit another's)
        App.set(a, "adHosts", setOf("known-ads.example"))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), HOST)
        return a
    }
    /** a finger on the screen: the bridge accepts a page's report only after one (a frame's script cannot fake it) */
    private fun touch(a: MainActivity) {
        val e = android.view.MotionEvent.obtain(0, 0, android.view.MotionEvent.ACTION_DOWN, 1f, 1f, 0)
        a.dispatchTouchEvent(e); e.recycle()
    }
    private fun hit(a: MainActivity, type: Int, extra: String? = null) = shadowOf(App.web(a)).setHitTestResult(ShadowWebView.createHitTestResult(type, extra))
    private fun nav(a: MainActivity, url: String, v: WebView = App.web(a)): Boolean =
        shadowOf(v).webViewClient.shouldOverrideUrlLoading(v, App.req(url)).also { ShadowLooper.idleMainLooper() }
    private fun texts(a: MainActivity) = App.texts(a.window.decorView)
    private fun notice(a: MainActivity, host: String) = texts(a).contains("حُظر انتقال إلى $host")
    private fun blockedCount(a: MainActivity) = App.get<Int>(a, "popupsBlocked")
    /** the secret the app put into its own script: a page cannot read it */
    private fun nonce(a: MainActivity) = App.get<String>(a, "tapNonce")

    /* ---- what the page may tell the app ---- */
    @Test fun anInvisibleLayerReportShowsTheNoticeOnlyAfterATouchOnTheTabOnScreen() {
        val a = start(); val b = App.bridge(a); val n = nonce(a)
        b.tapBlocked(AD, n); ShadowLooper.idleMainLooper()
        assertEquals("no touch: a page cannot make the app say anything", 0, blockedCount(a)); assertFalse(notice(a, "rotating-ads-4821.example"))
        touch(a); ShadowLooper.idleMainLooper(4, TimeUnit.SECONDS)
        b.tapBlocked(AD, n); ShadowLooper.idleMainLooper()
        assertEquals("the touch is older than 3 s", 0, blockedCount(a))
        touch(a); b.tapBlocked(AD, n); ShadowLooper.idleMainLooper()
        assertEquals(1, blockedCount(a)); assertTrue(notice(a, "rotating-ads-4821.example")); assertTrue(texts(a).contains("فتح"))
    }

    @Test fun aTabBehindTheOneOnScreenCannotSpeak() {
        val a = start(); val old = App.bridge(a); val n = nonce(a)
        App.call(a, "newTab", null, true); touch(a)
        old.tapBlocked(AD, n); old.tapForm("https://search.partner.example/results", n); old.tapLink("https://search.partner.example/results", n); ShadowLooper.idleMainLooper()
        assertEquals(0, blockedCount(a))
        hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        assertTrue("and its form report granted nothing", nav(a, "https://search.partner.example/results?q=a"))
    }

    @Test fun noticesAreRateLimitedAndTheSecondOneComesLater() {
        val a = start(); val b = App.bridge(a); val n = nonce(a); touch(a)
        for (i in 1..20) b.tapBlocked("https://rotating-ads-4821.example/click?id=$i", n)
        ShadowLooper.idleMainLooper()
        assertEquals("a page asking over and over gets one notice", 1, blockedCount(a))
        ShadowLooper.idleMainLooper(2, TimeUnit.SECONDS); touch(a)
        b.tapBlocked("https://other-ads.example/x", n); ShadowLooper.idleMainLooper()
        assertEquals(2, blockedCount(a))
    }

    @Test fun reportsThatAreNotAddressesAreIgnored() {
        val a = start(); val b = App.bridge(a); touch(a)
        for (u in listOf("javascript:alert(1)", "data:text/html,x", "https://x.example/" + "a".repeat(2100))) b.tapBlocked(u, nonce(a))
        ShadowLooper.idleMainLooper()
        assertEquals(0, blockedCount(a))
    }

    @Test fun theLinkThePageCalledAnInvisibleLayerIsNotATappedLinkAnyMore() {
        val a = start(); val link = WebView.HitTestResult.SRC_ANCHOR_TYPE
        hit(a, link, AD); assertFalse("before the report: the tapped link opens", nav(a, AD))
        touch(a); App.bridge(a).tapBlocked(AD, nonce(a)); ShadowLooper.idleMainLooper()
        hit(a, link, AD); assertTrue("after it: the finger was on a layer", nav(a, AD))
        hit(a, link, "https://legit.example/story"); assertFalse("other links are not affected", nav(a, "https://legit.example/story"))
    }

    @Test fun aSubmittedFormOpensItsPageOnce() {
        val a = start(); touch(a)
        hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        assertTrue("before: a script going to the form's site after a tap is refused", nav(a, "https://search.partner.example/results?q=a"))
        App.bridge(a).tapForm("https://search.partner.example/results", nonce(a))
        assertFalse(nav(a, "https://search.partner.example/results?q=a"))
        assertTrue("used up by that navigation", nav(a, "https://search.partner.example/results?q=b"))
        App.bridge(a).tapForm("https://search.partner.example/results", nonce(a))
        assertTrue("another site is not granted", nav(a, AD))
    }

    /** Review 1: the soft keyboard's Go key never touches the activity, so a form report may come long after the last touch */
    @Test fun aFormSubmittedWithTheKeyboardsGoKeyNeedsNoRecentTouch() {
        val a = start(); touch(a); ShadowLooper.idleMainLooper(20, TimeUnit.SECONDS) // typing the query
        hit(a, WebView.HitTestResult.EDIT_TEXT_TYPE)
        App.bridge(a).tapForm("https://www.bing.com/search", nonce(a))
        assertFalse(nav(a, "https://www.bing.com/search?q=%D9%81%D9%8A%D9%84%D9%85&form=QBLH"))
    }

    /** Review 2 / 3: any frame can call the bridge; only the page's own guard knows the secret */
    @Test fun aPageThatDoesNotKnowTheSecretCannotLoosenOrTightenAnything() {
        val a = start(); val b = App.bridge(a); touch(a)
        hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        for (wrong in listOf("", "x", "0".repeat(32), nonce(a).uppercase(), nonce(a).dropLast(1), nonce(a) + "0")) {
            b.tapForm(AD, wrong); b.tapLink(AD, wrong); b.tapBlocked("https://legit.example/story", wrong)
        }
        assertTrue("no form grant", nav(a, AD)); assertEquals(1, blockedCount(a)) // (this block is the navigation's own)
        hit(a, WebView.HitTestResult.UNKNOWN_TYPE); assertTrue("no link was named", nav(a, "https://legit.example/story"))
        assertFalse("and no layer was reported", App.get<com.aib.browser.shield.TapGuard>(a, "tapGuard").isOverlay("https://legit.example/story"))
    }

    @Test fun theLinkThePagesGuardSawIsTheTappedLink() {
        val a = start(); val b = App.bridge(a)
        hit(a, WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE, "https://cdn.example/poster.jpg") // a linked picture: the app only has the picture's address
        assertFalse("the guard says nothing: as before", nav(a, "https://other.example/film"))
        b.tapLink("https://other.example/film", nonce(a))
        assertFalse("the picture's own link", nav(a, "https://other.example/film"))
        assertTrue("any other address is not that link (Review 2: a picture link is no wildcard)", nav(a, AD))
        b.tapLink("", nonce(a)); hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        assertTrue("the finger was on no link", nav(a, "https://other.example/film"))
    }

    @Test fun enterOrTalkBackActivatingALinkWithoutATouchIsATappedLink() {
        val a = start(); hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        App.bridge(a).tapLink("https://other.example/story", nonce(a))
        assertFalse(nav(a, "https://other.example/story"))
    }

    @Test fun whatTheGuardSawAboutTheFingerIsOnlyForTenSeconds() {
        val a = start(); hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        App.bridge(a).tapLink("https://other.example/story", nonce(a)); ShadowLooper.idleMainLooper(11, TimeUnit.SECONDS)
        assertTrue(nav(a, "https://other.example/story"))
    }

    /* ---- the pop-up window path (target=_blank, window.open) ---- */
    private fun popup(a: MainActivity): WebView {
        val web = App.web(a); val t = web.WebViewTransport()
        val msg = Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }
        assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, msg))
        return t.webView
    }

    @Test fun aTargetBlankLinkOpensInANewTabButNotWhenThePageSaidItIsALayer() {
        val a = start(); val tabs = App.get<TabManager>(a, "tabs"); val n = tabs.list.size
        hit(a, WebView.HitTestResult.SRC_ANCHOR_TYPE, AD)
        val pw = popup(a); assertTrue(nav(a, AD, pw)); ShadowLooper.idleMainLooper()
        assertEquals("a tapped target=_blank link", n + 1, tabs.list.size)

        val b = start(); val tabsB = App.get<TabManager>(b, "tabs"); val m = tabsB.list.size
        touch(b); App.bridge(b).tapBlocked(AD, nonce(b)); ShadowLooper.idleMainLooper()
        hit(b, WebView.HitTestResult.SRC_ANCHOR_TYPE, AD)
        val pw2 = popup(b); assertTrue(nav(b, AD, pw2)); ShadowLooper.idleMainLooper()
        assertEquals("the layer's window is dropped", m, tabsB.list.size)
        assertTrue("with the same notice as every other block", notice(b, "rotating-ads-4821.example") && texts(b).contains("فتح"))
    }

    @Test fun aPopUpNobodyAskedForShowsTheSameNoticeAndCountsOnce() {
        val a = start(); hit(a, WebView.HitTestResult.UNKNOWN_TYPE)
        val pw = popup(a); assertTrue(nav(a, AD, pw)); ShadowLooper.idleMainLooper()
        assertTrue(notice(a, "rotating-ads-4821.example")); assertEquals(1, blockedCount(a))
    }

    /* ---- the first load: ad checks wait (bounded) for the list that a thread is still reading ---- */
    private fun ask(a: MainActivity, url: String = "https://known-ads.example/ad.js", main: Boolean = false): Triple<Thread, AtomicReference<WebResourceResponse?>, CountDownLatch> {
        val w = App.web(a); val out = AtomicReference<WebResourceResponse?>(); val done = CountDownLatch(1)
        val t = Thread { try { out.set(shadowOf(w).webViewClient.shouldInterceptRequest(w, App.req(url, main = main))) } finally { done.countDown() } }
        t.start(); return Triple(t, out, done)
    }
    private fun loading(a: MainActivity, ms: Long = 3_000): CountDownLatch {
        val latch = CountDownLatch(1)
        App.set(a, "adHosts", emptySet<String>()); App.set(a, "adsReady", latch); App.set(a, "adListUntil", System.nanoTime() + ms * 1_000_000)
        return latch
    }

    @Test fun anAdRequestOfTheFirstPageWaitsForTheListInsteadOfSlippingThrough() {
        val a = start(); val latch = loading(a)
        val (t, out, done) = ask(a)
        assertFalse("the request is held while the list is being read", done.await(300, TimeUnit.MILLISECONDS))
        App.set(a, "adHosts", setOf("known-ads.example")); latch.countDown() // the thread has read the list
        assertTrue(done.await(5, TimeUnit.SECONDS)); t.join()
        assertNotNull("answered with the stand-in, the ad is not loaded", out.get())
    }

    @Test fun theStartUpOpensTheLatchWhenTheListIsRead() {
        val a = start()
        assertEquals(0L, App.get<CountDownLatch>(a, "adsReady").count)
        assertTrue(App.get<Set<String>>(a, "adHosts").isNotEmpty())
    }

    @Test fun theWaitIsBoundedAndNeverOnTheMainThread() {
        val a = start(); loading(a, ms = 400) // a list that never comes
        val t0 = System.nanoTime(); val (t, out, done) = ask(a, "https://fine.example/page.js")
        assertTrue(done.await(5, TimeUnit.SECONDS)); t.join()
        val ms = (System.nanoTime() - t0) / 1_000_000
        assertTrue("it waited for the deadline ($ms ms)", ms >= 300); assertTrue("and not much longer ($ms ms)", ms < 2_500)
        assertNull("an address that is not an ad goes on", out.get())

        loading(a, ms = 3_000) // the main thread (UI) never waits, even with the list still loading
        val m0 = System.nanoTime(); App.call(a, "awaitAdList")
        assertTrue("main thread", (System.nanoTime() - m0) / 1_000_000 < 500)
    }

    @Test fun noWaitWhereAdBlockingIsOffForTheSite() {
        val a = start(); App.call(a, "setPolicy", HOST, SitePolicy(adblock = false)); loading(a)
        val t0 = System.nanoTime(); val (t, out, done) = ask(a)
        assertTrue(done.await(2, TimeUnit.SECONDS)); t.join()
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 1_500)
        assertNull("the site asked for no blocking", out.get())
    }

    /* ---- the guard reaches every frame, with the switches ---- */
    private fun withScripts(f: () -> Unit) {
        val had = WebViewFeature.DOCUMENT_START_SCRIPT in WebViewFeature.supported
        WebViewFeature.supported += WebViewFeature.DOCUMENT_START_SCRIPT
        try { f() } finally { if (!had) WebViewFeature.supported.remove(WebViewFeature.DOCUMENT_START_SCRIPT) }
    }
    private fun mine(w: WebView) = WebViewCompat.scripts[w].orEmpty().filter { it.contains("aib.tapGuard") }

    @Test fun theGuardIsRegisteredForEveryFrameAndEveryNewTab() = withScripts {
        val a = App.start(scripts = true).get(); val w = App.web(a)
        assertEquals(1, mine(w).size)
        assertTrue("the global switch is in the script", mine(w)[0].contains("var ON = true\n") || mine(w)[0].contains("var ON = true "))
        assertFalse("the marker is gone", mine(w)[0].contains("/*AIB_POPUPS*/"))
        assertTrue("it comes after the site rules that define __aibOn", mine(w)[0].indexOf("window.__aibOn=") < mine(w)[0].indexOf("aib.tapGuard"))
        assertEquals(setOf("*"), WebViewCompat.lastOrigins)
        App.call(a, "newTab", "https://other.example/", true)
        assertEquals("a new tab has it before its first page", 1, mine(App.web(a)).size)
    }

    @Test fun theSettingsSwitchRegistersTheGuardAgainWithItsNewValue() = withScripts {
        val a = App.start(scripts = true).get(); val w = App.web(a)
        fun on() = mine(w).single().let { it.contains("var ON = true") }
        assertTrue(on())
        App.call(a, "showSettings")
        fun row(): android.view.View {
            val top = org.robolectric.shadows.ShadowDialog.getLatestDialog().window!!.decorView
            fun find(v: android.view.View): android.view.View? =
                if (v is android.widget.TextView && v.text.toString() == "منع النوافذ المنبثقة والتحويلات") v
                else (v as? android.view.ViewGroup)?.let { g -> (0 until g.childCount).firstNotNullOfOrNull { find(g.getChildAt(it)) } }
            var v: android.view.View = find(top)!!
            while (!v.isClickable) v = v.parent as android.view.View
            return v
        }
        row().performClick(); ShadowLooper.idleMainLooper()
        assertEquals("registered again, not stacked", 1, mine(w).size); assertFalse("the global switch is off now", on())
        row().performClick(); ShadowLooper.idleMainLooper()
        assertEquals(1, mine(w).size); assertTrue(on())
    }

    @Test fun theSiteSwitchReachesThePageScriptAsPP() {
        val p = SitePolicies().with("www.films.example", SitePolicy(popups = false)).with("www.other.example", SitePolicy(popups = true, adblock = false))
        val o = org.json.JSONObject(p.jsMap())
        assertEquals(0, o.getJSONObject("films.example").getInt("pp"))
        assertEquals(1, o.getJSONObject("other.example").getInt("pp")); assertEquals(0, o.getJSONObject("other.example").getInt("ab"))
        assertFalse("a site whose switch was never touched is not listed", SitePolicies().with("x.example", SitePolicy(adblock = false)).jsMap().contains("\"pp\""))
    }

    @Test fun theGuardShipsInTheAppAndTheActivityLoadsIt() {
        val repo = File(System.getProperty("repo"))
        val js = File(repo, "android/app/src/main/assets/tapguard.js")
        assertTrue(js.length() > 2_000)
        assertTrue("the marker the activity fills in", js.readText().contains("var ON = true /*AIB_POPUPS*/"))
        assertTrue(File(repo, "android/app/src/main/java/com/aib/browser/MainActivity.kt").readText().contains("asset(\"tapguard.js\")"))
    }
}
