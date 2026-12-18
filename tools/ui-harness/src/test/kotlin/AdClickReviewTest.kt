import android.os.Handler
import android.os.Looper
import android.os.Message
import android.webkit.WebView
import com.aib.browser.MainActivity
import com.aib.browser.Media
import com.aib.browser.TabManager
import com.aib.browser.shield.SitePolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowWebView
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * The review of the first click-hijack commit: real flows it dropped (Review 1) and ways around it (Review 2, 3), each as the inputs WebView hands
 * the app (hasGesture, isRedirect, hit test, what the page's guard reported). Names say what must hold now.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class AdClickReviewTest {
    private val AD = "https://rotating-ads-4821.example/click?id=7"
    private val none = WebView.HitTestResult.UNKNOWN_TYPE
    private val link = WebView.HitTestResult.SRC_ANCHOR_TYPE
    private val picture = WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE

    private fun start(host: String = "www.news.example"): MainActivity {
        val a = App.start().get(); App.listsLoaded(a)
        a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("blockNotice", true).commit() // (the notice is off by default: these tests are about what it says)
        App.set(a, "bundle\$delegate", lazyOf("/* engine */")); App.set(a, "cookieJs\$delegate", lazyOf("/* cookies */")) // (the harness serves no page scripts: onPageStarted injects them)
        for (h in listOf("www.news.example", "www.films.example", "msn.example")) App.call(a, "setPolicy", h, SitePolicy())
        App.set(a, "adHosts", setOf("known-ads.example"))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), host)
        App.set(a, "pageHost", host)
        return a
    }
    private fun hit(a: MainActivity, type: Int, extra: String? = null) = shadowOf(App.web(a)).setHitTestResult(ShadowWebView.createHitTestResult(type, extra))
    private fun nav(a: MainActivity, url: String, gesture: Boolean = true, redirect: Boolean = false, v: WebView = App.web(a)): Boolean =
        shadowOf(v).webViewClient.shouldOverrideUrlLoading(v, App.req(url, redirect = redirect, gesture = gesture)).also { ShadowLooper.idleMainLooper() }
    private fun touch(a: MainActivity) { val e = android.view.MotionEvent.obtain(0, 0, android.view.MotionEvent.ACTION_DOWN, 1f, 1f, 0); a.dispatchTouchEvent(e); e.recycle() }
    private fun texts(a: MainActivity) = App.texts(a.window.decorView)
    private fun later(ms: Long) = ShadowLooper.idleMainLooper(ms, TimeUnit.MILLISECONDS)
    private fun pageStarted(a: MainActivity, url: String) { val w = App.web(a); shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper() }
    private fun popup(a: MainActivity): WebView {
        val web = App.web(a); val t = web.WebViewTransport()
        val msg = Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }
        shadowOf(web).webChromeClient.onCreateWindow(web, false, true, msg)
        return t.webView
    }
    private fun media(a: MainActivity, w: WebView) = App.call(a, "mediaOf", w) as Collection<*>
    private fun nonce(a: MainActivity) = App.get<String>(a, "tapNonce")
    /** the page loads a stream (WebView's network thread calls shouldInterceptRequest) */
    private fun loadStream(a: MainActivity, url: String = "https://cdn.films.example/master.m3u8") {
        val w = App.web(a); shadowOf(w).webViewClient.shouldInterceptRequest(w, App.req(url, main = false))
    }
    /** true = the other app was started; WebView itself never loads these */
    private fun handOff(a: MainActivity, url: String, gesture: Boolean = true, redirect: Boolean = false): Boolean {
        assertTrue("WebView never loads $url itself", nav(a, url, gesture = gesture, redirect = redirect))
        return shadowOf(a).nextStartedActivity != null
    }
    private fun clickAction(a: MainActivity, text: String) {
        fun find(v: android.view.View): android.widget.TextView? =
            if (v is android.widget.TextView && v.text.toString() == text && v.isClickable) v
            else if (v is android.view.ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        val b = find(a.window.decorView); assertNotNull("no «$text» button on screen", b); b!!.performClick(); ShadowLooper.idleMainLooper()
    }

    /* ======================= Review 1: flows the first commit dropped ======================= */

    @Test fun shareAndPayAndJoinButtonsOpenTheirAppButStoreAndOpenInAppNeedTheLink() {
        val a = start(); hit(a, none) // a <button> / <a href="javascript:..."> (hit test: not a link)
        val stuck = listOf("whatsapp://send?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7/1", "tg://msg_url?url=https%3A%2F%2Fnews.example%2Fa", "upi://pay?pa=shop@bank&pn=Shop&am=10&cu=INR",
            "zoommtg://zoom.us/join?confno=123456789", "fb-messenger://share?link=https%3A%2F%2Fnews.example%2Fa").filter { !handOff(a, it) }
        assertTrue("tapped hand-offs refused: $stuck", stuck.isEmpty())
        assertFalse(handOff(a, "intent://scan/#Intent;scheme=zxing;package=com.example.app;end")); assertFalse(handOff(a, "market://details?id=com.example.app"))
        assertTrue("the way out is on screen", texts(a).contains("فتح"))
        assertFalse("nobody tapped", handOff(a, "whatsapp://send?text=x", gesture = false))
    }

    @Test fun aServerHopToAnAppAfterATappedLinkOpensTheApp() {
        val a = start(); hit(a, link, "https://app.adjust-like.example/abc123")
        assertFalse(nav(a, "https://app.adjust-like.example/abc123"))
        assertTrue(handOff(a, "market://details?id=com.example.app&referrer=x", redirect = true))
    }

    @Test fun theFilmOfAnEarlierPageOfTheSiteIsNotAFilmOnTheDownloadCountdownPage() {
        val a = start("www.films.example"); val w = App.web(a)
        loadStream(a); assertTrue(media(a, w).isNotEmpty())
        later(1_000)
        pageStarted(a, "https://www.films.example/download/1") // «تحميل»: a page of the same site, the film list is still there
        assertTrue("the list survives a page of the same site (the native player may need it)", media(a, w).isNotEmpty())
        hit(a, none); later(10_000)
        assertFalse("10 s countdown: a script sends the person to the file host", nav(a, "https://filehost.example/get/abc", gesture = false))
        loadStream(a, "https://cdn.films.example/trailer2.m3u8") // THIS page loads a film
        assertTrue(nav(a, AD, gesture = false))
    }

    @Test fun aFilmThePlayerReportedBeforeThePageStartedIsNotThisPagesFilm() {
        val a = start("www.films.example"); App.set(a, "videoPlaying", true); App.set(a, "playingAt", android.os.SystemClock.uptimeMillis())
        hit(a, none); assertTrue("plays on this page", nav(a, AD, gesture = false))
        later(1_000); pageStarted(a, "https://www.films.example/download/1") // a new document: the old page's video is gone (the flag is stale)
        assertFalse(nav(a, "https://filehost.example/get/abc", gesture = false))
        App.set(a, "playingAt", android.os.SystemClock.uptimeMillis()); assertTrue("the new page plays", nav(a, AD, gesture = false))
    }

    @Test fun aSessionThatRanOutGoesToTheSignInPageEvenOnAFilmSite() {
        val a = start("www.films.example"); App.set(a, "videoPlaying", true); hit(a, none)
        assertFalse(nav(a, "https://accounts.google.com/o/oauth2/auth?client_id=1&redirect_uri=x", gesture = false))
        assertTrue("an ad is still an ad", nav(a, AD, gesture = false))
    }

    @Test fun theStartPageOfTheAppDoesNotWaitForTheAdList() {
        val a = start(); val latch = CountDownLatch(1)
        App.set(a, "adHosts", emptySet<String>()); App.set(a, "adsReady", latch); App.set(a, "adListUntil", System.nanoTime() + 3_000_000_000L) // the list is still being read
        val w = App.web(a); val out = AtomicReference<android.webkit.WebResourceResponse?>(); val done = CountDownLatch(1)
        val t = Thread { try { out.set(shadowOf(w).webViewClient.shouldInterceptRequest(w, App.req("https://appassets.min.local/start", main = true))) } finally { done.countDown() } }
        t.start()
        val quick = done.await(500, TimeUnit.MILLISECONDS)
        latch.countDown(); done.await(5, TimeUnit.SECONDS); t.join()
        assertTrue("the app's own pages never need the list: the first screen of a cold start must not wait for it", quick)
    }

    @Test fun aBlockOffersToAllowTheSiteAndGoesOn() {
        val a = start(); hit(a, none); assertTrue(nav(a, "https://cdn-files-host.example/dl/movie.html"))
        assertTrue(texts(a).containsAll(listOf("فتح", "السماح لهذا الموقع")))
        clickAction(a, "السماح لهذا الموقع")
        assertEquals("the site's own switch is off now", false, (App.call(a, "policy", "www.news.example") as SitePolicy).popups)
        assertEquals("and the page the person wanted opens", "https://cdn-files-host.example/dl/movie.html", shadowOf(App.web(a)).lastLoadedUrl)
        hit(a, none); assertFalse("from now on this site's scripts may send the page on", nav(a, AD))
        assertEquals(false, (App.call(a, "policy", "www.news.example") as SitePolicy).popups)
        assertFalse("another site is not affected", (App.call(a, "policy", "www.films.example") as SitePolicy).popups == false)
    }

    @Test fun theAllowButtonOfAnInvisibleLayerOnlyTurnsTheGuardOff() {
        val a = start(); touch(a); val before = shadowOf(App.web(a)).lastLoadedUrl
        App.bridge(a).tapBlocked(AD, nonce(a)); ShadowLooper.idleMainLooper()
        clickAction(a, "السماح لهذا الموقع")
        assertEquals(false, (App.call(a, "policy", "www.news.example") as SitePolicy).popups)
        assertEquals("nothing was opened", before, shadowOf(App.web(a)).lastLoadedUrl)
    }

    @Test fun theAllowButtonOfABlockedPopUpOpensItInANewTab() {
        val a = start(); hit(a, none); val tabs = App.get<TabManager>(a, "tabs"); val n = tabs.list.size
        val pw = popup(a); assertTrue(nav(a, AD, v = pw)); ShadowLooper.idleMainLooper()
        assertEquals(n, tabs.list.size)
        clickAction(a, "السماح لهذا الموقع")
        assertEquals(n + 1, tabs.list.size); assertEquals(AD, shadowOf(App.web(a)).lastLoadedUrl)
    }

    @Test fun theSiteSettingsHaveTheSwitchForRedirectsAndPopUps() {
        val a = start(); App.web(a).loadUrl("https://www.news.example/x"); App.call(a, "showSiteSettings")
        val top = org.robolectric.shadows.ShadowDialog.getLatestDialog().window!!.decorView
        fun find(v: android.view.View): android.view.View? =
            if (v is android.widget.TextView && v.text.toString() == "منع النوافذ المنبثقة والتحويلات") v
            else (v as? android.view.ViewGroup)?.let { g -> (0 until g.childCount).firstNotNullOfOrNull { find(g.getChildAt(it)) } }
        var row: android.view.View = find(top) ?: throw AssertionError("the site's sheet has no pop-up switch")
        while (!row.isClickable) row = row.parent as android.view.View
        row.performClick(); ShadowLooper.idleMainLooper()
        assertEquals("this site only", false, (App.call(a, "policy", "www.news.example") as SitePolicy).popups)
        hit(a, none); assertFalse(nav(a, AD))
    }

    /* ======================= Review 2 and 3: ways around it ======================= */

    @Test fun aFirstPartyRedirectorDoesNotCarryThePersonToAnAd() {
        val a = start(); hit(a, none)
        assertFalse("the page's own address is allowed", nav(a, "https://www.news.example/go/x"))
        assertTrue("its 302 away from the site is not", nav(a, AD, redirect = true))
        // the same hop of a link the person tapped
        hit(a, link, "https://www.news.example/go/y"); assertFalse(nav(a, "https://www.news.example/go/y"))
        assertFalse("a hop of a tapped link", nav(a, AD, redirect = true))
    }

    @Test fun theRedirectorPageThatJumpsOnByItselfIsStoppedForAFewSecondsAndACountdownIsNot() {
        val a = start(); hit(a, none)
        assertFalse(nav(a, "https://www.news.example/go/x")); later(2_000)
        assertTrue("an interstitial doing location=ad right away", nav(a, AD, gesture = false))
        later(9_000)
        assertFalse("a countdown that ends long after", nav(a, "https://filehost.example/get/abc", gesture = false))
    }

    @Test fun theWholeChainStaysSuspectWhileThePagesJumpOnByThemselves() {
        val a = start(); hit(a, none)
        assertFalse(nav(a, "https://www.news.example/go/x")); later(5_000)
        assertFalse("a page of the site jumping to a page of the site", nav(a, "https://www.news.example/go/y", gesture = false)); later(5_000)
        assertTrue("the chain went on: 10 s after the first jump but 5 s after the last", nav(a, AD, redirect = true, gesture = false))
    }

    @Test fun aRedirectorAddressThatTheCleanerReloadsStaysSuspect() {
        val a = start(); hit(a, none)
        assertTrue("(the tracking cleaner loads it again by itself)", nav(a, "https://www.news.example/go/x?utm_source=a&id=3"))
        assertTrue(nav(a, AD, redirect = true))
    }

    @Test fun aWindowOpenOfThePagesOwnRedirectorLoadsIntoTheTabAndItsHopIsJudged() {
        val a = start(); hit(a, none)
        val pw = popup(a); assertTrue(nav(a, "https://www.news.example/out/x", v = pw)); ShadowLooper.idleMainLooper()
        assertEquals("https://www.news.example/out/x", shadowOf(App.web(a)).lastLoadedUrl)
        assertTrue(nav(a, AD, redirect = true, gesture = false))
    }

    @Test fun anAddressTheAppOpensItselfStartsATrustedChain() {
        val a = start(); hit(a, none)
        assertFalse(nav(a, "https://www.news.example/go/x"))
        App.call(a, "load", "https://www.news.example/", App.web(a), true) // typed / history / bookmark
        assertFalse("a hop of a typed address", nav(a, "https://t.example/abc", redirect = true))
    }

    @Test fun aTimerAfterATapIsTheTapsWorkWhenChromiumsOwnGestureHasLapsed() {
        val a = start(); touch(a); hit(a, none); later(5_600) // Chromium's activation lasts ~5 s
        assertTrue("setTimeout(location = ad, 5600)", nav(a, AD, gesture = false))
        later(4_000)
        assertFalse("long after the tap it is a countdown", nav(a, AD, gesture = false))
    }

    @Test fun aTouchOnAnEarlierPageIsNotATapOnThisOne() {
        val a = start(); touch(a); hit(a, none); later(1_000)
        pageStarted(a, "https://www.news.example/countdown") // the tap on «تحميل» started this page
        later(1_000)
        assertFalse("5 s countdown after the link tap", nav(a, "https://filehost.example/get/abc", gesture = false))
        touch(a); later(1_000)
        assertTrue("but a tap on this page counts", nav(a, AD, gesture = false))
    }

    @Test fun aBlobPageIsAPageOfTheSiteThatMadeItAndItsJumpsAreJudged() {
        val a = start("www.films.example"); App.set(a, "videoPlaying", true); hit(a, none)
        val blob = "blob:https://www.films.example/3f1c9a2e-0000-4000-8000-000000000000"
        assertFalse("a blob of the site itself", nav(a, blob)); pageStarted(a, blob)
        assertTrue("the film flag is not forgotten", App.get<Boolean>(a, "videoPlaying"))
        assertEquals("films.example", com.aib.browser.shield.HostLists.site(App.call(a, "tabHost", App.web(a)) as String?))
        assertTrue("the blob page's script going to the ad (no tap, a film)", nav(a, AD, gesture = false))
        assertTrue("a blob of another site is another site", nav(a, "blob:https://rotating-ads-4821.example/1"))
    }

    @Test fun aLinkedPictureWithTargetBlankOpensItsOwnLinkOnly() {
        val a = start(); val tabs = App.get<TabManager>(a, "tabs"); val n = tabs.list.size
        hit(a, picture, "https://cdn.news.example/poster.png"); App.bridge(a).tapLink("https://other.example/film", nonce(a))
        val ok = popup(a); assertTrue(nav(a, "https://other.example/film", v = ok)); ShadowLooper.idleMainLooper()
        assertEquals("its own link: a new tab", n + 1, tabs.list.size)
        hit(a, picture, "https://cdn.news.example/poster.png"); App.bridge(a).tapLink("https://other.example/film", nonce(a))
        val bad = popup(a); assertTrue(nav(a, AD, v = bad)); ShadowLooper.idleMainLooper()
        assertEquals("a picture is no wildcard", n + 1, tabs.list.size)
    }

    @Test fun aGhostLinkTheGuardKnowsOfIsNotATappedLinkEvenIfItLooksLikeOne() {
        val a = start(); touch(a); App.bridge(a).tapLink(AD, nonce(a)); hit(a, link, AD)
        assertFalse(nav(a, AD)) // (nothing told the app it was a layer)
        App.bridge(a).tapBlocked(AD, nonce(a)); ShadowLooper.idleMainLooper(); hit(a, link, AD)
        assertTrue(nav(a, AD))
    }
}
