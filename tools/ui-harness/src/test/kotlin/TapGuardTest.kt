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
                    tap: Tap = Tap.NONE, film: Boolean = false, ours: Boolean = false, suspect: Boolean = false) =
        TapGuard.Nav(url, TapGuard.hostOf(url), TapGuard.hostOf(page), gesture, redirect, tap, film, ours, suspect)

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

    @Test fun signInAndPaymentHandOversOfTheKnownServicesPassWithoutALink() {
        for (u in listOf("https://accounts.google.com/o/oauth2/v2/auth?client_id=1",
            "https://appleid.apple.com/auth/authorize?x=1", "https://login.microsoftonline.com/common/oauth2/authorize", "https://github.com/login/oauth/authorize",
            "https://www.paypal.com/checkoutnow?token=EC-1", "https://checkout.stripe.com/c/pay/cs_1", "https://secure.paymob.com/x", "https://acme.okta.com/app/x/sso/saml",
            // gateways of the Gulf / Egypt (Review 1: merchant -> gateway after a JS button)
            "https://fawrypay.com/atfawry/plugin/checkout?token=1", "https://paypage.ngenius-payments.com/?code=1", "https://checkouts.kashier.io/?merchantId=1",
            "https://gateway.knet.com.kw/pay?id=1", "https://secure.telr.com/gateway/process.html?o=1", "https://secure.ccavenue.com/x"))
            assertNull(u, g.sameTab(nav(u)))
    }

    /** Review 2: everything a page can spell itself is not a sign-in: host labels, paths, query parameters, its own address */
    @Test fun whatAPageCanSpellItselfIsNeverASignIn() {
        for (u in listOf("https://login.rotating-ads-4821.example/x", "https://pay.rotating-ads-4821.example/", "https://id.rotating-ads-4821.example/", "https://sso.rotating-ads-4821.example/",
            "https://rotating-ads-4821.example/oauth/ad", "https://rotating-ads-4821.example/login", "https://rotating-ads-4821.example/auth/x", "https://rotating-ads-4821.example/account/x",
            "https://rotating-ads-4821.example/signin", "https://rotating-ads-4821.example/?client_id=1", "https://rotating-ads-4821.example/?redirect_uri=a",
            "https://rotating-ads-4821.example/cb?response_type=code&state=1", "https://login-bonus-win.example/", "https://ads.example/pay-per-click/1", "https://account-ads.example/"))
            assertNotNull(u, g.sameTab(nav(u)))
    }

    @Test fun aSignInPageMaySendThePersonBack() {
        assertNull(g.sameTab(nav("https://news.example/cb?code=1", page = "https://accounts.google.com/signin/oauth")))
        assertNull(g.sameTab(nav("https://news.example/order/1/thanks", page = "https://fawrypay.com/atfawry/plugin/done")))
        assertNotNull("a page that only looks like one (its path, host label) is not one", g.sameTab(nav("https://news.example/cb", page = "https://login.partner.example/x")))
        assertNotNull(g.sameTab(nav("https://news.example/cb", page = "https://partner.example/oauth2/authorize?client_id=1")))
        assertNotNull(g.sameTab(nav("https://news.example/cb", page = "https://partner.example/watch")))
    }

    /** Review 1: a session that ran out sends the person to the sign-in page by script, and a film was loaded earlier on the site */
    @Test fun aSignInHostIsNotAnAdEvenWhenAFilmIsOnTheScreen() {
        assertNull(g.sameTab(nav("https://accounts.google.com/o/oauth2/auth?client_id=1", gesture = false, film = true)))
        assertNotNull(g.sameTab(nav(AD, gesture = false, film = true)))
    }

    /** Review 2: the server decides what an address is, not its file name: a redirector can answer landing.jpg with an ad page */
    @Test fun aFileNameIsNotADownload() {
        for (e in listOf("zip", "pdf", "mp4", "jpg", "png", "txt", "apk")) assertNotNull(e, g.sameTab(nav("https://rotating-ads-4821.example/landing.$e?id=7")))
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

    @Test fun anOverlayBlocksItsAddressWhateverTheWayItIsOpened() {
        g.noteOverlay("https://ads.example/go")
        assertNotNull("a hop of the navigation", g.sameTab(nav("https://ads.example/go", redirect = true, tap = Tap.THE_LINK)))
        assertNotNull("no tap at all", g.sameTab(nav("https://ads.example/go", gesture = false)))
        assertNull("another address of that site is not the layer", g.sameTab(nav("https://ads.example/watch", tap = Tap.THE_LINK)))
    }

    @Test fun aSubmittedGetFormOpensItsPageOnceWithinFiveSeconds() {
        val u = "https://search.partner.example/results?q=movie"
        assertNotNull(g.sameTab(nav(u)))
        g.noteForm("https://search.partner.example/results")
        assertNull(g.sameTab(nav(u)))
        assertNotNull("one grant, one navigation: a second jump to it is a script's", g.sameTab(nav(u)))
        g.noteForm("https://search.partner.example/results")
        assertNotNull("not the form's site at large, only the page the form sends to", g.sameTab(nav("https://www.partner.example/other")))
        assertNotNull("another site is not granted", g.sameTab(nav(AD)))
        now += 5_001
        assertNotNull(g.sameTab(nav(u)))
    }

    @Test fun onlyOneFormGrantIsPendingAtATime() {
        g.noteForm("https://a.partner.example/x"); g.noteForm("https://b.partner.example/y")
        assertNotNull(g.sameTab(nav("https://a.partner.example/x?q=1")))
        assertNull(g.sameTab(nav("https://b.partner.example/y?q=1")))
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
    }

    /** Review 1: the share / pay / join buttons of ordinary sites are scripts, not links */
    @Test fun messengerPaymentAndMeetingAppsNeedATapOnly() {
        for (u in listOf("whatsapp://send?text=x/1", "tg://msg_url?url=x", "fb-messenger://share?link=x", "upi://pay?pa=shop@bank&am=10", "zoommtg://zoom.us/join?confno=1", "msteams://x"))
            assertNull(u, g.app(nav(u, tap = Tap.NONE)))
        assertNotNull("not without a tap", g.app(nav("whatsapp://send?text=x", gesture = false)))
        g.noteOverlay("whatsapp://send?text=ad")
        assertNotNull("not what an invisible layer carries", g.app(nav("whatsapp://send?text=ad", tap = Tap.THE_LINK)))
    }

    @Test fun theStoreAndOpenInAppAreWhatAdsThrowSoTheyNeedTheLink() {
        for (u in listOf("intent://scan/#Intent;scheme=zxing;package=com.ads.app;end", "market://details?id=com.ads.app", "https-not-a-scheme-app://x")) {
            assertNotNull(u, g.app(nav(u, tap = Tap.NONE))); assertNull(u, g.app(nav(u, tap = Tap.THE_LINK)))
        }
    }

    /** Review 1: an install-campaign link answering 302 market:// */
    @Test fun aHopOfATrustedChainMayEndInAnApp() {
        assertNull(g.app(nav("market://details?id=com.example.app", redirect = true)))
        assertNotNull("not when nobody tapped", g.app(nav("market://details?id=com.example.app", redirect = true, gesture = false)))
        assertNotNull("not in a chain a script began", g.app(nav("market://details?id=com.example.app", redirect = true, suspect = true)))
        g.noteOverlay("market://details?id=com.ads.app")
        assertNotNull("not what an invisible layer carries", g.app(nav("market://details?id=com.ads.app", redirect = true)))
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
        assertFalse("the path never counts", TapGuard.signIn("https://rotating-ads-4821.example/oauth/authorize?client_id=1", "rotating-ads-4821.example"))
        assertTrue(TapGuard.signInHost("accounts.google.com")); assertFalse(TapGuard.signInHost(null))
    }

    /* ---- chains: a script's jump to a first-party redirector is allowed (it stays on the site), the 302 away from it is not ---- */
    @Test fun aRedirectHopOfASuspectChainIsJudgedLikeAnyOtherNavigation() {
        assertNull("a hop of a chain a link started", g.sameTab(nav(redirect = true, suspect = false)))
        assertNotNull("a hop of a chain a script began after a tap on no link", g.sameTab(nav(redirect = true, suspect = true)))
        assertNull("sign-in is still sign-in", g.sameTab(nav("https://accounts.google.com/x", redirect = true, suspect = true)))
        assertNull("same site is still same site", g.sameTab(nav("https://m.news.example/x", redirect = true, suspect = true)))
        g.noteOverlay(AD); assertNotNull("an invisible layer's address never passes, hop or not", g.sameTab(nav(redirect = true)))
    }

    @Test fun theNextPageOfASuspectChainMayNotJumpOnByItself() {
        assertNotNull(g.sameTab(nav(gesture = false, suspect = true)))
        assertNull("without the chain: a countdown", g.sameTab(nav(gesture = false)))
    }

    @Test fun whichNavigationsStartAChain() {
        fun start(n: TapGuard.Nav) = g.startsChain(n)
        assertTrue(start(nav("https://www.news.example/go/x", tap = Tap.NONE)))
        assertTrue(start(nav("https://www.news.example/go/x", tap = Tap.OTHER_LINK)))
        assertFalse("the tapped link", start(nav("https://www.news.example/go/x", tap = Tap.THE_LINK)))
        assertFalse("a linked picture", start(nav("https://www.news.example/go/x", tap = Tap.PICTURE_LINK)))
        assertFalse("nobody tapped", start(nav("https://www.news.example/go/x", gesture = false)))
        assertFalse("a hop", start(nav("https://www.news.example/go/x", redirect = true)))
        assertFalse("the app's own page", start(nav("https://www.news.example/go/x", ours = true)))
    }

    /* ---- what the page's guard says about the finger ---- */
    @Test fun theLinkUnderTheFingerIsRememberedForTenSeconds() {
        assertNull("nothing yet", g.reportedLink())
        g.noteLink("https://t.example/abc"); assertEquals("https://t.example/abc", g.reportedLink())
        g.noteLink(""); assertEquals("a finger on no link", "", g.reportedLink())
        g.noteLink("javascript:void(0)"); assertEquals("a script link is no link", "", g.reportedLink())
        g.noteLink("https://t.example/abc"); now += 9_999; assertNotNull(g.reportedLink()); now += 2; assertNull(g.reportedLink())
    }
}
