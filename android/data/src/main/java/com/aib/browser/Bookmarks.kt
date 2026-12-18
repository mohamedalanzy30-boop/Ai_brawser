package com.aib.browser

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

data class Bookmark(val url: String, val title: String, val ts: Long)

/** Bookmarks, newest first. One per page (the #fragment does not count). Pure: storage is [Bookmarks]. */
class BookmarkList(items: List<Bookmark> = emptyList()) {
    val items: List<Bookmark> = items.toList()
    fun contains(url: String?): Boolean = url != null && items.any { key(it.url) == key(url) }
    /** Adds (or moves to the top with the new title). */
    fun add(url: String, title: String, now: Long = System.currentTimeMillis()): BookmarkList =
        BookmarkList(listOf(Bookmark(url, title.ifBlank { url }, now)) + items.filter { key(it.url) != key(url) })
    fun remove(url: String): BookmarkList = BookmarkList(items.filter { key(it.url) != key(url) })
    fun rename(url: String, title: String): BookmarkList = BookmarkList(items.map { if (key(it.url) == key(url)) it.copy(title = title) else it })

    fun toJson(): String = JSONArray().apply { for (b in items) put(JSONObject().put("u", b.url).put("t", b.title).put("d", b.ts)) }.toString()

    companion object {
        /** one bookmark per page: the #fragment and a trailing / do not make another */
        fun key(u: String) = u.substringBefore('#').trimEnd('/')
        fun fromJson(s: String?): BookmarkList {
            if (s.isNullOrBlank()) return BookmarkList()
            return try {
                val a = JSONArray(s)
                BookmarkList((0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let { o -> o.optString("u").takeIf { it.isNotEmpty() }?.let { Bookmark(it, o.optString("t"), o.optLong("d")) } } })
            } catch (e: Exception) { BookmarkList() }
        }
    }
}

/** Kept on the phone only (SharedPreferences "bookmarks"). */
object Bookmarks {
    private fun prefs(c: Context) = c.getSharedPreferences("bookmarks", Context.MODE_PRIVATE)
    fun load(c: Context): BookmarkList = BookmarkList.fromJson(prefs(c).getString("items", null))
    fun save(c: Context, l: BookmarkList) { prefs(c).edit().putString("items", l.toJson()).apply() }
    /** Star tapped: adds the page, or removes it if it was there. Returns true if the page is now bookmarked. */
    fun toggle(c: Context, url: String, title: String): Boolean {
        val l = load(c)
        return if (l.contains(url)) { save(c, l.remove(url)); false } else { save(c, l.add(url, title)); true }
    }
}
