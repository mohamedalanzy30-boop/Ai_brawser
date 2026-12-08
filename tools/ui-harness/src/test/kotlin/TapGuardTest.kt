import com.aib.browser.shield.TapGuard
import com.aib.browser.shield.TapGuard.Tap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The click-hijack decisions (shield/TapGuard.kt): pure JVM, a fake clock. The WebView side is AdClickTest, the page side engine-tests/tapguard-*.js. */
class TapGuardTest {
    private var now = 1_000L
    private val g = TapGuard { now }
    private val AD = "https://rotating-ads-4821.example/click?id=7"

    private fun nav(url: String = AD, page: String = "https://www.news.example/watch", gesture: Boolean = true, redirect: Boolean = false,
                    tap: Tap = Tap.NONE, film: Boolean = false, ours: Boolean = false) =
        TapGuard.Nav(url, TapGuard.hostOf(url), TapGuard.hostOf(page), page, gesture, redirect, tap, film, ours)

    /* ---- sameTab: the decision matrix ---- */
    @Test fun aTapThatIsNotOnTheLinkIsDropped() {
        assertNotNull(g.sameTab(nav(tap = Tap.NONE)))
        assertNotNull("a tap on some other link", g.sameTab(nav(tap = Tap.OTHER_LINK)))
        assertNull(g.sameTab(nav(tap = Tap.THE_LINK)))
        assertNull("a linked picture", g.sameTab(nav(tap = Tap.PICTURE_LINK)))
    }

    @Test fun sameSiteAndTheAppsOwnPagesAreNeverTouched() {
        for (t in Tap.values()) for (film in listOf(true, false)) for (gesture in listOf(true, false)) {
            assertNull(g.sameTab(nav("https://m.news.example/next", tap = t, film = film, gesture = gesture)))
            assertNull(g.sameTab(nav(AD, tap = t, film = film, gesture = gesture, ours = true)))
        }
        assertNull("registrable domain, not the exact host", g.sameTab(nav("https://news.example/", page = "https://www.news.example/x")))
        assertNotNull("a look-alike is another site", g.sameTab(nav("https://news.example.evil.example/")))
        assertNotNull(g.sameTab(nav("https://evilnews.example/")))
    }

    @Test fun serverRedirectHopsGoOn() {
        for (t in Tap.values()) assertNull(g.sameTab(nav(tap = t, redirect = true)))
        assertNull(g.sameTab(nav(tap = Tap.NONE, redirect = true, gesture = false, film = true)))
    }

    @Test fun withoutATapOnlyAFilmMakesItAnAd() {
        assertNull("an article, a shortener, a countdown", g.sameTab(nav(gesture = false)))
        assertNotNull("a film on the page", g.sameTab(nav(gesture = false, film = true)))
        assertNull("a film but a tap: the tap rules decide", g.sameTab(nav(tap = Tap.THE_LINK, film = true)))
    }

    @Test fun signInAndPaymentHandOversPassWithoutALink() {
        for (u in listOf("https://accounts.google.com/o/oauth2/v2/auth?client_id=1",
            "https://appleid.apple.com/auth/authorize?x=1", "https://login.microsoftonline.com/common/oauth2/authorize",
            "https://www.paypal.com/checkoutnow?token=EC-1", "https://checkout.stripe.com/c/pay/cs_1", "https://pay.mada.example/session/1",
            "https://login.partner.example/anything", "https://sso.partner.example/", "https://id.partner.example/",
            "https://partner.example/oauth2/authorize?x=1", "https://partner.example/saml/login", "https://partner.example/sso/start",
            "https://partner.example/auth/google", "https://partner.example/connect/authorize", "https://partner.example/cb?client_id=7&state=1",
            "https://partner.example/x?redirect_uri=https%3A%2F%2Fa.example", "https://partner.example/x?response_type=code&state=1"))
            assertNull(u, g.sameTab(nav(u)))
    }

    @Test fun anAdWithSignInInTheMiddleOfItsNameIsStillAnAd() {
        for (u in listOf("https://rotating-ads-4821.example/click?id=7", "https://login-bonus-win.example/", "https://ads.example/pay-per-click/1",
            "https://bestauthdeals.example/", "https://ads.example/go/login-now", "https://ads.example/c?utm_source=login&code=1",
            "https://account-ads.example/", "https://ads.example/", "https://track.example/click/authors"))
            assertNotNull(u, g.sameTab(nav(u)))
    }

    @Test fun aSignInPageMaySendThePersonBack() {
        assertNull(g.sameTab(nav("https://news.example/cb?code=1", page = "https://accounts.google.com/signin/oauth")))
        assertNull(g.sameTab(nav("https://news.example/cb", page = "https://login.partner.example/x")))
        assertNull(g.sameTab(nav("https://news.example/cb", page = "https://partner.example/oauth2/authorize?client_id=1")))
        assertNotNull(g.sameTab(nav("https://news.example/cb", page = "https://partner.example/watch")))
    }

    @Test fun documentDownloadsPassInstallersDoNot() {
        for (e in listOf("zip", "pdf", "srt", "mp4", "MP3", "torrent", "epub")) assertNull(e, g.sameTab(nav("https://files.example/get/a.$e?t=1#x")))
        for (e in listOf("apk", "exe", "msi", "dmg", "jar", "bat", "sh", "html", "php")) assertNotNull(e, g.sameTab(nav("https://files.example/get/a.$e")))
        assertNotNull("a dot in the host is not an extension", g.sameTab(nav("https://files.example")))
        assertNotNull("the query is not the file name", g.sameTab(nav("https://files.example/get?f=a.zip")))
        assertTrue(TapGuard.document("https://x.example/a/b.pdf")); assertFalse(TapGuard.document("https://x.example/a/b.apk"))
    }

    /* ---- what the page says: it can only tighten, except for the form it submitted ---- */
    @Test fun anInvisibleLayerTheTappedLinkWasOnIsDropped() {
        assertNull(g.sameTab(nav(tap = Tap.THE_LINK)))
        g.noteOverlay("https://rotating-ads-4821.example/click?id=7")
        assertTrue(g.isOverlay(AD))
        assertNotNull("the link the finger was on is the layer", g.sameTab(nav(tap = Tap.THE_LINK)))
        assertNotNull("a linked picture too", g.sameTab(nav(tap = Tap.PICTURE_LINK)))
        assertNotNull("even a sign-in looking address (the page can only tighten)", run {
            g.noteOverlay("https://accounts.google.com/o/oauth2/auth"); g.sameTab(nav("https://accounts.google.com/o/oauth2/auth", tap = Tap.THE_LINK))
        })
        assertNull("another link of the page is not affected", g.sameTab(nav("https://legit.example/story", tap = Tap.THE_LINK)))
    }

    @Test fun anOverlayIsRememberedForEightSecondsAndSpellingsOfTheLinkShareIt() {
        g.noteOverlay("https://ads.example/Go/")
        assertTrue(g.isOverlay("https://ads.example/go"))
        assertTrue(g.isOverlay("https://ADS.example/go#frag"))
        assertTrue("the query of an address is not part of the layer", g.isOverlay("https://ads.example/go?a=1"))
        assertFalse(g.isOverlay("https://ads.example/go/other"))
        assertFalse(g.isOverlay("https://other.example/go"))
        now += 7_999; assertTrue(g.isOverlay("https://ads.example/go"))
        now += 2; assertFalse(g.isOverlay("https://ads.example/go"))
    }

    @Test fun anOverlayDoesNotBlockAnythingWithoutAGestureOrAFilm() {
        g.noteOverlay("https://ads.example/go")
        assertNull("a hop of the navigation", g.sameTab(nav("https://ads.example/go", redirect = true, tap = Tap.THE_LINK)))
        assertNull("no tap and no film: not a hijack", g.sameTab(nav("https://ads.example/go", gesture = false)))
    }

    @Test fun aSubmittedGetFormOpensItsSiteForFiveSeconds() {
        val u = "https://search.partner.example/results?q=movie"
        assertNotNull(g.sameTab(nav(u)))
        g.noteForm("https://search.partner.example/results")
        assertNull(g.sameTab(nav(u)))
        assertNull("any address of that site (the form may redirect)", g.sameTab(nav("https://www.partner.example/other")))
        assertNotNull("another site is not granted", g.sameTab(nav(AD)))
        now += 5_001
        assertNotNull(g.sameTab(nav(u)))
    }

    @Test fun aFormGrantDoesNotBeatAnOverlay() {
        g.noteForm("https://ads.example/search"); g.noteOverlay("https://ads.example/search?q=1")
        assertNotNull(g.sameTab(nav("https://ads.example/search?q=1")))
    }

    @Test fun aFormActionThatIsNotAnAddressGrantsNothing() {
        for (a in listOf("", "javascript:void(0)", "about:blank", "/relative")) g.noteForm(a)
        assertNotNull(g.sameTab(nav(AD)))
        assertNotNull(g.sameTab(nav("https://x.example/")))
    }

    @Test fun grantsAreBounded() {
        repeat(5_000) { g.noteOverlay("https://ads.example/$it"); g.noteForm("https://s$it.example/") ; now += 100 }
        assertTrue("old entries are dropped as new ones come", g.isOverlay("https://ads.example/4999"))
        assertFalse(g.isOverlay("https://ads.example/0"))
    }

    @Test fun aPageCannotMakeUsRememberWithoutLimit() {
        repeat(5_000) { g.noteOverlay("https://ads.example/$it"); g.noteForm("https://site$it.example/") }
        assertTrue(g.isOverlay("https://ads.example/0")); assertFalse("past the cap: dropped, nothing grows", g.isOverlay("https://ads.example/4999"))
        now += 8_001; g.noteOverlay("https://ads.example/new"); assertTrue("the room comes back as entries expire", g.isOverlay("https://ads.example/new"))
    }

    @Test fun noticesAreRateLimited() {
        assertTrue(g.noticeDue()); assertFalse(g.noticeDue())
        now += 1_499; assertFalse(g.noticeDue())
        now += 2; assertTrue(g.noticeDue()); assertFalse(g.noticeDue())
    }

    /* ---- other apps ---- */
    @Test fun appAddressesNeedTheTappedLink() {
        val i = "intent://scan/#Intent;scheme=zxing;package=com.ads.app;end"
        assertNotNull(g.app(nav(i, gesture = false)))
        assertNotNull("a tap on the page that is not this link", g.app(nav(i, tap = Tap.NONE)))
        assertNotNull(g.app(nav(i, tap = Tap.OTHER_LINK)))
        assertNull(g.app(nav(i, tap = Tap.THE_LINK)))
        assertNull(g.app(nav("market://details?id=com.ads.app", tap = Tap.PICTURE_LINK)))
        assertNull("the app's own page", g.app(nav(i, ours = true, gesture = false)))
    }

    @Test fun mailAndPhoneLinksOnlyNeedATap() {
        for (u in listOf("mailto:a@b.example", "tel:+966500000000", "sms:+966500000000?body=x", "smsto:+966500000000", "geo:21.5,39.1"))
            assertNull(u, g.app(nav(u, tap = Tap.NONE)))
        assertNotNull("not without a tap", g.app(nav("mailto:a@b.example", gesture = false)))
        assertNotNull("whatsapp is an app, not a personal scheme", g.app(nav("whatsapp://send?text=x", tap = Tap.NONE)))
    }

    @Test fun anAppAddressTheLayerCarriesIsDroppedUnlessItIsAMailLink() {
        g.noteOverlay("market://details?id=com.ads.app")
        assertNotNull(g.app(nav("market://details?id=com.ads.app", tap = Tap.THE_LINK)))
        assertNull(g.app(nav("market://details?id=com.other", tap = Tap.THE_LINK)))
    }

    /* ---- helpers ---- */
    @Test fun hostParsing() {
        assertEquals("a.example", TapGuard.hostOf("https://User:pw@A.Example:8443/p?q#f"))
        assertEquals("a.example", TapGuard.hostOf("http://a.example./"))
        assertEquals("[::1]", TapGuard.hostOf("http://[::1]:80/x"))
        assertNull(TapGuard.hostOf("mailto:a@b.example")); assertNull(TapGuard.hostOf("https://"))
        assertEquals("a.example", TapGuard.hostOf("https://a.example?x=1")); assertEquals("a.example", TapGuard.hostOf("https://a.example#x"))
        assertEquals("a.example", TapGuard.hostOf("https://evil.example@a.example/"))
    }

    @Test fun schemes() {
        assertEquals("intent", TapGuard.scheme("INTENT://x")); assertEquals("", TapGuard.scheme("//x")); assertEquals("", TapGuard.scheme("nocolon"))
    }

    @Test fun theKnownSignInHostsMovedFromTheChromeAreStillThere() {
        for (h in listOf("accounts.google.com", "appleid.apple.com", "github.com", "login.microsoftonline.com")) assertTrue(h, h in TapGuard.AUTH_HOSTS)
        assertTrue(TapGuard.signIn("https://github.com/login/oauth", "github.com"))
        assertFalse(TapGuard.signIn("https://rotating-ads-4821.example/click", "rotating-ads-4821.example"))
        assertTrue("a page without an address is judged by its host", TapGuard.signInPage(null, "accounts.google.com"))
        assertFalse(TapGuard.signInPage(null, null))
    }
}
