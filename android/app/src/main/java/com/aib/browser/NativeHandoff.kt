package com.aib.browser

import android.content.Intent
import android.net.Uri
import android.webkit.WebResourceRequest
import android.webkit.WebView

/* Handing the page's video to the native AI player (PlayerActivity): the streams and subtitles a page loads, which
 * playlist is the film (StreamPick), and when the page may open the player at all. */

/** scheme://host[:port]/ of an http(s) address: what a request names as its Referer (the page's path and query stay private). */
internal fun originOf(url: String?): String? = url?.let { android.net.Uri.parse(it) }?.takeIf { it.scheme == "http" || it.scheme == "https" }?.let { u -> u.authority?.let { "${u.scheme}://$it/" } }

/** Loopback, private-range, link-local and .local hosts (and anything that is not a plain name): a page's script must not aim the player at the phone's own network. */
internal fun isLocalHost(host: String?): Boolean {
    val h = host?.lowercase()?.trimEnd('.')?.takeIf { it.isNotEmpty() } ?: return true
    if (h == "localhost" || h.endsWith(".localhost") || h.endsWith(".local") || h.endsWith(".internal") || h.contains(':')) return true // ':' = IPv6 literal
    val p = h.split('.').mapNotNull { it.toIntOrNull() }
    if (p.size != 4 || h.any { !it.isDigit() && it != '.' }) return false
    return p[0] == 10 || p[0] == 127 || p[0] == 0 || (p[0] == 169 && p[1] == 254) || (p[0] == 172 && p[1] in 16..31) || (p[0] == 192 && p[1] == 168) || (p[0] == 100 && p[1] in 64..127)
}

/** A stream or file the page loaded: [hls] an HLS playlist, [dash] a DASH manifest (.mpd), neither = a whole file; [at] uptime of the request. */
internal data class Media(val url: String, val referer: String?, val hls: Boolean, val dash: Boolean = false, val at: Long = 0)
/** an address's path ends in .mpd (a DASH manifest; its query may carry anything) */
internal fun isDashUrl(url: String): Boolean = Uri.parse(url).path?.endsWith(".mpd", true) == true
private val mediaExt = Regex("\\.(mp4|m4v|webm|mkv|mov)$", RegexOption.IGNORE_CASE)
private val subExt = Regex("\\.(vtt|webvtt|srt)$", RegexOption.IGNORE_CASE)
private val subSegment = Regex("(?i)(seg|segment|chunk|frag)[^/]*$|[_-]\\d{1,5}\\.(vtt|webvtt)$") // pieces of an HLS subtitle stream, not whole files

/** Uptime from which a request of [view] is its present page's own ([pageBegan]). The lists live on through the pages of a site, so
 *  without this a page got the film (or the subtitles) of the one before. */
internal fun MainActivity.ownSince(view: WebView) = ownAt[view] ?: 0L

/** WebView says that a page of [view] began. It says so on the screen's thread, seconds late when that is busy, while the page's
 *  requests come on another: what the page loads itself counts from the request for the page ([askedAt]). A page nobody asked the
 *  app for (about:, blob:): from now, and half a second before. */
internal fun MainActivity.pageBegan(view: WebView) {
    val now = android.os.SystemClock.uptimeMillis()
    docStartAt[view] = now; ownAt[view] = askedAt.remove(view) ?: (now - 500)
}

/** The page that just began in [view] is of another site: the films of the one left behind are forgotten (not what this page asked for already). */
internal fun MainActivity.leftSite(view: WebView) { val since = ownSince(view); mediaOf(view).removeIf { it.at < since }; subsOf(view).removeIf { it.at < since } }

/** What the page on screen loaded itself; nothing (it plays what the page before it loaded): everything the site's pages loaded. */
internal fun MainActivity.pageMedia(): List<Media> { val since = ownSince(web); return media.filter { it.at >= since }.ifEmpty { media } }

/** Adds [m]; an address that only an earlier page asked for counts as this page's now. False: this page has it already. */
private fun MainActivity.note(list: MutableList<Media>, m: Media, view: WebView, most: Int): Boolean {
    if (list.any { it.url == m.url && it.at >= ownSince(view) }) return false
    list.removeIf { it.url == m.url }; list.add(m); while (list.size > most) list.removeAt(0)
    return true
}

internal fun MainActivity.noteMedia(view: WebView, req: WebResourceRequest) {
    val media = mediaOf(view); val subs = subsOf(view)
    val u = req.url; val path = u.path ?: ""
    if (subExt.containsMatchIn(path)) {
        if (!subSegment.containsMatchIn(path)) note(subs, Media(u.toString(), null, false, at = android.os.SystemClock.uptimeMillis()), view, 8)
        return
    }
    val hls = path.endsWith(".m3u8", true) || path.endsWith(".m3u", true)
    val dash = path.endsWith(".mpd", true)
    if (!hls && !dash && !mediaExt.containsMatchIn(path)) return
    val now = android.os.SystemClock.uptimeMillis()
    val first = media.isEmpty()
    if (note(media, Media(u.toString(), req.requestHeaders["Referer"], hls, dash, now), view, 30) && first) ui.post { if (view === web) filmFound() }
}

/** The page's bridge may open the native player only while the browser is in front (Android may drop a start from the
 *  background, and nativeOpen would stay set), never on top of itself and at most once every 2 s. A film still open in the
 *  player (in its small window, picture in picture) keeps it: a press of the page's «AI ▶» ([pressed]) is told why, the
 *  automatic switch stays silent. Any thread (the bridge's). */
internal fun MainActivity.nativeAllowed(pressed: Boolean = false): Boolean {
    val now = android.os.SystemClock.uptimeMillis()
    if (playerOpen()) { if (pressed && resumed) ui.post { playerBusy() }; return false }
    if (!resumed || picking || now - lastNativeAt < 2000) return false
    lastNativeAt = now; return true
}

/** One film at a time: a second player would play over the first, and the first one's requests would carry the cookies of
 *  whichever tab opened the second (WebViewCookies is one for the process). */
internal fun MainActivity.playerBusy() {
    addLog("[AIB] native player: a film is still open in the player, not opening another")
    snack("المشغّل مفتوح بفيلم آخر، أغلقه أولاً")
}

/**
 * @param durSec the page video's duration (0 = unknown). With a blob: source the page's stream is one of the playlists it
 *   loaded; movie sites load a trailer first, so the film is the playlist whose length matches the video (StreamPick).
 */
internal fun MainActivity.openNative(src: String, posSec: Double, durSec: Double = 0.0) {
    if (picking || playerOpen()) return // (a film already in the player: its cookies stay its own; the paths a person presses say why)
    useCookiesOf(web) // the playlist probes below ask java.net too
    val cookies = WebViewCookies.private // each probe keeps them, even after this tab is left
    // the address the page player has: the Referer its frame sent for it (an embedded player of another site), else the page's origin
    val media = pageMedia()
    val direct = if (src.startsWith("http")) Media(src, media.lastOrNull { it.url == src }?.referer ?: originOf(web.url), src.contains(".m3u8", true), isDashUrl(src)) else null
    val hls = media.filter { it.hls }
    // a DASH page (dash.js, Shaka: a blob: source) loads its manifest and then pieces of the film (.m4s, or .mp4 that are not whole
    // files): the manifest is the film, not the last piece
    if (direct != null || hls.size <= 1) { launchNative(direct ?: hls.firstOrNull() ?: media.lastOrNull { it.dash } ?: media.lastOrNull(), src, posSec); return }
    picking = true
    // the tab and document the film is on: a switch or a new page while the playlists are read drops the request (it would take
    // the other page's cookies, Referer and «أكمل المشاهدة»)
    val from = web; val doc = docStartAt[from]
    val ua = web.settings.userAgentString; val page = originOf(web.url) ?: ""
    val cands = hls.takeLast(8)
    Thread {
        val m = try {
            val futures: List<java.util.concurrent.Future<StreamPick.Candidate>> = cands.map { c -> pickIo.submit(java.util.concurrent.Callable { WebViewCookies.asOwner(cookies) { describe(c, ua, page) } }) }
            val described = futures.mapIndexed { k, f ->
                try { f.get(6L, java.util.concurrent.TimeUnit.SECONDS) } catch (e: Exception) { StreamPick.Candidate(cands[k].url, false, -1.0) }
            }
            futures.forEach { it.cancel(true) } // (one still queued behind a slow server never starts)
            val pick = StreamPick.choose(described, durSec)
            val note = ("[AIB] native player: ${described.size} playlists, video ${durSec.toInt()}s -> " +
                described.joinToString { "${if (it.master) "M" else "V"}${it.durationSec.toInt()}s" + if (it == pick) "*" else "" })
            ui.post { addLog(note) }
            cands.firstOrNull { it.url == pick?.url }
        } catch (e: Exception) { addLog("[AIB] native player: the film's playlist was not picked: ${e.javaClass.simpleName}"); null }
        ui.post {
            picking = false
            if (web === from && docStartAt[from] == doc && !isDestroyed) launchNative(m ?: hls.last(), src, posSec)
            else { if (!playerOpen()) WebViewCookies.private = null; addLog("[AIB] native player: the page changed while the playlists were read, not opened") }
        }
    }.start()
}

/** one candidate's kind and length (a master: the length of its first variant); -1 = could not read */
internal fun MainActivity.describe(c: Media, ua: String, page: String): StreamPick.Candidate {
    val p = fetchPlaylist(c.url, c.referer ?: page, ua)?.let { StreamPick.parse(it, c.url) } ?: return StreamPick.Candidate(c.url, false, -1.0)
    if (!p.master) return StreamPick.Candidate(c.url, false, if (p.live) -1.0 else p.durationSec)
    val v = p.firstVariant?.let { u -> fetchPlaylist(u, c.referer ?: page, ua)?.let { StreamPick.parse(it, u) } }
    return StreamPick.Candidate(c.url, true, if (v == null || v.master || v.live) -1.0 else v.durationSec)
}

internal fun MainActivity.fetchPlaylist(url: String, referer: String, ua: String): String? = if (proxy.appBlocked) null else try {
    val c = java.net.URL(url).openConnection() as java.net.HttpURLConnection
    c.connectTimeout = 3000; c.readTimeout = 3000
    c.setRequestProperty("User-Agent", ua); c.setRequestProperty("Referer", referer)
    // cookies: java.net asks WebViewCookies for this host (and every redirect hop) by itself
    try {
        if (c.responseCode !in 200..299) null
        else c.inputStream.use { inp -> // playlists are text; 4 MB cap (readNBytes needs API 33)
            val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(16384)
            while (out.size() < (4 shl 20)) { val n = inp.read(buf); if (n < 0) break; out.write(buf, 0, n) }
            out.toString("UTF-8")
        }
    } finally { c.disconnect() }
} catch (e: Exception) { addLog("[AIB] native player: a playlist was not read: ${e.javaClass.simpleName}"); null } // (its message names the host)

internal fun MainActivity.launchNative(m: Media?, src: String, posSec: Double) {
    if (playerOpen()) return // one film at a time (nativeAllowed)
    // the player's connections follow the proxy (the process-wide selector, HTTP proxies only); otherwise nothing may connect
    proxy.appNote()?.let { snack("المشغّل متوقف: $it", "الوسيط") { showProxy() }; return }
    if (m == null) {
        addLog("[AIB] native player: no video address found (src=${src.take(40)}, seen=${media.size})")
        snack("لم أجد رابط الفيديو الحقيقي (قد يكون محمياً)"); return
    }
    val own = ownSince(web); val ownFilm = src.startsWith("http") || m.at >= own // (its subtitles are this page's too, or there are none)
    val page = pageUrl ?: web.url ?: "" // the address the page player saves «أكمل المشاهدة» under (Bridge.position)
    if (isLocalHost(Uri.parse(m.url).host) && !isLocalHost(Uri.parse(page).host)) { // a page of the internet cannot reach into the phone's own network
        addLog("[AIB] native player: refused a local address from ${logUrl(web, pageHost ?: "?")}"); snack("هذا الفيديو على شبكة محلية، لن يُفتح من صفحة على الإنترنت"); return
    }
    val saved = Resume.position(this, page)
    val pos = if (posSec < 5 && saved > 0) saved else (posSec * 1000).toLong()
    addLog("[AIB] native player: ${if (m.hls) "HLS" else if (m.dash) "DASH" else "file"} ${logUrl(web, m.url.take(120))} from ${pos / 1000}s")
    nativeHost = pageHost; nativeOpen = true; nativeMark = OpenPlayers.mark()
    filmView = java.lang.ref.WeakReference(web); filmPage = page; nativePrivate = isPrivate(web)
    useCookiesOf(web)
    startActivityForResult(Intent(this, PlayerActivity::class.java)
        .putStringArrayListExtra("subs", ArrayList(subs.filter { !ownFilm || it.at >= own }.map { it.url }))
        .putExtra("url", m.url).putExtra("hls", m.hls).putExtra("dash", m.dash).putExtra("referer", m.referer ?: originOf(page) ?: "")
        .putExtra("ua", web.settings.userAgentString)
        .putExtra("pos", pos).putExtra("title", web.title ?: "").putExtra("page", page)
        .putExtra(PlayerActivity.EXTRA_PRIVATE, isPrivate(web)).putExtra(PlayerActivity.EXTRA_ENHANCE, enhanceFor(pageHost))
        .putExtra(PlayerActivity.EXTRA_LAUNCH, OpenPlayers.launch(android.os.SystemClock.elapsedRealtime()))
        .putExtra(PlayerActivity.EXTRA_DATA_SAVER, on("dataSaver") && MediaGlue.realtime360(this)), PLAYER_REQ, growFromTouch())
}

/** The player's screen grows out of the place that was touched («AI ▶», a row of the menu); opened by itself: Android's own way in. */
private fun MainActivity.growFromTouch(): android.os.Bundle? {
    val at = Ui.lastTouch() ?: return null
    val o = IntArray(2).also { content.getLocationOnScreen(it) }
    return android.app.ActivityOptions.makeScaleUpAnimation(content, at.x.toInt() - o[0], at.y.toInt() - o[1], 0, 0).toBundle()
}

/** java.net (the native player, its subtitles and playlist probes) sends the cookies of [w]'s profile: a private tab's own, or the browser's. */
internal fun MainActivity.useCookiesOf(w: WebView) {
    WebViewCookies.private = if (isPrivate(w)) WebViewCookies.Private(privateTabs.cookies()) else null
}
