package com.aib.browser

import android.net.Uri
import android.webkit.ServiceWorkerClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import androidx.webkit.ServiceWorkerClientCompat
import androidx.webkit.ServiceWorkerControllerCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.Stealth
import java.util.concurrent.TimeUnit

/**
 * Requests of service workers (plan 5.2). A site's worker fetches apart from its pages: WebView asks the profile's
 * ServiceWorkerClient about those requests, never the pages' WebViewClient. Without this a site could fetch ads and trackers
 * through its worker, past the ad and adult lists, and around a wanted proxy that is not in force. One filter for the normal
 * profile (set when the browser screen starts, before its first WebView) and for every private profile ([PrivateTabs]).
 */
internal object Workers {
    /** the browser screen whose lists, site rules and proxy apply; with none (closed) nothing goes out */
    var screen: MainActivity?
        get() = ref?.get()
        set(v) { ref = v?.let { java.lang.ref.WeakReference(it) } }
    @Volatile private var ref: java.lang.ref.WeakReference<MainActivity>? = null

    private fun check(r: WebResourceRequest): WebResourceResponse? {
        val a = screen ?: return WebResourceResponse("text/plain", "utf-8", 503, "Browser closed", mapOf("Cache-Control" to "no-store"), "".byteInputStream())
        return a.workerRequest(r)
    }
    /** for a private profile (androidx.webkit.Profile hands out WebView's own controller) */
    val client = object : ServiceWorkerClient() { override fun shouldInterceptRequest(request: WebResourceRequest) = check(request) }
    private val compat = object : ServiceWorkerClientCompat() { override fun shouldInterceptRequest(request: WebResourceRequest) = check(request) }

    fun start(a: MainActivity) {
        screen = a
        if (WebViewFeature.isFeatureSupported(WebViewFeature.SERVICE_WORKER_BASIC_USAGE) &&
            WebViewFeature.isFeatureSupported(WebViewFeature.SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST))
            ServiceWorkerControllerCompat.getInstance().setServiceWorkerClient(compat)
        else a.addLog("[AIB] service workers: this WebView cannot filter them") // (every WebView of Android 7+ can)
    }
    fun stop(a: MainActivity) { if (screen === a) screen = null }
}

/**
 * A service worker's request: the rules of a page's other files ([PageClient]). WebView does not say which tab it serves, so the
 * site is the worker's own address in the Referer (WebView may not pass it, and a site may drop it: then the global switches
 * apply, never fewer rules). Stricter than for a page in one way: an ad host is blocked even when the worker's site is one.
 */
internal fun MainActivity.workerRequest(r: WebResourceRequest): WebResourceResponse? {
    workerSeen++
    proxy.block(r, null)?.let { workerBlocked++; return it } // a wanted proxy that is not in force: nothing goes out
    val u = r.url; val host = u.host
    // the app's own files are for its own pages; a site's worker gets nothing (and the name never goes to DNS)
    if (host == ASSET_HOST) return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream())
    if (u.scheme != "http" && u.scheme != "https") return null
    val site = r.requestHeaders?.entries?.firstOrNull { it.key.equals("Referer", true) }?.value?.let { Uri.parse(it).host }
    val ab = adblockFor(site)
    if (ab) awaitAdList() // right after a cold start (WebView's threads, at most 3 s), as for pages
    if (adultOn && adultReady.count > 0) try { adultReady.await(3, TimeUnit.SECONDS) } catch (e: InterruptedException) { }
    if ((ab && (isAd(host) || Stealth.isAntiAdblock(u.toString()))) || isAdult(host)) {
        blocked++; workerBlocked++
        return fakeResponse(r)
    }
    return null
}
