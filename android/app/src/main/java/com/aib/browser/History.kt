package com.aib.browser

import android.graphics.Bitmap
import android.net.Uri
import com.aib.browser.shield.UrlCleaner
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Browsing history and page thumbnails, on the phone only (files/history.json, files/thumbs/<md5>.jpg).
 * Thread-safe: pages record from the main thread, the start page and address suggestions read from any thread.
 */
/** [notKept]: the list could not be read or saved (what, why); null = one line in [log] */
class History(private val dir: File, private val notKept: ((String, Exception) -> Unit)? = null, private val log: (String) -> Unit) {
    data class Page(val url: String, val title: String, val host: String, val time: Long, val visits: Int = 1)

    private val file = File(dir, "history.json")
    private val items: JSONArray by lazy { if (!file.exists()) JSONArray() else try { JSONArray(file.readText()) } catch (e: Exception) { lost("فتح السجل المحفوظ", e); JSONArray() } }

    fun pageKey(url: String) = url.substringBefore('#')
    private fun hostOf(url: String) = Uri.parse(url).host?.removePrefix("www.") ?: url
    /** One suggestion per page: the same page with "www.", another scheme, a last slash or tracking parameters is not another. */
    fun suggestKey(url: String) = SearchText.key(UrlCleaner.cleanUrl(Uri.parse(url))?.toString() ?: url)

    /** What a page is found by. Kept while the page keeps its title, so that one new visit does not prepare the whole list again. */
    private inner class Words(url: String, val title: String) {
        val host = hostOf(url)
        val text by lazy(LazyThreadSafetyMode.NONE) { SearchText.page(url, title.ifBlank { host }) }
        val key by lazy(LazyThreadSafetyMode.NONE) { suggestKey(url) }
    }
    private class Entry(val page: Page, val words: Words)
    private var words = HashMap<String, Words>()
    /** Newest first, each page once (its latest visit); made again after a change ([save]). */
    private var entries: List<Entry>? = null
    private fun entries(): List<Entry> = entries ?: run {
        val seen = HashSet<String>(); val kept = HashMap<String, Words>()
        (items.length() - 1 downTo 0).map { items.getJSONObject(it) }.filter { seen.add(pageKey(it.optString("u"))) }.map { o ->
            val u = o.optString("u"); val t = o.optString("t")
            val w = words[u]?.takeIf { it.title == t } ?: Words(u, t)
            kept[u] = w
            Entry(Page(u, t.ifBlank { w.host }, w.host, o.optLong("d"), o.optInt("n", 1)), w)
        }.also { entries = it; words = kept }
    }

    @Synchronized fun size() = items.length()

    /** One entry per page: a page visited again moves to the top; the same title on the same site within 10 minutes
     *  (search pages, players that rewrite the address) replaces the older entry. [skip] = ad hosts. */
    @Synchronized fun record(url: String, title: String?, skip: (String?) -> Boolean) {
        if (!url.startsWith("http") || skip(Uri.parse(url).host)) return
        val n = items.length()
        val last = if (n > 0) items.getJSONObject(n - 1) else null
        val now = System.currentTimeMillis()
        if (last != null && last.optString("u") == url) {
            if (!title.isNullOrBlank()) last.put("t", title)
            if (now - last.optLong("d") >= 600_000) last.put("n", last.optInt("n", 1) + 1) // opened again later; sooner it is the same visit, loading on
            last.put("d", now); save(); return
        }
        val host = Uri.parse(url).host
        var visits = 1
        for (i in n - 1 downTo maxOf(0, n - 200)) {
            val o = items.getJSONObject(i)
            val sameTitle = !title.isNullOrBlank() && o.optString("t") == title && Uri.parse(o.optString("u")).host == host && now - o.optLong("d") < 600_000
            if (o.optString("u") == url || sameTitle) { visits += o.optInt("n", 1); items.remove(i) }
        }
        items.put(JSONObject().put("u", url).put("t", title ?: "").put("d", now).put("n", visits))
        while (items.length() > 1500) items.remove(0)
        save()
    }

    /** Newest first, each page once (its latest visit); [q]: only the pages whose address or title contains every word of it. */
    @Synchronized fun pages(q: String = "", limit: Int = Int.MAX_VALUE): List<Page> {
        val query = SearchText.Query(q)
        return entries().asSequence().filter { q.isBlank() || query.rank(it.words.text) > 0 }.map { it.page }.take(limit).toList()
    }

    /** Start page shortcuts: the sites visited most in the last 30 days (by visits, then by how recent), one page per site. */
    @Synchronized fun topSites(n: Int): List<Page> {
        val since = System.currentTimeMillis() - 30 * 86_400_000L
        val bySite = LinkedHashMap<String, Pair<Page, Int>>()
        for (p in pages()) {
            if (p.time < since) break
            val k = com.aib.browser.shield.HostLists.site(Uri.parse(p.url).host)
            val cur = bySite[k]
            // the site's home page or its newest page stands for the site; visits add up over all its pages
            bySite[k] = if (cur == null) p to p.visits else cur.first to cur.second + p.visits
        }
        return bySite.values.sortedWith(compareByDescending<Pair<Page, Int>> { it.second }.thenByDescending { it.first.time }).take(n).map { it.first }
    }

    /** Address-bar suggestions: pages whose address or title contains every typed word. First the site being typed, then words
     *  that start with what is typed, then the rest; among equals the page visited often and lately. */
    @Synchronized fun suggest(q: String, n: Int): List<Page> {
        val query = SearchText.Query(q)
        if (query.isEmpty) return emptyList()
        val now = System.currentTimeMillis()
        val found = LinkedHashMap<String, Triple<Page, Int, Int>>() // page, rank, weight
        for (e in entries()) {
            val r = query.rank(e.words.text)
            if (r == 0) continue
            val w = SearchText.weight(e.page.visits, now - e.page.time); val f = found[e.words.key]
            // the newest address stands for the page; visits by its other addresses count for it
            found[e.words.key] = if (f == null) Triple(e.page, r, w) else Triple(f.first, maxOf(f.second, r), f.third + w)
        }
        return found.values.sortedWith(compareByDescending<Triple<Page, Int, Int>> { it.second }.thenByDescending { it.third }).take(n).map { it.first }
    }

    @Synchronized fun remove(url: String) {
        val key = pageKey(url)
        for (j in items.length() - 1 downTo 0) if (pageKey(items.getJSONObject(j).optString("u")) == key) items.remove(j)
        save(); io.execute { thumbFile(url).delete() }
    }

    /** «تصدير بياناتك»: history.json as it is (oldest first). */
    @Synchronized fun json(): JSONArray = JSONArray(items.toString())

    /** «استيراد من ملف»: the file's pages join this history (Backup.mergeHistory: importing the same file twice adds nothing). */
    @Synchronized fun add(file: List<Backup.Visit>) {
        if (file.isEmpty()) return
        val m = Backup.mergeHistory(items, file)
        while (items.length() > 0) items.remove(items.length() - 1)
        for (i in 0 until m.length()) items.put(m.get(i))
        save()
    }

    @Synchronized fun clear() { while (items.length() > 0) items.remove(0); save(); io.execute { thumbDir.listFiles()?.forEach { it.delete() } } }

    private fun lost(what: String, e: Exception) = notKept?.invoke(what, e) ?: log("[AIB] $what: $e")
    /** The file is replaced whole: the app killed in the middle of a write must not leave half a list, which reads as no history at all. */
    private fun save() {
        entries = null; val txt = items.toString()
        io.execute { try { WholeFile.write(file, txt) } catch (e: Exception) { lost("حفظ السجل", e) } }
    }

    /* ---------------- thumbnails: one JPEG per page (360x432, ~25 KB), at most [THUMB_MAX] files (~8 MB) ---------------- */
    val thumbDir = File(dir, "thumbs")
    private var thumbSaves = 0

    fun thumbFile(url: String): File {
        val md = java.security.MessageDigest.getInstance("MD5").digest(pageKey(url).toByteArray())
        return File(thumbDir, md.joinToString("") { "%02x".format(it) } + ".jpg")
    }

    /** Saves [bmp] (recycled afterwards) as the picture of [url], off the main thread. A page that is still one plain
     *  colour (white while loading, a black video) keeps its earlier picture. */
    fun saveThumb(url: String, bmp: Bitmap) = io.execute {
        try {
            val c0 = bmp.getPixel(0, 0); var plain = true
            for (i in 1..63) { if (bmp.getPixel(i * 37 % bmp.width, i * 53 % bmp.height) != c0) { plain = false; break } }
            if (plain) return@execute
            thumbDir.mkdirs()
            WholeFile.write(thumbFile(url), flush = false) { if (!bmp.compress(Bitmap.CompressFormat.JPEG, 72, it)) throw java.io.IOException("JPEG not written") }
            if (++thumbSaves % 25 == 1) prune()
        } catch (e: Exception) { log("[AIB] thumbnail failed: $e") } finally { bmp.recycle() }
    }

    /** Decodes the picture of [url] off the main thread; [done] runs on the main thread (null = none yet). */
    fun loadThumb(url: String, ui: android.os.Handler, wanted: () -> Boolean = { true }, done: (Bitmap?) -> Unit) = io.execute {
        if (!wanted()) return@execute // the card was already replaced (list redrawn or closed)
        val f = thumbFile(url)
        val b = if (!f.exists()) null else try {
            android.graphics.BitmapFactory.decodeFile(f.path, android.graphics.BitmapFactory.Options().apply { inPreferredConfig = Bitmap.Config.RGB_565 })
        } catch (e: Throwable) { null }
        ui.post { done(b) }
    }

    private fun prune() {
        val files = thumbDir.listFiles() ?: return
        if (files.size <= THUMB_MAX) return
        files.sortedBy { it.lastModified() }.take(files.size - THUMB_MAX).forEach { it.delete() }
    }

    companion object {
        /** One for the app, not one for each browser screen: a closed screen leaves no thread, and two never write the same file at once. */
        internal val io = java.util.concurrent.Executors.newSingleThreadExecutor { r -> Thread(r, "history-io").apply { isDaemon = true } }
        const val THUMB_W = 360
        const val THUMB_RATIO = 1.2f
        const val THUMB_MAX = 300
    }
}
