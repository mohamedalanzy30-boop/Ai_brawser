package com.aib.browser.shield

/**
 * Click-hijack rules (movie sites: "I tap somewhere and another site opens"). Pure decisions, no WebView, no Android: the browser fills in
 * a [Nav] from what WebView says about a navigation and the hit test of the last touch, and asks. A null answer = let it go; text = the
 * reason it is dropped (for the log; the person gets «حُظر انتقال إلى …» with «فتح» and «السماح لهذا الموقع»).
 *
 * A navigation of the page's main frame to ANOTHER SITE is allowed when it is
 *  - a server redirect hop of a chain that began with a tap on a link, a typed address or the like (t.co, l.facebook.com, /url?q=). A chain
 *    that began with a script after a tap that was not on a link ([Nav.suspect]) is judged hop by hop,
 *  - a sign-in / payment hand-over: the destination or the page being left is one of the CLOSED list of identity providers and payment
 *    services (hosts only: a page can write any path, query, host label or page address it likes, so none of those count),
 *  - the link the finger was on (the hit test, or the link the page's own guard saw under the finger), unless the page said it is an invisible layer,
 *  - a GET form the person submitted (the page's guard reports a trusted submit: one grant, 5 s, used up by the first navigation it matches),
 *  - on one of the app's own pages (the start page),
 *  - with no tap behind it and no film on THIS page (link shorteners, "redirecting" pages, download countdowns, session-expired sign-ins).
 * Everything else after a tap (location.href / assign / replace, a script clicking a link, a capture listener on document, a frame
 * navigating the top window, a delayed timer) is dropped. App hand-offs (intent:, market:) need the tapped link itself; the schemes of mail,
 * phone, messengers, payment and meeting apps need a tap only; a hop of a trusted chain may end in an app. Same-site navigation, typed
 * addresses, history, bookmarks and POST forms never come here.
 * The page can only ever TIGHTEN this ([noteOverlay]); what it may say that loosens (a submitted form) or names the tapped link only
 * counts when it comes through the app's bridge with the secret the app gave its own script (Bridge.tapForm / tapLink).
 */
class TapGuard(private val clock: () -> Long = { System.currentTimeMillis() }) {
    /** what the hit test of the last touch says about the address being opened */
    enum class Tap {
        /** the finger was not on a link */
        NONE,
        /** on a link whose address is the one being opened (ignoring #fragment, ?query, trailing "/") */
        THE_LINK,
        /** on a link, but the page is opening something else */
        OTHER_LINK,
        /** on a linked picture and the page's guard said nothing about the link (the hit test only has the picture's own address) */
        PICTURE_LINK
    }

    class Nav(
        val url: String,
        /** host of [url] as WebView parses it (the origin's host for blob:) */
        val host: String?,
        /** host of the page the navigation leaves, as it was when the page started (never read from the page's own address: a page can rewrite that) */
        val pageHost: String?,
        /** the request carries a user gesture, or the finger was on this page a moment ago */
        val gesture: Boolean,
        /** a server redirect hop */
        val redirect: Boolean,
        val tap: Tap,
        /** a film is on THIS document (playing, or a stream it loaded) */
        val film: Boolean,
        /** the page is one of the app's own (start page): its links are the person's */
        val ours: Boolean = false,
        /** the chain this navigation belongs to began with a script after a tap that was not on a link (see [startsChain]) */
        val suspect: Boolean = false,
    )

    private val lock = Any()
    private val overlays = HashMap<String, Long>() // link key -> until
    private var form: Pair<String, Long>? = null // key of the form's action -> until: one grant
    private var link: Pair<String, Long>? = null // the link the page's guard saw under the finger ("" = none) -> until
    private var noticeAt = -1_000_000L

    /** The page reported (assets/tapguard.js) that [url] is an invisible layer over the page: the tapped link that is [url] is no longer a tap on a link. */
    fun noteOverlay(url: String) = synchronized(lock) { prune(overlays); if (overlays.size < MAX_NOTES) overlays[key(url)] = clock() + OVERLAY_MS; Unit }
    fun isOverlay(url: String): Boolean = synchronized(lock) { (overlays[key(url)] ?: return false) > clock() }

    /** The person submitted a GET form whose action is [action] (reported by the page's guard after a tap on its submit button / Enter). One grant at a time. */
    fun noteForm(action: String) = synchronized(lock) {
        if (hostOf(action) == null) return@synchronized
        form = key(action) to clock() + FORM_MS
    }
    private fun takeForm(url: String): Boolean = synchronized(lock) {
        val f = form ?: return false
        if (f.second <= clock()) { form = null; return false }
        if (f.first != key(url)) return false
        form = null; true
    }

    /** The page's guard saw the finger on the link [url] (a trusted pointerdown / click); "" = on no link. */
    fun noteLink(url: String) = synchronized(lock) { link = (if (url.startsWith("javascript:")) "" else url) to clock() + LINK_MS }
    /** The link the page's guard last saw under a finger (null = nothing lately; "" = the finger was on no link). */
    fun reportedLink(): String? = synchronized(lock) { link?.takeIf { it.second > clock() }?.first }

    /** True at most once in 1.5 s: the notices a page asks for are rate limited. */
    fun noticeDue(): Boolean = synchronized(lock) { val t = clock(); if (t - noticeAt < 1_500) false else { noticeAt = t; true } }

    private fun prune(m: HashMap<String, Long>) { val t = clock(); m.entries.removeAll { it.value <= t } }

    /** A navigation of the main frame to an http(s) address (or a blob: of a page). */
    fun sameTab(n: Nav): String? {
        if (n.ours || HostLists.site(n.host) == HostLists.site(n.pageHost)) return null
        if (isOverlay(n.url)) return "the page said it is an invisible layer" // the page can only tighten: this beats every allowance below
        val known = signInHost(n.host) || signInHost(n.pageHost)
        if (n.redirect) return if (n.suspect && !known) "a redirect of a navigation nobody tapped a link for" else null
        if (known) return null
        if (!n.gesture) return when {
            n.film -> "nobody tapped, a film is on the page"
            n.suspect -> "a page that nobody tapped a link for sent the person on"
            else -> null
        }
        if (n.tap == Tap.THE_LINK || n.tap == Tap.PICTURE_LINK) return null
        if (takeForm(n.url)) return null
        return if (n.tap == Tap.OTHER_LINK) "the tap was on another link" else "a tap that is not on this link"
    }

    /** An address of another app (intent:, market:, whatsapp: ...). */
    fun app(n: Nav): String? {
        if (n.ours) return null
        val s = scheme(n.url)
        if (!n.gesture) return "nobody tapped"
        if (s in PERSONAL_SCHEMES) return null // (a mailto: link a ghost covers is still a mail window the person opened)
        if (isOverlay(n.url)) return "the page said it is an invisible layer"
        if (n.redirect && !n.suspect) return null // a hop of a chain that began with the person's tap (an install-campaign link answering 302 market://)
        if (s in APP_SCHEMES) return null
        if (n.tap == Tap.THE_LINK || n.tap == Tap.PICTURE_LINK) return null
        return "an app opened by the page, not by a tap on its link"
    }

    /**
     * Does allowing [n] start a chain the redirect hops after it must be judged for? A navigation that stays on the site but was made by a script
     * after a tap that was not on a link ("/go/x", "/out/x", "/click/x": the first-party redirector of an ad) is allowed, and so is its page,
     * but the server's 302 away from the site (or the page's own next jump) is not trusted just because it follows an allowed hop.
     */
    fun startsChain(n: Nav): Boolean = !n.redirect && !n.ours && n.gesture && n.tap != Tap.THE_LINK && n.tap != Tap.PICTURE_LINK

    companion object {
        private const val OVERLAY_MS = 8_000L
        private const val FORM_MS = 5_000L
        private const val LINK_MS = 10_000L
        /** what a page may have us remember at once (it can call the bridge for as long as the finger was down) */
        private const val MAX_NOTES = 256

        /** Sign-in pages that must open as a real pop-up window (they talk back to the page that opened them); also never a hijack. */
        val AUTH_HOSTS = setOf("accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com", "login.microsoftonline.com",
            "login.live.com", "github.com", "api.twitter.com", "twitter.com", "x.com", "discord.com", "www.linkedin.com", "accounts.spotify.com")

        /** Schemes whose apps only compose a message or dial: a tap on the page is enough. */
        val PERSONAL_SCHEMES = setOf("mailto", "tel", "sms", "smsto", "geo")

        /**
         * Messenger, payment and meeting apps: the "share" / "pay" / "join" buttons of ordinary sites are scripts, not links, so a tap on the
         * page is enough (an app address a ghost layer carries is still refused). The Play Store and "open in app" (intent:, market:) are what
         * ads throw people into: those need the tapped link.
         */
        val APP_SCHEMES = setOf("whatsapp", "tg", "telegram", "fb-messenger", "viber", "skype", "line", "upi", "tez", "gpay", "phonepe", "paytmmp", "bhim",
            "zoommtg", "zoomus", "msteams", "webex")

        private val authSites = AUTH_HOSTS.map { HostLists.site(it) }.toSet()
        /** payment services and identity providers: a CLOSED list (a page can name a path or a host label however it likes, so only the registrable domain counts) */
        private val payers = setOf("paypal.com", "stripe.com", "braintreegateway.com", "adyen.com", "checkout.com", "mollie.com", "klarna.com", "razorpay.com",
            "paytm.com", "paytabs.com", "payfort.com", "moyasar.com", "myfatoorah.com", "hyperpay.com", "paymob.com", "tap.company", "tabby.ai", "tamara.co",
            "fawrypay.com", "atfawry.com", "kashier.io", "knet.com.kw", "ngenius-payments.com", "network.ae", "ccavenue.com", "telr.com", "2checkout.com", "paddle.com",
            "payoneer.com", "skrill.com", "sadad.com", "okta.com", "auth0.com", "onelogin.com", "pingidentity.com", "id.me", "login.gov")

        fun scheme(url: String): String {
            val i = url.indexOf(':')
            return if (i <= 0) "" else url.substring(0, i).lowercase()
        }

        /** the host of an http(s) address (or of the origin a blob: carries), lower case, no port or user name */
        fun hostOf(url: String): String? {
            val i = url.indexOf("://"); if (i < 0) return null
            var a = url.substring(i + 3).substringBefore('/').substringBefore('?').substringBefore('#').substringAfterLast('@')
            a = if (a.startsWith("[")) a.substringBefore(']') + "]" else a.substringBefore(':')
            return a.lowercase().trimEnd('.').ifEmpty { null }
        }

        private fun pathOf(url: String): String {
            val i = url.indexOf("://"); if (i < 0) return ""
            val rest = url.substring(i + 3)
            return "/" + rest.substringAfter('/', "").substringBefore('?').substringBefore('#')
        }

        /** host + path of a web address (what two spellings of one link share); any other address (intent:, market:) is its own key, apart from the #fragment */
        private fun key(url: String): String =
            if (scheme(url).let { it == "http" || it == "https" }) (hostOf(url) ?: "") + pathOf(url).trimEnd('/').lowercase() else url.substringBefore('#')

        /** a known sign-in or payment service (by host: the closed lists above) */
        fun signInHost(host: String?): Boolean {
            val h = (host ?: return false).lowercase()
            return h in AUTH_HOSTS || HostLists.site(h) in payers || HostLists.site(h) in authSites
        }
        /** [signInHost] for an address */
        fun signIn(url: String, host: String?): Boolean = signInHost(host ?: hostOf(url))
    }
}
