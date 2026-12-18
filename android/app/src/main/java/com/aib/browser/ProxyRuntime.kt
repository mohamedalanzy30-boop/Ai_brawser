package com.aib.browser

import android.view.View
import android.webkit.HttpAuthHandler
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import java.util.concurrent.Executor

/**
 * The proxy as one screen sees it (ProxyNet is the process-wide part): turning it on, off or over to the other slot, what the
 * tabs do about it (the WebRTC guard script, a reload), and the indicator. See ProxyNet for what is routed and what is switched off.
 * Everything here runs on the main thread except [block] (WebView's network thread) and [guardScript].
 */
internal class ProxyRuntime(private val a: MainActivity) {
    private val gate get() = ProxyNet.gate
    private val waiting = ArrayList<() -> Unit>()
    private val guards = java.util.WeakHashMap<WebView, ScriptHandler>() // tabs and pop-ups; weak so a closed pop-up is not kept alive
    // web views whose guard could not be registered while a proxy is wanted: they load nothing (block). Read on WebView's network thread.
    private val unguarded: MutableSet<WebView> = java.util.Collections.synchronizedSet(java.util.Collections.newSetFromMap(java.util.WeakHashMap<WebView, Boolean>()))
    // the explanation page each web view shows now (its address): only the button of that page may ask to stop the proxy
    private val shown: MutableMap<WebView, String> = java.util.Collections.synchronizedMap(java.util.WeakHashMap<WebView, String>())
    private var reloadOnSettle = false
    private var guardMissingLogged = false
    private val onSettle: () -> Unit = { settled() }
    private val ex = Executor { a.ui.post(it) }
    private val later: (Long, Runnable) -> Unit = { ms, r -> a.ui.postDelayed(r, ms) }

    /** a proxy is wanted (on, being set, or failed: pages do not load directly in any of those) */
    val wanted get() = gate.wanted
    /** the app's own connections (lists, playlists, the player, packs) cannot go out now; [appNote] says why (null = they can) */
    val appBlocked get() = gate.blocksApp
    fun appNote() = ProxyNet.appNote()

    /** Process start of a screen: the selector / authenticator exist, the wanted proxy goes into WebView before any page loads. */
    fun begin() {
        ProxyNet.install(a)
        ProxyNet.listeners.add(onSettle)
        if (gate.phase == ProxyGate.Phase.APPLYING) ProxyNet.apply(a, ex, later)
    }
    fun end() { ProxyNet.listeners.remove(onSettle) }

    /** [block] now, unless a proxy is being set right now: then when that is settled (the first page of a start waits for it) */
    fun whenSettled(block: () -> Unit) { if (gate.phase == ProxyGate.Phase.APPLYING) waiting.add(block) else block() }

    /** «تشغيل»: [c] (checked and stored by the sheet) is the proxy now; switching from the other slot is the same step. */
    fun activate(c: ProxyConfig) {
        ProxyNet.store(a).active = c.slot
        gate.want(c); reloadOnSettle = true
        refresh() // the guard says "relay only" and Safe Browsing is off from now on; pages wait for WebView's confirmation
        ProxyNet.apply(a, ex, later)
    }

    /** «إيقاف»: direct again. Nothing else is cleared (cookies, history, tabs stay). */
    fun deactivate() {
        ProxyNet.store(a).active = 0
        gate.off(); reloadOnSettle = false
        refresh()
        ProxyNet.clear(ex, Runnable { reloadAll() })
        flush()
    }

    /** a navigation to [ProxyNet.OFF_URL]: only the button of our own explanation page (main frame, a tap, the page we served in this view) asks;
     *  a site can contain that link too, and one that is ignored here cannot even put the question to the person */
    fun offLink(view: WebView, req: WebResourceRequest) {
        val page = shown[view]?.substringBefore('#')
        val ours = page != null && req.isForMainFrame && req.hasGesture() && page == view.url?.substringBefore('#')
        if (ours) confirmOff() else a.addLog("[AIB] «aib:proxyoff» ignored (not the tap on the explanation page)")
    }

    /** «إيقاف الوسيط» of the explanation page: asks first (a native dialog) */
    fun confirmOff() {
        if (!gate.wanted) return
        android.app.AlertDialog.Builder(a, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("إيقاف الوسيط؟").setMessage("ستُفتح الصفحات من شبكتك مباشرة، وسيرى الموقع عنوان IP الحقيقي لك.")
            .setNegativeButton("إلغاء", null).setPositiveButton("إيقاف") { _, _ -> deactivate() }.show()
    }

    private fun settled() {
        refresh()
        val rl = reloadOnSettle; reloadOnSettle = false
        if (rl) { // asked for just now (not the proxy of a start)
            reloadAll() // ready: the pages load through the proxy; failed: the explanation page says why
            if (gate.phase == ProxyGate.Phase.READY) a.snack("${statusLabel()} يعمل: الصفحات تُفتح عبره")
            else if (gate.phase == ProxyGate.Phase.FAILED) a.snack("تعذّر تشغيل الوسيط، ولا تُفتح الصفحات حتى تُوقفه أو تُصلحه", "التفاصيل") { a.showProxy() }
        }
        flush()
    }
    /** why the proxy is not working, in words (the proxy sheet shows it under the switch) */
    fun problemText(): String? = if (gate.phase != ProxyGate.Phase.FAILED) null else when (gate.reason) {
        ProxyGate.Reason.UNSUPPORTED -> "إصدار Android System WebView على هذا الهاتف لا يدعم الوسيط. حدّثه من Google Play."
        ProxyGate.Reason.REJECTED -> "رفض المتصفح إعدادات الوسيط. راجع النوع والعنوان والمنفذ."
        ProxyGate.Reason.TIMEOUT -> "لم يتأكد المتصفح من تشغيل الوسيط في الوقت المحدد."
        ProxyGate.Reason.NO_GUARD -> "ملف حماية WebRTC مفقود من التطبيق، فلا تُفتح الصفحات عبر الوسيط."
        ProxyGate.Reason.NO_SCRIPTS -> "إصدار WebView على هذا الهاتف لا يشغّل سكربتاً قبل الصفحة (حماية WebRTC)، فلا تُفتح الصفحات عبر الوسيط."
        ProxyGate.Reason.NO_PASSWORD -> "كلمة مرور الوسيط لم تعد متاحة على هذا الهاتف. أدخلها من جديد."
        else -> "إعدادات الوسيط المحفوظة تالفة. أدخلها من جديد."
    }
    private fun flush() { val w = waiting.toList(); waiting.clear(); w.forEach { it() } }

    /** everything that follows the state: the WebRTC guard of every tab, Safe Browsing, the indicator */
    fun refresh() {
        shown.clear() // an address that showed the explanation page may be a real page now
        val all = (a.liveViews() + guards.keys + unguarded).distinct() // an open pop-up window too
        for (w in all) a.applySafeBrowsing(w) // (Safe Browsing's lookups leave from Play services, outside the proxy)
        for (w in all) registerGuard(w)
        updateIndicator()
    }

    /** every tab loads again (new documents get the guard, and go through the proxy or direct, as now chosen) */
    private fun reloadAll() {
        for (w in a.liveViews()) {
            val u = w.url ?: continue
            if (w === a.web) a.reloadPage() // an error page tries its address again
            else if ((u.startsWith("http://") || u.startsWith("https://")) && !StartPage.isStart(u)) w.reload()
        }
    }

    /* ---------------- the WebRTC guard: runs first in every frame, learns from the constant whether a proxy is wanted ---------------- */
    fun registerGuard(w: WebView) {
        guards.remove(w)?.let { try { it.remove() } catch (e: Exception) { } }
        unguarded.remove(w)
        // a view without the guard must not load pages while a proxy is wanted: its WebRTC would show the real address (block(), per view)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) { unguarded.add(w); return } // (the whole proxy already fails closed: ProxyNet.apply)
        val js = ProxyNet.guardLoader(a)
        if (js == null) { unguarded.add(w); if (!guardMissingLogged) { guardMissingLogged = true; a.addLog("[AIB] ${ProxyNet.GUARD_ASSET} not found") }; return }
        // the WebView test (debug builds, MainActivity.webTest): 1 = as with a proxy, plus a mark in every frame; 2 = no guard at all
        if (a.webTest == 2) { unguarded.remove(w); return }
        val script = if (a.webTest == 1) guardScript(js, true) + "\n;window.__aibRtcRan=(window.__aibRtcRan|0)+1;" else guardScript(js, gate.relayOnly)
        try { guards[w] = WebViewCompat.addDocumentStartJavaScript(w, script, setOf("*")) }
        catch (e: Exception) { unguarded.add(w); a.addLog("[AIB] WebRTC guard not registered: ${e.javaClass.simpleName}") } // a destroyed pop-up, a dead renderer
    }
    fun dropGuard(w: WebView) { guards.remove(w)?.let { try { it.remove() } catch (e: Exception) { } }; unguarded.remove(w); shown.remove(w) }

    /* ---------------- fail closed: what a page request gets while a proxy is wanted but not in force ---------------- */
    /** null = let it through. WebView's network thread: [gate] is thread-safe, nothing else is touched. */
    fun block(req: WebResourceRequest, view: WebView? = null): WebResourceResponse? {
        val s = req.url.scheme
        // a saved page (file:) carries its own scripts and may use WebRTC; that the guard reaches file: documents is not verified: not opened while a proxy is wanted
        val fileDoc = gate.wanted && s == "file" && req.isForMainFrame
        val bare = fileDoc || (view != null && gate.wanted && unguarded.contains(view)) // or this view has no WebRTC guard
        if (!bare && !gate.blocksWeb) return null
        if (!fileDoc && ((s != "http" && s != "https" && s != "ftp") || req.url.host == ASSET_HOST)) return null // the start page and app files never reach the network
        val body = if (req.isForMainFrame) {
            if (view != null) shown[view] = req.url.toString()
            ErrorPage.proxy(req.url.toString(), gate.phase, if (bare && !gate.blocksWeb) ProxyGate.Reason.GUARD else gate.reason, gate.config?.slot ?: 0) // (the gate's own reason first)
        } else ""
        return WebResourceResponse("text/html", "utf-8", 503, "Proxy not ready", mapOf("Cache-Control" to "no-store", BLOCK_HEADER to "1"), body.byteInputStream())
    }

    /** WebView's own password challenge of the proxy (host = the proxy). Only this proxy's, at most twice, then cancelled. */
    fun answerAuth(h: HttpAuthHandler, host: String?): Boolean {
        val c = gate.config
        if (c == null || !gate.wanted || !c.hasAuth || !c.isHost(host)) return false
        if (!ProxyNet.webAuth.allow("web|${c.slot}|${c.host}")) { h.cancel(); a.snack("الوسيط رفض اسم المستخدم أو كلمة المرور"); return true }
        h.proceed(c.user, c.password); return true
    }

    /* ---------------- indicator and labels ---------------- */
    fun updateIndicator() {
        val t = a.proxyTag ?: return
        if (!gate.wanted) { t.visibility = View.GONE; return }
        val n = gate.config?.slot ?: ProxyNet.store(a).active
        val ready = gate.phase == ProxyGate.Phase.READY
        t.text = "وسيط $n"
        t.setTextColor(if (ready) Ui.AI else Ui.RED)
        t.contentDescription = if (ready) "الوسيط $n يعمل: عنوانك الحقيقي مخفي" else "الوسيط $n لا يعمل: الصفحات متوقفة"
        t.visibility = View.VISIBLE
    }
    /** the row in Settings / the ✨ menu: off, or which slot */
    fun statusLabel(): String {
        if (!gate.wanted) return "إيقاف"
        val n = gate.config?.slot ?: ProxyNet.store(a).active
        return if (gate.phase == ProxyGate.Phase.FAILED) "الوسيط $n (متعذّر)" else "الوسيط $n"
    }

    companion object {
        const val BLOCK_HEADER = "X-AIB-Proxy"

        /**
         * The WebRTC guard (assets/webrtc_guard.js) with the constant it reads put in front: `const __AIB_RELAY_ONLY = true;`
         * while a proxy is wanted, false otherwise. A file that already begins with its own declaration of it gets that line
         * replaced (a second `const` of the same name would be a SyntaxError and the guard would not run at all).
         */
        fun guardScript(js: String, relayOnly: Boolean): String {
            val decl = "const __AIB_RELAY_ONLY = $relayOnly;"
            val lines = js.lines()
            return if (Regex("""^\s*(const|let|var)\s+__AIB_RELAY_ONLY\b""").containsMatchIn(lines.firstOrNull().orEmpty()))
                decl + "\n" + lines.drop(1).joinToString("\n") else decl + "\n" + js
        }
    }
}
