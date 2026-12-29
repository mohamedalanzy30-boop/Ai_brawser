package com.aib.browser

import android.os.Bundle
import android.os.Parcel
import android.webkit.WebView
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/**
 * Tabs with a memory limit: at most [limit] pages are live WebViews (each has its own renderer memory); the others sleep
 * as their saved state (back/forward list, WebView.saveState) in files/tabs/<id>.bin plus address and title in tabs.json,
 * and are restored when picked. The tab on screen keeps its state in session.bin as before (MainActivity.saveSession), so a
 * phone updated from the one-page version finds its page again as tab 1.
 *
 * Private tabs ([TabInfo.private]) are never written: not in tabs.json, no state file; one put to sleep keeps only its
 * address, in memory.
 *
 * Main thread only, except [hostOf] (read by shouldInterceptRequest on WebView's network thread).
 */
class TabManager(private val dir: File, private val listFile: File, private val create: (TabInfo) -> WebView, private val dispose: (WebView) -> Unit, private val log: (String) -> Unit,
                 private val notKept: (String, Exception) -> Unit = { what, e -> log("[AIB] $what: $e") }) {
    var list = TabList(); private set
    var limit = 3
    private val live = LinkedHashMap<Long, WebView>()
    private val byView = ConcurrentHashMap<WebView, Long>()
    private val hosts = ConcurrentHashMap<Long, String>()

    fun liveViews(): List<WebView> = live.values.toList()
    fun tabOf(w: WebView): TabInfo? = byView[w]?.let { list.byId(it) }
    fun hasPrivate() = list.tabs.any { it.private }
    fun isLive(id: Long) = live.containsKey(id)
    /** Host of the page in [w] (the page, not its frames): ad blocking and site rules decide by it. Any thread. */
    fun hostOf(w: WebView): String? = byView[w]?.let { hosts[it] }
    fun setHost(w: WebView, host: String?) { val id = byView[w] ?: return; if (host == null) hosts.remove(id) else hosts[id] = host }
    fun note(w: WebView, url: String?, title: String?) {
        val t = tabOf(w) ?: return
        // a reading page lives in memory only: the tab keeps the address of the page it was made from, so a tab that sleeps or comes back after the app was stopped opens that page
        if (!url.isNullOrEmpty() && !url.startsWith("data:") && !Reader.isReader(url)) t.url = url
        if (title != null) t.title = title
    }

    /** Reads tabs.json (true); none yet (first start after the update) = one tab, the page of the old single-page session (false). */
    fun load(sessUrl: String?): Boolean {
        val lost = { e: Exception -> notKept("فتح علامات التبويب المحفوظة", e) }
        val saved = try { TabList.fromJson(listFile.takeIf { it.exists() }?.readText(), lost) } catch (e: java.io.IOException) { lost(e); null }
        list = saved ?: TabList().apply { add(sessUrl ?: "", select = true) }
        // a sleeping tab whose state file is gone still has its address
        dir.mkdirs()
        dir.listFiles()?.forEach { f -> if (f.name.removeSuffix(".bin").toLongOrNull()?.let { list.byId(it) } == null) f.delete() } // closed tabs
        return saved != null
    }
    fun persist() {
        try { WholeFile.write(listFile, list.toJson().toByteArray(), flush = false) } catch (e: Exception) { notKept(SAVE, e); return }
        History.io.execute { try { WholeFile.settle(listFile) } catch (e: Exception) { log("[AIB] tab list not flushed: $e") } } // (or deleted meanwhile: cleared on exit)
    }

    /** The live WebView of [t], or a new one. Returns (view, restored): restored = its saved back/forward list was put back. */
    fun open(t: TabInfo, restore: Boolean = true): Pair<WebView, Boolean> {
        live[t.id]?.let { return it to true }
        val w = create(t)
        live[t.id] = w; byView[w] = t.id
        var ok = false
        if (restore && !t.private) {
            val f = stateFile(t.id)
            if (f.exists()) try {
                ok = w.restoreState(bytesToBundle(f.readBytes())) != null && w.copyBackForwardList().size > 0
            } catch (e: Exception) { log("[AIB] tab restore failed: $e") }
        }
        return w to ok
    }

    /** Puts tabs to sleep until at most [limit] are live (least recently used first, never the one on screen). */
    fun enforceLimit() { for (id in list.toEvict(live.keys, limit)) sleep(id) }

    fun sleep(id: Long) {
        val w = live[id] ?: return
        if (list.byId(id)?.private != true) saveState(id, w)
        release(id)
    }
    /** Writes the state of every live tab except the one on screen (that one goes to session.bin). */
    fun saveBackground() { val cur = list.cur()?.id; for ((id, w) in live) if (id != cur && list.byId(id)?.private != true) saveState(id, w) }
    private fun saveState(id: Long, w: WebView) {
        try {
            val b = Bundle()
            if (w.saveState(b) != null) WholeFile.write(stateFile(id), bundleToBytes(b), flush = false)
        } catch (e: Exception) { notKept(SAVE, e) }
    }
    /** The renderer of a background tab died: drop its WebView; the tab reopens from its address / last saved state when picked. */
    fun dropDead(w: WebView) { val id = byView[w] ?: return; release(id) }
    /** Frees the WebView of tab [id] without saving it (it holds nothing worth keeping); the tab sleeps on its saved state. */
    fun discardView(id: Long) = release(id)
    private fun release(id: Long) {
        val w = live.remove(id) ?: return
        byView.remove(w); hosts.remove(id)
        dispose(w)
    }

    fun close(id: Long): TabInfo? {
        release(id)
        stateFile(id).delete()
        return list.close(id)
    }

    /** The old single-page session file becomes the saved state of tab [id] (the tab is put to sleep, e.g. when a link from another app opens a new tab at start). */
    fun adoptState(id: Long, f: File) { try { if (f.exists()) WholeFile.copy(f, stateFile(id)) } catch (e: Exception) { notKept(SAVE, e) } }

    /**
     * [f] (session.bin) holds the page of tab [of], the one on screen when the browser last went to the background. It was closed
     * without that since (a crash, no memory), or a private tab was on screen then, and the tab on screen now has another page or
     * a newer one of its own: [f] goes back to its tab, unless that has a newer one, and becomes the page of the tab on screen
     * (it is removed when that tab has none saved: its address opens). Returns true when [f] changed.
     */
    fun settle(of: Long, f: File): Boolean {
        val cur = list.cur() ?: return false; val own = stateFile(cur.id)
        if (of == cur.id && own.lastModified() <= f.lastModified()) return false
        if (of != cur.id && list.byId(of) != null && f.lastModified() > stateFile(of).lastModified()) adoptState(of, f)
        try { if (own.exists()) WholeFile.copy(own, f) else f.delete() } catch (e: Exception) { log("[AIB] session not settled: $e"); f.delete() }
        return true
    }

    fun destroyAll() { for (id in live.keys.toList()) release(id) }

    private fun stateFile(id: Long) = File(dir, "$id.bin")

    companion object {
        private const val SAVE = "حفظ علامات التبويب"
        fun bundleToBytes(b: Bundle): ByteArray { val p = Parcel.obtain(); try { b.writeToParcel(p, 0); return p.marshall() } finally { p.recycle() } }
        fun bytesToBundle(bytes: ByteArray): Bundle {
            val p = Parcel.obtain()
            try { p.unmarshall(bytes, 0, bytes.size); p.setDataPosition(0); return Bundle.CREATOR.createFromParcel(p) } finally { p.recycle() }
        }
    }
}
