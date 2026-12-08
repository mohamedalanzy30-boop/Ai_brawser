package com.aib.browser

import android.content.Intent
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView

/* Handing the page's video to the native AI player (PlayerActivity): the streams and subtitles a page loads, which
 * playlist is the film (StreamPick), and when the page may open the player at all. */

internal data class Media(val url: String, val referer: String?, val hls: Boolean)
private val mediaExt = Regex("\\.(mp4|m4v|webm|mkv|mov)$", RegexOption.IGNORE_CASE)
private val subExt = Regex("\\.(vtt|webvtt|srt)$", RegexOption.IGNORE_CASE)
private val subSegment = Regex("(?i)(seg|segment|chunk|frag)[^/]*$|[_-]\\d{1,5}\\.(vtt|webvtt)$") // pieces of an HLS subtitle stream, not whole files

internal fun MainActivity.noteMedia(view: WebView, req: WebResourceRequest) {
    val media = mediaOf(view); val subs = subsOf(view)
    val u = req.url; val path = u.path ?: ""
    if (subExt.containsMatchIn(path)) {
        val s = u.toString()
        if (!subSegment.containsMatchIn(path) && s !in subs) { subs.add(s); while (subs.size > 8) subs.removeAt(0) }
        return
    }
    val hls = path.endsWith(".m3u8", true) || path.endsWith(".m3u", true)
    if (!hls && !mediaExt.containsMatchIn(path)) return
    val s = u.toString()
    if (media.none { it.url == s }) { media.add(Media(s, req.requestHeaders["Referer"], hls)); while (media.size > 30) media.removeAt(0) }
}

/** The page's bridge may open the native player only while the browser is in front (Android may drop a start from the
 *  background, and nativeOpen would stay set), never on top of itself and at most once every 2 s. */
internal fun MainActivity.nativeAllowed(): Boolean {
    val now = android.os.SystemClock.uptimeMillis()
    if (!resumed || nativeOpen || picking || now - lastNativeAt < 2000) return false
    lastNativeAt = now; return true
}

/**
 * @param durSec the page video's duration (0 = unknown). With a blob: source the page's stream is one of the playlists it
 *   loaded; movie sites load a trailer first, so the film is the playlist whose length matches the video (StreamPick).
 */
internal fun MainActivity.openNative(src: String, posSec: Double, durSec: Double = 0.0) {
    if (picking) return
    val direct = if (src.startsWith("http")) Media(src, web.url, src.contains(".m3u8", true)) else null
    val hls = media.filter { it.hls }
    if (direct != null || hls.size <= 1) { launchNative(direct ?: hls.firstOrNull() ?: media.lastOrNull(), src, posSec); return }
    picking = true
    val ua = web.settings.userAgentString; val page = web.url ?: ""
    val cands = hls.takeLast(8)
    Thread {
        val m = try {
            val futures: List<java.util.concurrent.Future<StreamPick.Candidate>> = cands.map { c -> pickIo.submit(java.util.concurrent.Callable { describe(c, ua, page) }) }
            val described = futures.mapIndexed { k, f ->
                try { f.get(6L, java.util.concurrent.TimeUnit.SECONDS) } catch (e: Exception) { StreamPick.Candidate(cands[k].url, false, -1.0) }
            }
            val pick = StreamPick.choose(described, durSec)
            val note = ("[AIB] native player: ${described.size} playlists, video ${durSec.toInt()}s -> " +
                described.joinToString { "${if (it.master) "M" else "V"}${it.durationSec.toInt()}s" + if (it == pick) "*" else "" })
            ui.post { addLog(note) }
            cands.firstOrNull { it.url == pick?.url }
        } catch (e: Exception) { null }
        ui.post { picking = false; launchNative(m ?: hls.last(), src, posSec) }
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
    CookieManager.getInstance().getCookie(url)?.let { c.setRequestProperty("Cookie", it) }
    try {
        if (c.responseCode !in 200..299) null
        else c.inputStream.use { inp -> // playlists are text; 4 MB cap (readNBytes needs API 33)
            val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(16384)
            while (out.size() < (4 shl 20)) { val n = inp.read(buf); if (n < 0) break; out.write(buf, 0, n) }
            out.toString("UTF-8")
        }
    } finally { c.disconnect() }
} catch (e: Exception) { null }

internal fun MainActivity.launchNative(m: Media?, src: String, posSec: Double) {
    // the player's connections follow the proxy (the process-wide selector, HTTP proxies only); otherwise nothing may connect
    proxy.appNote()?.let { snack("المشغّل متوقف: $it", "الوسيط") { showProxy() }; return }
    if (m == null) {
        addLog("[AIB] native player: no video address found (src=${src.take(40)}, seen=${media.size})")
        snack("لم أجد رابط الفيديو الحقيقي (قد يكون محمياً)"); return
    }
    val page = pageUrl ?: web.url ?: "" // the address the page player saves «أكمل المشاهدة» under (Bridge.position)
    val saved = Resume.position(this, page)
    val pos = if (posSec < 5 && saved > 0) saved else (posSec * 1000).toLong()
    addLog("[AIB] native player: ${if (m.hls) "HLS" else "file"} ${m.url.take(120)} from ${pos / 1000}s")
    nativeHost = pageHost; nativeOpen = true
    startActivityForResult(Intent(this, PlayerActivity::class.java)
        .putStringArrayListExtra("subs", ArrayList(subs))
        .putExtra("url", m.url).putExtra("hls", m.hls).putExtra("referer", m.referer ?: page)
        .putExtra("ua", web.settings.userAgentString).putExtra("cookie", CookieManager.getInstance().getCookie(m.url) ?: "")
        .putExtra("pos", pos).putExtra("title", web.title ?: "").putExtra("page", page)
        .putExtra(PlayerActivity.EXTRA_DATA_SAVER, on("dataSaver") && MediaGlue.realtime360(this)), PLAYER_REQ)
}
