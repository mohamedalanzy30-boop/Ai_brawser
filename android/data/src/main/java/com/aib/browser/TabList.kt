package com.aib.browser

import org.json.JSONArray
import org.json.JSONObject

/** One tab as it is saved: its id (names the saved page-state file), address, title and when it was last on screen.
 *  [private]: a private tab, never saved (it lives as long as the browser is open). */
data class TabInfo(val id: Long, var url: String, var title: String, var lastUsed: Long, val private: Boolean = false)

/**
 * The open tabs and which one is on screen. Pure (no WebView): the app keeps the live pages next to it.
 * Saved as tabs.json; the page state of each tab (back/forward list) is a separate file.
 */
class TabList(tabs: List<TabInfo> = emptyList(), current: Int = 0) {
    val tabs = ArrayList(tabs)
    var current: Int = if (tabs.isEmpty()) -1 else current.coerceIn(0, tabs.size - 1)
        private set
    private var nextId = (tabs.maxOfOrNull { it.id } ?: 0L) + 1

    val size get() = tabs.size
    fun cur(): TabInfo? = tabs.getOrNull(current)
    fun byId(id: Long): TabInfo? = tabs.firstOrNull { it.id == id }
    fun indexOf(id: Long): Int = tabs.indexOfFirst { it.id == id }

    /** New tab right after the current one (like Chrome for links); [select] puts it on screen. */
    fun add(url: String, title: String = "", select: Boolean = true, now: Long = System.currentTimeMillis(), private: Boolean = false): TabInfo {
        val t = TabInfo(nextId++, url, title, now, private)
        val at = if (current < 0) tabs.size else current + 1
        tabs.add(at, t)
        if (select || current < 0) current = at
        return t
    }

    fun select(id: Long, now: Long = System.currentTimeMillis()): TabInfo? {
        val i = indexOf(id); if (i < 0) return null
        current = i; tabs[i].lastUsed = now
        return tabs[i]
    }

    /** Closes a tab. If it was on screen, the neighbour after it takes its place (the one before, if it was the last). Returns the closed tab. */
    fun close(id: Long): TabInfo? {
        val i = indexOf(id); if (i < 0) return null
        val t = tabs.removeAt(i)
        current = when {
            tabs.isEmpty() -> -1
            i < current -> current - 1
            i == current -> i.coerceAtMost(tabs.size - 1)
            else -> current
        }
        return t
    }

    /**
     * Which live pages to put to sleep (their state is saved, the WebView freed) so that at most [limit] stay live:
     * the least recently used first, never the tab on screen.
     */
    fun toEvict(live: Collection<Long>, limit: Int): List<Long> {
        val over = live.size - limit.coerceAtLeast(1)
        if (over <= 0) return emptyList()
        val curId = cur()?.id
        return live.filter { it != curId }.sortedBy { byId(it)?.lastUsed ?: Long.MIN_VALUE }.take(over)
    }

    /** Private tabs are left out; with one on screen, the saved tab before it (else the first) is the one on screen next time. */
    fun toJson(): String {
        val kept = tabs.filter { !it.private }
        val cur = cur()?.let { c -> kept.indexOf(c).takeIf { it >= 0 } ?: kept.indexOfLast { tabs.indexOf(it) < current } } ?: -1
        return JSONObject().put("cur", cur.coerceAtLeast(0)).put("tabs", JSONArray().apply {
            for (t in kept) put(JSONObject().put("id", t.id).put("u", t.url).put("t", t.title).put("d", t.lastUsed))
        }).toString()
    }

    companion object {
        /** Null: none saved. [damaged] is told when there is a list that cannot be read. */
        fun fromJson(s: String?, damaged: (Exception) -> Unit = {}): TabList? {
            if (s.isNullOrBlank()) return null
            return try {
                val o = JSONObject(s); val a = o.getJSONArray("tabs")
                val list = (0 until a.length()).map { i -> a.getJSONObject(i).let { TabInfo(it.getLong("id"), it.optString("u"), it.optString("t"), it.optLong("d")) } }
                if (list.isEmpty()) null else TabList(list, o.optInt("cur", 0))
            } catch (e: Exception) { damaged(e); null }
        }

        /**
         * How many pages stay live (each is a renderer with its own memory); the others sleep as saved state and are
         * reloaded when picked. By the phone's RAM: 12 GB (S25 Ultra) -> 4, 8 GB (Snapdragon 888 phones) -> 3, less -> 2.
         */
        fun liveLimit(totalMemBytes: Long, lowRam: Boolean): Int {
            val gb = totalMemBytes / (1024.0 * 1024 * 1024)
            return when {
                lowRam || gb < 5.5 -> 2
                gb < 9.5 -> 3
                else -> 4
            }
        }
    }
}
