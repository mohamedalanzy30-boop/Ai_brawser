package com.aib.browser

import android.app.Dialog
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.HttpAuthHandler
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout

/* The page's browser side (WebChromeClient): titles, progress, fullscreen video, camera / microphone / location,
 * file uploads and new windows (pop-ups, target=_blank links, sign-in windows). */

/** The files a picker answered with: several come in the ClipData, one in the data. */
private fun Intent.pickedFiles(): List<Uri> {
    val clip = clipData?.let { c -> (0 until c.itemCount).mapNotNull { c.getItemAt(it).uri } }.orEmpty()
    return clip.ifEmpty { listOfNotNull(data) }
}

/**
 * The picker's answer for a page's file button (null: nothing was chosen). The picker can be any app on the phone, and WebView reads
 * what it names with the browser's own rights: a file: address could be the browser's cookies, so only content: ones (their provider
 * decides who reads them) go to the page.
 */
internal fun MainActivity.filesPicked(answer: Intent?) {
    val cb = fileCallback ?: return
    fileCallback = null
    val (ok, no) = answer?.pickedFiles().orEmpty().partition { it.scheme == "content" }
    if (no.isNotEmpty()) {
        ActionLog.problem(ActionLog.Kind.FAIL, "رفع ملف", "${no.size} من ${ok.size + no.size}: عنوان من تطبيق الملفات لا يبدأ بـcontent (${no.map { it.scheme }.distinct()})")
        snack("لم يُرفع ملف: اختره من تطبيق ملفات آخر", "السبب") { showProblems() }
    }
    cb.onReceiveValue(ok.toTypedArray().ifEmpty { null })
}

/** Sign-in pages that must open as a real pop-up window (they talk back to the page that opened them). */
private val authHosts = com.aib.browser.shield.TapGuard.AUTH_HOSTS

internal class PageChrome(private val a: MainActivity, private val owner: WebView) : WebChromeClient() {
    override fun onReceivedTitle(view: WebView, title: String?) { a.tabs.note(view, null, title); if (view === a.web) a.pageTitle = title ?: "" }
    override fun onProgressChanged(view: WebView, p: Int) {
        if (view !== a.web) return // a background tab loading
        a.progress.progress = p; a.progress.visibility = if (p in 1..99) View.VISIBLE else View.GONE
        if (p == 100) { a.refresher.isRefreshing = false; a.lookAtPage() }
    }
    override fun onShowCustomView(view: View, cb: CustomViewCallback) { // fullscreen video
        a.customView = view; a.customCallback = cb; a.updateGlass()
        a.content.addView(view, FrameLayout.LayoutParams(-1, -1))
        a.content.setPadding(0, 0, 0, 0)
        Ui.immersive(a.window, true)
        a.requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        a.keepScreenOn(true)
        if (a.on("brightness")) a.window.attributes = a.window.attributes.also { it.screenBrightness = 1f }
    }
    override fun onHideCustomView() { a.exitFullscreen() }
    /**
     * Camera / microphone: before, every request was refused. Now the site's rule decides (ask by default: an Arabic prompt
     * with allow once / always / block); other kinds (MIDI, protected media ids) are still refused, as before.
     */
    override fun onPermissionRequest(request: android.webkit.PermissionRequest) {
        val kinds = HashSet<PermissionGate.Kind>()
        for (r in request.resources) when (r) {
            android.webkit.PermissionRequest.RESOURCE_VIDEO_CAPTURE -> kinds.add(PermissionGate.Kind.CAMERA)
            android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE -> kinds.add(PermissionGate.Kind.MIC)
        }
        if (kinds.isEmpty()) { request.deny(); return }
        a.gate.request(request.origin?.host, kinds, remember = !a.isPrivate(owner)) { ok ->
            val res = request.resources.filter {
                (it == android.webkit.PermissionRequest.RESOURCE_VIDEO_CAPTURE && PermissionGate.Kind.CAMERA in ok) ||
                    (it == android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE && PermissionGate.Kind.MIC in ok)
            }
            try { if (res.isEmpty()) request.deny() else request.grant(res.toTypedArray()) } catch (e: Exception) { a.addLog("[AIB] permission answer failed: $e") }
        }
    }
    /** Location: before, geolocation was switched off for every page. Now the same per-site rule (ask by default). */
    override fun onGeolocationPermissionsShowPrompt(origin: String, cb: android.webkit.GeolocationPermissions.Callback) {
        a.gate.request(Uri.parse(origin).host, setOf(PermissionGate.Kind.LOCATION), remember = !a.isPrivate(owner)) { ok -> cb.invoke(origin, PermissionGate.Kind.LOCATION in ok, false) }
    }
    override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
        a.fileCallback?.onReceiveValue(null); a.fileCallback = cb
        return try { a.startActivityForResult(params.createIntent().apply { if (params.mode == FileChooserParams.MODE_OPEN_MULTIPLE) putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true) }, FILE_REQ); true }
        catch (e: Exception) { a.fileCallback = null; false }
    }
    override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: android.os.Message): Boolean {
        // Pop-ups: a tap-less pop-up is always an ad. Otherwise catch the first address in a hidden window and decide:
        // sign-in pages open as a real window, same-site links open here, ads and pop-unders to other sites are dropped.
        val strict = a.popupsFor(a.tabHost(view))
        if (strict && !isUserGesture) { a.popupsBlocked++; a.addLog("[AIB] blocked pop-up (no tap)"); return false }
        // the link the person tapped, if any: a window that opens exactly that address is a target=_blank link, not an ad
        // (a linked picture: hitTestResult holds the picture's address, the link's comes from the page)
        val hit = view.hitTestResult
        var tapped = hit.takeIf { it.type == WebView.HitTestResult.SRC_ANCHOR_TYPE }?.extra
        if (hit.type == WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE) view.requestFocusNodeHref(Handler(Looper.getMainLooper()) { m -> tapped = m.data.getString("url"); true }.obtainMessage())
        if (tapped == null && view === a.web) tapped = a.tapGuard.reportedLink()?.takeIf { it.isNotEmpty() } // the link the page's own guard saw under the finger
        val pw = WebView(a)
        if (a.isPrivate(view)) a.privateTabs.attach(pw) // a private tab's pop-up shares its profile (before anything else is done with the WebView)
        pw.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; userAgentString = a.web.settings.userAgentString; setSupportMultipleWindows(false) }
        a.applySite(pw, a.tabHost(view)) // third-party cookies, dark mode and desktop site follow the site rules, as in a tab (always allowed before, plan 5.6): the opener's until the window has an address
        a.applySafeBrowsing(pw) // (a pop-up starts with Safe Browsing on: its lookups would leave outside a wanted proxy)
        a.proxy.registerGuard(pw) // the WebRTC guard runs in a pop-up's pages too; without it the pop-up loads nothing (block)
        var decided = false
        pw.webViewClient = object : WebViewClient() {
            // same fail-closed answer and proxy password rules as the tabs (PageClient)
            override fun shouldInterceptRequest(v: WebView, r: WebResourceRequest): WebResourceResponse? = a.proxy.block(r, v)
            override fun onReceivedHttpAuthRequest(v: WebView, h: HttpAuthHandler, host: String?, realm: String?) { if (!a.proxy.answerAuth(h, host)) super.onReceivedHttpAuthRequest(v, h, host, realm) }
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                if (decided) return false
                decided = true
                val host = r.url.host; val u = r.url.toString(); val scheme = r.url.scheme
                val link = tapped?.takeIf { a.sameLink(it, u) && !a.tapGuard.isOverlay(u) } // (a link the page said is an invisible layer is not a tap on a link)
                return when {
                    // never into the page (javascript: / data: would run in it); a tapped mailto: / tel: / intent: link opens its app
                    scheme != "http" && scheme != "https" -> {
                        if (link != null && scheme != null && scheme !in webSchemes) a.openInApp(u, view, gesture = true)
                        else { a.popupsBlocked++; a.addLog("[AIB] blocked pop-up ($scheme:)") }
                        a.ui.post { a.destroyPopup(v) }; true
                    }
                    host in authHosts -> { a.applySite(pw, host); a.showPopup(pw); false } // (from here the sign-in window's own client: showPopup)
                    a.isAd(host) || a.isAdult(host) -> { a.popupsBlocked++; a.addLog("[AIB] blocked pop-up -> $host"); a.ui.post { a.destroyPopup(v) }; true }
                    // target=_blank: a new tab, as in Chrome. Not to another site from a page with a video: movie sites lay a
                    // transparent target=_blank ad link over the player, so a tap on the film "taps" the ad (blocked below, «فتح» offered)
                    link != null && !(strict && a.site(host) != a.site(a.tabHost(view)) && a.hasVideo(view)) -> { a.ui.post { a.destroyPopup(v); if (view === a.web) a.newTab(u) else a.load(u, view) }; true }
                    strict && a.site(host) != a.site(a.tabHost(view)) -> {
                        // not an ad host: the person may have wanted it (Chrome's "pop-up blocked" bar): «حُظر انتقال إلى host» with «فتح»
                        a.ui.post { a.destroyPopup(v); if (u.startsWith("http")) a.blockedNav(view, u, "pop-up", AllowThen.NEW_TAB) else { a.popupsBlocked++; a.addLog("[AIB] blocked pop-up -> $host") } }
                        true
                    }
                    else -> { a.load(u, view); if (link == null && strict) a.markChain(view); a.ui.post { a.destroyPopup(v) }; true } // (a window nobody tapped a link for that loads into the tab: its redirects are judged hop by hop)
                }
            }
            // without this a crash of the pop-up's page engine closes the whole browser
            override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean { a.addLog("[CRASH] pop-up renderer gone"); a.ui.post { a.destroyPopup(v) }; return true }
        }
        // a window that never goes anywhere (about:blank pop-unders) is not kept alive
        a.ui.postDelayed({ if (!decided) { decided = true; a.addLog("[AIB] closed an empty pop-up"); a.destroyPopup(pw) } }, 15_000)
        (resultMsg.obj as WebView.WebViewTransport).webView = pw
        resultMsg.sendToTarget()
        return true
    }
    override fun onConsoleMessage(m: ConsoleMessage): Boolean {
        val msg = m.message()
        val noise = msg.startsWith("Permissions policy violation") || msg.contains("VerifyEachNodeIsAssignedToAnEp") || msg.startsWith("ResizeObserver loop")
        a.htmlInsteadOfFile(msg)
        if (a.webTest != 0 && (msg.startsWith("[AIB] webtest ") || msg.startsWith("[AIB] rtcleak "))) android.util.Log.i("AIBWebTest", msg) // the emulator script reads these
        // the WebRTC leak test's lines, from the app's own page only (any page can print "[AIB] rtcleak"): the log and the phone report
        if (msg.startsWith("[AIB] rtcleak ") && m.sourceId().startsWith(RTCLEAK_URL) && owner.url?.startsWith(RTCLEAK_URL) == true) {
            a.addLog("[AIB] WebRTC leak test: " + msg.removePrefix("[AIB] rtcleak ")); return true
        }
        if (!noise && (msg.startsWith("[AIB]") || m.messageLevel() == ConsoleMessage.MessageLevel.ERROR)) a.addLog("[${m.messageLevel()}] $msg (${m.sourceId().substringAfterLast('/')}:${m.lineNumber()})")
        return true
    }
}

internal fun MainActivity.sameLink(a: String, b: String) = a.substringBefore('#').trimEnd('/') == b.substringBefore('#').trimEnd('/')

/** a film on the page in [w] (playing on screen, or a stream / file THIS page loaded) */
internal fun MainActivity.hasVideo(w: WebView) = filmOnDoc(w)

/** Addresses a page handles itself; every other scheme (intent:, market:, mailto:, tel:, whatsapp: ...) belongs to an app. */
internal val webSchemes = setOf("http", "https", "about", "data", "blob", "javascript")

/** Schemes whose apps never reach the network for the page (they only compose a message or dial): the only hand-offs a wanted proxy lets through at once. */
private val offlineSchemes = setOf("mailto", "tel", "sms", "smsto")

/** Opens [url] in its app. An intent: link whose app is not installed carries the site's own web address for it
 *  (intent:...;S.browser_fallback_url=...;end), as Chrome does: that opens in [w] unless it is an ad host.
 *  While a proxy is wanted the other app would fetch the page from the phone's own address (a browser, a store, a video app: none of them uses
 *  the proxy), so a page cannot start one: the site's web address (if it gave one) opens here, through the proxy, and a tap may still open the app. */
internal fun MainActivity.openInApp(url: String, w: WebView, gesture: Boolean) {
    try {
        val it = Intent.parseUri(url, Intent.URI_INTENT_SCHEME)
        it.addCategory(Intent.CATEGORY_BROWSABLE); it.component = null; it.selector = null
        val fb = it.getStringExtra("browser_fallback_url")?.takeIf { f -> f.startsWith("https://") || f.startsWith("http://") }?.takeIf { f -> !isAd(Uri.parse(f).host) }
        if (proxy.wanted && it.scheme?.lowercase() !in offlineSchemes) {
            addLog("[AIB] app hand-off held: a proxy is wanted (${it.scheme})")
            if (fb != null) load(fb, w)
            else if (gesture && w === web) snack("الوسيط يعمل: التطبيق الآخر لا يمر عبره وسيرى عنوانك الحقيقي", "فتح على أي حال") { try { startActivity(it) } catch (e: Exception) { snack("لا يوجد تطبيق على جوالك يفتح هذا الرابط") } }
            return
        }
        try { startActivity(it) } catch (e: android.content.ActivityNotFoundException) {
            if (fb != null) load(fb, w) else if (gesture && w === web) snack("لا يوجد تطبيق على جوالك يفتح هذا الرابط")
        }
    } catch (e: Exception) { addLog("[AIB] app link not opened: ${e.javaClass.simpleName}") } // (its message holds the whole link)
}

/** A real pop-up window (sign-in with Google/Apple/...): shown as a sheet, closes itself when the page calls window.close(). */
internal fun MainActivity.showPopup(pw: WebView) {
    val dlg = Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar)
    val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Ui.SURFACE) /* full-screen page: opaque */ }
    // full-screen window on Android 15 is edge-to-edge: keep the header below the status bar
    col.setOnApplyWindowInsetsListener { v, i -> val b = Ui.bars(i); v.setPadding(b.left, b.top, b.right, b.bottom); Ui.consumed(i) }
    val head = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPaddingRelative(dp(16), 0, dp(4), 0) }
    // the header names the page's REAL host and lock (a sign-in window has no address bar: it must not be a blank frame for a fake page)
    val title = Ui.text(this, "تسجيل الدخول", 17f, bold = true).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END }
    head.addView(title, LinearLayout.LayoutParams(0, -2, 1f))
    head.addView(Ui.text(this, "إغلاق", 17f, Ui.BLUE).apply { gravity = Gravity.CENTER; setPadding(dp(12), 0, dp(12), 0); setOnClickListener { dlg.dismiss() } }, LinearLayout.LayoutParams(-2, dp(48)))
    col.addView(head, LinearLayout.LayoutParams(-1, dp(52)))
    (pw.parent as? ViewGroup)?.removeView(pw)
    col.addView(pw, LinearLayout.LayoutParams(-1, 0, 1f))
    pw.webChromeClient = object : WebChromeClient() { override fun onCloseWindow(w: WebView) { dlg.dismiss() } }
    applySafeBrowsing(pw)
    // sign-in pages load as usual; a crash of their page engine closes only this window. The window may only go to the sign-in
    // services and the site that opened it: anything else (a phishing page dressed as a login) is closed and offered as a normal tab
    val opener = site(tabHost(web)); val allowed = authHosts.map { site(it) }.toSet() + setOfNotNull(opener)
    pw.webViewClient = object : WebViewClient() {
        override fun shouldInterceptRequest(v: WebView, r: WebResourceRequest): WebResourceResponse? = proxy.block(r, v)
        override fun onReceivedHttpAuthRequest(v: WebView, h: HttpAuthHandler, host: String?, realm: String?) { if (!proxy.answerAuth(h, host)) super.onReceivedHttpAuthRequest(v, h, host, realm) }
        override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
            if (!r.isForMainFrame) return false
            val host = r.url.host; val ok = (r.url.scheme == "https" || r.url.scheme == "http") && host != null && site(host) in allowed && !isAd(host) && !isAdult(host)
            if (ok) { applySite(v, host); return false } // the rules of the page about to open, as in a tab (PageClient)
            addLog("[AIB] sign-in window refused ${r.url.scheme}://$host")
            val u = r.url.toString(); ui.post { if (dlg.isShowing) dlg.dismiss(); if (u.startsWith("http")) snack("نافذة الدخول حاولت فتح موقع آخر: ${host?.removePrefix("www.") ?: ""}", "فتح") { newTab(u) } }
            return true
        }
        override fun onPageStarted(v: WebView, url: String, f: Bitmap?) {
            applySite(v, Uri.parse(url).host) // (also for pages that never asked shouldOverrideUrlLoading: back, reload)
            val h = Uri.parse(url).host?.removePrefix("www.")
            title.text = if (h == null) "تسجيل الدخول" else (if (url.startsWith("https://")) "🔒 " else "") + h
        }
        override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean {
            ActionLog.problem(ActionLog.Kind.CRASH, "تسجيل الدخول", "محرك صفحة تسجيل الدخول توقف، أُغلقت النافذة"); ui.post { if (dlg.isShowing) dlg.dismiss() }; return true
        }
    }
    dlg.setOnDismissListener { destroyPopup(pw) }
    // back steps back inside the sign-in pages first, then closes
    if (android.os.Build.VERSION.SDK_INT >= 33)
        dlg.onBackInvokedDispatcher.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT) { if (pw.canGoBack()) historyGo(-1, pw) else dlg.dismiss() }
    else dlg.setOnKeyListener { _, k, e -> if (k == KeyEvent.KEYCODE_BACK && e.action == KeyEvent.ACTION_UP && pw.canGoBack()) { historyGo(-1, pw); true } else false }
    // a private tab's sign-in window is private too: no Recents picture or screenshot of it (its own window, not the tab's)
    if (isPrivate(pw)) dlg.window?.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
    dlg.setContentView(col); dlg.show()
}
