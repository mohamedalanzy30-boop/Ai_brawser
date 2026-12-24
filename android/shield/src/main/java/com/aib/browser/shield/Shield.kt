package com.aib.browser.shield

import android.net.Uri

/*
 * Ad / tracker blocking and privacy helpers that hold no state: the browser keeps the lists, switches and counters,
 * these functions only decide. Moved out of MainActivity unchanged (same rules, same edge cases).
 */

/** Block lists: parsing downloaded lists, matching hosts, telling sites apart. */
object HostLists {
    private val domainRx = Regex("^[a-z0-9][a-z0-9.-]*\\.[a-z]{2,}$")

    /** One domain per line from hosts files ("0.0.0.0 x"), plain domain lists, and whole-domain ad-filter rules ("||x^"). */
    fun parseListLine(raw: String): String? {
        val l = raw.trim().lowercase()
        if (l.isEmpty() || l[0] == '#' || l[0] == '!') return null
        val d = when {
            l.startsWith("||") -> { val e = l.indexOf('^'); if (e < 0 || (e + 1 < l.length && l.substring(e + 1) != "\$third-party")) return null; l.substring(2, e) }
            l.startsWith("0.0.0.0 ") || l.startsWith("127.0.0.1 ") -> l.substringAfter(' ').trim().substringBefore(' ').substringBefore('#')
            ' ' !in l && '/' !in l -> l
            else -> return null
        }
        return if (domainRx.matches(d) && d != "0.0.0.0") d else null
    }

    /** The hosts of a stored list (one per line, as the updater writes it or as bundled in assets): blank lines are skipped, lines are kept as they are. */
    fun hostSet(lines: Sequence<String>): Set<String> = HostSet(lines.filter { it.isNotBlank() })

    /**
     * Limits of a list update (plan 5.6): one source may send at most [MAX_SOURCE_BYTES], and all sources together at most
     * [MAX_HOSTS] hosts (today about 320k). A source over either is left out whole, so a broken or runaway source cannot fill
     * the memory: before, the update read everything it was sent, and running out of memory there killed the app on every start.
     */
    const val MAX_SOURCE_BYTES = 30L * 1024 * 1024
    const val MAX_HOSTS = 1_000_000

    /** Adds the hosts of one downloaded list to [into]. False, with [into] unchanged, if [input] is over [maxBytes] or [into] would pass [maxHosts]. */
    fun addSource(into: MutableSet<String>, input: java.io.InputStream, maxBytes: Long = MAX_SOURCE_BYTES, maxHosts: Int = MAX_HOSTS): Boolean {
        var n = 0L
        fun count(k: Int) { if (k > 0) { n += k; if (n > maxBytes) throw TooBig() } }
        val counted = object : java.io.FilterInputStream(input) {
            override fun read(): Int = super.read().also { if (it >= 0) count(1) }
            override fun read(b: ByteArray, off: Int, len: Int): Int = super.read(b, off, len).also(::count)
        }
        val add = HashSet<String>()
        try {
            counted.bufferedReader().useLines { ls -> for (l in ls) { val d = parseListLine(l) ?: continue; if (d !in into && add.add(d) && into.size + add.size > maxHosts) return false } }
        } catch (e: TooBig) { return false }
        into += add
        return true
    }
    private class TooBig : java.io.IOException()

    /** A downloaded update replaces the current list only if at least 2 sources answered and it is complete enough (a partial download must never shrink protection). */
    fun updateIsComplete(sourcesOk: Int, newSize: Int, currentSize: Int): Boolean = sourcesOk >= 2 && newSize > maxOf(10000, currentSize / 2)

    /** True if [host] or one of its parent domains (down to two labels) is in [list]. */
    fun inList(list: Set<String>, host: String?): Boolean {
        if (host == null || list.isEmpty()) return false
        var h = host.lowercase().trimEnd('.') // «ads.example.com.» is the same host (a trailing dot must not walk around the list)
        while (true) { // also matches subdomains (x.ads.example.com -> ads.example.com)
            if (h in list) return true
            val i = h.indexOf('.'); if (i < 0 || h.indexOf('.', i + 1) < 0) return false
            h = h.substring(i + 1)
        }
    }

    /** Public suffixes whose subdomains belong to different owners (a site's permissions and relaxed mode must not spread across them). */
    private val sharedHosting = setOf("github.io", "gitlab.io", "blogspot.com", "herokuapp.com", "vercel.app", "netlify.app", "pages.dev", "workers.dev",
        "web.app", "firebaseapp.com", "appspot.com", "azurewebsites.net", "onrender.com", "glitch.me", "repl.co", "wordpress.com", "weebly.com",
        "wixsite.com", "myshopify.com", "cloudfront.net", "amazonaws.com", "fly.dev", "surge.sh", "000webhostapp.com", "ngrok.io", "trycloudflare.com")

    /** Registrable domain, good enough to tell "same site" from "another site". */
    fun site(host: String?): String {
        val p = (host ?: "").lowercase().split('.').filter { it.isNotEmpty() }
        if (p.size <= 2) return p.joinToString(".")
        if (p.takeLast(2).joinToString(".") in sharedHosting) return p.takeLast(3).joinToString(".") // a.github.io and b.github.io are two sites
        val sld = p[p.size - 2]
        val n = if (sld.length <= 3 && sld in setOf("co", "com", "net", "org", "gov", "edu", "ac", "or", "ne")) 3 else 2
        return p.takeLast(n).joinToString(".")
    }
}

/** Tracking parameters in links. */
object UrlCleaner {
    private val trackingParams = Regex("^(utm_.*|fbclid|gclid|dclid|gbraid|wbraid|msclkid|yclid|mc_eid|mc_cid|igshid|_hsenc|_hsmi|ref_src|" +
        // the same kind of mark from other ad networks and mailing tools
        "gad_source|gad_campaignid|srsltid|igsh|ttclid|twclid|li_fat_id|__hssc|__hstc|__hsfp|_openstat|oly_enc_id|oly_anon_id|vero_id|vero_conv|wickedid|rb_clickid|ml_subscriber(_hash)?)$")

    /** True for a query parameter name that only tracks the visitor (utm_*, fbclid, gclid...). Case sensitive, as it always was. */
    fun isTrackingParam(name: String): Boolean = trackingParams.matches(name)

    /** Removes tracking parameters (utm_*, fbclid, gclid...) from a URL; returns null if nothing changed. The other parameters
     *  stay byte for byte: decoding and encoding them again turned a "+" (a space in a search) into "%2B" (a real plus).
     *  Now that every address the app opens is cleaned, that would have changed what pages receive. */
    fun cleanUrl(u: Uri): Uri? {
        val pairs = (if (u.isHierarchical) u.encodedQuery else null)?.split('&') ?: return null
        val kept = pairs.filter { !isTrackingParam(Uri.decode(it.substringBefore('='))) }
        if (kept.size == pairs.size) return null
        return u.buildUpon().encodedQuery(kept.joinToString("&").ifEmpty { null }).build()
    }
}

/** Stealth blocking: a blocked request gets a harmless "200 OK" of the right kind, so anti-adblock checks see nothing. */
object Stealth {
    /** Known ad / tracking libraries and the silent stand-in that replaces each (a file in the app's assets/surrogates). */
    private val surrogates = listOf(
        Regex("adsbygoogle\\.js") to "adsbygoogle.js",
        Regex("/(gpt|pubads_impl[^/]*)\\.js|googletagservices\\.com/tag/js") to "gpt.js",
        Regex("/ima3(_dai|_debug)?\\.js") to "ima3.js",
        Regex("/(analytics|ga|gtag/js|gtm)(\\.js)?(\\?|$)") to "analytics.js",
        Regex("(fuckadblock|blockadblock|sniffadblock|adblock-?detect(or)?|detect-?adblock|adblock-?checker|just-detect-adblock)[^/]*\\.js", RegexOption.IGNORE_CASE) to "adblock-detect.js")
    private val antiAdblock = Regex("(fuckadblock|blockadblock|sniffadblock|adblock-?detect(or)?|detect-?adblock|adblock-?checker|just-detect-adblock)[^/]*\\.js", RegexOption.IGNORE_CASE)
    /** Transparent 1x1 GIF (the same bytes android.util.Base64 gave; java.util.Base64 keeps this testable off the phone). */
    val GIF_1X1: ByteArray = java.util.Base64.getDecoder().decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")

    /** True for an anti-adblock library URL (often served from the site itself). */
    fun isAntiAdblock(url: String): Boolean = antiAdblock.containsMatchIn(url)

    /** Name of the stand-in script for [url] (a file in assets/surrogates), or null. */
    fun surrogateFor(url: String): String? = surrogates.firstOrNull { it.first.containsMatchIn(url) }?.second

    class Stub(val mime: String, val body: ByteArray)
    /** The empty answer of the right kind for a blocked request that has no surrogate. [path] must already be lowercase. */
    fun stubFor(path: String, accept: String): Stub = when {
        path.endsWith(".js") || accept.contains("javascript") -> Stub("application/javascript", ByteArray(0))
        Regex("\\.(gif|png|jpe?g|webp|svg|ico|bmp)$").containsMatchIn(path) || accept.startsWith("image/") -> Stub("image/gif", GIF_1X1)
        path.endsWith(".css") || accept.startsWith("text/css") -> Stub("text/css", ByteArray(0))
        accept.contains("text/html") -> Stub("text/html", "<!doctype html><html><head></head><body></body></html>".toByteArray())
        path.endsWith(".xml") || path.contains("vast") || path.contains("vmap") -> Stub("text/xml", "<?xml version=\"1.0\"?><VAST version=\"3.0\"/>".toByteArray()) // "no ad" for video players
        accept.contains("json") || path.endsWith(".json") -> Stub("application/json", "{}".toByteArray())
        else -> Stub("text/plain", ByteArray(0))
    }
}
