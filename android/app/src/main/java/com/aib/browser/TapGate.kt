package com.aib.browser

import android.net.Uri
import android.os.Looper
import android.webkit.WebResourceRequest
import android.webkit.WebView
import com.aib.browser.shield.TapGuard
import java.util.concurrent.TimeUnit

/* Click-hijack protection, the app's side (the rules: shield/TapGuard.kt, the page's side: assets/tapguard.js, what the page's guard may say: Bridge.tap*).
 * Every block shows «حُظر انتقال إلى …» with «فتح» (opens it in a new tab) and «السماح لهذا الموقع» (turns the site's guard off and goes on), and
 * counts as a blocked pop-up; the site's switch «منع النوافذ المنبثقة والتحويلات» (SitePolicy.popups / the global one) turns all of it off. */

/** How long a script's jump away from a page, or the hops after it, are still the work of the tap that was not on a link (ms). */
private const val CHAIN_MS = 8_000L
/** A finger on the page this recently counts as "the person tapped" for a navigation WebView says has no gesture (Chromium's own activation lapses after ~5 s). */
private const val TOUCH_MS = 8_000L

/**
 * What the last touch says about [url] (the address a navigation is going to): the hit test of WebView, and the link the page's own guard
 * saw under the finger or on the click (also Enter and TalkBack's double tap, which have no hit test). A linked picture only counts when the
 * page's guard said nothing: otherwise it is the link it named that counts, not the picture.
 */
internal fun MainActivity.tapOf(view: WebView, url: String): TapGuard.Tap {
    val hit = view.hitTestResult
    val said = if (view === web) tapGuard.reportedLink() else null // null = nothing lately, "" = the finger was on no link
    if (hit.type == WebView.HitTestResult.SRC_ANCHOR_TYPE && sameTarget(hit.extra, url)) return TapGuard.Tap.THE_LINK
    if (!said.isNullOrEmpty() && sameTarget(said, url)) return TapGuard.Tap.THE_LINK
    return when (hit.type) {
        WebView.HitTestResult.SRC_ANCHOR_TYPE -> TapGuard.Tap.OTHER_LINK
        WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE -> if (said == null) TapGuard.Tap.PICTURE_LINK else TapGuard.Tap.OTHER_LINK // (hit.extra is the picture's address, not the link's)
        else -> if (!said.isNullOrEmpty()) TapGuard.Tap.OTHER_LINK else TapGuard.Tap.NONE
    }
}

/** The same link: web addresses by host + path (a script may add a parameter, a tracker may be cleaned), others (intent:, market:) exactly. */
private fun sameTarget(link: String?, url: String): Boolean {
    if (link == null) return false
    val web = url.startsWith("http://") || url.startsWith("https://")
    return if (web) docKey(link, query = false) == docKey(url, query = false) else link.trim() == url.trim()
}

/** The finger touched THIS page (not the address bar, not the page before it) a moment ago: a script's jump now is the tap's, whatever Chromium's own gesture flag says. */
private fun MainActivity.touchedPage(view: WebView): Boolean = view === web && touchedWithin(TOUCH_MS) && touchedSince(docStartAt[view] ?: 0L)

/**
 * A film is on THIS document: it plays (said after the page started), or the page loaded a playlist / video file since it started. A page of the same
 * site that came after the film (a download countdown, the sign-in page of a session that ran out) has none.
 */
internal fun MainActivity.filmOnDoc(view: WebView): Boolean {
    val start = docStartAt[view] ?: 0L
    val loaded = mediaOf(view).isNotEmpty() && (mediaAt[view]?.let { it >= start } ?: true)
    return (view === web && videoPlaying && playingAt >= start) || loaded
}

private fun MainActivity.chainSuspect(view: WebView): Boolean = suspectAt[view]?.let { android.os.SystemClock.uptimeMillis() - it <= CHAIN_MS } == true

/** [view] is in a chain that began with a script after a tap that was not on a link (a pop-up that loads into the tab calls this too: PageChrome). */
internal fun MainActivity.markChain(view: WebView) { suspectAt[view] = android.os.SystemClock.uptimeMillis() }

/**
 * A navigation WebView is about to make: true = it is dropped here (and the person told). Main-frame http(s) addresses (and blob: documents, which carry
 * their origin) and the addresses of other apps (any frame) after a tap or a script; everything else (frames, data:, same-site, ...) is the other checks' business.
 */
internal fun MainActivity.tapStops(view: WebView, req: WebResourceRequest): Boolean {
    val ph = tabHost(view)
    if (!popupsFor(ph)) return false
    val u = req.url; val url = u.toString(); val scheme = u.scheme ?: return false
    val web = scheme == "http" || scheme == "https" || scheme == "blob"
    if (web && !req.isForMainFrame) return false
    if (!web && scheme in webSchemes) return false
    val host = if (scheme == "blob") TapGuard.hostOf(url) else u.host // (a blob: page is a page of the origin that made it)
    val nav = TapGuard.Nav(url, host, ph, req.hasGesture() || touchedPage(view), req.isRedirect, tapOf(view, url), filmOnDoc(view), ours = ph == ASSET_HOST, suspect = chainSuspect(view))
    val why = (if (web) tapGuard.sameTab(nav) else tapGuard.app(nav))
    if (why == null) {
        if (web && !nav.redirect) { // (hops keep the chain they belong to)
            if (tapGuard.startsChain(nav) || (!nav.gesture && nav.suspect)) markChain(view) // the page a suspect chain came to, jumping on by itself, keeps the chain
            else suspectAt.remove(view)
        }
        return false
    }
    blockedNav(view, url, why)
    return true
}

/** What «السماح لهذا الموقع» does after it turns the site's guard off. */
internal enum class AllowThen { SAME_TAB, NEW_TAB, NOTHING }

/**
 * A blocked navigation / pop-up / invisible layer: logged and counted always; «حُظر انتقال إلى host» with «فتح» (a new tab, or the app for an app address) and
 * «السماح لهذا الموقع» is shown only when the person asked for it (Settings > «إشعار عند حجب انتقال»: off by default, a tap on a video that an ad cover
 * catches would show it on every film), and only for the tab on screen.
 */
internal fun MainActivity.blockedNav(view: WebView, url: String, why: String, then: AllowThen = AllowThen.SAME_TAB) {
    popupsBlocked++
    val isWeb = url.startsWith("http://") || url.startsWith("https://")
    val isBlob = url.startsWith("blob:")
    val label = if (isWeb) (Uri.parse(url).host?.removePrefix("www.") ?: url) else if (isBlob) (TapGuard.hostOf(url) ?: "صفحة مولَّدة") else "تطبيق آخر"
    addLog("[AIB] blocked navigation ($why) -> ${if (isWeb) label else url.substringBefore(':') + ":"}")
    if (view !== web || !on("blockNotice")) return
    if (isBlob) { snack("حُظر انتقال إلى $label"); return } // (nothing to open: a page made of the page's own data)
    val site = tabHost(view)
    snackTwo("حُظر انتقال إلى $label", "فتح", { if (isWeb) newTab(url) else openInApp(url, view, gesture = true) },
        if (site != null && site != ASSET_HOST) "السماح لهذا الموقع" else null) { allowSite(view, site, url, isWeb, then) }
}

/** «السماح لهذا الموقع»: the site's pop-up / redirect guard goes off (the same switch as in the site's settings), and what was blocked goes on. */
private fun MainActivity.allowSite(view: WebView, site: String?, url: String, isWeb: Boolean, then: AllowThen) {
    if (site == null) return
    setPolicy(site, policy(site).copy(popups = false))
    addLog("[AIB] the person allowed redirects and pop-ups for $site")
    when {
        then == AllowThen.NOTHING -> Unit
        !isWeb -> openInApp(url, view, gesture = true)
        then == AllowThen.NEW_TAB -> newTab(url)
        else -> load(url, view)
    }
}

/**
 * A page's guard says a tap landed on an invisible link or window (Bridge.tapBlocked, any thread, only after a real touch): the notice, and the
 * address is no longer "the tapped link" for a few seconds. At most one notice per 1.5 s; nothing here lets anything through.
 */
internal fun MainActivity.tapNotice(owner: WebView, url: String) {
    if (url.length > 2000 || url.startsWith("javascript:") || url.startsWith("data:")) return
    tapGuard.noteOverlay(url)
    if (tapGuard.noticeDue()) ui.post { blockedNav(owner, url, "an invisible layer over the page", AllowThen.NOTHING) }
}

/**
 * The first page after a cold start loads while the ad list is still being read (a thread; the adult list has its own latch): requests of
 * a page with ad blocking on wait for it, on WebView's network threads only (never the main thread), and never beyond 3 s from the start of the read.
 */
internal fun MainActivity.awaitAdList() {
    if (adsReady.count == 0L || Looper.myLooper() == Looper.getMainLooper()) return
    val left = adListUntil - System.nanoTime()
    val inTime = left > 0 && try { adsReady.await(left, TimeUnit.NANOSECONDS) } catch (e: InterruptedException) { true }
    if (!inTime && adsLate.compareAndSet(false, true)) { // (once: the requests of the first page may show ads)
        addLog("[AIB] the ad list was not read in 3 s: the first requests go out without it"); android.util.Log.w("AIB", "[AIB] ad list late")
    }
}
