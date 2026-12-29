package com.aib.browser

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebStorage
import android.webkit.WebView
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import androidx.webkit.ScriptHandler
import androidx.webkit.WebSettingsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.HostLists
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import com.aib.browser.shield.UrlCleaner
import org.json.JSONObject

internal const val ASSET_HOST = StartPage.HOST
/** The WebView test page (debug builds only: assets/webtest.html is in src/debug), opened from adb, see [MainActivity.webTest]. */
internal const val WEBTEST_URL = "https://$ASSET_HOST/webtest"
/** Settings > التشخيص > «فحص تسريب WebRTC» (plan 5.1): assets/rtcleak.html, served by [PageClient] with the proxy's state. */
internal const val RTCLEAK_URL = "https://$ASSET_HOST/rtcleak"
/** The door for adb's test switches (the activity-alias in AndroidManifest.xml, which needs DUMP): see [MainActivity.onCreate]. */
internal const val SHELL_START = "com.aib.browser.ShellStart"
internal const val FILE_REQ = 41
internal const val PLAYER_REQ = 42
/** storage permission for downloads on Android 8-9 (43 is PermissionGate.REQ) */
internal const val STORAGE_REQ = 44
/** «تصدير بياناتك» / «استيراد من ملف»: the file the person picked (DataBackup.kt) */
internal const val EXPORT_REQ = 45
internal const val IMPORT_REQ = 46
/** a bookmarks file another browser exported (47 is ROLE_REQ) */
internal const val IMPORT_HTML_REQ = 48

class MainActivity : Activity() {
    /** The WebView of the tab on screen (all tabs: [tabs]; every WebView is set up by [setupWebView]). */
    internal lateinit var web: WebView
    internal lateinit var tabs: TabManager
    internal lateinit var tabBtn: TextView
    internal lateinit var tabsBox: FrameLayout
    /** the bar's buttons exist (only this class can ask a lateinit property: TabActions) */
    internal val tabBtnReady get() = ::tabBtn.isInitialized
    internal lateinit var siteBtn: ImageView
    internal lateinit var refresher: SwipeRefreshLayout
    internal lateinit var content: FrameLayout
    internal lateinit var bottomBar: LinearLayout
    internal lateinit var column: LinearLayout
    /** the page under the bar, the glass over it, and the bar's drops (AddressBar.kt) */
    internal lateinit var stage: GlassStage
    internal lateinit var glass: GlassLayer
    internal lateinit var pillDrop: Drop
    internal lateinit var aiDrop: Drop
    internal var sideDrops = emptyList<Drop>()
    /** the page behind the bar is light: light glass, dark writing */
    internal var barLite = false
    internal val pageLook = Runnable { readPageBehindBar() }
    /** battery saver turned on or off while the browser is up (the quick settings do not pause it): the live glass follows */
    internal val saverChanged = object : android.content.BroadcastReceiver() { override fun onReceive(c: Context, i: Intent) = updateGlass() }
    internal val barGone = Runnable { if (barCollapsed) bottomBar.visibility = View.INVISIBLE }
    /** the small address capsule shown while the bar is tucked away */
    internal var miniBar: TextView? = null
    internal var barCollapsed = false
    internal var insetBottom = 0
    internal lateinit var addressPill: FrameLayout
    internal lateinit var addressText: TextView
    internal lateinit var lock: ImageView
    /** hosts whose http address we switched to https: if https fails, they get the http page instead */
    internal val upgraded = HashSet<String>()
    internal val noHttps = HashSet<String>()
    /** the exact https address each page was last upgraded to: only a certificate error on that very page (not on a picture or
     *  script of some page) means the site has no working https */
    internal val upgradedUrl = HashMap<WebView, String>()
    /** per tab, the page that just failed and what opens instead of it once WebView's own error page is in (PageClient.onReceivedError) */
    internal val afterError = HashMap<WebView, Pair<String, () -> Unit>>()
    internal lateinit var urlEdit: EditText
    internal lateinit var progress: ProgressBar
    internal lateinit var backBtn: ImageView
    internal lateinit var reloadBtn: ImageView
    internal lateinit var aiBtn: ImageView
    internal lateinit var clearBtn: ImageView
    internal var customView: View? = null
    internal var customCallback: WebChromeClient.CustomViewCallback? = null
    private val scriptHandlers = HashMap<WebView, ScriptHandler>()
    internal var fileCallback: ValueCallback<Array<Uri>>? = null
    internal val ui = Handler(Looper.getMainLooper())
    /** the person's own proxy (Settings > الوسيط): state, the WebRTC guard, fail-closed page answers; [proxyTag] is its pill in the address bar */
    internal val proxy = ProxyRuntime(this)
    internal var proxyTag: TextView? = null
    internal val prefs by lazy { getSharedPreferences("enhance", Context.MODE_PRIVATE) }
    internal fun dp(v: Int) = Ui.dp(this, v)
    internal fun on(k: String) = prefs.getBoolean(k, defaults[k] == true)

    /* ======================= diagnostics log (the log and problems sheets: Diagnostics.kt) ======================= */
    internal val logLines = ArrayDeque<String>()
    private val timeFmt = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US)
    /**
     * The WebView test from adb (debug builds only, plan 1.5): 0 off; 1 the test page ([WEBTEST_URL]) with both guards, which
     * then leave a mark in every frame they reach and the WebRTC guard behaves as with a proxy (relay only); 2 the same page
     * with both guards left out, which the page must notice. Results go to logcat, tag AIBWebTest.
     */
    internal var webTest = 0
    private var webTestUrl = WEBTEST_URL
    internal fun addLog(line: String) = synchronized(logLines) {
        val last = logLines.lastOrNull()
        if (last != null && last.substringAfter(' ').replace(Regex(" ×\\d+$"), "") == line) {
            val n = Regex(" ×(\\d+)$").find(last)?.groupValues?.get(1)?.toInt() ?: 1
            logLines.removeLast(); logLines.addLast("${timeFmt.format(java.util.Date())} $line ×${n + 1}")
        } else {
            logLines.addLast("${timeFmt.format(java.util.Date())} $line")
            while (logLines.size > 400) logLines.removeFirst()
        }
    }

    /* ======================= settings ======================= */
    /** every switch of the settings sheet with its default (a backup file carries the ones changed by hand: DataBackup.kt) */
    internal val defaults = mapOf(
        "enabled" to true, "neural" to true, "tone" to true, "images" to true,
        "autoNative" to true, "gestures" to false, "brightness" to false,
        "adblock" to true, "popups" to true, "blockNotice" to false, "protect" to true, "adult" to false, "dark" to true, "cookies" to true, "noAutoplay" to true,
        "gpc" to true, "antiFp" to true, "clearOnExit" to false, "dataSaver" to false, "liveGlass" to true,
        "clearHistoryOnExit" to false, "clearTabsOnExit" to false, "clearResumeOnExit" to false, // «مسح عند الخروج» (ExitClear.kt; clearOnExit: site data)
        "updateCheck" to true // once a day: is a newer `latest` build published? (UpdateCheck.kt; Settings > حول)
    )
    /** search engines: Google keeps the old behaviour; DuckDuckGo and Startpage do not build a profile of your searches */
    internal val engineLabels = arrayOf("Google", "DuckDuckGo", "Startpage")
    private val engineSearch = arrayOf("https://www.google.com/search?q=", "https://duckduckgo.com/?q=", "https://www.startpage.com/sp/search?query=")
    internal fun engine() = prefs.getInt("engine", 0).coerceIn(0, engineLabels.size - 1)
    internal val zooms = intArrayOf(0, 90, 110, 125)
    internal val zoomLabels = arrayOf("حسب الجوال", "أصغر", "أكبر", "كبير جداً")
    internal fun textZoomNow(): Int = prefs.getInt("textZoom", 0).let { if (it > 0) it else Math.round(resources.configuration.fontScale * 100) }
    internal val targets = intArrayOf(0, 720, 1080, 1440, 2160)
    internal val targetLabels = arrayOf("تلقائي", "720p", "1080p", "2K", "4K")
    internal val denoise = floatArrayOf(0f, 0.2f, 0.35f, 0.6f)
    internal val denoiseLabels = arrayOf("بدون", "خفيف", "متوسط", "قوي")

    /**
     * The settings of the in-page engine (engine.js cfg: images, the AI player button, gestures) and, for the phone report,
     * the native player's neural and tone switches (the page ignores them: films are enhanced only in the native player).
     */
    internal fun config(): JSONObject = JSONObject().apply {
        for (k in listOf("enabled", "neural", "tone", "images", "gestures", "autoNative")) put(k, on(k))
        put("target", prefs.getInt("target", 0)); put("denoise", prefs.getFloat("denoise", 0.35f).toDouble())
    }

    /* ======================= blocking: ads, trackers, adult (bundled lists, no network; Blocking.kt) ======================= */
    @Volatile internal var adHosts: Set<String> = emptySet()
    @Volatile internal var adultHosts: Set<String> = emptySet()
    @Volatile internal var blocked = 0
    /** requests of service workers seen and blocked (Workers; the phone report) */
    @Volatile internal var workerSeen = 0
    @Volatile internal var workerBlocked = 0
    /** Ads and trackers blocked since the app was installed (start page): saved when the app goes to the background. */
    internal fun blockedTotal(): Long = prefs.getLong("blockedTotal", 0L) + blocked - blockedSaved
    @Volatile private var blockedSaved = 0
    private fun saveBlocked() { val n = blocked; prefs.edit().putLong("blockedTotal", prefs.getLong("blockedTotal", 0L) + n - blockedSaved).apply(); blockedSaved = n }
    /** The logo (assets/brand, shared with the start page) for native views: welcome sheet, start-page cards. */
    internal val brandLogo: Bitmap? by lazy { try { assets.open("brand/logo.webp").use { android.graphics.BitmapFactory.decodeStream(it) } } catch (e: Exception) { null } }
    @Volatile internal var popupsBlocked = 0
    @Volatile internal var adblockOn = true
    @Volatile internal var adultOn = false
    /** Open once the adult list is in memory: the first page after a cold start (restored page, link from another app) is
     *  already loading by then and must not slip through an empty list (shouldInterceptRequest waits for it). */
    internal val adultReady = java.util.concurrent.CountDownLatch(1)
    /** Same for the ad list (320k hosts, read after the adult one): requests of a page with ad blocking on wait for it (awaitAdList, at most 3 s from [adListUntil]). */
    internal val adsReady = java.util.concurrent.CountDownLatch(1)
    internal val adsLate = java.util.concurrent.atomic.AtomicBoolean()
    @Volatile internal var adListUntil = 0L // System.nanoTime() after which nobody waits for the ad list any more
    /** Click-hijack rules and what pages reported (TapGuard / TapGate.kt). */
    internal val tapGuard = com.aib.browser.shield.TapGuard { android.os.SystemClock.uptimeMillis() }
    /** The secret of the app's own page scripts (engine.js, tapguard.js, PULL_JS, SHARE_JS): put into their text at registration and sent
     *  back with every bridge call (Bridge, plan 5.4), so a page or a frame of another site cannot speak for them. */
    internal val tapNonce: String = ByteArray(16).also { java.security.SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
    internal fun tapNonceOk(n: String) = java.security.MessageDigest.isEqual(n.toByteArray(), tapNonce.toByteArray())
    /**
     * The bridge's secret as the app's scripts take it (plan 5.9), in place of 'AIB_NONCE' in engine.js and tapguard.js and in
     * the pull and share snippets: an expression that gives it only to a document whose window no page reached before the app's
     * scripts ran there. A frame starts with an empty document of its parent's origin, which the parent reaches at once; when the
     * frame's first page is of that origin (an address given before the frame was put in the page, srcdoc, a blob:), Chromium
     * keeps that window for the page with whatever the parent put in it, and the scripts would take the parent's Reflect.apply or
     * bridge at document start (engine-tests/bridge-kept.js). So the secret goes to the top page (a tab's own: pop-ups get no
     * bridge) and to a frame whose parent's origin is known and is not its own (an about: page has its parent's); elsewhere ''
     * (the app ignores those calls: a player shown from the page's own site loses its buttons). It reads only what no page can
     * replace: window, top and location (every member of Location is unforgeable, the list's items too).
     */
    private val NONCE_JS = """(function(w,l){try{var t=w.top===w,p=t||l.ancestorOrigins[0];return t||typeof p==='string'&&p!=='null'&&l.protocol!=='about:'&&p!==l.origin?'$tapNonce':''}catch(e){return''}})(window,location)"""
    /** Per tab (written on the UI thread): when its current document started (uptime ms), and when a script after a tap that was not on a link started the chain it is in (TapGate.kt). */
    internal val docStartAt: MutableMap<WebView, Long> = java.util.Collections.synchronizedMap(java.util.WeakHashMap())
    internal val suspectAt = java.util.WeakHashMap<WebView, Long>()
    /** Per tab: when its next page was asked for (any thread), and from when on a request is its present page's own (pageBegan). */
    internal val askedAt = java.util.concurrent.ConcurrentHashMap<WebView, Long>()
    internal val ownAt = java.util.concurrent.ConcurrentHashMap<WebView, Long>()
    /** When the page on screen last said a film plays. */
    @Volatile internal var playingAt = 0L
    /* ---- list updates: the same public lists the build uses, fetched weekly on Wi-Fi (plain downloads, nothing about you is sent) ---- */
    internal val updatedList by lazy { java.io.File(filesDir, "adhosts.txt") }
    @Volatile internal var updating = false
    @Volatile internal var pageHost: String? = null
    /** Host of the page in [w] (any tab; any thread): blocking decisions are made for the page, not for its frames. */
    internal fun tabHost(w: WebView): String? = if (::tabs.isInitialized) tabs.hostOf(w) else pageHost

    /* ======================= per-site rules (shield button in the address bar) ======================= */
    @Volatile internal var policies = SitePolicies()
    internal fun policy(host: String?): SitePolicy = policies.lookup(host)
    internal fun adblockFor(host: String?) = policy(host).adblock ?: adblockOn
    internal fun popupsFor(host: String?) = policy(host).popups ?: on("popups")
    private fun darkFor(host: String?) = policy(host).dark ?: on("dark")
    internal fun enhanceFor(host: String?) = policy(host).enhance ?: on("enabled")
    /** third-party cookies stay allowed unless a site is set to block them: embedded movie players and sign-in need them */
    private fun thirdPartyFor(host: String?) = policy(host).thirdPartyCookies ?: true
    /** «السماح بـJavaScript» of the site; the app's own pages (start page, leak test, licenses) always run theirs */
    internal fun jsFor(host: String?) = host == StartPage.HOST || policy(host).javascript != false
    /** Dark mode, third-party cookies, JavaScript and mobile / desktop site for the page about to load in [w] (set on every navigation). */
    internal fun applySite(w: WebView, host: String?) {
        if (WebViewFeature.isFeatureSupported(WebViewFeature.ALGORITHMIC_DARKENING)) WebSettingsCompat.setAlgorithmicDarkeningAllowed(w.settings, darkFor(host))
        CookieManager.getInstance().setAcceptThirdPartyCookies(w, thirdPartyFor(host))
        jsFor(host).let { if (w.settings.javaScriptEnabled != it) w.settings.javaScriptEnabled = it } // (every frame of the page, the app's scripts too)
        applyDesktop(w, policy(host).desktop == true)
    }

    /* ---- «نسخة سطح المكتب» (per site, menu ✨): the site sees a desktop Chrome on Linux, as Chrome's "desktop site" does ---- */
    /** The phone's Chrome-like identity (set up in [setupWebView]) and its client hints. */
    private var mobileUa: String? = null
    private var mobileMeta: androidx.webkit.UserAgentMetadata? = null
    private fun desktopUa(mobile: String) = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) " +
        (Regex("Chrome/[\\d.]+").find(mobile)?.value ?: "Chrome/131.0.0.0") + " Safari/537.36"
    private fun applyDesktop(w: WebView, desktop: Boolean) {
        val m = mobileUa ?: return
        val ua = if (desktop) desktopUa(m) else m
        if (w.settings.userAgentString == ua) return
        w.settings.userAgentString = ua // used from the next navigation on
        // Sec-CH-UA-Mobile / navigator.userAgentData must agree with the string, or sites still send the phone page
        val meta = mobileMeta ?: return
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.USER_AGENT_METADATA)) return
        try {
            WebSettingsCompat.setUserAgentMetadata(w.settings, if (!desktop) meta else
                androidx.webkit.UserAgentMetadata.Builder(meta).setMobile(false).setPlatform("Linux").setPlatformVersion("").setModel("").build())
        } catch (e: Exception) { addLog("[AIB] desktop client hints: $e") }
    }
    internal fun toggleDesktop() {
        val url = web.url ?: return
        val host = Uri.parse(url).host ?: return
        val on = policy(host).desktop != true
        setPolicy(host, policy(host).copy(desktop = if (on) true else null))
        snack(if (on) "نسخة سطح المكتب لـ ${host.removePrefix("www.")}" else "عادت نسخة الجوال")
        load(url) // same address again, now with the other identity
    }

    internal fun site(host: String?) = HostLists.site(host)

    /* ======================= native player hand-off (NativeHandoff.kt) and the page bridge (Bridge.kt) ======================= */
    private val mediaByView = java.util.concurrent.ConcurrentHashMap<WebView, java.util.concurrent.CopyOnWriteArrayList<Media>>()
    internal fun mediaOf(w: WebView) = mediaByView.getOrPut(w) { java.util.concurrent.CopyOnWriteArrayList() }
    /** videos the page on screen loaded (each tab keeps its own) */
    internal val media get() = mediaOf(web)
    @Volatile internal var videoPlaying = false
    @Volatile internal var sessPos = 0.0; @Volatile internal var sessPage: String? = null; @Volatile internal var pageUrl: String? = null
    internal var pendingSeek: Pair<String, Double>? = null
    @Volatile internal var videoAspect = android.util.Rational(16, 9)
    /** subtitle files the page loaded (.vtt / .srt): handed to the native player */
    private val subsByView = java.util.concurrent.ConcurrentHashMap<WebView, java.util.concurrent.CopyOnWriteArrayList<Media>>()
    internal fun subsOf(w: WebView) = subsByView.getOrPut(w) { java.util.concurrent.CopyOnWriteArrayList() }
    internal val subs get() = subsOf(web)
    /** sites where the native player could not play the video: they stay in the page player for this session */
    internal val noNative = java.util.Collections.synchronizedSet(HashSet<String?>())
    internal var nativeHost: String? = null
    /** the tab and page the film in the player came from: its video is moved to where the player stopped only while still there */
    internal var filmView: java.lang.ref.WeakReference<WebView>? = null; internal var filmPage = ""
    /** the film in the player is a private tab's: the problems log names no site, whatever the cookie field says by then */
    internal var nativePrivate = false
    /** when this screen last went off screen (elapsedRealtime). A film result that reaches it after it stayed in front since
     *  the film closed (Android 13 and older keep it for the next resume) is late: the page's video may have moved on */
    internal var pausedAt = 0L
    @Volatile internal var nativeOpen = false // also read on the JavaScript bridge thread
    /** OpenPlayers.mark() when [nativeOpen] was set: its player has closed once OpenPlayers.gone(it) */
    @Volatile internal var nativeMark = 0L
    /**
     * A film is open in the native player (one film at a time). Any player alive in this process counts, whichever browser
     * screen opened it (this one may be new: the old one was swiped from Recents while the film played on in its small
     * window); and [nativeOpen] is cleared once its player has closed even if no result came back. Any thread.
     */
    internal fun playerOpen(): Boolean {
        if (nativeOpen && OpenPlayers.gone(nativeMark)) {
            nativeOpen = false; WebViewCookies.private = null // the browser's own cookies again (as onActivityResult)
            addLog("[AIB] native player: closed without a result, free again")
        }
        return nativeOpen || OpenPlayers.live > 0
    }
    /** on screen and in front (onResume .. onPause): bridge calls that act on the phone are ignored otherwise */
    @Volatile internal var resumed = false
    @Volatile internal var lastNativeAt = 0L
    /** When a finger last touched the screen: a page's script cannot fake it, so the bridge asks it before it opens the player. */
    @Volatile private var lastTouchAt = -1_000_000L
    internal fun touchedWithin(ms: Long) = android.os.SystemClock.uptimeMillis() - lastTouchAt <= ms
    /** The finger touched the screen at or after [t] (uptime ms). */
    internal fun touchedSince(t: Long) = lastTouchAt >= t
    /** turned round: the bar has more room or less for the address */
    override fun onConfigurationChanged(c: android.content.res.Configuration) { super.onConfigurationChanged(c); if (urlEdit.visibility != View.VISIBLE) showAddress(web.url) }
    override fun dispatchTouchEvent(ev: android.view.MotionEvent): Boolean {
        Ui.touched(ev)
        if (ev.actionMasked == android.view.MotionEvent.ACTION_DOWN || ev.actionMasked == android.view.MotionEvent.ACTION_UP) lastTouchAt = android.os.SystemClock.uptimeMillis()
        return super.dispatchTouchEvent(ev)
    }
    /** fetches candidate playlists (StreamPick) off the UI thread */
    internal val pickIo = java.util.concurrent.ThreadPoolExecutor(4, 4, 20, java.util.concurrent.TimeUnit.SECONDS, java.util.concurrent.LinkedBlockingQueue()).apply { allowCoreThreadTimeOut(true) } // (idle threads end: each browser screen has its own four)
    @Volatile internal var picking = false

    /** title of the page on screen (the bridge thread must not touch the WebView) */
    @Volatile internal var pageTitle = ""
    /** the film of [trackPage]: the longest video reported there */
    @Volatile internal var trackPage: String? = null; @Volatile internal var trackDur = 0.0
    /** «أكمل المشاهدة» from the site's own player: saved at most every 10 s */
    @Volatile internal var lastResumePage: String? = null; @Volatile internal var lastResumeAt = 0L

    @Volatile internal var lastShare = 0L
    internal fun shareText(subject: String, text: String) {
        try { startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, subject).putExtra(Intent.EXTRA_TEXT, text), "مشاركة")) }
        catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, "مشاركة", ActionLog.describe(e)) }
    }

    /** The screen must not go dark while a video plays (the phone's sleep timer ignores web video). */
    internal fun keepScreenOn(keep: Boolean) {
        if (keep) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    /* ======================= picture in picture ======================= */
    private fun pipParams(): android.app.PictureInPictureParams {
        val b = android.app.PictureInPictureParams.Builder().setAspectRatio(videoAspect)
        if (android.os.Build.VERSION.SDK_INT >= 31) b.setAutoEnterEnabled(videoPlaying).setSeamlessResizeEnabled(true)
        return b.build()
    }
    internal fun updatePipParams() { try { setPictureInPictureParams(pipParams()) } catch (e: Exception) { addLog("[AIB] small window not set up: $e") } }
    internal fun enterPip() { if (videoPlaying) try { enterPictureInPictureMode(pipParams()) } catch (e: Exception) { addLog("[AIB] PiP failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "صورة داخل صورة", ActionLog.describe(e)) } }
    override fun onUserLeaveHint() { super.onUserLeaveHint(); if (android.os.Build.VERSION.SDK_INT < 31 && videoPlaying) enterPip() }
    override fun onPictureInPictureModeChanged(inPip: Boolean, newConfig: android.content.res.Configuration) {
        super.onPictureInPictureModeChanged(inPip, newConfig)
        bottomBar.visibility = if (inPip || barCollapsed) View.INVISIBLE else View.VISIBLE
        miniBar?.visibility = if (!inPip && barCollapsed) View.VISIBLE else View.INVISIBLE
        glass.visibility = if (inPip) View.INVISIBLE else View.VISIBLE; updateGlass()
        if (inPip) content.setPadding(0, 0, 0, 0) else content.requestApplyInsets()
        web.evaluateJavascript("window.__aibPip&&window.__aibPip($inPip)", null)
    }

    /* ======================= privacy: sites and trackers cannot collect and sell your data ======================= */
    /** "Do not sell or share my data" (Global Privacy Control, legally binding in several US states) + Do Not Track, on pages the app opens */
    private fun privacyHeaders(): Map<String, String> = if (on("gpc")) mapOf("Sec-GPC" to "1", "DNT" to "1") else emptyMap()
    /**
     * Every page the app opens itself (address bar, history, bookmarks, continue watching, session, links from other apps,
     * pop-up links). loadUrl() never passes through shouldOverrideUrlLoading, so the protection a tapped link gets is applied
     * here: tracking parameters removed, http upgraded to https (http fallback: onReceivedError / onReceivedSslError).
     * [upgrade] false: a redirect the site itself sent to http (upgrading it again would loop).
     */
    internal fun load(url: String, w: WebView = web, upgrade: Boolean = true) {
        var u = url
        upgradedUrl.remove(w); afterError.remove(w)
        if (on("protect") && (u.startsWith("http://") || u.startsWith("https://"))) {
            val p = Uri.parse(u); var c = UrlCleaner.cleanUrl(p) ?: p
            val host = c.host
            if (upgrade && c.scheme == "http" && host != null && host !in noHttps) { upgraded.add(host); c = c.buildUpon().scheme("https").build(); upgradedUrl[w] = c.toString() }
            if (c !== p) u = c.toString() // unchanged addresses load exactly as given
        }
        suspectAt.remove(w) // an address the app opens (typed, history, bookmark, a link from another app) starts a trusted chain
        applySite(w, Uri.parse(u).host); if (w === web) mainTarget = u; w.loadUrl(u, privacyHeaders())
    }

    /* ======================= error pages ======================= */
    /** The page on screen that failed (its error page is shown under its address), or null. */
    private val errorPages = java.util.WeakHashMap<WebView, String>() // per tab: coming back to a tab keeps its own «try again»
    internal var errorPageFor: String?
        get() = errorPages[web]
        set(v) { if (v == null) errorPages.remove(web) else errorPages[web] = v }
    internal var errorLoading = false
    /** The address the tab on screen is going to (for telling a page's certificate error from a picture's). */
    @Volatile internal var mainTarget: String? = null
    internal fun online() = try { (getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager).activeNetwork != null } catch (e: Exception) { true }
    /** A site's page (not the start page, not an error page): what bookmarks, saving, printing and site settings act on. */
    internal fun isWebPage(url: String?) = url != null && (url.startsWith("https://") || url.startsWith("http://")) && !StartPage.isStart(url) && !isAppPage(url) && url != errorPageFor
    /** One of the app's own pages (start page, reading mode, licenses, leak test): never a site, so no bookmark, site settings, history or page picture. */
    internal fun isAppPage(url: String?) = url != null && Uri.parse(url).host == ASSET_HOST
    internal fun showErrorPage(w: WebView, url: String, html: String) { errorLoading = true; w.loadDataWithBaseURL(url, html, "text/html", "utf-8", url) }
    /** Reload button / pull to refresh: an error page tries its address again (WebView's reload would only redraw the error). */
    internal fun reloadPage() { val e = errorPageFor; if (e != null && web.url == e) { errorPageFor = null; load(e) } else web.reload() }
    /**
     * Runs before any site script, in every frame. Small and free at run time (a few property getters):
     * - GPC / DNT signals for scripts that read them (navigator.globalPrivacyControl, navigator.doNotTrack)
     * - fingerprint resistance: the values that tell one phone from another (CPU cores, memory, battery level/charging) look the
     *   same as on most phones. Canvas/WebGL/WebGPU are left alone: the video engine draws with them.
     * - anti-adblock: the flags that "ads.js" bait files set are already set, so sites see "ads can run"
     */
    private fun privacyJs(): String {
        val sb = StringBuilder("(function(){if(window.__aibPriv)return;window.__aibPriv=1;var N=Navigator.prototype;" +
            "function def(o,k,v){try{Object.defineProperty(o,k,{get:function(){return v},configurable:true,enumerable:true})}catch(e){}}")
        if (on("gpc")) sb.append("def(N,'globalPrivacyControl',true);def(N,'doNotTrack','1');")
        // per site (site settings / «الموقع لا يعمل؟»): __aibOn(key, global) comes from siteJs(), which runs first
        sb.append("if(__aibOn('fp',${on("antiFp")})){def(N,'hardwareConcurrency',8);def(N,'deviceMemory',8);try{delete N.getBattery}catch(e){}" +
            "try{if(window.NetworkInformation){var C=NetworkInformation.prototype;def(C,'downlink',10);def(C,'rtt',50);def(C,'effectiveType','4g')}}catch(e){}}")
        sb.append("if(__aibOn('ab',$adblockOn)){var w=window;['canRunAds','canShowAds','adsLoaded'].forEach(function(k){if(w[k]===undefined)w[k]=true});" +
            "['isAdBlockActive','adBlockEnabled','adblockDetected','adBlockDetected'].forEach(function(k){if(w[k]===undefined)w[k]=false})}")
        return sb.append("})();").toString()
    }
    /** Cookies, site storage (localStorage, IndexedDB), cache and form data: everything sites keep to recognise you. History stays. */
    internal fun clearSiteData(then: (() -> Unit)? = null) {
        WebStorage.getInstance().deleteAllData()
        web.clearCache(true); web.clearFormData()
        CookieManager.getInstance().removeAllCookies { CookieManager.getInstance().flush(); then?.invoke() }
    }

    /* ======================= in-page engine ======================= */
    private fun asset(path: String): String = assets.open(path).bufferedReader().use { it.readText() }
    private val cookieJs by lazy { asset("cookies.js") }
    /** assets/tapguard.js (click-hijack guard, every frame) with the global pop-up setting in it; its own site switch is __aibOn('pp'). */
    private val tapAsset by lazy { try { asset("tapguard.js") } catch (e: Exception) { addLog("[AIB] tapguard.js missing: $e"); "" } }
    private fun tapJs() = tapAsset.replace("true /*AIB_POPUPS*/", on("popups").toString()).replace("'AIB_NONCE'", NONCE_JS)
    private val bundle by lazy { asset("engine.js") }
    /** assets/reader_extract.js: reading mode's extractor ([openReader] runs it in the page on screen); null when the file is missing */
    internal val readerJs: String? by lazy { try { asset("reader_extract.js") } catch (e: java.io.IOException) { addLog("[AIB] reader_extract.js missing: $e"); null } }
    /** the engine as registered at document start, with the bridge's secret (the late fallback injection gets none: Bridge) */
    private val engineJs by lazy { bundle.replace("'AIB_NONCE'", NONCE_JS) }
    /** The engine, injected at document start into EVERY frame (also embedded players in iframes). */
    internal fun registerScript() { for (w in liveViews()) registerScript(w) }
    internal fun registerScript(w: WebView) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return
        scriptHandlers.remove(w)?.remove()
        val extra = "\n;if(__aibOn('ck',${on("cookies")})){\n" + cookieJs + "\n}\n;" + PULL_JS + "\n;" + privacyJs() + "\n;" + SHARE_JS +
            (if (webTest == 2) "" else "\n;" + tapJs()) + (if (webTest == 1) "\n;window.__aibTapRan=(window.__aibTapRan|0)+1;" else "")
        scriptHandlers[w] = WebViewCompat.addDocumentStartJavaScript(w, siteJs() + "\nwindow.__minCfg0=${config()};__minCfg0.enabled=__aibOn('en',__minCfg0.enabled);\n$engineJs$extra", setOf("*"))
    }
    /**
     * Defines __aibOn(key, global) for the rest of the script: the switch set for the site of the TOP page (frames such as
     * embedded players follow the page they are in, via location.ancestorOrigins), with subdomain fallback, else the global setting.
     */
    private fun siteJs() = "(function(){var S=${policies.jsMap()},h=location.hostname;try{var a=location.ancestorOrigins;if(a&&a.length)h=new URL(a[a.length-1]).hostname}catch(e){}" +
        "var p={};h=(h||'').toLowerCase();for(var d=h;d;){if(S[d]){p=S[d];break}var i=d.indexOf('.');if(i<0||d.indexOf('.',i+1)<0)break;d=d.substring(i+1)}" +
        "window.__aibOn=function(k,g){var v=p[k];return v===undefined?g:v===1}})();"
    internal fun liveViews(): List<WebView> = if (::tabs.isInitialized) tabs.liveViews() else if (::web.isInitialized) listOf(web) else emptyList()
    /** config() with the enhancement switch of the site of [host] */
    private fun configFor(host: String?): JSONObject = config().put("enabled", enhanceFor(host))
    /** Tells the app on every touch whether the touched content is scrolled to its top (inner scroll areas too), so pull-to-refresh never fires mid-page. */
    private val PULL_JS = """(function(){if(window.__aibPull)return;window.__aibPull=1;var N=window.AIBNative,F=N&&N.pullOk,A=Reflect.apply,K=${NONCE_JS};addEventListener('touchstart',function(e){if(!e.isTrusted||typeof F!=='function')return;var ok=(document.scrollingElement||document.documentElement).scrollTop<=0;for(var el=e.target;ok&&el&&el.nodeType===1;el=el.parentElement){if(el.scrollTop>0)ok=false}try{A(F,N,[ok,K])}catch(x){}},{passive:true,capture:true});window.__aibResume=function(t,play,fresh){var vs=[].slice.call(document.querySelectorAll('video')).filter(function(v){return v.duration>0});vs.sort(function(a,b){return b.duration-a.duration});var v=vs[0];if(v){if(t>1&&!(fresh&&v.currentTime>2))v.currentTime=t;if(play)v.play().catch(function(){})}for(var i=0;i<frames.length;i++)try{frames[i].postMessage({__aibResume:[t,play,fresh]},'*')}catch(x){}};addEventListener('message',function(e){if(e.data&&e.data.__aibResume&&e.source===parent)window.__aibResume(e.data.__aibResume[0],e.data.__aibResume[1],e.data.__aibResume[2])})})();"""
    @Volatile internal var pullOk = true
    /**
     * navigator.share() (WebView has none, so "share" buttons on sites did nothing): only after a tap in the page, through the
     * phone's share sheet where the person picks or cancels. Files are not shared (canShare says so).
     */
    private val SHARE_JS = """(function(){try{if(navigator.share||window.top!==window||!window.AIBNative)return;var N=window.AIBNative,F=N.share,A=Reflect.apply,K=${NONCE_JS},U=navigator.userActivation,G=U&&Object.getOwnPropertyDescriptor(Object.getPrototypeOf(U),'isActive'),H=G&&G.get;if(typeof F!=='function')return;navigator.share=function(d){d=d||{};if(H&&!A(H,U,[]))return Promise.reject(new DOMException('Must be handling a user gesture','NotAllowedError'));if(d.files&&d.files.length)return Promise.reject(new DOMException('Files are not supported','NotAllowedError'));var u='';try{u=d.url?new URL(d.url,location.href).href:''}catch(e){return Promise.reject(new TypeError('Invalid URL'))}A(F,N,[String(d.title||''),String(d.text||''),u,K]);return Promise.resolve()};navigator.canShare=function(d){return !!d&&!(d.files&&d.files.length)&&(d.url!==undefined||d.text!==undefined||d.title!==undefined)}}catch(e){}})();"""
    internal fun applyConfig() {
        registerScript()
        for (w in liveViews()) w.evaluateJavascript("window.__minEnhanceSet&&window.__minEnhanceSet(${configFor(tabHost(w))})", null)
    }
    // main frame only, used if document-start scripts are unsupported. Without the bridge's secret: it runs after the page's
    // scripts, which may have replaced the bridge by then (the player buttons do nothing there)
    internal fun injectFallback(w: WebView = web) {
        w.evaluateJavascript("if(!window.__minEnhance){window.__minCfg0=${configFor(tabHost(w))};$bundle\n}", null)
    }

    /* ======================= UI ======================= */
    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        // problems log, crash handler, last-run exit report, crash-loop guard and freeze watchdog start in AibApp
        super.onCreate(savedInstanceState)
        // a browser started by a link (LinkActivity) is the root of its task with that link's intent, so Android answers the
        // launcher icon with a second browser on top of it instead of just showing the task: this one steps aside
        if (!isTaskRoot && intent?.action == Intent.ACTION_MAIN && intent.hasCategory(Intent.CATEGORY_LAUNCHER)) { steppedAside = true; finish(); return }
        // a film still open in the player (picture in picture) while Android recreated this screen (language, font size,
        // density) or made a new one (the old one swiped from Recents): it is still one film at a time with its own cookies;
        // its result comes to this copy (onActivityResult) or, when it cannot, playerOpen() frees it once the player closed.
        // The page it came from is known only to a copy of the same process.
        if (OpenPlayers.live > 0) {
            nativeOpen = true; nativeMark = OpenPlayers.mark()
            if (savedInstanceState?.getLong(STATE_PROCESS) == PROCESS) { nativeHost = savedInstanceState.getString(STATE_NATIVE_HOST); nativePrivate = savedInstanceState.getBoolean(STATE_NATIVE_PRIVATE) }
        }
        MediaGlue.init(this) // device profile (re-measured after an app / system update), NPU pack list
        adblockOn = on("adblock"); adultOn = on("adult")
        if (android.os.Build.VERSION.SDK_INT >= 33)
            onBackInvokedDispatcher.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                onBack()
            }

        content = FrameLayout(this).apply { setBackgroundColor(Ui.BG) }
        column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        policies = SitePolicyStore.load(this)
        // the test switches below: only from adb (or this app), through the door ShellStart (AndroidManifest.xml), which an installed
        // app cannot open (it needs DUMP). The referrer is no proof: any app can name the shell in Intent.EXTRA_REFERRER, and it
        // started the WebView test with no guard at all on a debug build like the one on the phone (plan 5.8)
        val fromShell = intent?.component?.className == SHELL_START
        // CI / adb, debug builds only (.github/scripts/emulator-selftest.sh), read before the first WebView gets its scripts:
        // am start -n com.aib.browser/.ShellStart --ez aib_webtest true [--ez aib_webtest_noguard true]
        webTest = if (BuildConfig.DEBUG && fromShell && intent?.getBooleanExtra("aib_webtest", false) == true)
            (if (intent.getBooleanExtra("aib_webtest_noguard", false)) 2 else 1) else 0
        // ... on the WebRTC leak test page instead of the WebView test page (plan 5.1): --ez aib_rtcleak true
        webTestUrl = if (webTest != 0 && fromShell && intent.getBooleanExtra("aib_rtcleak", false)) RTCLEAK_URL else WEBTEST_URL
        // a wanted proxy goes into WebView before the first WebView loads anything (the first page below also waits for its confirmation)
        proxy.begin()
        // service workers fetch apart from the pages: their requests get the same lists and proxy gate (before the first WebView)
        Workers.start(this)
        // tabs: the one on screen gets its WebView now, the others sleep until picked (first start after the update: the old page is tab 1)
        // the private profiles of an earlier run of the app (wiped when their last tab closed, or left by a browser closed with
        // private tabs open): WebView deletes a profile only in a process that has not loaded it (PrivateTabs)
        privateTabs.sweep()
        // «مسح عند الخروج»: the browser was closed without being left the usual way (swiped away, stopped in the background), so
        // what was chosen goes now, before any page loads: the saved tabs before they are read, the rest below (ExitClear.kt)
        val exitPending = prefs.getBoolean("clearPending", false) && exitClearOn()
        if (exitPending && on("clearTabsOnExit")) forgetTabs()
        tabs = TabManager(java.io.File(filesDir, "tabs"), java.io.File(filesDir, "tabs.json"), { t -> newWebView(t.private).also { fileAccessFor(it, t.url) } }, ::disposeWebView, ::addLog, ::notKept)
        tabs.limit = liveTabLimit()
        val cur = if (tabs.load(prefs.getString("sessUrl", null))) tabs.list.cur() else null
        // the saved session is another tab's page, or an older one than this tab's own
        if (cur != null && tabs.settle(prefs.getLong("sessTab", cur.id), sessFile))
            prefs.edit().putLong("sessTab", cur.id).putString("sessUrl", cur.url.ifEmpty { null }).remove("sessSeek").apply()
        web = tabs.open(tabs.list.cur()!!, restore = false).first
        // the pages sit in one frame inside the pull-to-refresh layout, so switching tabs swaps only the WebView in it
        pages = FrameLayout(this).apply { addView(web, FrameLayout.LayoutParams(-1, -1)) }
        refresher = SwipeRefreshLayout(this).apply {
            addView(pages)
            setColorSchemeColors(Ui.BLUE); setProgressBackgroundColorSchemeColor(Ui.SURFACE) // opaque in both looks
            setOnRefreshListener { reloadPage() }
            // only when the page itself is scrolled to the top (pages with their own scrolling area keep working)
            setOnChildScrollUpCallback { _, _ -> web.scrollY > 0 || customView != null || !pullOk }
        }
        column.addView(refresher, LinearLayout.LayoutParams(-1, 0, 1f))
        stage = GlassStage(this).apply { addView(column, FrameLayout.LayoutParams(-1, -1)) }
        content.addView(stage, FrameLayout.LayoutParams(-1, -1))
        bottomBar = buildBottomBar()
        attachBar()
        proxy.updateIndicator()
        setContentView(content)

        // Android 15 draws edge-to-edge: keep content clear of the system bars; the bar colour runs under the nav bar
        content.setOnApplyWindowInsetsListener { v, insets ->
            // the camera cutout counts too: in landscape the page and the bar must not slide under it
            val b = Ui.bars(insets, cutout = true)
            v.setPadding(b.left, b.top, b.right, 0)
            insetBottom = b.bottom; placeBar()
            Ui.consumed(insets)
        }

        loadLists()
        updateTabButton()
        val restore = prefs.getString("restoreUrl", null); prefs.edit().remove("restoreUrl").apply()
        // crash-loop guard (StartGuard): the app closed twice right after starting, so the last page is not reopened this time;
        // it stays in its tab (asleep), a new tab with the start page goes on screen
        val safe = StartGuard.safeMode && !safeStartDone
        if (safe) safeStartDone = true
        // a link opens once: when Android recreates the browser (from recents after closing it in the background, or after a
        // configuration change) the same link intent comes back, and then the session continues instead of another tab for it
        val fromHistory = savedInstanceState != null || (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0
        val link = intent?.dataString?.takeIf { !fromHistory && (it.startsWith("http://") || it.startsWith("https://")) }
        val start = {
            started = true
            val early = earlyLink; earlyLink = null // (a link that came while the start waited: onNewIntent)
            val l = link ?: early
            when {
                webTest != 0 -> go(webTestUrl)
                restore != null -> openAddress(restore) // (a saved page opens as its file) renderer crash: reload that page (crash-loop guard picks the start page)
                l != null -> openLinkAtStart(l)
                safe -> openLinkAtStart(StartPage.URL)
                !restoreSession() -> go(StartPage.URL)
            }
            // that link was not the first page (a test page, a crashed page reloaded, or the intent's own link): its own tab, as onNewIntent
            if (early != null && (webTest != 0 || restore != null || link != null)) newTab(early, true, false)
        }
        // the first page (and the restored tabs) wait while a wanted proxy is being put into WebView; whatever is loaded earlier by
        // accident is answered by the explanation page (ProxyRuntime.block), never sent out directly
        val first = { proxy.whenSettled { start() } }
        // "clear on exit": the app was closed without a clean exit (swiped from recents, or killed), so clear now, before any page loads
        if (exitPending) {
            prefs.edit().putBoolean("clearPending", false).apply()
            try { clearExitData { ui.post { first() } } } catch (e: Exception) { notKept("المسح عند الخروج", e); first() }
        } else { prefs.edit().putBoolean("clearPending", false).apply(); first() }
        // CI / adb: am start -n com.aib.browser/.ShellStart --ez aib_selftest true
        val selfTest = fromShell && intent?.getBooleanExtra("aib_selftest", false) == true
        if (selfTest) openSelfTest()
        // adb: am start -n com.aib.browser/.ShellStart --es aib_framebridge <url>  (frame bridge measurement, logcat tag AIBFrameBridge)
        // only from adb (the shell) or this app (fromShell, above): another app must not make the browser load its URL with the measurement bridge on
        val bridge = if (fromShell) intent?.getStringExtra(FrameBridgeProbe.EXTRA)?.also { startFrameBridge(it) } else null
        // CI / adb, debug builds only (.github/scripts/emulator-selftest.sh): the native player on a stream for a few seconds, its log
        // in logcat AIBPlayTest: am start -n com.aib.browser/.ShellStart --es aib_playtest <url> [--es aib_playtest_audio <language>]
        // [--es aib_playtest_sub <subtitle file> --ei aib_playtest_subshift <ms>: subtitle timing, played to the end]
        val playTest = if (BuildConfig.DEBUG && fromShell) intent?.getStringExtra("aib_playtest") else null
        if (playTest != null) startActivity(Intent(this, PlayerActivity::class.java).putExtra("url", playTest).putExtra("dash", isDashUrl(playTest))
            .putExtra(PlayerActivity.EXTRA_PLAYTEST, true).putExtra(PlayerActivity.EXTRA_PLAYTEST_AUDIO, intent.getStringExtra("aib_playtest_audio"))
            .apply { intent.getStringExtra("aib_playtest_sub")?.let { putStringArrayListExtra("subs", arrayListOf(it)).putExtra(PlayerActivity.EXTRA_PLAYTEST_SUBSHIFT, intent.getIntExtra("aib_playtest_subshift", 0)) } })
        if (!selfTest && bridge == null && webTest == 0 && playTest == null) ui.postDelayed({ if (!isFinishing) startNotices(safe, restore != null) }, 700)
    }

    /** Settings > التشخيص > «قياس جسر الإطارات (تجريبي)»: measurement only (phase 3 step A), see FrameBridgeProbe. */
    private var frameBridge: FrameBridgeProbe? = null
    internal fun startFrameBridge(url: String?) {
        if (url == null && !videoPlaying) { snack("شغّل فيديو أولاً"); return }
        frameBridge?.cancel(); frameBridge = FrameBridgeProbe(this, web, ::addLog) { load(it) }.also { it.start(url) }
    }

    /* ======================= tabs ======================= */
    internal lateinit var pages: FrameLayout
    internal var tabsSheet: Ui.Sheet? = null
    /** [private]: a private tab's page (its own WebView profile, set before anything else is done with the WebView) */
    private fun newWebView(private: Boolean = false): WebView = WebView(this).also { if (private) privateTabs.attach(it) }.apply { setBackgroundColor(Ui.BG) }.also { setupWebView(it); proxy.registerGuard(it); registerScript(it) }
    /** A pop-up's window ends here: its scripts come off first. Removing one from a destroyed WebView (the next proxy switch
     *  did) crashes the app in native code, which no catch can stop. */
    internal fun destroyPopup(w: WebView) { proxy.dropGuard(w); privateTabs.drop(w); w.destroy() }
    private fun disposeWebView(w: WebView) {
        frameBridge?.takeIf { it.web === w }?.cancel() // (it has a script on this view too)
        proxy.dropGuard(w); privateTabs.drop(w)
        scriptHandlers.remove(w)?.let { try { it.remove() } catch (e: Exception) { } }
        mediaByView.remove(w); subsByView.remove(w); upgradedUrl.remove(w); afterError.remove(w); askedAt.remove(w); ownAt.remove(w); docStartAt.remove(w); suspectAt.remove(w)
        (w.parent as? ViewGroup)?.removeView(w)
        try { w.stopLoading(); w.destroy() } catch (e: Exception) { }
    }
    /** The first page has been put on screen (onCreate's start: it may wait for a proxy or «مسح عند الخروج»). */
    private var started = false
    /** A link that came before that: Android recreating a browser it killed in the background hands the link to onNewIntent
     *  right after onCreate, before the session is put back; it opens once the start runs, instead of being loaded over. */
    private var earlyLink: String? = null
    /** A link tapped in another app while the browser runs (through LinkActivity): it opens in a new tab, as at start. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent); setIntent(intent)
        val link = intent.dataString?.takeIf { intent.action == Intent.ACTION_VIEW && (it.startsWith("http://") || it.startsWith("https://")) } ?: return
        if (!started) { earlyLink = link; return }
        newTab(link, true, false) // (never a private tab) back on its first page has nothing to step back to: the browser goes to the background and that app shows again
    }

    internal val gate by lazy {
        PermissionGate(this, { policies }, { p -> policies = p; SitePolicyStore.save(this, p) }) { host, what, remember, decide -> showPermissionPrompt(host, what, remember, decide) }
    }
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        if (requestCode == STORAGE_REQ) onStorageResult(grantResults)
        else if (!gate.onResult(requestCode)) super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    }

    /** Settings > التشخيص > «اختبار الذكاء الاصطناعي»: the built-in 360p clip through the native player, with a copyable report. */
    internal fun openSelfTest() {
        // a film open in the player (picture in picture): a second player would run over it, two models on the NPU at once,
        // and the test's frame times would be taken with another film playing
        if (playerOpen()) { playerBusy(); return }
        startActivity(Intent(this, PlayerActivity::class.java).putExtra(PlayerActivity.EXTRA_SELFTEST, true))
    }

    /**
     * Back with nothing left to go back to: the browser is left. Its own task (opened from the launcher or, through LinkActivity,
     * by a link) goes to the background with its tabs, like the system default, and Android shows what was there before: the
     * app a link came from. A copy that another app started inside its own task closes. «مسح عند الخروج» clears what was chosen
     * now (going to the background never runs onDestroy, so nothing was cleared before): ExitClear.kt.
     */
    private fun leaveApp(toBackground: Boolean) {
        if (exitClearOn()) try {
            if (on("clearTabsOnExit")) closeAllTabs() // the browser stays in the background: its tabs go now, a new start page waits (ExitClear.kt)
            clearExitData(); prefs.edit().putBoolean("clearPending", false).apply()
        } catch (e: Exception) { notKept("المسح عند الخروج", e) }
        if (toBackground) moveTaskToBack(false) else finish()
    }

    /** What was in the address field when editing began (the page's own address: no suggestions for it). */
    internal var editStart = ""
    internal var suggestBox: LinearLayout? = null

    /** Find in page: a bar at the top (the keyboard covers the bottom), "3/12", previous / next. */
    internal var findBar: LinearLayout? = null

    /** Everything a page WebView needs; every tab's WebView goes through here (the tab on screen is [web]). */
    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    private fun setupWebView(w: WebView) {
        // a steady scroll down tucks the bar away, a scroll up (or the top of the page) brings it back
        var run = 0
        w.setOnScrollChangeListener { _, _, y, _, oy ->
            if (miniBar == null || w !== web) return@setOnScrollChangeListener
            lookAtPage()
            val dy = y - oy
            run = if ((dy > 0) == (run > 0)) run + dy else dy
            if (y <= 0 || run < -dp(40)) setBarCollapsed(false) else if (run > dp(56) && y > dp(120)) setBarCollapsed(true)
        }
        // long press on a link: open in a new tab / in the background / copy
        w.setOnLongClickListener {
            val r = w.hitTestResult
            when (r.type) {
                WebView.HitTestResult.SRC_ANCHOR_TYPE -> r.extra?.let { showLinkMenu(it); true } ?: false
                WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE -> {
                    w.requestFocusNodeHref(Handler(Looper.getMainLooper()) { m -> m.data.getString("url")?.let { showLinkMenu(it) }; true }.obtainMessage()); true
                }
                else -> false
            }
        }
        w.settings.apply {
            javaScriptEnabled = true; domStorageEnabled = true
            // data saver: videos start only when you tap play (pages cannot autoplay)
            mediaPlaybackRequiresUserGesture = on("noAutoplay")
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            setSupportZoom(true); builtInZoomControls = true; displayZoomControls = false
            useWideViewPort = true; loadWithOverviewMode = true
            standardFontFamily = "sans-serif"; sansSerifFontFamily = "sans-serif"; fixedFontFamily = "monospace"; serifFontFamily = "serif"
            // text follows the phone's font size setting (or the size picked in ✨), and desktop-only pages get readable
            // text the way Chrome does it (font boosting) instead of tiny zoomed-out text
            textZoom = textZoomNow()
            @Suppress("DEPRECATION")
            layoutAlgorithm = WebSettings.LayoutAlgorithm.TEXT_AUTOSIZING
            setSupportMultipleWindows(true); javaScriptCanOpenWindowsAutomatically = false
            offscreenPreRaster = true
            // look like Chrome, not like an embedded WebView: Google sign-in and some sites refuse WebViews
            userAgentString = (mobileUa ?: userAgentString.replace("; wv", "").replace(Regex("Version/\\d+\\.\\d+ "), "").also { mobileUa = it })
            // location: the site asks, the person answers (site rule: ask / allow / block); before, it was always off
            allowFileAccess = false; allowContentAccess = false; setGeolocationEnabled(true)
        }
        applySafeBrowsing(w)
        // dark mode + third-party cookies (allowed unless a site blocks them: embedded movie players and sign-in need them;
        // trackers are cut by the host list); set again for every page by applySite
        CookieManager.getInstance().setAcceptCookie(true)
        if (mobileMeta == null && WebViewFeature.isFeatureSupported(WebViewFeature.USER_AGENT_METADATA))
            mobileMeta = try { WebSettingsCompat.getUserAgentMetadata(w.settings) } catch (e: Exception) { null }
        applySite(w, null)
        w.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false)
        w.addJavascriptInterface(Bridge(this, w), "AIBNative")
        w.setDownloadListener { url, ua, disposition, mime, _ -> download(url, ua, disposition, mime, isPrivate(w), w) }
        w.webChromeClient = PageChrome(this, w)
        w.webViewClient = PageClient(this)
    }

    /**
     * Some Google font files (old /ea/ fonts) are served without CORS headers, so pages cannot use them: those are passed
     * through with the header added. Every font used to be fetched here first and, when it already had the header (almost
     * always), thrown away and downloaded a second time by WebView. Now the first file of each kind (/s/, /ea/, ...) is
     * answered from that one download, and kinds known to have the header load normally (with WebView's cache).
     */
    internal val fontCors = java.util.concurrent.ConcurrentHashMap<String, Boolean>()

    /** A page opened by a button that is still loading after 45 s: that button "did not respond". */
    internal var loadBy = ""; internal var loadHost: String? = null
    internal val loadTimeout = Runnable { ActionLog.problem(ActionLog.Kind.SLOW, loadBy, "الصفحة لم تكتمل خلال 45 ثانية (${web.progress}%)\n$loadHost") }

    /* ======================= downloads (Downloads.kt) ======================= */
    /** the download waiting for the storage permission (Android 8-9) */
    internal var pendingDownload: (() -> Unit)? = null
    internal val blobJobs = java.util.concurrent.ConcurrentHashMap<String, BlobJob>()
    /* ---- download finished: a snackbar with «فتح» (PDF, documents, videos open in the phone's app for them) ---- */
    internal val ourDownloads = java.util.Collections.synchronizedSet(HashSet<Long>())
    internal var downloadsReceiver: android.content.BroadcastReceiver? = null

    @Deprecated("plain Activity API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == PLAYER_REQ) {
            // Android 13 and older queue a finished player's result for this screen's next resume, maybe after the next film
            // started: an earlier film's result must not free the newer one or its cookies
            if (OpenPlayers.stale(data?.getLongExtra(PlayerActivity.EXTRA_LAUNCH, 0L) ?: 0L)) return
            if (data == null && OpenPlayers.live > 0) return // (Android closed a player by itself: playerOpen() frees it later)
            val priv = nativePrivate || WebViewCookies.private != null // the film was a private tab's: the problems log names no site
            nativeOpen = false; WebViewCookies.private = null // the browser's own cookies again (the film may have been a private tab's)
            val failed = data?.getBooleanExtra("failed", false) == true
            val pos = (data?.getLongExtra("pos", 0L) ?: 0L) / 1000.0
            if (failed) {
                noNative.add(nativeHost)
                ActionLog.problem(ActionLog.Kind.FALLBACK, "المشغّل الأصلي", "لم يستطع تشغيل الفيديو، أُكمل في مشغّل الموقع\n${if (priv) "علامة خاصة" else nativeHost}\n" + synchronized(PlayerActivity.log) { PlayerActivity.log.takeLast(3).joinToString("\n") })
                snack("المشغّل الأصلي لم يستطع تشغيل هذا الفيديو، أكملته هنا", "السبب") { showProblems() }
            }
            // the page video continues from where the native player stopped (it plays again only if the native player failed),
            // only on the page the film came from: another tab's or page's video is left as it is («أكمل المشاهدة» has the place),
            // and so is a video the person went on with before a late result came
            val late = pausedAt - (data?.getLongExtra(PlayerActivity.EXTRA_FINISHED_AT, pausedAt) ?: pausedAt) > 3_000
            if (!late && filmView?.get() === web && docKey(pageUrl ?: web.url) == docKey(filmPage))
                web.evaluateJavascript("window.__aibResume&&window.__aibResume($pos,$failed)", null)
            filmView = null
            return
        }
        if (requestCode == ROLE_REQ) { onDefaultBrowserResult(); return }
        if (requestCode == EXPORT_REQ || requestCode == IMPORT_REQ) {
            data?.data?.takeIf { resultCode == RESULT_OK }?.let { if (requestCode == EXPORT_REQ) writeBackup(it) else readBackup(it) }
            return
        }
        if (requestCode == IMPORT_HTML_REQ) { data?.data?.takeIf { resultCode == RESULT_OK }?.let { readBookmarksFile(it) }; return }
        if (requestCode == FILE_REQ) { fileCallback?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data)); fileCallback = null; return }
        @Suppress("DEPRECATION") super.onActivityResult(requestCode, resultCode, data)
    }

    internal fun go(input: String) {
        val t = AddressText.clean(input)
        if (t.isEmpty()) return
        // typed without a scheme ("neverssl.com", "192.168.1.1"): with protection on it is upgraded in load() like any http
        // address, so a site without working https still opens (http fallback); without it, https as before
        load(AddressText.address(t, if (on("protect")) "http" else "https") ?: (engineSearch[engine()] + java.net.URLEncoder.encode(t, "UTF-8")))
    }

    internal fun exitFullscreen() {
        customView?.let { content.removeView(it) }
        customView = null
        customCallback?.onCustomViewHidden(); customCallback = null
        updateGlass()
        Ui.immersive(window, false)
        window.attributes = window.attributes.also { it.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE }
        requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        keepScreenOn(videoPlaying)
        content.requestApplyInsets()
    }

    /* ======================= ✨ menu: the page's tools in one sheet (Sheets.kt) ======================= */
    /* ======================= offline pages (web archives on the phone; Sheets.kt) ======================= */
    internal val savedDir by lazy { java.io.File(filesDir, "saved").apply { mkdirs() } }

    /* ======================= browsing history and page thumbnails (on the phone only, see History; HistorySheet.kt) ======================= */
    internal val hist by lazy { History(filesDir, ::notKept, ::addLog) }
    internal val privateTabs by lazy { PrivateTabs(prefs, ::addLog) }
    /** a page of a private tab, or a pop-up opened from one: nothing about it is kept (PrivateTabs). Any thread. */
    internal fun isPrivate(w: WebView?): Boolean = w != null && privateTabs.owns(w)
    /** an address as the logs may name it: never one of a private tab (the problems log is a file; the tech log goes into the phone report) */
    internal fun logUrl(w: WebView?, u: Any?): String = if (isPrivate(w)) "(علامة خاصة)" else u.toString()
    internal val captureLater = Runnable { captureThumb() }
    /** Bumped when the history sheet is redrawn or closed: thumbnails still decoding for old cards are dropped. */
    internal var histGen = 0

    /* ======================= back navigation ======================= */
    /**
     * One back = one page. Pages (and ads) leave duplicate or redirect entries in the history, and some
     * phones deliver back twice; so: ignore a second back within 450 ms, and skip entries that are the
     * same address as the current page or an ad host.
     */
    private var lastBack = 0L
    /** Back / forward [steps] entries in [w]. The rules of the page that comes back are set first (JavaScript, desktop site):
     *  such a load asks no shouldOverrideUrlLoading, and set at onPageStarted they come too late for the first scripts. */
    internal fun historyGo(steps: Int, w: WebView = web) {
        val list = w.copyBackForwardList(); val i = list.currentIndex + steps
        if (steps == 0 || i < 0 || i >= list.size) return
        val to = list.getItemAtIndex(i).url
        applySite(w, Uri.parse(to).host); fileAccessFor(w, to)
        w.goBackOrForward(steps)
    }
    internal fun goBackOnce(): Boolean {
        val now = android.os.SystemClock.uptimeMillis()
        if (now - lastBack < 450) return true
        lastBack = now
        if (customView != null) { exitFullscreen(); return true }
        if (urlEdit.visibility == View.VISIBLE) { endEdit(); return true }
        if (findBar != null) { hideFind(); return true }
        val list = web.copyBackForwardList(); val cur = list.currentIndex
        if (cur <= 0) return false
        val here = list.currentItem?.url?.substringBefore('#')
        var i = cur - 1
        while (i >= 0) {
            val u = list.getItemAtIndex(i).url; val host = Uri.parse(u).host
            val failedTry = u.startsWith("https://") && host in noHttps // the https try of a site that has none: it would only fail again
            if (u.substringBefore('#') != here && !failedTry && !isAd(host)) break
            i--
        }
        // only copies of this page (redirects), failed https tries or ads behind it: nothing to go back to, so this press leaves the browser
        // (stepping to entry 0 anyway looked like a press that did nothing)
        if (i < 0) return false
        historyGo(i - cur)
        return true
    }
    /** One back press: one step back, or the browser is left (see [leaveApp]). */
    private fun onBack() { if (!goBackOnce()) leaveApp(isTaskRoot) }
    // Back: Android 13+ delivers it through the back dispatcher registered in onCreate (from targetSdk 36 the old key /
    // onBackPressed path is gone there); Android 12 and older still call onBackPressed.
    @Deprecated("Android 12 and older only")
    @SuppressLint("GestureBackNavigation") // Android 13+ goes through onBackInvokedDispatcher (onCreate); this is the path before it
    override fun onBackPressed() { onBack() }

    /* ======================= stale page: the site's own files come back as HTML (Diagnostics.kt) ======================= */
    // A page shown from the cache (a restored session, back/forward) whose session token or anti-bot cookie has expired:
    // the site answers its own .css/.js with an HTML page (login / challenge / error), so nothing works ("jQuery is not defined").
    // Two such files from the page's own site => reload it once from the network, bypassing the cache.
    internal var htmlAsFiles = 0
    internal var healedUrl: String? = null

    /* ======================= session: Android may close the browser in the background; reopening continues ======================= */
    internal val sessFile by lazy { java.io.File(filesDir, "session.bin") }
    private fun saveSession() {
        try { tabs.saveBackground(); tabs.persist() } catch (x: Exception) { addLog("[AIB] tabs save failed: $x") } // the other tabs; the one on screen below, as before
        if (isPrivate(web)) return // a private tab on screen: the saved session stays the last ordinary page
        try {
            val b = Bundle(); if (web.saveState(b) == null) return
            WholeFile.write(sessFile, TabManager.bundleToBytes(b), flush = false)
            val e = prefs.edit().putString("sessUrl", web.url).putLong("sessTab", tabs.list.cur()!!.id)
            if (sessPage != null && sessPage == web.url && sessPos > 0) e.putString("sessSeek", "${sessPos}|$sessPage") else e.remove("sessSeek")
            e.apply()
        } catch (x: Exception) { notKept("حفظ الجلسة", x) }
    }
    private val told = HashSet<String>(); private val untold = LinkedHashSet<String>(); private var phoneFull = false
    /** Something of the person's ([what]) did not reach the disk, or could not be read back: the reason goes to the problems log, and
     *  they are told once (a full disk would say it at every page), now or when they are back at the browser. Any thread. */
    private fun notKept(what: String, e: Exception) {
        val why = if (e is org.json.JSONException) "JSONException" else ActionLog.describe(e) // (its message is the text it read: the person's pages)
        addLog("[AIB] $what failed: ${why.substringBefore('\n')}"); ActionLog.problem(ActionLog.Kind.FAIL, what, why)
        ui.post { if ("ENOSPC" in why) phoneFull = true; if (told.add(what)) { untold.add(what); ui.postDelayed(tellUntold, 1_000) } }
    }
    /** (a second later, and after what is being said: the notices of the start, a download) */
    private val tellUntold: Runnable = object : Runnable {
        override fun run() {
            ui.removeCallbacks(this)
            if (!resumed || untold.isEmpty()) return // (onResume)
            if (content.findViewWithTag<View>("aib-snack") != null) { ui.postDelayed(this, 1_000); return }
            val msg = "تعذّر ${untold.joinToString(" و")}" + if (phoneFull) ": لا مساحة في الهاتف" else ""
            untold.clear(); snack(msg, "سجل المشاكل") { showProblems() }
        }
    }
    private fun restoreSession(): Boolean {
        val seek = prefs.getString("sessSeek", null)?.split("|", limit = 2)
        if (seek != null && seek.size == 2) seek[0].toDoubleOrNull()?.let { pendingSeek = seek[1] to it }
        try {
            if (sessFile.exists()) {
                val bytes = sessFile.readBytes(); val p = android.os.Parcel.obtain()
                try {
                    p.unmarshall(bytes, 0, bytes.size); p.setDataPosition(0)
                    val b = Bundle.CREATOR.createFromParcel(p)
                    fileAccessFor(web, prefs.getString("sessUrl", null)) // a saved page: WebView reads it as the state goes back
                    if (web.restoreState(b) != null && web.copyBackForwardList().size > 0) {
                        applySite(web, Uri.parse(web.url ?: "").host) // a restored page asks no shouldOverrideUrlLoading: its site's rules (JavaScript) before it commits
                        fileAccessFor(web, web.url)
                        addLog("[AIB] session restored: ${web.url}"); return true
                    }
                } finally { p.recycle() }
            }
        } catch (x: Exception) { addLog("[AIB] session restore failed: $x"); ActionLog.problem(ActionLog.Kind.FAIL, "استعادة الجلسة", ActionLog.describe(x)) }
        val u = prefs.getString("sessUrl", null) ?: return false
        openAddress(u); return true
    }
    /** once the restored page has loaded: put its film back where it was (paused; the page or the native player continues on play) */
    internal fun seekRestored(url: String) {
        val (page, t) = pendingSeek ?: return
        pendingSeek = null
        // only the first page that loads gets it: one that redirects elsewhere must not leave it waiting for a later visit (it
        // waited for an exact match before). Sites add or change the ?query and a trailing "/" on the way in, so host + path decide.
        if (docKey(url, query = false) != docKey(page, query = false)) return
        // the player may appear late (iframes, scripts): try for 30 s
        web.evaluateJavascript("(function(n){var f=function(){if(window.__aibResume){window.__aibResume($t,false,true)};if(--n>0)setTimeout(f,3000)};setTimeout(f,1500)})(10)", null)
        snack("أكمل من ${(t / 60).toInt()}:${"%02d".format((t % 60).toInt())}")
    }

    /**
     * Android asks the app to give memory back (while it is on screen: RUNNING_LOW / CRITICAL; cached in the background: BACKGROUND and worse; the newest
     * Android versions send little more than UI_HIDDEN, which is no shortage and is ignored). The pages that are not on screen go to sleep (state saved, they
     * reopen when picked), and the event is written down: a kill for lack of memory leaves nothing else behind (ExitReport).
     */
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level < android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW || level == android.content.ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN) return
        if (!::tabs.isInitialized) return
        val before = tabs.liveViews().size
        val mi = android.app.ActivityManager.MemoryInfo().also { (getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager).getMemoryInfo(it) }
        try { val keep = tabs.limit; tabs.limit = 1; try { tabs.enforceLimit(); tabs.persist() } finally { tabs.limit = keep } } catch (e: Exception) { addLog("[AIB] trim: $e") }
        val line = "trim level $level: free ${mi.availMem shr 20} of ${mi.totalMem shr 20} MB (low=${mi.lowMemory}), live pages $before -> ${tabs.liveViews().size}, ${if (resumed) "on screen" else "in background"}"
        addLog("[AIB] $line"); ExitReport.noteMemory(line)
    }
    override fun onResume() { super.onResume(); resumed = true; Workers.screen = this; playerOpen(); updateGlass(); lookAtPage(); tellUntold.run() } // (playerOpen: a film closed without a result frees the player here) // (two browser screens: the one in front)
    override fun onPause() { resumed = false; pausedAt = android.os.SystemClock.elapsedRealtime(); ui.removeCallbacks(captureLater); captureThumb(); super.onPause() } // the page as it was left
    override fun onStop() { ui.removeCallbacks(updateTask); saveSession(); saveBlocked(); android.webkit.CookieManager.getInstance().flush();
         if (exitClearOn() && !isChangingConfigurations) prefs.edit().putBoolean("clearPending", true).apply(); super.onStop(); if (!isInPictureInPictureMode && (nativeOpen || !videoPlaying)) { web.onPause(); web.pauseTimers() } }
    override fun onStart() { super.onStart(); prefs.edit().putBoolean("clearPending", false).apply(); web.onResume(); web.resumeTimers()
        ui.removeCallbacks(updateTask); ui.postDelayed(updateTask, UpdateCheck.DELAY_MS) }
    /** the daily update check (UpdateCheck.kt), a few seconds after the screen comes to the front; [updateAsking] while its request runs */
    internal val updateTask = Runnable { checkForUpdate() }
    internal var updateAsking = false
    private companion object {
        /** Safe start is done once per process (recreate() after a page crash must not open another new tab). */
        @Volatile var safeStartDone = false
        /** this process (onSaveInstanceState): a saved «film open in the player» counts only in the process that saved it */
        val PROCESS = System.nanoTime()
        const val STATE_PROCESS = "aib.process"; const val STATE_NATIVE_HOST = "aib.nativeHost"; const val STATE_NATIVE_PRIVATE = "aib.nativePrivate"
    }
    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putLong(STATE_PROCESS, PROCESS); outState.putString(STATE_NATIVE_HOST, nativeHost); outState.putBoolean(STATE_NATIVE_PRIVATE, nativePrivate)
    }
    /** This copy finished in onCreate (launcher icon over a task a link started): nothing was set up, so nothing to clear or close. */
    private var steppedAside = false

    override fun onDestroy() { if (steppedAside) { super.onDestroy(); return }; Workers.stop(this); try { unregisterReceiver(saverChanged) } catch (e: Exception) { }; downloadsReceiver?.let { try { unregisterReceiver(it) } catch (e: Exception) { } }; downloadsReceiver = null; frameBridge?.cancel(); if (isFinishing && !isChangingConfigurations && exitClearOn()) try { if (on("clearTabsOnExit")) forgetTabs(); clearExitData() } catch (e: Exception) { notKept("المسح عند الخروج", e) }; for (j in blobJobs.values) j.target?.let { Saver.finish(this, it, false) }; blobJobs.clear(); ui.removeCallbacksAndMessages(null); proxy.end(); try { tabs.destroyAll() } catch (e: Exception) { }; try { wipePrivate() } catch (e: Exception) { }; super.onDestroy() } // (private tabs end with their screen: what their sites stored goes now)
}
