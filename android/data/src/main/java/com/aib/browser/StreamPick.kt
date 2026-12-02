package com.aib.browser

/**
 * Which stream the page is really playing, when its <video> only shows a blob: address (hls.js, video.js, Shaka...).
 * Movie sites usually load a trailer (or an ad clip) first and the film after it, so "the first .m3u8 the page loaded"
 * opened the trailer in the native player. The film is found by its length instead: the playlist whose total duration
 * matches the <video>'s duration. Pure (no network, no Android), so it is unit-tested; the app does the fetching.
 */
object StreamPick {
    /** A playlist the page loaded, in load order. [durationSec] = total length (a master: that of its first variant), -1 = unknown. */
    data class Candidate(val url: String, val master: Boolean, val durationSec: Double)

    /** One fetched playlist: a master lists variants (#EXT-X-STREAM-INF), a media playlist lists segments (#EXTINF). */
    data class Parsed(val master: Boolean, val firstVariant: String?, val durationSec: Double, val live: Boolean)

    fun parse(text: String, baseUrl: String): Parsed? {
        if (!text.trimStart().startsWith("#EXTM3U")) return null
        val lines = text.lines().map { it.trim() }
        if (lines.any { it.startsWith("#EXT-X-STREAM-INF") }) {
            var variant: String? = null
            for (i in lines.indices) if (lines[i].startsWith("#EXT-X-STREAM-INF")) {
                val uri = lines.drop(i + 1).firstOrNull { it.isNotEmpty() && !it.startsWith("#") }
                if (uri != null) { variant = resolve(baseUrl, uri); break }
            }
            return Parsed(true, variant, -1.0, false)
        }
        var total = 0.0
        for (l in lines) if (l.startsWith("#EXTINF:")) total += l.substring(8).substringBefore(',').trim().toDoubleOrNull() ?: 0.0
        return Parsed(false, null, total, lines.none { it.startsWith("#EXT-X-ENDLIST") })
    }

    fun resolve(base: String, ref: String): String = try { java.net.URI(base).resolve(ref.replace(" ", "%20")).toString() } catch (e: Exception) { ref }

    /** Two lengths are the same film when they differ by at most 5 s or 3 %. */
    fun matches(a: Double, b: Double): Boolean = a > 0 && b > 0 && Math.abs(a - b) <= Math.max(5.0, 0.03 * Math.max(a, b))

    /**
     * @param videoDurationSec the <video>'s duration (0 / NaN / infinite = unknown, e.g. live)
     * @return the candidate to open: the newest one whose length matches the video (a master before its own variants,
     *   so quality can still adapt); with no match, the newest master; then the newest playlist; null if none.
     */
    fun choose(cands: List<Candidate>, videoDurationSec: Double): Candidate? {
        if (cands.isEmpty()) return null
        val known = videoDurationSec.isFinite() && videoDurationSec > 0
        if (known) {
            val hit = cands.filter { matches(it.durationSec, videoDurationSec) }
            hit.lastOrNull { it.master }?.let { return it }
            hit.lastOrNull()?.let { return it }
        }
        return cands.lastOrNull { it.master } ?: cands.last()
    }
}
