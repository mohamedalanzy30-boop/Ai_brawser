package com.aib.browser

import android.graphics.Bitmap
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Browsing history and page thumbnails, on the phone only (files/history.json, files/thumbs/<md5>.jpg).
 * Thread-safe: pages record from the main thread, the start page and address suggestions read from any thread.
 */
class History(private val dir: File, private val log: (String) -> Unit) {
    data class Page(val url: String, val title: String, val host: String, val time: Long, val visits: Int = 1)

    private val file = File(dir, "history.json")
    private val items: JSONArray by lazy { try { JSONArray(file.readText()) } catch (e: Exception) { JSONArray() } }
    private val io = java.util.concurrent.Executors.newSingleThreadExecutor { r -> Thread(r, "history-io").apply { isDaemon = true } }

    fun pageKey(url: String) = url.substringBefore('#')
    private fun hostOf(url: String) = Uri.parse(url).host?.removePrefix("www.") ?: url

    @Synchronized fun size() = items.length()

    /** One entry per page: a page visited again moves to the top; the same title on the same site within 10 minutes
     *  (search pages, players that rewrite the address) replaces the older entry. [skip] = ad hosts. */
    @Synchronized fun record(url: String, title: String?, skip: (String?) -> Boolean) {
        if (!url.startsWith("http") || skip(Uri.parse(url).host)) return
        val n = items.length()
        val last = if (n > 0) items.getJSONObject(n - 1) else null
        if (last != null && last.optString("u") == url) { if (!title.isNullOrBlank()) last.put("t", title); save(); return }
        val now = System.currentTimeMillis(); val host = Uri.parse(url).host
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

    /** Newest first, each page once (its latest visit); [q] filters by address or title. */
    @Synchronized fun pages(q: String = "", limit: Int = Int.MAX_VALUE): List<Page> {
        val seen = HashSet<String>(); val out = ArrayList<Page>()
        for (i in items.length() - 1 downTo 0) {
            val o = items.getJSONObject(i); val u = o.optString("u")
            if (!seen.add(pageKey(u))) continue
            val host = hostOf(u); val t = o.optString("t").ifBlank { host }
            if (q.isNotEmpty() && !u.contains(q, true) && !t.contains(q, true)) continue
            out.add(Page(u, t, host, o.optLong("d"), o.optInt("n", 1)))
            if (out.size >= limit) break
        }
        return out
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

    /** Address-bar suggestions: pages whose address or title contains every typed word, most visited first. */
    @Synchronized fun suggest(q: String, n: Int): List<Page> {
        val words = q.lowercase().split(' ').filter { it.isNotBlank() }
        if (words.isEmpty()) return emptyList()
        return pages().filter { p -> words.all { w -> p.url.lowercase().contains(w) || p.title.lowercase().contains(w) } }
            .sortedWith(compareByDescending<Page> { if (it.host.startsWith(words[0])) 1 else 0 }.thenByDescending { it.visits }.thenByDescending { it.time })
            .take(n)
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

    private fun save() { val txt = items.toString(); io.execute { try { file.writeText(txt) } catch (e: Exception) { } } }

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
            val f = thumbFile(url); val tmp = File(thumbDir, f.name + ".tmp")
            tmp.outputStream().use { bmp.compress(Bitmap.CompressFormat.JPEG, 72, it) }
            tmp.renameTo(f)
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
        const val THUMB_W = 360
        const val THUMB_RATIO = 1.2f
        const val THUMB_MAX = 300
    }
}
