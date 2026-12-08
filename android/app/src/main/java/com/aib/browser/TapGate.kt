package com.aib.browser

import android.net.Uri
import android.os.Looper
import android.webkit.WebResourceRequest
import android.webkit.WebView
import com.aib.browser.shield.TapGuard
import java.util.concurrent.TimeUnit

/* Click-hijack protection, the app's side (the rules: shield/TapGuard.kt, the page's side: assets/tapguard.js, the notices of the page: Bridge.tapBlocked).
 * Every block shows «حُظر انتقال إلى …» with «فتح» (opens it in a new tab) and counts as a blocked pop-up; the site's switch
 * «منع النوافذ المنبثقة والتحويلات» (SitePolicy.popups / the global one) turns all of it off. */

/** What the hit test of the last touch says about [url] (the address a navigation is going to). */
internal fun MainActivity.tapOf(view: WebView, url: String): TapGuard.Tap {
    val hit = view.hitTestResult
    return when (hit.type) {
        WebView.HitTestResult.SRC_ANCHOR_TYPE -> if (sameTarget(hit.extra, url)) TapGuard.Tap.THE_LINK else TapGuard.Tap.OTHER_LINK
        WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE -> TapGuard.Tap.PICTURE_LINK // (hit.extra is the picture's address, not the link's)
        else -> TapGuard.Tap.NONE
    }
}

/** The same link: web addresses by host + path (a script may add a parameter, a tracker may be cleaned), others (intent:, market:) exactly. */
private fun sameTarget(link: String?, url: String): Boolean {
    if (link == null) return false
    val web = url.startsWith("http://") || url.startsWith("https://")
    return if (web) docKey(link, query = false) == docKey(url, query = false) else link.trim() == url.trim()
}

/**
 * A navigation WebView is about to make: true = it is dropped here (and the person told). Main-frame http(s) addresses and the addresses of
 * other apps (any frame) after a tap or a script; everything else (frames, data:, same-site, redirects...) is the other checks' business.
 */
internal fun MainActivity.tapStops(view: WebView, req: WebResourceRequest): Boolean {
    val ph = tabHost(view)
    if (!popupsFor(ph)) return false
    val u = req.url; val url = u.toString(); val scheme = u.scheme ?: return false
    val web = scheme == "http" || scheme == "https"
    if (web && !req.isForMainFrame) return false
    if (!web && scheme in webSchemes) return false
    val nav = TapGuard.Nav(url, u.host, ph, view.url, req.hasGesture(), req.isRedirect, tapOf(view, url), hasVideo(view), ours = ph == ASSET_HOST)
    val why = (if (web) tapGuard.sameTab(nav) else tapGuard.app(nav)) ?: return false
    blockedNav(view, url, why)
    return true
}

/** «حُظر انتقال إلى host» with «فتح» (a new tab, or the app for an app address); only the tab on screen shows it. */
internal fun MainActivity.blockedNav(view: WebView, url: String, why: String) {
    popupsBlocked++
    val isWeb = url.startsWith("http://") || url.startsWith("https://")
    val label = if (isWeb) (Uri.parse(url).host?.removePrefix("www.") ?: url) else "تطبيق آخر"
    addLog("[AIB] blocked navigation ($why) -> ${if (isWeb) label else url.substringBefore(':') + ":"}")
    if (view !== web) return
    snack("حُظر انتقال إلى $label", "فتح") { if (isWeb) newTab(url) else openInApp(url, view, gesture = true) }
}

/**
 * A page script says a tap landed on an invisible link or window (Bridge.tapBlocked, any thread, only after a real touch): the notice, and the
 * address is no longer "the tapped link" for a few seconds. At most one notice per 1.5 s; nothing here lets anything through.
 */
internal fun MainActivity.tapNotice(owner: WebView, url: String) {
    if (url.length > 2000 || url.startsWith("javascript:") || url.startsWith("data:")) return
    tapGuard.noteOverlay(url)
    if (tapGuard.noticeDue()) ui.post { blockedNav(owner, url, "an invisible layer over the page") }
}

/**
 * The first page after a cold start loads while the ad list is still being read (a thread; the adult list has its own latch): requests of
 * a page with ad blocking on wait for it, on WebView's network threads only (never the main thread), and never beyond 3 s from the start of the read.
 */
internal fun MainActivity.awaitAdList() {
    if (adsReady.count == 0L || Looper.myLooper() == Looper.getMainLooper()) return
    val left = adListUntil - System.nanoTime()
    if (left > 0) try { adsReady.await(left, TimeUnit.NANOSECONDS) } catch (e: InterruptedException) { }
}
