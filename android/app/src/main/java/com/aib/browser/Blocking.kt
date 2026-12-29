package com.aib.browser

import android.content.Context
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.widget.Toast
import com.aib.browser.shield.HostLists
import com.aib.browser.shield.Stealth

/* Ad, tracker and adult blocking for MainActivity: the bundled host lists, their weekly update, and the stand-in
 * answers that keep sites from noticing (Stealth), the blocked-page notice and Google fonts. */

internal fun MainActivity.loadList(name: String): Set<String> = try { assets.open(name).bufferedReader().useLines(HostLists::hostSet) } catch (e: Exception) {
    addLog("[AIB] list $name not read: $e"); emptySet()
}

/** The updated list goes to the phone and into use; false (said in the log) when it could not be saved: the lists stay as they were. */
@Synchronized internal fun MainActivity.saveList(set: Set<String>): Boolean = try {
    WholeFile.write(updatedList) { out -> val w = out.bufferedWriter(); for (d in set) { w.write(d); w.write("\n") }; w.flush() }
    adHosts = HostLists.hostSet(set.asSequence()); prefs.edit().putLong("listsAt", System.currentTimeMillis()).apply(); true
} catch (e: Exception) { addLog("[AIB] list save failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "حفظ قوائم الحظر", ActionLog.describe(e)); false }

internal fun MainActivity.loadLists() {
    adListUntil = System.nanoTime() + 3_000_000_000L // requests wait for the ad list at most this long (awaitAdList)
    Thread {
        // the small adult list first, so that first page waits as little as possible
        try { if (adultOn) { adultHosts = loadList("adulthosts.txt"); addLog("[AIB] adult filter: ${adultHosts.size} hosts") } } finally { adultReady.countDown() }
        try {
            // the list updated on the phone (if any) is newer than the one bundled at build time
            adHosts = updatedList.takeIf { it.length() > 0 }?.let { f -> try { f.bufferedReader().useLines(HostLists::hostSet) } catch (e: Exception) { addLog("[AIB] updated list not read: $e"); null } }
                ?.takeIf { it.size > 10000 } ?: loadList("adhosts.txt")
            addLog("[AIB] ad blocker: ${adHosts.size} hosts")
        } finally { adsReady.countDown() } // (the first page's requests were waiting: an unreadable list must not keep them waiting)
        if (System.currentTimeMillis() - prefs.getLong("listsAt", 0) > 7 * 86_400_000L && !metered()) updateLists(false)
    }.start()
}

private val listSources = listOf(
    "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",                          // ads + trackers (MIT)
    "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/pro-onlydomains.txt", // ads, trackers, pop-unders (GPL-3.0)
    "https://easylist.to/easylist/easyprivacy.txt",                                              // trackers / analytics (EasyPrivacy)
    "https://raw.githubusercontent.com/easylist/listear/master/Liste_AR.txt")                     // Arabic sites (Liste AR)

internal fun MainActivity.metered() = try { (getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager).isActiveNetworkMetered } catch (e: Exception) { true }

internal fun MainActivity.updateLists(manual: Boolean) {
    if (updating) return
    // the list sources are fetched through the proxy like everything the app sends (the process-wide selector, HTTP proxies only)
    proxy.appNote()?.let { note -> if (manual) runOnUiThread { snack("القوائم لم تُحدَّث: $note") }; return } // updateLists also runs on the loader thread
    updating = true
    Thread { WebViewCookies.without { // the app's own request: no browsing cookies (raw.githubusercontent.com, easylist.to)
        val set = HashSet<String>(400_000); var ok = 0
        for (src in listSources) try {
            val c = java.net.URL(src).openConnection() as java.net.HttpURLConnection
            c.connectTimeout = 10_000; c.readTimeout = 30_000
            if (c.responseCode == 200) {
                // a source over the limits is left out whole (HostLists.MAX_SOURCE_BYTES, MAX_HOSTS); one that says so up front is not downloaded
                if (c.contentLengthLong <= HostLists.MAX_SOURCE_BYTES && HostLists.addSource(set, c.inputStream)) ok++
                else addLog("[AIB] list update: ${src.substringAfterLast('/')} left out (over ${HostLists.MAX_SOURCE_BYTES shr 20} MB or ${HostLists.MAX_HOSTS} hosts in all)")
            }
            c.disconnect()
        } catch (e: Exception) { addLog("[AIB] list update failed: ${src.substringAfterLast('/')} ${e.javaClass.simpleName}") } // the class only: a message may name the proxy
        // a partial download must never shrink protection: keep the old list unless the new one is complete enough
        val good = HostLists.updateIsComplete(ok, set.size, adHosts.size) && saveList(set)
        addLog("[AIB] block lists ${if (good) "updated" else "not updated"}: ${set.size} hosts from $ok/${listSources.size} sources")
        updating = false
        if (manual) ui.post { Toast.makeText(this, if (good) "تم تحديث قوائم الحظر: ${set.size} نطاق" else "تعذّر التحديث، القوائم الحالية باقية", Toast.LENGTH_SHORT).show() }
    } }.start()
}

internal fun MainActivity.isAd(host: String?) = HostLists.inList(adHosts, host)

internal fun MainActivity.isAdult(host: String?) = adultOn && HostLists.inList(adultHosts, host)

/* ======================= stealth blocking: sites cannot tell that ads were blocked ======================= */
/**
 * Known ad / tracking libraries are swapped for silent stand-ins that "work" (assets/surrogates).
 * A blocked request gets a normal-looking "200 OK" of the right kind instead of an error: scripts load (as harmless stand-ins
 * or empty), images are a transparent pixel, frames are an empty page. Anti-adblock checks that watch for failed loads see nothing.
 */
internal fun MainActivity.fakeResponse(req: WebResourceRequest): WebResourceResponse {
    val u = req.url.toString(); val path = (req.url.path ?: "").lowercase()
    val accept = req.requestHeaders["Accept"] ?: ""
    val h = mapOf("Access-Control-Allow-Origin" to (req.requestHeaders["Origin"] ?: "*"), "Access-Control-Allow-Credentials" to "true", "Cache-Control" to "no-store")
    fun ok(mime: String, body: ByteArray) = WebResourceResponse(mime, "utf-8", 200, "OK", h, java.io.ByteArrayInputStream(body))
    val sur = Stealth.surrogateFor(u)
    if (sur != null) return try { ok("application/javascript", assets.open("surrogates/$sur").use { it.readBytes() }) } catch (e: Exception) { ok("application/javascript", ByteArray(0)) }
    return Stealth.stubFor(path, accept).let { ok(it.mime, it.body) }
}

/** viewport meta: without it the page is laid out 980px wide and zoomed out (tiny text); the address bar shows the blocked host */
internal fun MainActivity.blockedHtml(host: String?): String {
    val h = android.text.TextUtils.htmlEncode(host ?: "")
    return "<!doctype html><html dir='rtl' lang='ar'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><style>${PageLook.CSS}" +
        "body{display:flex;align-items:center;justify-content:center;min-height:100vh;padding:16px;text-align:center}main{width:100%;max-width:420px;padding:28px 20px}" +
        "main .ic{width:40px;height:40px;color:var(--on)}h1{font-size:20px;line-height:1.45;margin:14px 0 6px}p{margin:0;color:var(--soft);overflow-wrap:anywhere}</style></head>" +
        "<body>${PageLook.GROUND}<main class='g'>${PageLook.icon("shield")}<h1>هذا الموقع محجوب</h1><p dir='ltr'>$h</p></main></body></html>"
}

internal fun MainActivity.blockedPage(host: String?, w: WebView = web) =
    w.loadDataWithBaseURL(null, blockedHtml(host), "text/html", "utf-8", if (host != null) "https://$host/" else null)

internal fun MainActivity.proxyFont(req: WebResourceRequest): WebResourceResponse? {
    val kind = req.url.pathSegments.firstOrNull() ?: ""
    if (fontCors[kind] == true || proxy.appBlocked) return null // (blocked: WebView fetches the font itself, through the proxy)
    return try {
        val c = java.net.URL(req.url.toString()).openConnection() as java.net.HttpURLConnection
        c.connectTimeout = 8000; c.readTimeout = 15000
        for (h in listOf("User-Agent", "Accept", "Referer", "Origin"))
            req.requestHeaders.entries.firstOrNull { it.key.equals(h, true) }?.value?.let { c.setRequestProperty(h, it) }
        val code = c.responseCode
        if (code == 200) fontCors[kind] = c.getHeaderField("Access-Control-Allow-Origin") != null
        if (code != 200) { // font removed by Google: fail quietly, the page falls back to the phone font
            c.disconnect()
            WebResourceResponse("text/plain", "utf-8", 404, "Not Found", mapOf("Access-Control-Allow-Origin" to "*"), "".byteInputStream())
        } else WebResourceResponse(c.contentType?.substringBefore(';') ?: "font/woff2", null, 200, "OK",
            mapOf("Access-Control-Allow-Origin" to "*", "Cache-Control" to "public, max-age=31536000"), c.inputStream)
    } catch (e: Exception) { null }
}
