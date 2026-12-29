package com.aib.browser

import android.graphics.Bitmap
import android.net.Uri
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.Stealth
import com.aib.browser.shield.TapGuard
import com.aib.browser.shield.UrlCleaner
import java.io.FileNotFoundException

/* Every request and navigation of every page (WebViewClient): protection (lists, https, tracking parameters,
 * adult filter), the start page and app files, error pages, renderer crashes, page start / finish. */

/** An address the way both we and WebView write it: host case, a trailing "/" (WebView adds one to "https://a.com") and the
 *  #fragment do not count; the ?query only when asked. */
internal fun docKey(url: String?, query: Boolean = true): String {
    val u = Uri.parse((url ?: "").substringBefore('#'))
    return (u.host ?: "").lowercase() + (if (u.port >= 0) ":${u.port}" else "") + (u.encodedPath ?: "").trimEnd('/') +
        (if (query && u.encodedQuery != null) "?${u.encodedQuery}" else "")
}

/** The site's name in the problems log: its host without "www." (the start of the address when it has no host). */
internal fun siteName(u: Uri): String = u.host?.lowercase()?.removePrefix("www.")?.takeIf { it.isNotEmpty() } ?: u.toString().take(60)
/** the site a problem is logged under: a private tab's is never named (PrivateTabs) */
internal fun MainActivity.siteOf(view: WebView, u: Uri): String = if (isPrivate(view)) "علامة خاصة" else siteName(u)

/**
 * The app's files a page may load from https://$ASSET_HOST/ (plan 5.5), with their type; any other path is 404. Before, every
 * file of assets/ went to any site that asked (the page scripts, the ad stand-ins, the self-test film, the NPU models). Listed:
 * the start page's logo. The start page, its page pictures and the WebView test page are answered before this list.
 */
internal fun assetMime(path: String): String? = when {
    path == "brand/logo.webp" -> "image/webp"
    else -> null
}
/** assets/rtcleak.html with the proxy's state written in (ready, applying, failed or off: [ProxyGate.Phase]) */
internal fun rtcLeakPage(open: () -> java.io.InputStream): WebResourceResponse {
    val state = ProxyNet.gate.phase.name.lowercase()
    val html = try { open().use { it.readBytes().toString(Charsets.UTF_8) } }
        catch (e: java.io.IOException) { return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream()) }
    return WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"),
        html.replace("'AIB_PROXY_STATE'", "'$state'").byteInputStream())
}
/** The answer to a page asking for the app file [path] (no leading "/"): a listed one from [open], anything else 404. */
internal fun assetResponse(path: String, open: (String) -> java.io.InputStream): WebResourceResponse {
    val cors = mapOf("Access-Control-Allow-Origin" to "*")
    val mime = assetMime(path) ?: return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", cors, "".byteInputStream())
    return try { WebResourceResponse(mime, null, 200, "OK", cors, open(path)) }
    catch (e: FileNotFoundException) { WebResourceResponse("text/plain", "utf-8", 404, "Not Found", cors, "".byteInputStream()) }
}

internal class PageClient(private val a: MainActivity) : WebViewClient() {
    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
        a.proxy.block(request, view)?.let { return it } // fail closed: a wanted proxy that is not in force means no page goes out (explanation page instead)
        val u = request.url
        if (request.isForMainFrame) a.askedAt[view] = android.os.SystemClock.uptimeMillis() // what comes after it is the new page's (pageBegan)
        // the adult filter for pages that never ask shouldOverrideUrlLoading (typed, history, links from other apps, restored
        // pages); right after a cold start it waits for the list (this is WebView's network thread, at most 3 s)
        if (request.isForMainFrame && a.adultOn) {
            if (a.adultReady.count > 0) try { a.adultReady.await(3, java.util.concurrent.TimeUnit.SECONDS) } catch (e: InterruptedException) { }
            if (a.isAdult(u.host)) { a.blocked++; return WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"), a.blockedHtml(u.host).byteInputStream()) }
        }
        val ph = a.tabHost(view); val ab = a.adblockFor(ph) // the rule of the page's site (site settings / «الموقع لا يعمل؟»)
        // the first page after a cold start loads while the 320k-host list is still being read: wait for it (here: WebView's network thread, at most 3 s); the app's own pages never need it
        if (ab && u.host != ASSET_HOST && (u.scheme == "http" || u.scheme == "https")) a.awaitAdList()
        if (!(ab && a.isAd(u.host))) a.noteMedia(view, request)
        // anti-adblock libraries are often served from the site itself: answer them with a stand-in that says "no blocker"
        if (ab && !request.isForMainFrame && Stealth.isAntiAdblock(u.toString())) return a.fakeResponse(request)
        if (!request.isForMainFrame && ((ab && a.isAd(u.host) && !a.isAd(ph)) || a.isAdult(u.host))) {
            a.blocked++
            return a.fakeResponse(request)
        }
        if (u.host == "fonts.gstatic.com" && request.method == "GET") return a.proxyFont(request)
        if (u.host != ASSET_HOST) return null
        val path = u.path.orEmpty().trimStart('/')
        // the start page is built for each load; only it may show the page pictures (another site asking for one gets nothing)
        if (path == "start" && request.isForMainFrame) return WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"),
            StartPage.html(a, a.hist, a.blockedTotal(), a.engineLabels[a.engine()], a.isPrivate(view)).byteInputStream())
        // the WebView test page from adb (MainActivity.webTest); the file is only in debug builds
        if (path == "webtest" && a.webTest != 0 && request.isForMainFrame) return try {
            WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"), a.assets.open("webtest.html"))
        } catch (e: java.io.IOException) { WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream()) }
        // the WebRTC leak test (plan 5.1; release builds too): the page learns the proxy's state from the app
        if (path == "rtcleak" && request.isForMainFrame) return rtcLeakPage { a.assets.open("rtcleak.html") }
        // the open-source licenses (plan 6.1): the list and each full text, as pages of their own
        if ((path == "licenses" || path.startsWith("licenses/")) && request.isForMainFrame) return Licenses.response(path) { a.assets.open("licenses/$it") }
        // reading mode (✨ menu): an article the app made from the page, kept in memory under a random id; a main frame only
        if (path.startsWith("${Reader.PATH}/") && request.isForMainFrame) return Reader.response(path)
        if (path.startsWith("thumb/")) {
            val f = java.io.File(a.hist.thumbDir, path.substringAfter("thumb/"))
            val fromStart = request.requestHeaders["Referer"]?.let { StartPage.isStart(it) } == true
            return if (fromStart && f.parentFile == a.hist.thumbDir && f.isFile) WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "no-store"), f.inputStream())
                else WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream())
        }
        return assetResponse(path) { a.assets.open(it) }
    }
    /**
     * WebView reports the failure first and brings its own «Webpage not available» in a moment later. A load started in between was lost to that
     * page about once in five times on a slow device, so what opens instead waits for it ([MainActivity.afterError], [doUpdateVisitedHistory]).
     */
    override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
        if (req.isForMainFrame || req.url.host == ASSET_HOST) a.addLog("[LOAD ERROR] ${a.logUrl(view, req.url)} -> ${err.description}")
        // a page that a button opened and that failed is logged under the site, with the button in the detail (pages failing on their own are not logged)
        if (req.isForMainFrame) ActionLog.recentAction(10_000)?.let { ActionLog.problem(ActionLog.Kind.FAIL, a.siteOf(view, req.url), "الصفحة لم تفتح: ${err.description} (${err.errorCode})\nبعد «$it»") }
        // the site has no working https: open its plain http page (old sites, some movie mirrors)
        val host = req.url.host
        // only when https itself cannot be reached or negotiated: a DNS failure, a timeout or a flaky network says nothing about https
        val httpsMissing = err.errorCode == WebViewClient.ERROR_CONNECT || err.errorCode == WebViewClient.ERROR_FAILED_SSL_HANDSHAKE
        if (req.isForMainFrame && req.url.scheme == "https" && host != null && host in a.upgraded && httpsMissing && a.upgradedUrl[view]?.let { docKey(it) == docKey(req.url.toString()) } == true) { // only the page WE turned into https
            a.upgraded.remove(host); a.noHttps.add(host)
            a.addLog("[AIB] ${a.logUrl(view, host)} has no https, using http")
            val http = req.url.buildUpon().scheme("http").build().toString()
            a.afterError[view] = req.url.toString() to { a.load(http, view) }
            return
        }
        // the tab on screen: a clear page with "try again" instead of WebView's grey error (Safe Browsing keeps its own warning)
        if (req.isForMainFrame && err.errorCode != WebViewClient.ERROR_UNSAFE_RESOURCE) {
            val (title, detail) = ErrorPage.reason(err.errorCode, a.online())
            val page = ErrorPage.html(req.url.toString(), title, detail, "${err.description} (${err.errorCode})")
            a.afterError[view] = req.url.toString() to { if (view === a.web) a.showErrorPage(view, req.url.toString(), page) }
        }
    }
    /**
     * A certificate the phone does not trust: never "continue anyway"; the page says why (sub-resources are just refused).
     * But when WE turned the address into https (it was typed or linked as http), a certificate error on that very page means
     * the site simply has no working https: the http page it asked for opens, as it would have without the upgrade.
     */
    override fun onReceivedSslError(view: WebView, handler: android.webkit.SslErrorHandler, error: android.net.http.SslError) {
        handler.cancel()
        val up = a.upgradedUrl[view]; val host = Uri.parse(error.url).host
        if (up != null && host != null && docKey(error.url) == docKey(up)) {
            a.upgradedUrl.remove(view); a.upgraded.remove(host); a.noHttps.add(host)
            a.addLog("[AIB] ${a.logUrl(view, host)} has no valid https certificate, using http")
            a.load(Uri.parse(error.url).buildUpon().scheme("http").build().toString(), view)
            return
        }
        a.addLog("[AIB] certificate refused (${error.primaryError}): ${a.logUrl(view, error.url)}")
        if (view === a.web && error.url.trimEnd('/') == a.mainTarget?.trimEnd('/'))
            a.showErrorPage(view, error.url, ErrorPage.html(error.url, "اتصال غير آمن", "شهادة أمان هذا الموقع غير موثوقة (منتهية أو مزوّرة أو لموقع آخر)، فأوقف المتصفح الاتصال ليحمي بياناتك.", "SSL error ${error.primaryError}", retry = false))
    }
    /** The proxy's password challenge (the host asking is the proxy): answered only for the person's own proxy, twice at most. */
    override fun onReceivedHttpAuthRequest(view: WebView, handler: android.webkit.HttpAuthHandler, host: String?, realm: String?) {
        if (a.proxy.answerAuth(handler, host)) return
        super.onReceivedHttpAuthRequest(view, handler, host, realm)
    }
    override fun onReceivedHttpError(view: WebView, req: WebResourceRequest, resp: WebResourceResponse) {
        if (resp.responseHeaders?.containsKey(ProxyRuntime.BLOCK_HEADER) == true) return // our own "proxy not ready" page, not a site's error
        if (req.url.host == ASSET_HOST || req.isForMainFrame) a.addLog("[HTTP ${resp.statusCode}] ${a.logUrl(view, req.url)}")
        if (req.isForMainFrame && resp.statusCode >= 400) ActionLog.recentAction(10_000)?.let { ActionLog.problem(ActionLog.Kind.FAIL, a.siteOf(view, req.url), "الموقع ردّ بخطأ ${resp.statusCode}\nبعد «$it»") }
    }
    override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
        a.addLog("[CRASH] WebView renderer gone, didCrash=${detail.didCrash()}")
        // a background tab: only its page is dropped; it reopens from its address when picked
        if (view !== a.web) { a.tabs.dropDead(view); return true }
        ActionLog.problem(ActionLog.Kind.CRASH, ActionLog.recentAction(5_000) ?: "محرك الصفحة", (if (detail.didCrash()) "محرك الصفحة انهار" else "أغلق Android محرك الصفحة لنقص الذاكرة") + ", أُعيد فتح الصفحة\n${a.logUrl(view, view.url?.let { Uri.parse(it).host })}")
        // the page engine died (out of memory or a crash): reopen the same page in a fresh screen instead of staying blank
        // a page that kills the renderer again right after a restore is not reopened (no endless crash loop)
        val again = System.currentTimeMillis() - a.prefs.getLong("restoreAt", 0) < 15_000
        // (a private tab's page is not reopened: it would come back as an ordinary tab; the private tabs close with the old screen,
        // and the ordinary tab that takes its place comes back as it was: nothing is loaded over it)
        a.prefs.edit().apply { if (a.isPrivate(view)) remove("restoreUrl") else putString("restoreUrl", if (again) StartPage.URL else (view.url ?: StartPage.URL)) }.putLong("restoreAt", System.currentTimeMillis()).apply()
        a.ui.post { a.recreate() }
        return true
    }
    override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
        val scheme = req.url.scheme ?: ""
        if (req.url.toString() == StartPage.EDIT) { if (view === a.web && StartPage.isStart(view.url)) a.startEdit(); return true } // the start page's search capsule
        // the explanation page's «إيقاف الوسيط»: a site can contain that link too, so it only asks (a dialog; nothing changes without the tap on it)
        if (req.url.toString() == ProxyNet.OFF_URL) { a.proxy.offLink(view, req); return true } // (a tap on our own explanation page asks; anything else is ignored)
        if (scheme !in webSchemes) {
            // intent://, market:// ... : ads use these to throw you into Chrome or the Play Store
            if (a.popupsFor(a.tabHost(view)) && (!req.hasGesture() || req.url.toString().contains("package=com.android.chrome"))) {
                a.popupsBlocked++; a.addLog("[AIB] blocked app redirect $scheme://${req.url.host}"); return true
            }
            if (a.tapStops(view, req)) return true // a tap that was not on this link (a ghost layer, a script): «حُظر انتقال إلى …»
            a.openInApp(req.url.toString(), view, req.hasGesture()); return true
        }
        if (req.isForMainFrame && a.isAdult(req.url.host)) { a.blockedPage(req.url.host, view); return true }
        val ph = a.tabHost(view)
        // pop-under / redirect ads: a frame or the page jumping to an ad host is dropped (before the tracking cleaner below: it reloads an address by itself, which nobody checks)
        if (a.adblockFor(ph) && a.isAd(req.url.host) && !a.isAd(ph)) { a.blocked++; a.addLog("[AIB] blocked ad redirect ${req.url.host}"); return true }
        // another site after a tap that was not on that link, or (a film on the page) with no tap at all: an ad redirect (TapGuard)
        if (req.isForMainFrame && a.tapStops(view, req)) return true
        if (req.isForMainFrame && a.on("protect")) { // tracking parameters off, http -> https: load() does both
            val upgrade = scheme == "http" && !req.isRedirect && req.url.host !in a.noHttps
            if (upgrade || UrlCleaner.cleanUrl(req.url) != null) { // (the same navigation again, cleaned: a chain a script began stays that chain)
                val chain = a.suspectAt[view]; a.load(req.url.toString(), view, upgrade = !req.isRedirect); if (chain != null) a.suspectAt[view] = chain
                return true
            }
        }
        if (req.isForMainFrame) { a.applySite(view, req.url.host); if (view === a.web) a.mainTarget = req.url.toString() } // dark mode / cookies / desktop of the site about to open
        return false
    }
    override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
        val host = Uri.parse(url).host ?: if (url.startsWith("blob:")) TapGuard.hostOf(url) else null // (a blob: page belongs to the site that made it: it must not look like a new site, which forgets the film and the page)
        a.pageBegan(view) // a new document: its own film (NativeHandoff.kt), its own taps (TapGate.kt)
        a.afterError.remove(view) // (the failed page's own start came before its error)
        if (view === a.web) { a.htmlAsFiles = 0; a.errorPageFor = if (a.errorLoading) url else null; a.errorLoading = false; a.hideFind() }
        a.applySite(view, host)
        a.fileAccessFor(view, url) // files only for a saved page (WebView reads it when the load goes out: set before it too, where that is ours)
        if (view !== a.web) { // a background tab: its own videos, nothing on screen changes
            if (a.site(host) != a.site(a.tabs.hostOf(view))) a.leftSite(view)
            a.tabs.setHost(view, host)
            if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) a.injectFallback(view)
            return
        }
        if (a.site(host) != a.site(a.pageHost)) { a.videoPlaying = false; a.leftSite(view); a.keepScreenOn(false); a.updateGlass() }
        a.pageHost = host; a.tabs.setHost(view, host)
        // a new document: until its address is known (doUpdateVisitedHistory / onPageFinished) no film position is saved under the old one
        if (url != a.pageUrl) a.pageUrl = null
        if (!a.urlEdit.hasFocus()) a.showAddress(url)
        a.setBarCollapsed(false) // a new page starts with the bar in view
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) a.injectFallback(view)
        a.ui.removeCallbacks(a.loadTimeout)
        ActionLog.recentAction(3_000)?.let { a.loadBy = it; a.loadHost = a.logUrl(view, host); a.ui.postDelayed(a.loadTimeout, 45_000) } // only loads a button started
    }
    /** The new document is on screen: whatever played in the one before is gone and can no longer say so (a film of the new one
     *  reports itself every 1.5 s). Without this a link to another page of the same site left the screen held on, Home shrinking
     *  a page without a film into a small window, and no live glass. */
    override fun onPageCommitVisible(view: WebView, url: String) {
        if (view !== a.web || !a.videoPlaying) return
        a.videoPlaying = false; a.keepScreenOn(false); a.updatePipParams(); a.updateGlass()
    }
    override fun onPageFinished(view: WebView, url: String) {
        a.tabs.note(view, url, view.title)
        if (view.settings.cacheMode == WebSettings.LOAD_NO_CACHE) view.settings.cacheMode = WebSettings.LOAD_DEFAULT // back after a fresh reload
        if (view !== a.web) { // a background tab finished loading: it counts as a visit, nothing on screen changes
            Uri.parse(url).host?.let { a.upgraded.remove(it) }
            a.recordHistory(view, url, view.title)
            if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) a.injectFallback(view)
            return
        }
        a.ui.removeCallbacks(a.loadTimeout)
        a.refresher.isRefreshing = false
        Uri.parse(url).host?.let { a.upgraded.remove(it) } // https worked: no http fallback needed for this site
        if (!a.urlEdit.hasFocus()) a.showAddress(url)
        a.recordHistory(view, url, view.title); a.pageUrl = url; a.seekRestored(url)
        a.ui.removeCallbacks(a.captureLater); a.ui.postDelayed(a.captureLater, 1500) // after the first paint settles
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) a.injectFallback(view)
    }
    /** also called for pushState pages (m.youtube.com) where onPageFinished never comes again: each film keeps its own address */
    override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
        a.tabs.note(view, url, null)
        if (view === a.web) { a.pageUrl = url; if (!a.urlEdit.hasFocus()) a.showAddress(url) }
        a.afterError[view]?.let { (failed, open) -> if (docKey(url) == docKey(failed)) { a.afterError.remove(view); open() } } // WebView's error page is in (told here only)
    }
}
