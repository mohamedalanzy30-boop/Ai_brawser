package com.aib.browser.shield

/**
 * Click-hijack rules (movie sites: "I tap somewhere and another site opens"). Pure decisions, no WebView, no Android: the browser fills in
 * a [Nav] from what WebView says about a navigation and the hit test of the last touch, and asks. A null answer = let it go; text = the
 * reason it is dropped (for the log; the person gets «حُظر انتقال إلى …» with «فتح»).
 *
 * A navigation of the page's main frame to ANOTHER SITE is allowed when it is
 *  - a server redirect hop of an allowed navigation (t.co, l.facebook.com, /url?q=) or has no tap behind it and no film is loaded
 *    (link shorteners, "redirecting" pages, download countdowns),
 *  - the link the finger was on (or a linked picture), unless the page said that link is an invisible layer,
 *  - a sign-in / payment hand-over (the known sign-in hosts, hosts and paths that look like sign-in, a page that is itself a sign-in page),
 *  - a GET form the person submitted (the page reports it; the grant is for that form's site, a few seconds),
 *  - a document-like download (not an installer),
 *  - on one of the app's own pages (the start page).
 * Everything else after a tap (location.href / assign / replace, a script clicking a link, a capture listener on document, a frame
 * navigating the top window) is dropped. App hand-offs (intent:, market:, any other scheme) need the tapped link itself; mailto: / tel: /
 * sms: / geo: need a tap only. Same-site navigation, typed addresses, history, bookmarks and POST forms never come here.
 * The page can only ever TIGHTEN this ([noteOverlay]); the one thing it may loosen is a form it says the person submitted ([noteForm]).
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
        /** on a linked picture (WebView does not tell the link's own address at once) */
        PICTURE_LINK
    }

    class Nav(
        val url: String,
        /** host of [url] as WebView parses it */
        val host: String?,
        /** host and address of the page the navigation leaves */
        val pageHost: String?,
        val pageUrl: String?,
        /** the request carries a user gesture (a tap in the last seconds) */
        val gesture: Boolean,
        /** a server redirect hop */
        val redirect: Boolean,
        val tap: Tap,
        /** the page has a film (playing, or a stream it loaded) */
        val film: Boolean,
        /** the page is one of the app's own (start page): its links are the person's */
        val ours: Boolean = false,
    )

    private val lock = Any()
    private val overlays = HashMap<String, Long>() // link key -> until
    private val forms = HashMap<String, Long>() // site -> until
    private var noticeAt = -1_000_000L

    /** The page reported (assets/tapguard.js) that [url] is an invisible layer over the page: the tapped link that is [url] is no longer a tap on a link. */
    fun noteOverlay(url: String) = synchronized(lock) { prune(overlays); if (overlays.size < MAX_NOTES) overlays[key(url)] = clock() + OVERLAY_MS; Unit }
    fun isOverlay(url: String): Boolean = synchronized(lock) { (overlays[key(url)] ?: return false) > clock() }

    /** The person submitted a GET form whose action is [action] (reported by the page after a tap on its submit button / Enter). */
    fun noteForm(action: String) = synchronized(lock) { prune(forms); if (forms.size < MAX_NOTES) hostOf(action)?.let { forms[HostLists.site(it)] = clock() + FORM_MS }; Unit }
    private fun formGranted(h: String?): Boolean = synchronized(lock) { (forms[HostLists.site(h)] ?: return false) > clock() }

    /** True at most once in 1.5 s: the notices a page asks for are rate limited. */
    fun noticeDue(): Boolean = synchronized(lock) { val t = clock(); if (t - noticeAt < 1_500) false else { noticeAt = t; true } }

    private fun prune(m: HashMap<String, Long>) { val t = clock(); m.entries.removeAll { it.value <= t } }

    /** A navigation of the main frame to an http(s) address. */
    fun sameTab(n: Nav): String? {
        if (n.ours || HostLists.site(n.host) == HostLists.site(n.pageHost)) return null
        if (n.redirect) return null
        if (!n.gesture) return if (n.film) "nobody tapped, a film is on the page" else null
        if (isOverlay(n.url)) return "the page said it is an invisible layer" // the page can only tighten: this beats every allowance below
        if (n.tap == Tap.THE_LINK || n.tap == Tap.PICTURE_LINK) return null
        if (signIn(n.url, n.host) || signInPage(n.pageUrl, n.pageHost)) return null
        if (formGranted(n.host)) return null
        if (document(n.url)) return null
        return if (n.tap == Tap.OTHER_LINK) "the tap was on another link" else "a tap that is not on this link"
    }

    /** An address of another app (intent:, market:, whatsapp: ...). */
    fun app(n: Nav): String? {
        if (n.ours) return null
        if (!n.gesture) return "nobody tapped"
        if (scheme(n.url) in PERSONAL_SCHEMES) return null // (a mailto: link a ghost covers is still a mail window the person opened)
        if (isOverlay(n.url)) return "the page said it is an invisible layer"
        if (n.tap == Tap.THE_LINK || n.tap == Tap.PICTURE_LINK) return null
        return "an app opened by the page, not by a tap on its link"
    }

    companion object {
        private const val OVERLAY_MS = 8_000L
        private const val FORM_MS = 5_000L
        /** what a page may have us remember at once (it can call the bridge for as long as the finger was down) */
        private const val MAX_NOTES = 256

        /** Sign-in pages that must open as a real pop-up window (they talk back to the page that opened them); also never a hijack. */
        val AUTH_HOSTS = setOf("accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com", "login.microsoftonline.com",
            "login.live.com", "github.com", "api.twitter.com", "twitter.com", "x.com", "discord.com", "www.linkedin.com", "accounts.spotify.com")

        /** Schemes whose apps only compose a message or dial: a tap on the page is enough. */
        val PERSONAL_SCHEMES = setOf("mailto", "tel", "sms", "smsto", "geo")

        private val authSites = AUTH_HOSTS.map { HostLists.site(it) }.toSet()
        private val payers = setOf("paypal.com", "stripe.com", "braintreegateway.com", "adyen.com", "checkout.com", "mollie.com", "klarna.com", "razorpay.com",
            "paytm.com", "paytabs.com", "payfort.com", "moyasar.com", "myfatoorah.com", "hyperpay.com", "paymob.com", "tap.company", "tabby.ai", "tamara.co")
        private val signInLabels = setOf("login", "signin", "sign-in", "sso", "auth", "accounts", "account", "id", "idp", "oauth", "secure", "pay", "payment", "payments",
            "checkout", "billing", "identity", "myaccount")
        private val signInSegments = setOf("oauth", "oauth2", "authorize", "saml", "saml2", "sso", "openid", "openid-connect", "login", "signin", "sign-in", "logon")
        private val signInFirstSegments = setOf("auth", "connect", "idp", "cas", "account", "accounts")
        private val signInQuery = Regex("(^|&)(client_id|redirect_uri|response_type|samlrequest|samlresponse|relaystate|oauth_token|code_challenge)=", RegexOption.IGNORE_CASE)
        /** documents and media: a download a page starts by script. Installers and scripts (apk, exe, msi, dmg, jar ...) are left out on purpose. */
        private val documentExt = setOf("zip", "rar", "7z", "tar", "gz", "tgz", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "csv", "txt", "epub", "mobi",
            "mp3", "m4a", "flac", "wav", "ogg", "mp4", "mkv", "avi", "mov", "webm", "m4v", "srt", "vtt", "jpg", "jpeg", "png", "gif", "webp", "torrent")

        fun scheme(url: String): String {
            val i = url.indexOf(':')
            return if (i <= 0) "" else url.substring(0, i).lowercase()
        }

        /** the host of an http(s) address, lower case, no port or user name */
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

        /** a sign-in or payment hand-over (hosts and paths of identity providers, OAuth / SAML parameters, known payment services) */
        fun signIn(url: String, host: String?): Boolean {
            val h = (host ?: hostOf(url) ?: return false).lowercase()
            if (h in AUTH_HOSTS || HostLists.site(h) in payers || HostLists.site(h) in authSites) return true
            if (h.substringBefore('.') in signInLabels && '.' in h) return true
            val segs = pathOf(url).split('/').filter { it.isNotEmpty() }.map { it.lowercase() }
            if (segs.any { it in signInSegments } || (segs.firstOrNull() in signInFirstSegments)) return true
            return signInQuery.containsMatchIn(url.substringAfter('?', "").substringBefore('#'))
        }

        /** the page is itself a sign-in page (its JS hands the person back to the site that asked) */
        fun signInPage(url: String?, host: String?): Boolean = (url != null || host != null) && signIn(url ?: "", host)

        /** the address of a document / media file (an installer is not one) */
        fun document(url: String): Boolean {
            val last = pathOf(url).substringAfterLast('/')
            return last.contains('.') && last.substringAfterLast('.').lowercase() in documentExt
        }
    }
}
