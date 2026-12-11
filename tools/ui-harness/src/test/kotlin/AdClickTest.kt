import android.webkit.WebView
import com.aib.browser.MainActivity
import com.aib.browser.TabManager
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

/**
 * Click hijack, the native half: what PageClient decides for a main-frame navigation the page started after a tap (the hostile
 * pages of vectors b, c, d, e and f), and which legitimate navigations must keep working. WebView hands the app the request
 * (hasGesture, isRedirect) and the hit test of the last touch; the pages' own scripts are tested in engine-tests/tapguard-*.js.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class AdClickTest {
    private val AD = "https://rotating-ads-4821.example/click?id=7" // not in any host list: a rotating domain

    private fun start(host: String = "www.news.example"): MainActivity {
        val a = App.start().get(); App.listsLoaded(a)
        a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("blockNotice", true).commit() // (the notice is off by default: these tests are about what it says)
        for (h in listOf("www.news.example", "www.films.example")) App.call(a, "setPolicy", h, SitePolicy()) // (site rules are kept in a static cache: a test must not inherit another's)
        App.set(a, "adHosts", setOf("known-ads.example"))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), host)
        return a
    }
    private fun hit(a: MainActivity, type: Int, extra: String? = null) =
        shadowOf(App.web(a)).setHitTestResult(ShadowWebView.createHitTestResult(type, extra))
    private val none = WebView.HitTestResult.UNKNOWN_TYPE
    private val link = WebView.HitTestResult.SRC_ANCHOR_TYPE
    private val picture = WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE
    /** true = the app dropped the navigation (WebView stays on the page); false = it goes on */
    private fun nav(a: MainActivity, url: String, gesture: Boolean = true, redirect: Boolean = false, main: Boolean = true): Boolean {
        val w = App.web(a)
        return shadowOf(w).webViewClient.shouldOverrideUrlLoading(w, App.req(url, main = main, redirect = redirect, gesture = gesture)).also { ShadowLooper.idleMainLooper() }
    }
    private fun texts(a: MainActivity) = App.texts(a.window.decorView)
    private fun film(a: MainActivity) = App.set(a, "videoPlaying", true)

    /* ---- vectors b / c / d: the page sends the tapped person somewhere nobody tapped ---- */
    @Test fun locationChangeAfterATapOnThePageIsBlockedWithANotice() {
        val a = start(); hit(a, none) // location.href = ad / location.assign / replace / a capture listener on document / form.submit() (GET)
        assertTrue("a tap that is not a link must not take the page to another site", nav(a, AD))
        assertTrue(texts(a).any { it == "حُظر انتقال إلى rotating-ads-4821.example" })
        assertTrue("reversible: «فتح»", texts(a).contains("فتح"))
        assertEquals(1, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun byDefaultTheBlockIsSilentButStillCounted() {
        val a = start(); a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("blockNotice", false).commit()
        hit(a, none)
        assertTrue(nav(a, AD))
        assertFalse("no notice unless the person turned it on", texts(a).any { it.startsWith("حُظر") } || texts(a).contains("فتح"))
        assertEquals(1, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun theNoticeOffersTheAddressInANewTab() {
        val a = start(); val tabs = App.get<TabManager>(a, "tabs"); val n = tabs.list.size; val page = App.web(a)
        hit(a, none); assertTrue(nav(a, AD))
        assertEquals("nothing opened by itself", n, tabs.list.size)
        clickAction(a, "فتح"); ShadowLooper.idleMainLooper()
        assertEquals(n + 1, tabs.list.size)
        assertEquals(AD, shadowOf(App.web(a)).lastLoadedUrl)
        assertTrue("the page it came from is still there", page !== App.web(a))
    }

    @Test fun aTapOnSomeOtherLinkDoesNotMakeTheAdsAddressALegitimateOne() {
        val a = start(); hit(a, link, "https://legit.example/story") // the finger was on a real link, the page's script went elsewhere
        assertTrue(nav(a, AD))
    }

    /* ---- what must keep working ---- */
    @Test fun theTappedLinkItselfOpensEvenOnAnotherSite() {
        val a = start()
        hit(a, link, "https://other.example/story#top"); assertFalse(nav(a, "https://other.example/story"))
        hit(a, link, "https://other.example/story/"); assertFalse("a trailing slash does not matter", nav(a, "https://other.example/story"))
        hit(a, link, "https://other.example/story"); assertFalse("a script adding a parameter to the link", nav(a, "https://other.example/story?ref=news"))
        assertEquals(0, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun aLinkedPictureIsATappedLink() {
        val a = start(); hit(a, picture, "https://cdn.example/thumb.jpg") // the link's own address is not known to the app
        assertFalse(nav(a, "https://other.example/story"))
    }

    @Test fun sameSiteNavigationIsNeverTouched() {
        val a = start(); film(a); hit(a, none)
        assertFalse(nav(a, "https://www.news.example/next"))
        assertFalse(nav(a, "https://m.news.example/next"))
        assertFalse(nav(a, "https://news.example/"))
    }

    @Test fun serverRedirectsOfAnAllowedNavigationGoOn() {
        val a = start(); hit(a, link, "https://t.example/abc")
        assertFalse("a hop of the tapped link (t.co, l.facebook.com, /url?q=)", nav(a, "https://dest.example/page", redirect = true))
        hit(a, none); assertFalse(nav(a, "https://dest.example/page", redirect = true, gesture = false))
    }

    @Test fun signInAndPaymentFlowsOfTheKnownServicesPass() {
        val a = start(); hit(a, none) // buttons that run location = provider
        for (u in listOf("https://accounts.google.com/o/oauth2/v2/auth?client_id=1&redirect_uri=https%3A%2F%2Fnews.example%2Fcb&response_type=code",
            "https://www.facebook.com/v12.0/dialog/oauth?client_id=1", "https://login.microsoftonline.com/common/oauth2/v2.0/authorize?client_id=1",
            "https://appleid.apple.com/auth/authorize?client_id=1", "https://github.com/login/oauth/authorize?client_id=1",
            "https://checkout.stripe.com/c/pay/cs_live_1", "https://www.paypal.com/checkoutnow?token=EC-1", "https://fawrypay.com/atfawry/plugin/checkout?token=1"))
            assertFalse(u, nav(a, u))
        // the sign-in page sending the person back to the site that asked
        App.get<TabManager>(a, "tabs").setHost(App.web(a), "accounts.google.com")
        assertFalse(nav(a, "https://news.example/cb?code=1"))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), "fawrypay.com")
        assertFalse(nav(a, "https://news.example/order/1/thanks"))
    }

    @Test fun aSignInLookingAddressOrPageIsNotASignIn() {
        val a = start(); hit(a, none)
        for (u in listOf("https://login.rotating-ads-4821.example/x", "https://pay.rotating-ads-4821.example/", "https://rotating-ads-4821.example/oauth/ad",
            "https://rotating-ads-4821.example/?client_id=1")) assertTrue(u, nav(a, u))
        // a page that says it is a sign-in page: its address is its own to write (history.replaceState), only the host it started from counts
        App.web(a).loadUrl("https://www.news.example/login/watch?client_id=1&redirect_uri=x")
        assertTrue(nav(a, AD))
    }

    @Test fun aFileNameIsNotADownload() {
        val a = start(); hit(a, none)
        for (u in listOf("https://rotating-ads-4821.example/landing.jpg", "https://rotating-ads-4821.example/go/ad.png?x=1", "https://rotating-ads-4821.example/click.pdf?id=7",
            "https://rotating-ads-4821.example/x.mp4", "https://rotating-ads-4821.example/a.txt", "https://cdn.files.example/get/free-app.apk")) assertTrue(u, nav(a, u))
    }

    @Test fun aTappedLinkToAFileOpensIt() {
        val a = start(); hit(a, link, "https://cdn.files.example/get/movie-subtitles.zip")
        assertFalse(nav(a, "https://cdn.files.example/get/movie-subtitles.zip"))
    }

    @Test fun headerPagesOfTheAppAreTheirOwnLinks() {
        val a = start(com.aib.browser.ASSET_HOST); hit(a, none) // the start page: its tiles are links, however the page was told about them
        assertFalse(nav(a, "https://other.example/"))
    }

    /* ---- no tap at all: scripts, timers and frames that navigate the top window ---- */
    @Test fun redirectsNobodyTappedAreStoppedOnlyWhereAFilmIsOnTheScreen() {
        val a = start()
        assertFalse("an article, a link shortener or a download countdown: a script may send the page on", nav(a, AD, gesture = false))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), "www.films.example")
        film(a)
        assertTrue("a film plays: a frame or timer sending the page away is an ad", nav(a, AD, gesture = false))
        assertTrue(texts(a).contains("فتح"))
        assertFalse("a hop of an allowed navigation", nav(a, AD, gesture = false, redirect = true))
    }

    @Test fun aFilmThePageLoadedButDidNotPlayYetCountsToo() {
        val a = start("www.films.example"); val w = App.web(a)
        a.mediaOf(w).add(com.aib.browser.Media("https://cdn.films.example/master.m3u8", null, true))
        assertTrue(nav(a, AD, gesture = false))
        // a tab behind the one on screen
        val tabs = App.get<TabManager>(a, "tabs"); val first = App.web(a)
        App.call(a, "newTab", null, true); val second = App.web(a)
        assertTrue(second !== first)
        assertFalse("another tab has no film", navIn(second, AD, gesture = false))
        assertTrue("the sleeping tab with the film is guarded the same way", navIn(first, AD, gesture = false))
        assertNotNull(tabs)
    }
    private fun navIn(w: WebView, url: String, gesture: Boolean) = shadowOf(w).webViewClient.shouldOverrideUrlLoading(w, App.req(url, gesture = gesture)).also { ShadowLooper.idleMainLooper() }

    @Test fun framesAndPiecesOfThePageAreNotNavigations() {
        val a = start(); film(a); hit(a, none)
        assertFalse(nav(a, AD, main = false)) // an ad frame navigating itself is the host list's business
        assertEquals(0, App.get<Int>(a, "popupsBlocked"))
    }

    /* ---- vector f: intent:// and market:// ---- */
    /** an address of another app: the app is started (true) or not (false); WebView itself never navigates to it */
    private fun handOff(a: MainActivity, url: String, gesture: Boolean = true): Boolean {
        assertTrue("the WebView does not load it either way", nav(a, url, gesture = gesture))
        return shadowOf(a).nextStartedActivity != null
    }
    @Test fun appHandOffsNobodyTappedAreRefusedAfterATapToo() {
        val a = start(); hit(a, none)
        assertFalse(handOff(a, "intent://scan/#Intent;scheme=zxing;package=com.example.app;end"))
        assertFalse(handOff(a, "market://details?id=com.example.app"))
        assertTrue(texts(a).contains("فتح"))
        assertEquals(2, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun aTappedAppLinkAndPersonalSchemesOpenTheirApp() {
        val a = start()
        val intent = "intent://scan/#Intent;scheme=zxing;package=com.example.app;end"
        hit(a, link, intent); assertTrue(handOff(a, intent))
        hit(a, none)
        for (u in listOf("mailto:someone@example.com", "tel:+966500000000", "sms:+966500000000")) assertTrue(u, handOff(a, u))
    }

    @Test fun appHandOffsWithoutATapStayBlocked() {
        val a = start(); hit(a, none)
        assertFalse(handOff(a, "intent://x/#Intent;package=com.example.app;end", gesture = false))
        assertFalse(handOff(a, "market://details?id=x", gesture = false))
    }

    /* ---- ad hosts that are in the lists ---- */
    @Test fun anAdHostWithTrackingParametersIsNotOpenedByTheAppForTheAd() {
        val a = start(); hit(a, none); val w = App.web(a); val before = shadowOf(w).lastLoadedUrl
        assertTrue(nav(a, "https://known-ads.example/c?utm_source=x&id=2")) // (the tracking cleaner used to reload it by itself: a typed-in page is never checked)
        assertEquals("the ad was not loaded under the cleaner's name", before, shadowOf(w).lastLoadedUrl)
        assertEquals(1, a.blocked)
    }

    /* ---- the person's switch: pop-ups and redirects off for a site ---- */
    @Test fun theSiteSwitchTurnsTheGuardOff() {
        val a = start()
        App.call(a, "setPolicy", "www.news.example", SitePolicy(popups = false))
        hit(a, none)
        assertFalse(nav(a, AD)); assertTrue(handOff(a, "intent://x/#Intent;package=com.example.app;end"))
        film(a); assertFalse(nav(a, AD, gesture = false))
        assertEquals(0, App.get<Int>(a, "popupsBlocked"))
    }

    @Test fun theGlobalSwitchTurnsItOffToo() {
        val a = start(); a.getSharedPreferences("enhance", android.content.Context.MODE_PRIVATE).edit().putBoolean("popups", false).commit()
        hit(a, none); assertFalse(nav(a, AD))
    }

    /** clicks the snackbar's action (a view over the page with this text) */
    private fun clickAction(a: MainActivity, text: String) {
        fun find(v: android.view.View): android.widget.TextView? =
            if (v is android.widget.TextView && v.text.toString() == text && v.isClickable) v
            else if (v is android.view.ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        val b = find(a.window.decorView); assertNotNull("no «$text» button on screen", b); b!!.performClick()
    }
}
