package com.aib.browser

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** A saved page. [folder]: the folder it is in, "" = none. One level of folders: a nested folder from another browser is named
 *  by its path ("عمل / مشاريع"). A folder exists while a bookmark is in it. */
data class Bookmark(val url: String, val title: String, val ts: Long, val folder: String = "")

/** Bookmarks, newest first. One per page (the #fragment does not count). Pure: storage is [Bookmarks]. */
class BookmarkList(items: List<Bookmark> = emptyList()) {
    val items: List<Bookmark> = items.toList()
    fun contains(url: String?): Boolean = url != null && items.any { key(it.url) == key(url) }
    private val texts by lazy { items.map { SearchText.page(it.url, it.title) } }
    /** Address bar: the bookmarks that hold every typed word, the best match first, then the newest. */
    fun suggest(q: String, n: Int): List<Bookmark> {
        val query = SearchText.Query(q)
        return items.indices.map { it to query.rank(texts[it]) }.filter { it.second > 0 }.sortedByDescending { it.second }.take(n).map { items[it.first] }
    }
    /** Adds (or moves to the top with the new title). */
    fun add(url: String, title: String, now: Long = System.currentTimeMillis(), folder: String = ""): BookmarkList =
        BookmarkList(listOf(Bookmark(url, title.ifBlank { url }, now, folderName(folder))) + items.filter { key(it.url) != key(url) })
    fun remove(url: String): BookmarkList = BookmarkList(items.filter { key(it.url) != key(url) })
    fun rename(url: String, title: String): BookmarkList = BookmarkList(items.map { if (key(it.url) == key(url)) it.copy(title = title.ifBlank { it.url }) else it })

    /** The folders that hold a bookmark, A to Z. */
    fun folders(): List<String> = items.mapNotNull { it.folder.ifEmpty { null } }.distinct().sortedWith(String.CASE_INSENSITIVE_ORDER)
    fun inFolder(folder: String): List<Bookmark> = items.filter { it.folder == folder }
    /** [url] into [folder] ("" = out of any folder). */
    fun move(url: String, folder: String): BookmarkList = folderName(folder).let { f -> BookmarkList(items.map { if (key(it.url) == key(url)) it.copy(folder = f) else it }) }
    /** Every bookmark of folder [from] into [to]: a folder that exists already takes them in, "" takes them out of any folder. */
    fun renameFolder(from: String, to: String): BookmarkList = folderName(to).let { t -> BookmarkList(items.map { if (it.folder == from && from.isNotEmpty()) it.copy(folder = t) else it }) }
    /** The folder goes; its bookmarks stay, out of any folder. */
    fun dropFolder(folder: String): BookmarkList = renameFolder(folder, "")
    /**
     * Adds the pages of [more] that are not here yet, as they are (title, time, folder; for a page twice in [more] the first
     * counts), newest first. At most [max] in all: this list's own stay, then the newest of [more].
     */
    fun addMissing(more: List<Bookmark>, max: Int): BookmarkList {
        val seen = items.mapTo(HashSet()) { key(it.url) }
        val fresh = more.filter { seen.add(key(it.url)) }.sortedByDescending { it.ts }.take((max - items.size).coerceAtLeast(0))
        return BookmarkList((items + fresh).sortedByDescending { it.ts })
    }

    fun toJson(): String = JSONArray().apply {
        for (b in items) put(JSONObject().put("u", b.url).put("t", b.title).put("d", b.ts).apply { if (b.folder.isNotEmpty()) put("f", b.folder) })
    }.toString()

    companion object {
        const val FOLDER_MAX = 100
        /** one bookmark per page: the #fragment and a trailing / do not make another */
        fun key(u: String) = u.substringBefore('#').trimEnd('/')
        /** a folder's name as kept: one line of text without control characters, at most [FOLDER_MAX] characters ("" = none) */
        fun folderName(s: String?): String = (s ?: "").replace(Regex("\\s+"), " ").filterNot { it.isISOControl() }.trim().take(FOLDER_MAX).trim()
        /** [damaged] is told when there is a list that cannot be read. */
        fun fromJson(s: String?, damaged: () -> Unit = {}): BookmarkList {
            if (s.isNullOrBlank()) return BookmarkList()
            return try {
                val a = JSONArray(s)
                BookmarkList((0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let { o -> o.optString("u").takeIf { it.isNotEmpty() }?.let { Bookmark(it, o.optString("t"), o.optLong("d"), folderName(o.optString("f"))) } } })
            } catch (e: Exception) { damaged(); BookmarkList() }
        }
    }
}

/** Kept on the phone only (SharedPreferences "bookmarks"). */
object Bookmarks {
    private fun prefs(c: Context) = c.getSharedPreferences("bookmarks", Context.MODE_PRIVATE)
    /** The list last read and the text it was read from: preferences give the same String until something is saved, and the address bar asks at every key. */
    @Volatile private var last: Pair<String, BookmarkList>? = null
    fun load(c: Context): BookmarkList {
        val s = prefs(c).getString("items", null) ?: return BookmarkList()
        last?.let { if (it.first === s) return it.second }
        return BookmarkList.fromJson(s) { ActionLog.problem(ActionLog.Kind.FAIL, "فتح الإشارات المرجعية المحفوظة", "ليست JSON سليماً (${s.length} حرف)") }.also { last = s to it }
    }
    fun save(c: Context, l: BookmarkList) { prefs(c).edit().putString("items", l.toJson()).apply() }
    /** Star tapped: adds the page, or removes it if it was there. Returns true if the page is now bookmarked. */
    fun toggle(c: Context, url: String, title: String): Boolean {
        val l = load(c)
        return if (l.contains(url)) { save(c, l.remove(url)); false } else { save(c, l.add(url, title)); true }
    }
}
