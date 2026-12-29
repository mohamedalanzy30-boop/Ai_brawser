package com.aib.browser

import android.content.Context
import org.json.JSONObject

/** "Continue watching": last position of each movie, keyed by the page it was opened from. Stored on the phone only. */
object Resume {
    private fun prefs(c: Context) = c.getSharedPreferences("resume", Context.MODE_PRIVATE)
    private fun all(c: Context): JSONObject {
        val s = prefs(c).getString("items", null) ?: return JSONObject()
        return try { JSONObject(s) } catch (e: org.json.JSONException) {
            ActionLog.problem(ActionLog.Kind.FAIL, "فتح «أكمل المشاهدة»", "ليس JSON سليماً (${s.length} حرف)"); JSONObject()
        }
    }

    /** One entry per film page for both players (the native one and the site's own): a #fragment (#t=..., #player) is not another film. */
    fun key(page: String) = page.substringBefore('#')

    /**
     * When a playing film saves its place again ([save] is cheap: one apply()): every [everyMs] of playback, so a crash (a native
     * NPU or GPU driver fault skips onPause and onDestroy) or Android killing the player loses that much at most, not the session.
     */
    class Autosave(private val everyMs: Long = 30_000L) {
        private var last = -1L
        /** Called twice a second by the player: true when it is time to save ([nowMs]: elapsedRealtime). Paused: nothing changes. */
        fun due(nowMs: Long, playing: Boolean): Boolean {
            if (!playing) return false
            if (last < 0) { last = nowMs; return false }
            if (nowMs - last < everyMs) return false
            last = nowMs; return true
        }
    }

    fun save(c: Context, pageUrl: String, title: String, posMs: Long, durMs: Long) {
        val page = key(pageUrl)
        if (page.isEmpty() || durMs < 5 * 60_000L) return // only real movies / episodes
        val o = all(c)
        if (posMs > durMs * 0.95 || posMs < 30_000L) o.remove(page) // finished, or barely started
        else o.put(page, JSONObject().put("p", posMs).put("d", durMs).put("t", title).put("ts", System.currentTimeMillis()))
        // keep the 40 most recent
        val keys = o.keys().asSequence().toList().sortedByDescending { o.getJSONObject(it).optLong("ts") }
        keys.drop(40).forEach { o.remove(it) }
        prefs(c).edit().putString("items", o.toString()).apply()
    }

    /** (entries saved before keys dropped the #fragment are still found under their old key) */
    fun position(c: Context, page: String): Long = all(c).let { it.optJSONObject(key(page)) ?: it.optJSONObject(page) }?.optLong("p") ?: 0L

    data class Item(val page: String, val title: String, val posMs: Long, val durMs: Long, val ts: Long)
    fun list(c: Context): List<Item> {
        val o = all(c)
        return o.keys().asSequence().map { k -> val j = o.getJSONObject(k); Item(k, j.optString("t"), j.optLong("p"), j.optLong("d"), j.optLong("ts")) }
            .sortedByDescending { it.ts }.toList()
    }
    /** «تصدير بياناتك»: every entry as stored (page -> p, d, t, ts). */
    fun json(c: Context): JSONObject = all(c)
    /** «استيراد من ملف»: the file's films join these (Backup.mergeResume: the newer place of each film). */
    fun add(c: Context, file: List<Backup.Watch>) {
        if (file.isNotEmpty()) prefs(c).edit().putString("items", Backup.mergeResume(all(c), file).toString()).apply()
    }

    /** «مسح عند الخروج» (MainActivity, plan 5.7): every film. */
    fun clear(c: Context) { prefs(c).edit().remove("items").apply() }

    /** Writes only when there was something to remove (the page player reports the end of a film every 1.5 s for 20 s). */
    fun remove(c: Context, page: String) {
        val o = all(c)
        val gone = o.remove(key(page)) != null
        if (o.remove(page) == null && !gone) return
        prefs(c).edit().putString("items", o.toString()).apply()
    }
}
