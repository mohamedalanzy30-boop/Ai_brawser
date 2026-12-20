package com.aib.browser

import org.json.JSONArray
import org.json.JSONObject

/**
 * «تصدير بياناتك» and «استيراد من ملف» (plan 4, needed before the signing key changes: a new key means installing the
 * app again): bookmarks, history, site rules, «أكمل المشاهدة» and the settings in one JSON file that the user keeps
 * wherever they choose. Pure (org.json only): the app reads and writes its own stores.
 *
 * Importing adds to what is on the phone and never removes anything. Every value in a file is checked, because a file
 * can come from anywhere: http/https addresses only (a javascript: bookmark would run in the page on screen), capped
 * lengths and counts, and settings only from a fixed list with fixed values.
 */
object Backup {
    const val FORMAT = "aib-backup"
    const val VERSION = 1
    /** A bigger file is not read: 1500 history pages and the rest come to a few hundred KB. */
    const val MAX_BYTES = 8 * 1024 * 1024
    const val HISTORY_MAX = 1500
    const val RESUME_MAX = 40
    const val BOOKMARKS_MAX = 5000
    const val SITES_MAX = 5000
    private const val URL_MAX = 4096
    private const val TITLE_MAX = 500
    /** what Resume keeps: films of 5 minutes or more, from 30 s to 95 % */
    private const val FILM_MIN_MS = 5 * 60_000L

    /** A setting that a file may carry: its key in prefs "enhance" and the values it may take. */
    sealed class Setting(val key: String) {
        class Switch(key: String) : Setting(key)
        class Choice(key: String, val values: List<Int>) : Setting(key)
        class Level(key: String, val values: List<Float>) : Setting(key)
    }

    data class Visit(val url: String, val title: String, val time: Long, val visits: Int)
    data class Watch(val page: String, val title: String, val posMs: Long, val durMs: Long, val ts: Long)

    /** What a file holds once checked; [sites] maps a site to its rules as the app stores them (it reads them itself). */
    class Contents(
        val app: String, val created: Long,
        val bookmarks: List<Bookmark>, val history: List<Visit>, val sites: Map<String, JSONObject>,
        val resume: List<Watch>, val settings: JSONObject,
    )

    enum class Bad { NOT_OURS, NEWER, BROKEN }
    sealed class Read {
        class Ok(val contents: Contents) : Read()
        class No(val why: Bad) : Read()
    }

    fun write(app: String, now: Long, bookmarks: BookmarkList, history: JSONArray, sites: JSONObject, resume: JSONObject, settings: JSONObject): String =
        JSONObject().put("format", FORMAT).put("version", VERSION).put("app", app).put("created", now)
            .put("bookmarks", JSONArray(bookmarks.toJson())).put("history", history).put("sites", sites).put("resume", resume)
            .put("settings", settings).toString(1)

    fun read(text: String): Read {
        val o = try { JSONObject(text) } catch (e: Exception) { return Read.No(Bad.BROKEN) }
        if (o.optString("format") != FORMAT) return Read.No(Bad.NOT_OURS)
        val v = o.optInt("version", 0)
        if (v < 1) return Read.No(Bad.BROKEN)
        if (v > VERSION) return Read.No(Bad.NEWER)
        return Read.Ok(Contents(
            o.optString("app").take(100), o.optLong("created"),
            objects(o.optJSONArray("bookmarks")).mapNotNull { b -> web(b.optString("u"))?.let { Bookmark(it, title(b.optString("t")), b.optLong("d").coerceAtLeast(0), BookmarkList.folderName(b.optString("f"))) } }.take(BOOKMARKS_MAX),
            objects(o.optJSONArray("history")).mapNotNull { visit(it) }.sortedBy { it.time }.takeLast(HISTORY_MAX),
            sites(o.optJSONObject("sites")),
            o.optJSONObject("resume")?.let { r -> r.keys().asSequence().mapNotNull { k -> r.optJSONObject(k)?.let { watch(k, it) } }.toList() }
                ?.sortedByDescending { it.ts }?.take(RESUME_MAX) ?: emptyList(),
            o.optJSONObject("settings") ?: JSONObject(),
        ))
    }

    /** One bookmark per page (the file's and the phone's), the newer one kept; newest first. */
    fun merge(phone: BookmarkList, file: List<Bookmark>): BookmarkList {
        val seen = HashSet<String>()
        return BookmarkList((phone.items + file).sortedByDescending { it.ts }.filter { seen.add(BookmarkList.key(it.url)) }.take(BOOKMARKS_MAX))
    }

    /** history.json (oldest first) with the file's pages: one entry per address with its latest visit and the larger count
     *  (importing the same file twice adds nothing), the newest [HISTORY_MAX] kept. */
    fun mergeHistory(phone: JSONArray, file: List<Visit>): JSONArray {
        val by = LinkedHashMap<String, Visit>()
        for (v in objects(phone).mapNotNull { visit(it) } + file) {
            val cur = by[v.url]
            by[v.url] = if (cur == null) v else {
                val (new, old) = if (v.time > cur.time) v to cur else cur to v
                new.copy(title = new.title.ifBlank { old.title }, visits = maxOf(new.visits, old.visits))
            }
        }
        return JSONArray().apply {
            for (v in by.values.sortedBy { it.time }.takeLast(HISTORY_MAX)) put(JSONObject().put("u", v.url).put("t", v.title).put("d", v.time).put("n", v.visits))
        }
    }

    /** Resume's entries (page -> p, d, t, ts) with the file's: the newer position of each film, the [RESUME_MAX] most recent. */
    fun mergeResume(phone: JSONObject, file: List<Watch>): JSONObject {
        val by = HashMap<String, Watch>()
        for (w in phone.keys().asSequence().mapNotNull { k -> phone.optJSONObject(k)?.let { watch(k, it) } }.toList() + file) {
            val cur = by[w.page]
            if (cur == null || w.ts > cur.ts) by[w.page] = w
        }
        return JSONObject().apply {
            for (w in by.values.sortedByDescending { it.ts }.take(RESUME_MAX))
                put(w.page, JSONObject().put("p", w.posMs).put("d", w.durMs).put("t", w.title).put("ts", w.ts))
        }
    }

    /** The settings of [spec] that [file] carries with an allowed value: key to Boolean, Int or Float. Anything else is left as it is. */
    fun settings(spec: List<Setting>, file: JSONObject): Map<String, Any> {
        val out = LinkedHashMap<String, Any>()
        for (s in spec) {
            val v = file.opt(s.key) ?: continue
            when (s) {
                is Setting.Switch -> if (v is Boolean) out[s.key] = v
                is Setting.Choice -> (v as? Number)?.takeIf { it.toDouble() == Math.rint(it.toDouble()) }?.toInt()?.takeIf { it in s.values }?.let { out[s.key] = it }
                is Setting.Level -> (v as? Number)?.toFloat()?.let { f -> s.values.firstOrNull { Math.abs(it - f) < 1e-4f } }?.let { out[s.key] = it }
            }
        }
        return out
    }

    private fun objects(a: JSONArray?): List<JSONObject> = if (a == null) emptyList() else (0 until a.length()).mapNotNull { a.optJSONObject(it) }

    /**
     * an http or https address without spaces or control characters, else null. Its host must be one WebView would write: a
     * host name or IPv4 address, or an IPv6 address in brackets, with an optional port. No %-escapes there: android.net.Uri
     * decodes them, and a decoded host could carry markup into a page the app builds (the start page's «أكمل المشاهدة»).
     */
    internal fun web(u: String?): String? = u?.trim()?.takeIf { s ->
        s.length in 8..URL_MAX && (s.startsWith("https://", true) || s.startsWith("http://", true)) && s.none { it.isWhitespace() || it.isISOControl() } &&
            AUTHORITY.matches(s.substringAfter("://").takeWhile { it !in "/\\?#" }) // where android.net.Uri ends the authority
    }
    /** [user@]host[:port], the host as in [SITE] (any letter case) */
    private val AUTHORITY = Regex("(?:[^@]*@)?(?:[A-Za-z0-9][A-Za-z0-9._\\-]{0,252}|\\[[0-9A-Fa-f:.]{2,45}])(?::[0-9]{1,5})?")
    internal fun title(t: String?): String = (t ?: "").filterNot { it.isISOControl() }.take(TITLE_MAX)

    private fun visit(o: JSONObject): Visit? {
        val u = web(o.optString("u")) ?: return null
        val d = o.optLong("d").takeIf { it > 0 } ?: return null
        return Visit(u, title(o.optString("t")), d, o.optInt("n", 1).coerceIn(1, 1_000_000))
    }

    private fun watch(page: String, o: JSONObject): Watch? {
        val p = web(page)?.substringBefore('#') ?: return null
        val d = o.optLong("d"); val pos = o.optLong("p"); val ts = o.optLong("ts")
        if (d < FILM_MIN_MS || pos < 30_000L || pos > d * 0.95 || ts <= 0) return null
        return Watch(p, title(o.optString("t")), pos, d, ts)
    }

    /** a site key as SitePolicies stores it: a lowercase host name or IPv4 address, or an IPv6 address in brackets */
    private val SITE = Regex("[a-z0-9][a-z0-9._\\-]{0,252}|\\[[0-9a-f:.]{2,45}]")
    private fun sites(o: JSONObject?): Map<String, JSONObject> {
        if (o == null) return emptyMap()
        val m = LinkedHashMap<String, JSONObject>()
        for (k in o.keys()) {
            if (m.size >= SITES_MAX) break
            val v = o.optJSONObject(k) ?: continue
            if (SITE.matches(k)) m[k] = v
        }
        return m
    }
}
