package com.aib.browser

import android.annotation.SuppressLint
import android.app.Activity
import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.ConsoleMessage
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebStorage
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import androidx.webkit.ScriptHandler
import androidx.webkit.WebSettingsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.HostLists
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import com.aib.browser.shield.Stealth
import com.aib.browser.shield.UrlCleaner
import org.json.JSONArray
import org.json.JSONObject
import java.io.FileNotFoundException

private const val ASSET_HOST = StartPage.HOST
private const val FILE_REQ = 41
private const val PLAYER_REQ = 42
/** storage permission for downloads on Android 8-9 (43 is PermissionGate.REQ) */
private const val STORAGE_REQ = 44

class MainActivity : Activity() {
    /** The WebView of the tab on screen (all tabs: [tabs]; every WebView is set up by [setupWebView]). */
    private lateinit var web: WebView
    private lateinit var tabs: TabManager
    private lateinit var tabBtn: TextView
    private lateinit var starBtn: ImageView
    private lateinit var siteBtn: ImageView
    private lateinit var refresher: SwipeRefreshLayout
    private lateinit var content: FrameLayout
    private lateinit var bottomBar: LinearLayout
    private lateinit var column: LinearLayout
    /** Glass look only: the small floating address capsule shown while the bar is tucked away. */
    private var miniBar: TextView? = null
    private var barCollapsed = false
    private var insetBottom = 0
    private lateinit var addressPill: FrameLayout
    private lateinit var addressText: TextView
    private lateinit var lock: ImageView
    /** hosts whose http address we switched to https: if https fails, they get the http page instead */
    private val upgraded = HashSet<String>()
    private val noHttps = HashSet<String>()
    /** the exact https address each page was last upgraded to: only a certificate error on that very page (not on a picture or
     *  script of some page) means the site has no working https */
    private val upgradedUrl = HashMap<WebView, String>()
    private lateinit var urlEdit: EditText
    private lateinit var progress: ProgressBar
    private lateinit var backBtn: ImageView
    private lateinit var fwdBtn: ImageView
    private lateinit var aiBtn: ImageView
    private lateinit var clearBtn: ImageView
    private var customView: View? = null
    private var customCallback: WebChromeClient.CustomViewCallback? = null
    private val scriptHandlers = HashMap<WebView, ScriptHandler>()
    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private val ui = Handler(Looper.getMainLooper())
    private val prefs by lazy { getSharedPreferences("enhance", Context.MODE_PRIVATE) }
    private fun dp(v: Int) = Ui.dp(this, v)
    private fun on(k: String) = prefs.getBoolean(k, defaults[k] == true)

    /* ======================= diagnostics log ======================= */
    private val logLines = ArrayDeque<String>()
    private val timeFmt = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US)
    private fun addLog(line: String) = synchronized(logLines) {
        val last = logLines.lastOrNull()
        if (last != null && last.substringAfter(' ').replace(Regex(" ×\\d+$"), "") == line) {
            val n = Regex(" ×(\\d+)$").find(last)?.groupValues?.get(1)?.toInt() ?: 1
            logLines.removeLast(); logLines.addLast("${timeFmt.format(java.util.Date())} $line ×${n + 1}")
        } else {
            logLines.addLast("${timeFmt.format(java.util.Date())} $line")
            while (logLines.size > 400) logLines.removeFirst()
        }
    }
    private fun logText(): String {
        val wv = WebViewCompat.getCurrentWebViewPackage(this)
        @Suppress("DEPRECATION") val d = (if (android.os.Build.VERSION.SDK_INT >= 30) try { display } catch (e: Exception) { null } else null) ?: windowManager.defaultDisplay
        @Suppress("DEPRECATION") val hdrTypes = if (android.os.Build.VERSION.SDK_INT >= 34) d.mode.supportedHdrTypes else d.hdrCapabilities?.supportedHdrTypes
        val hdr = hdrTypes?.takeIf { it.isNotEmpty() }?.joinToString { when (it) { 1 -> "DolbyVision"; 2 -> "HDR10"; 3 -> "HLG"; 4 -> "HDR10+"; else -> "$it" } } ?: "none"
        val size = if (android.os.Build.VERSION.SDK_INT >= 30) windowManager.maximumWindowMetrics.bounds.let { "${it.width()}x${it.height()}" }
            else @Suppress("DEPRECATION") android.util.DisplayMetrics().also { d.getRealMetrics(it) }.let { "${it.widthPixels}x${it.heightPixels}" }
        val head = "display=$size dpi=${resources.displayMetrics.densityDpi} refresh=${Math.round(d.refreshRate)}Hz hdr=$hdr\n" +
            "AI Browser ${packageManager.getPackageInfo(packageName, 0).versionName} | ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} | Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT}) | WebView ${wv?.versionName}\n" +
            "config=${config()}\nadblock=${if (adblockOn) "on" else "off"} hosts=${adHosts.size} adult=${adultHosts.size} blocked=$blocked popups=$popupsBlocked\n" +
            "tabs=${tabs.list.size} live=${tabs.liveViews().size}/${tabs.limit} sites=${policies.map.size}\nurl=${web.url}\n"
        val pl = synchronized(PlayerActivity.log) { PlayerActivity.log.joinToString("\n") }
        return head + synchronized(logLines) { logLines.joinToString("\n") } + (if (pl.isNotEmpty()) "\n--- native player ---\n$pl" else "")
    }

    /* ======================= settings ======================= */
    private val defaults = mapOf(
        "enabled" to true, "neural" to true, "tone" to true, "images" to true,
        "autoNative" to true, "gestures" to false, "brightness" to false,
        "adblock" to true, "popups" to true, "protect" to true, "adult" to false, "dark" to true, "cookies" to true, "noAutoplay" to true,
        "gpc" to true, "antiFp" to true, "clearOnExit" to false, "dataSaver" to false
    )
    /** search engines: Google keeps the old behaviour; DuckDuckGo and Startpage do not build a profile of your searches */
    private val engineLabels = arrayOf("Google", "DuckDuckGo", "Startpage")
    private val engineSearch = arrayOf("https://www.google.com/search?q=", "https://duckduckgo.com/?q=", "https://www.startpage.com/sp/search?query=")
    private fun engine() = prefs.getInt("engine", 0).coerceIn(0, engineLabels.size - 1)
    private val zooms = intArrayOf(0, 90, 110, 125)
    private val zoomLabels = arrayOf("حسب الجوال", "أصغر", "أكبر", "كبير جداً")
    private fun textZoomNow(): Int = prefs.getInt("textZoom", 0).let { if (it > 0) it else Math.round(resources.configuration.fontScale * 100) }
    private val targets = intArrayOf(0, 720, 1080, 1440, 2160)
    private val targetLabels = arrayOf("تلقائي", "720p", "1080p", "2K", "4K")
    private val denoise = floatArrayOf(0f, 0.2f, 0.35f, 0.6f)
    private val denoiseLabels = arrayOf("بدون", "خفيف", "متوسط", "قوي")

    /** What the in-page engine needs (keys must match engine.js cfg). */
    private fun config(): JSONObject = JSONObject().apply {
        for (k in listOf("enabled", "neural", "tone", "images", "gestures", "autoNative")) put(k, on(k))
        put("target", prefs.getInt("target", 0)); put("denoise", prefs.getFloat("denoise", 0.35f).toDouble())
    }

    /* ======================= blocking: ads, trackers, adult (bundled lists, no network) ======================= */
    @Volatile private var adHosts: Set<String> = emptySet()
    @Volatile private var adultHosts: Set<String> = emptySet()
    @Volatile private var blocked = 0
    /** Ads and trackers blocked since the app was installed (start page): saved when the app goes to the background. */
    private fun blockedTotal(): Long = prefs.getLong("blockedTotal", 0L) + blocked - blockedSaved
    @Volatile private var blockedSaved = 0
    private fun saveBlocked() { val n = blocked; prefs.edit().putLong("blockedTotal", prefs.getLong("blockedTotal", 0L) + n - blockedSaved).apply(); blockedSaved = n }
    /** The logo (assets/brand, shared with the start page) for native views: welcome sheet, start-page cards. */
    private val brandLogo: Bitmap? by lazy { try { assets.open("brand/logo.webp").use { android.graphics.BitmapFactory.decodeStream(it) } } catch (e: Exception) { null } }
    @Volatile private var popupsBlocked = 0
    @Volatile private var adblockOn = true
    @Volatile private var adultOn = false
    private fun loadList(name: String): Set<String> = try { assets.open(name).bufferedReader().useLines(HostLists::hostSet) } catch (e: Exception) { emptySet() }
    /** Open once the adult list is in memory: the first page after a cold start (restored page, link from another app) is
     *  already loading by then and must not slip through an empty list (shouldInterceptRequest waits for it). */
    private val adultReady = java.util.concurrent.CountDownLatch(1)
    private fun loadLists() = Thread {
        // the small adult list first, so that first page waits as little as possible
        try { if (adultOn) { adultHosts = loadList("adulthosts.txt"); addLog("[AIB] adult filter: ${adultHosts.size} hosts") } } finally { adultReady.countDown() }
        // the list updated on the phone (if any) is newer than the one bundled at build time
        adHosts = updatedList.takeIf { it.length() > 0 }?.let { f -> try { f.bufferedReader().useLines(HostLists::hostSet) } catch (e: Exception) { null } }
            ?.takeIf { it.size > 10000 } ?: loadList("adhosts.txt")
        addLog("[AIB] ad blocker: ${adHosts.size} hosts")
        if (System.currentTimeMillis() - prefs.getLong("listsAt", 0) > 7 * 86_400_000L && !metered()) updateLists(false)
    }.start()
    /* ---- list updates: the same public lists the build uses, fetched weekly on Wi-Fi (plain downloads, nothing about you is sent) ---- */
    private val updatedList by lazy { java.io.File(filesDir, "adhosts.txt") }
    private val listSources = listOf(
        "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",                          // ads + trackers (MIT)
        "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/pro-onlydomains.txt", // ads, trackers, pop-unders (GPL-3.0)
        "https://easylist.to/easylist/easyprivacy.txt",                                              // trackers / analytics (EasyPrivacy)
        "https://raw.githubusercontent.com/easylist/listear/master/Liste_AR.txt")                     // Arabic sites (Liste AR)
    @Volatile private var updating = false
    private fun metered() = try { (getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager).isActiveNetworkMetered } catch (e: Exception) { true }
    private fun updateLists(manual: Boolean) {
        if (updating) return
        updating = true
        Thread {
            val set = HashSet<String>(400_000); var ok = 0
            for (src in listSources) try {
                val c = java.net.URL(src).openConnection() as java.net.HttpURLConnection
                c.connectTimeout = 10_000; c.readTimeout = 30_000
                if (c.responseCode == 200) { c.inputStream.bufferedReader().useLines { ls -> ls.forEach { HostLists.parseListLine(it)?.let(set::add) } }; ok++ }
                c.disconnect()
            } catch (e: Exception) { addLog("[AIB] list update failed: ${src.substringAfterLast('/')} $e") }
            // a partial download must never shrink protection: keep the old list unless the new one is complete enough
            val good = HostLists.updateIsComplete(ok, set.size, adHosts.size)
            if (good) try {
                val tmp = java.io.File(filesDir, "adhosts.tmp")
                tmp.bufferedWriter().use { w -> for (d in set) { w.write(d); w.write("\n") } }
                tmp.renameTo(updatedList)
                adHosts = set; prefs.edit().putLong("listsAt", System.currentTimeMillis()).apply()
            } catch (e: Exception) { addLog("[AIB] list save failed: $e") }
            addLog("[AIB] block lists ${if (good) "updated" else "not updated"}: ${set.size} hosts from $ok/${listSources.size} sources")
            updating = false
            if (manual) ui.post { Toast.makeText(this, if (good) "تم تحديث قوائم الحظر: ${set.size} نطاق" else "تعذّر التحديث، القوائم الحالية باقية", Toast.LENGTH_SHORT).show() }
        }.start()
    }
    private fun isAd(host: String?) = HostLists.inList(adHosts, host)
    private fun isAdult(host: String?) = adultOn && HostLists.inList(adultHosts, host)
    @Volatile private var pageHost: String? = null
    /** Host of the page in [w] (any tab; any thread): blocking decisions are made for the page, not for its frames. */
    private fun tabHost(w: WebView): String? = if (::tabs.isInitialized) tabs.hostOf(w) else pageHost

    /* ======================= per-site rules (shield button in the address bar) ======================= */
    @Volatile private var policies = SitePolicies()
    private fun policy(host: String?): SitePolicy = policies.lookup(host)
    private fun adblockFor(host: String?) = policy(host).adblock ?: adblockOn
    private fun popupsFor(host: String?) = policy(host).popups ?: on("popups")
    private fun darkFor(host: String?) = policy(host).dark ?: on("dark")
    private fun enhanceFor(host: String?) = policy(host).enhance ?: on("enabled")
    /** third-party cookies stay allowed unless a site is set to block them: embedded movie players and sign-in need them */
    private fun thirdPartyFor(host: String?) = policy(host).thirdPartyCookies ?: true
    /** Dark mode, third-party cookies and mobile / desktop site for the page about to load in [w] (set on every navigation). */
    private fun applySite(w: WebView, host: String?) {
        if (WebViewFeature.isFeatureSupported(WebViewFeature.ALGORITHMIC_DARKENING)) WebSettingsCompat.setAlgorithmicDarkeningAllowed(w.settings, darkFor(host))
        CookieManager.getInstance().setAcceptThirdPartyCookies(w, thirdPartyFor(host))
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
    private fun toggleDesktop() {
        val url = web.url ?: return
        val host = Uri.parse(url).host ?: return
        val on = policy(host).desktop != true
        setPolicy(host, policy(host).copy(desktop = if (on) true else null))
        snack(if (on) "نسخة سطح المكتب لـ ${host.removePrefix("www.")}" else "عادت نسخة الجوال")
        load(url) // same address again, now with the other identity
    }

    private fun site(host: String?) = HostLists.site(host)
    /** Sign-in pages that must open as a real pop-up window (they talk back to the page that opened them). */
    private val authHosts = setOf("accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com", "login.microsoftonline.com",
        "login.live.com", "github.com", "api.twitter.com", "twitter.com", "x.com", "discord.com", "www.linkedin.com", "accounts.spotify.com")

    /* ======================= native player hand-off ======================= */
    private data class Media(val url: String, val referer: String?, val hls: Boolean)
    private val mediaByView = java.util.concurrent.ConcurrentHashMap<WebView, java.util.concurrent.CopyOnWriteArrayList<Media>>()
    private fun mediaOf(w: WebView) = mediaByView.getOrPut(w) { java.util.concurrent.CopyOnWriteArrayList() }
    /** videos the page on screen loaded (each tab keeps its own) */
    private val media get() = mediaOf(web)
    private val mediaExt = Regex("\\.(mp4|m4v|webm|mkv|mov)$", RegexOption.IGNORE_CASE)
    @Volatile private var videoPlaying = false
    @Volatile private var sessPos = 0.0; @Volatile private var sessPage: String? = null; @Volatile private var pageUrl: String? = null
    private var pendingSeek: Pair<String, Double>? = null
    @Volatile private var videoAspect = android.util.Rational(16, 9)
    /** subtitle files the page loaded (.vtt / .srt): handed to the native player */
    private val subsByView = java.util.concurrent.ConcurrentHashMap<WebView, java.util.concurrent.CopyOnWriteArrayList<String>>()
    private fun subsOf(w: WebView) = subsByView.getOrPut(w) { java.util.concurrent.CopyOnWriteArrayList() }
    private val subs get() = subsOf(web)
    private val subExt = Regex("\\.(vtt|webvtt|srt)$", RegexOption.IGNORE_CASE)
    private val subSegment = Regex("(?i)(seg|segment|chunk|frag)[^/]*$|[_-]\\d{1,5}\\.(vtt|webvtt)$") // pieces of an HLS subtitle stream, not whole files
    private fun noteMedia(view: WebView, req: WebResourceRequest) {
        val media = mediaOf(view); val subs = subsOf(view)
        val u = req.url; val path = u.path ?: ""
        if (subExt.containsMatchIn(path)) {
            val s = u.toString()
            if (!subSegment.containsMatchIn(path) && s !in subs) { subs.add(s); while (subs.size > 8) subs.removeAt(0) }
            return
        }
        val hls = path.endsWith(".m3u8", true) || path.endsWith(".m3u", true)
        if (!hls && !mediaExt.containsMatchIn(path)) return
        val s = u.toString()
        if (media.none { it.url == s }) { media.add(Media(s, req.requestHeaders["Referer"], hls)); while (media.size > 30) media.removeAt(0) }
    }
    /** sites where the native player could not play the video: they stay in the page player for this session */
    private val noNative = java.util.Collections.synchronizedSet(HashSet<String?>())
    private var nativeHost: String? = null
    @Volatile private var nativeOpen = false // also read on the JavaScript bridge thread
    /** on screen and in front (onResume .. onPause): bridge calls that act on the phone are ignored otherwise */
    @Volatile private var resumed = false
    @Volatile private var lastNativeAt = 0L
    /** The page's bridge may open the native player only while the browser is in front (Android may drop a start from the
     *  background, and nativeOpen would stay set), never on top of itself and at most once every 2 s. */
    private fun nativeAllowed(): Boolean {
        val now = android.os.SystemClock.uptimeMillis()
        if (!resumed || nativeOpen || picking || now - lastNativeAt < 2000) return false
        lastNativeAt = now; return true
    }
    /** fetches candidate playlists (StreamPick) off the UI thread */
    private val pickIo = java.util.concurrent.Executors.newFixedThreadPool(4)
    @Volatile private var picking = false
    /**
     * @param durSec the page video's duration (0 = unknown). With a blob: source the page's stream is one of the playlists it
     *   loaded; movie sites load a trailer first, so the film is the playlist whose length matches the video (StreamPick).
     */
    private fun openNative(src: String, posSec: Double, durSec: Double = 0.0) {
        if (picking) return
        val direct = if (src.startsWith("http")) Media(src, web.url, src.contains(".m3u8", true)) else null
        val hls = media.filter { it.hls }
        if (direct != null || hls.size <= 1) { launchNative(direct ?: hls.firstOrNull() ?: media.lastOrNull(), src, posSec); return }
        picking = true
        val ua = web.settings.userAgentString; val page = web.url ?: ""
        val cands = hls.takeLast(8)
        Thread {
            val m = try {
                val futures: List<java.util.concurrent.Future<StreamPick.Candidate>> = cands.map { c -> pickIo.submit(java.util.concurrent.Callable { describe(c, ua, page) }) }
                val described = futures.mapIndexed { k, f ->
                    try { f.get(6L, java.util.concurrent.TimeUnit.SECONDS) } catch (e: Exception) { StreamPick.Candidate(cands[k].url, false, -1.0) }
                }
                val pick = StreamPick.choose(described, durSec)
                val note = ("[AIB] native player: ${described.size} playlists, video ${durSec.toInt()}s -> " +
                    described.joinToString { "${if (it.master) "M" else "V"}${it.durationSec.toInt()}s" + if (it == pick) "*" else "" })
                ui.post { addLog(note) }
                cands.firstOrNull { it.url == pick?.url }
            } catch (e: Exception) { null }
            ui.post { picking = false; launchNative(m ?: hls.last(), src, posSec) }
        }.start()
    }
    /** one candidate's kind and length (a master: the length of its first variant); -1 = could not read */
    private fun describe(c: Media, ua: String, page: String): StreamPick.Candidate {
        val p = fetchPlaylist(c.url, c.referer ?: page, ua)?.let { StreamPick.parse(it, c.url) } ?: return StreamPick.Candidate(c.url, false, -1.0)
        if (!p.master) return StreamPick.Candidate(c.url, false, if (p.live) -1.0 else p.durationSec)
        val v = p.firstVariant?.let { u -> fetchPlaylist(u, c.referer ?: page, ua)?.let { StreamPick.parse(it, u) } }
        return StreamPick.Candidate(c.url, true, if (v == null || v.master || v.live) -1.0 else v.durationSec)
    }
    private fun fetchPlaylist(url: String, referer: String, ua: String): String? = try {
        val c = java.net.URL(url).openConnection() as java.net.HttpURLConnection
        c.connectTimeout = 3000; c.readTimeout = 3000
        c.setRequestProperty("User-Agent", ua); c.setRequestProperty("Referer", referer)
        CookieManager.getInstance().getCookie(url)?.let { c.setRequestProperty("Cookie", it) }
        try {
            if (c.responseCode !in 200..299) null
            else c.inputStream.use { inp -> // playlists are text; 4 MB cap (readNBytes needs API 33)
                val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(16384)
                while (out.size() < (4 shl 20)) { val n = inp.read(buf); if (n < 0) break; out.write(buf, 0, n) }
                out.toString("UTF-8")
            }
        } finally { c.disconnect() }
    } catch (e: Exception) { null }
    private fun launchNative(m: Media?, src: String, posSec: Double) {
        if (m == null) {
            addLog("[AIB] native player: no video address found (src=${src.take(40)}, seen=${media.size})")
            snack("لم أجد رابط الفيديو الحقيقي (قد يكون محمياً)"); return
        }
        val page = pageUrl ?: web.url ?: "" // the address the page player saves «أكمل المشاهدة» under (Bridge.position)
        val saved = Resume.position(this, page)
        val pos = if (posSec < 5 && saved > 0) saved else (posSec * 1000).toLong()
        addLog("[AIB] native player: ${if (m.hls) "HLS" else "file"} ${m.url.take(120)} from ${pos / 1000}s")
        nativeHost = pageHost; nativeOpen = true
        startActivityForResult(Intent(this, PlayerActivity::class.java)
            .putStringArrayListExtra("subs", ArrayList(subs))
            .putExtra("url", m.url).putExtra("hls", m.hls).putExtra("referer", m.referer ?: page)
            .putExtra("ua", web.settings.userAgentString).putExtra("cookie", CookieManager.getInstance().getCookie(m.url) ?: "")
            .putExtra("pos", pos).putExtra("title", web.title ?: "").putExtra("page", page)
            .putExtra(PlayerActivity.EXTRA_DATA_SAVER, on("dataSaver") && MediaGlue.realtime360(this)), PLAYER_REQ)
    }

    /**
     * Small bridge for the in-page player controls. Every frame of every site (ads in iframes too) can call it, so each method
     * is harmless if a page calls it, and limited to what the engine needs.
     */
    inner class Bridge(private val owner: WebView) {
        /** pages in background tabs cannot open the player, keep the screen on or enter PiP */
        private fun front() = owner === web
        @android.webkit.JavascriptInterface fun openNative(src: String, pos: Double, dur: Double) {
            if (front() && nativeAllowed()) ui.post { if (front()) this@MainActivity.openNative(src, pos, dur) }
        }
        /** auto mode: only switches when a real video address is known; otherwise the page keeps playing */
        @android.webkit.JavascriptInterface fun autoNative(src: String, pos: Double, dur: Double): Boolean {
            if (!front() || !on("autoNative") || pageHost in noNative) return false
            if (!src.startsWith("http") && media.isEmpty()) return false
            if (!nativeAllowed()) return false
            ui.post { this@MainActivity.openNative(src, pos, dur) }
            return true
        }
        /** true when openNative would find a real address for this video (an http source, or a stream the page loaded) */
        @android.webkit.JavascriptInterface fun canNative(src: String): Boolean = src.startsWith("http") || mediaOf(owner).isNotEmpty()
        /** page engine: WebView has (or lacks) a WebGPU adapter -> device profile */
        @android.webkit.JavascriptInterface fun webgpu(ok: Boolean) { MediaGlue.webGpu(this@MainActivity, ok) }
        @android.webkit.JavascriptInterface fun playing(playing: Boolean, w: Int, h: Int) {
            if (!front()) return
            videoPlaying = playing
            if (w > 0 && h > 0) { val r = w.toDouble() / h; videoAspect = if (r > 2.39) android.util.Rational(239, 100) else if (r < 0.42) android.util.Rational(42, 100) else android.util.Rational(w, h) }
            ui.post { keepScreenOn(playing); updatePipParams(); if (playing) setBarCollapsed(true) } // the bar steps aside for the film
        }
        /** brightness / volume belong to the swipe gestures of the extra player tools: nothing happens unless those are on, a
         *  film plays in the tab on screen and the browser is in front; one call moves at most [MAX_STEP] */
        private fun gestureOk() = resumed && front() && videoPlaying && on("gestures")
        private val MAX_STEP = 0.2f
        @android.webkit.JavascriptInterface fun brightness(delta: Float): Float {
            val lp = window.attributes
            val cur = if (lp.screenBrightness < 0) try { android.provider.Settings.System.getInt(contentResolver, android.provider.Settings.System.SCREEN_BRIGHTNESS) / 255f } catch (e: Exception) { 0.5f } else lp.screenBrightness
            if (!gestureOk() || delta.isNaN()) return cur
            val v = (cur + delta.coerceIn(-MAX_STEP, MAX_STEP)).coerceIn(0.02f, 1f)
            ui.post { window.attributes = window.attributes.also { it.screenBrightness = v } }
            return v
        }
        @android.webkit.JavascriptInterface fun volume(delta: Float): Float {
            val am = getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
            val max = am.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC)
            val cur = am.getStreamVolume(android.media.AudioManager.STREAM_MUSIC)
            if (max <= 0) return 0f
            if (!gestureOk() || delta.isNaN()) return cur.toFloat() / max
            val next = (cur + Math.round(delta.coerceIn(-MAX_STEP, MAX_STEP) * max)).coerceIn(0, max)
            if (next != cur) am.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, next, 0)
            return next.toFloat() / max
        }
        @android.webkit.JavascriptInterface fun pip() { ui.post { if (front()) enterPip() } }
        @android.webkit.JavascriptInterface fun pullOk(ok: Boolean) { pullOk = ok }
        /* blob: downloads (saveBlob): only with the one-time key the app gave the page for a download the person started */
        @android.webkit.JavascriptInterface fun blobStart(key: String, size: Double, type: String) {
            val j = blobJobs[key] ?: return
            if (size > 2e9) { blobJobs.remove(key); ui.post { downloadFailed(java.io.IOException("file over 2 GB")) }; return }
            val mime = type.ifBlank { j.mime }
            try { j.target = Saver.create(this@MainActivity, Saver.nameFor(j.name, mime), mime) } catch (e: Exception) { blobJobs.remove(key); ui.post { downloadFailed(e) } }
        }
        @android.webkit.JavascriptInterface fun blobChunk(key: String, b64: String) {
            val j = blobJobs[key] ?: return; val tg = j.target ?: return
            try { val b = android.util.Base64.decode(b64, android.util.Base64.DEFAULT); tg.out.write(b); j.bytes += b.size }
            catch (e: Exception) { blobJobs.remove(key); Saver.finish(this@MainActivity, tg, false); ui.post { downloadFailed(e) } }
        }
        @android.webkit.JavascriptInterface fun blobEnd(key: String, ok: Boolean) {
            val j = blobJobs.remove(key) ?: return; val tg = j.target
            if (tg == null || !ok) { tg?.let { Saver.finish(this@MainActivity, it, false) }; ui.post { downloadFailed(null) }; return }
            val uri = Saver.finish(this@MainActivity, tg, true)
            ui.post { saved(tg, uri) }
        }
        /** navigator.share() for sites (WebView has none): the phone's share sheet, where the person picks or cancels. */
        @android.webkit.JavascriptInterface fun share(title: String, text: String, url: String) {
            val now = android.os.SystemClock.uptimeMillis()
            if (!front() || now - lastShare < 2_000) return // one sheet at a time; background tabs cannot pop it up
            lastShare = now
            ui.post { shareText(title, listOf(text, url).filter { it.isNotBlank() }.joinToString("\n")) }
        }
        /**
         * Position of the film playing in the tab on screen (any frame, every 1.5 s; its end from the 'ended' event): restores
         * the session after Android closed the app, and fills «أكمل المشاهدة» for films watched in the site's own player too,
         * under the page's current address (pushState sites change it without a new page). Every frame reports here, so the
         * longest video of the page is the film: a shorter ad or widget clip cannot overwrite or end it. The last 20 s clear
         * both: reopening must not jump to the credits.
         */
        @android.webkit.JavascriptInterface fun position(t: Double, dur: Double) {
            if (!front()) return
            val page = pageUrl?.takeIf { it.startsWith("http") } ?: return
            if (!t.isFinite() || !dur.isFinite() || dur <= 0) return // live streams
            if (page != trackPage) { trackPage = page; trackDur = 0.0 }
            if (dur < trackDur - 1) return
            trackDur = Math.max(trackDur, dur)
            if (dur - t <= 20) { // finished
                if (sessPage == page) { sessPos = 0.0; sessPage = null }
                if (dur >= 300) Resume.remove(this@MainActivity, page) // entries exist only for films of 5 min or more (Resume.save)
                return
            }
            if (t > 5) { sessPos = t; sessPage = page }
            // players report from second 0: below 30 s Resume.save would delete the saved spot before the seek to it lands
            if (t < 30) return
            val now = android.os.SystemClock.elapsedRealtime()
            if (page == lastResumePage && now - lastResumeAt < 10_000) return
            lastResumeAt = now; lastResumePage = page
            Resume.save(this@MainActivity, page, pageTitle, (t * 1000).toLong(), (dur * 1000).toLong())
        }
    }
    /** title of the page on screen (the bridge thread must not touch the WebView) */
    @Volatile private var pageTitle = ""
    /** the film of [trackPage]: the longest video reported there */
    @Volatile private var trackPage: String? = null; @Volatile private var trackDur = 0.0
    /** «أكمل المشاهدة» from the site's own player: saved at most every 10 s */
    @Volatile private var lastResumePage: String? = null; @Volatile private var lastResumeAt = 0L

    @Volatile private var lastShare = 0L
    private fun shareText(subject: String, text: String) {
        try { startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, subject).putExtra(Intent.EXTRA_TEXT, text), "مشاركة")) }
        catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, "مشاركة", ActionLog.describe(e)) }
    }

    /** The screen must not go dark while a video plays (the phone's sleep timer ignores web video). */
    private fun keepScreenOn(keep: Boolean) {
        if (keep) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    /* ======================= picture in picture ======================= */
    private fun pipParams(): android.app.PictureInPictureParams {
        val b = android.app.PictureInPictureParams.Builder().setAspectRatio(videoAspect)
        if (android.os.Build.VERSION.SDK_INT >= 31) b.setAutoEnterEnabled(videoPlaying).setSeamlessResizeEnabled(true)
        return b.build()
    }
    private fun updatePipParams() { try { setPictureInPictureParams(pipParams()) } catch (e: Exception) { } }
    private fun enterPip() { if (videoPlaying) try { enterPictureInPictureMode(pipParams()) } catch (e: Exception) { addLog("[AIB] PiP failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "صورة داخل صورة", ActionLog.describe(e)) } }
    override fun onUserLeaveHint() { super.onUserLeaveHint(); if (android.os.Build.VERSION.SDK_INT < 31 && videoPlaying) enterPip() }
    override fun onPictureInPictureModeChanged(inPip: Boolean, newConfig: android.content.res.Configuration) {
        super.onPictureInPictureModeChanged(inPip, newConfig)
        bottomBar.visibility = if (inPip || barCollapsed) View.GONE else View.VISIBLE
        miniBar?.visibility = if (!inPip && barCollapsed) View.VISIBLE else View.GONE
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
    private fun load(url: String, w: WebView = web, upgrade: Boolean = true) {
        var u = url
        upgradedUrl.remove(w)
        if (on("protect") && (u.startsWith("http://") || u.startsWith("https://"))) {
            val p = Uri.parse(u); var c = UrlCleaner.cleanUrl(p) ?: p
            val host = c.host
            if (upgrade && c.scheme == "http" && host != null && host !in noHttps) { upgraded.add(host); c = c.buildUpon().scheme("https").build(); upgradedUrl[w] = c.toString() }
            if (c !== p) u = c.toString() // unchanged addresses load exactly as given
        }
        applySite(w, Uri.parse(u).host); if (w === web) mainTarget = u; w.loadUrl(u, privacyHeaders())
    }

    /* ======================= error pages ======================= */
    /** The page on screen that failed (its error page is shown under its address), or null. */
    private var errorPageFor: String? = null
    private var errorLoading = false
    /** The address the tab on screen is going to (for telling a page's certificate error from a picture's). */
    @Volatile private var mainTarget: String? = null
    private fun online() = try { (getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager).activeNetwork != null } catch (e: Exception) { true }
    /** A site's page (not the start page, not an error page): what bookmarks, saving, printing and site settings act on. */
    private fun isWebPage(url: String?) = url != null && (url.startsWith("https://") || url.startsWith("http://")) && !StartPage.isStart(url) && url != errorPageFor
    private fun showErrorPage(w: WebView, url: String, html: String) { errorLoading = true; w.loadDataWithBaseURL(url, html, "text/html", "utf-8", url) }
    /** Reload button / pull to refresh: an error page tries its address again (WebView's reload would only redraw the error). */
    private fun reloadPage() { val e = errorPageFor; if (e != null && web.url == e) { errorPageFor = null; load(e) } else web.reload() }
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
    private fun clearSiteData(then: (() -> Unit)? = null) {
        WebStorage.getInstance().deleteAllData()
        web.clearCache(true); web.clearFormData()
        CookieManager.getInstance().removeAllCookies { CookieManager.getInstance().flush(); then?.invoke() }
    }

    /* ======================= in-page engine ======================= */
    private fun asset(path: String): String = assets.open(path).bufferedReader().use { it.readText() }
    private val cookieJs by lazy { asset("cookies.js") }
    private val bundle by lazy { asset("ort/ort.webgpu.min.js") + "\n;" + asset("engine.js") }
    /** Engine + ONNX Runtime injected at document start into EVERY frame (also embedded players in iframes). */
    private fun registerScript() { for (w in liveViews()) registerScript(w) }
    private fun registerScript(w: WebView) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return
        scriptHandlers.remove(w)?.remove()
        val extra = "\n;if(__aibOn('ck',${on("cookies")})){\n" + cookieJs + "\n}\n;" + PULL_JS + "\n;" + privacyJs() + "\n;" + SHARE_JS
        scriptHandlers[w] = WebViewCompat.addDocumentStartJavaScript(w, siteJs() + "\nwindow.__minCfg0=${config()};__minCfg0.enabled=__aibOn('en',__minCfg0.enabled);\n$bundle$extra", setOf("*"))
    }
    /**
     * Defines __aibOn(key, global) for the rest of the script: the switch set for the site of the TOP page (frames such as
     * embedded players follow the page they are in, via location.ancestorOrigins), with subdomain fallback, else the global setting.
     */
    private fun siteJs() = "(function(){var S=${policies.jsMap()},h=location.hostname;try{var a=location.ancestorOrigins;if(a&&a.length)h=new URL(a[a.length-1]).hostname}catch(e){}" +
        "var p={};h=(h||'').toLowerCase();for(var d=h;d;){if(S[d]){p=S[d];break}var i=d.indexOf('.');if(i<0||d.indexOf('.',i+1)<0)break;d=d.substring(i+1)}" +
        "window.__aibOn=function(k,g){var v=p[k];return v===undefined?g:v===1}})();"
    private fun liveViews(): List<WebView> = if (::tabs.isInitialized) tabs.liveViews() else if (::web.isInitialized) listOf(web) else emptyList()
    /** config() with the enhancement switch of the site of [host] */
    private fun configFor(host: String?): JSONObject = config().put("enabled", enhanceFor(host))
    /** Tells the app on every touch whether the touched content is scrolled to its top (inner scroll areas too), so pull-to-refresh never fires mid-page. */
    private val PULL_JS = """(function(){if(window.__aibPull)return;window.__aibPull=1;addEventListener('touchstart',function(e){var n=window.AIBNative;if(!n||!n.pullOk)return;var ok=(document.scrollingElement||document.documentElement).scrollTop<=0;for(var el=e.target;ok&&el&&el.nodeType===1;el=el.parentElement){if(el.scrollTop>0)ok=false}try{n.pullOk(ok)}catch(x){}},{passive:true,capture:true});window.__aibResume=function(t,play,fresh){var vs=[].slice.call(document.querySelectorAll('video')).filter(function(v){return v.duration>0});vs.sort(function(a,b){return b.duration-a.duration});var v=vs[0];if(v){if(t>1&&!(fresh&&v.currentTime>2))v.currentTime=t;if(play)v.play().catch(function(){})}for(var i=0;i<frames.length;i++)try{frames[i].postMessage({__aibResume:[t,play,fresh]},'*')}catch(x){}};addEventListener('message',function(e){if(e.data&&e.data.__aibResume&&e.source===parent)window.__aibResume(e.data.__aibResume[0],e.data.__aibResume[1],e.data.__aibResume[2])})})();"""
    @Volatile private var pullOk = true
    /**
     * navigator.share() (WebView has none, so "share" buttons on sites did nothing): only after a tap in the page, through the
     * phone's share sheet where the person picks or cancels. Files are not shared (canShare says so).
     */
    private val SHARE_JS = """(function(){try{if(navigator.share||window.top!==window||!window.AIBNative)return;var N=window.AIBNative;navigator.share=function(d){d=d||{};var a=navigator.userActivation;if(a&&!a.isActive)return Promise.reject(new DOMException('Must be handling a user gesture','NotAllowedError'));if(d.files&&d.files.length)return Promise.reject(new DOMException('Files are not supported','NotAllowedError'));var u='';try{u=d.url?new URL(d.url,location.href).href:''}catch(e){return Promise.reject(new TypeError('Invalid URL'))}N.share(String(d.title||''),String(d.text||''),u);return Promise.resolve()};navigator.canShare=function(d){return !!d&&!(d.files&&d.files.length)&&(d.url!==undefined||d.text!==undefined||d.title!==undefined)}}catch(e){}})();"""
    private fun applyConfig() {
        registerScript()
        for (w in liveViews()) w.evaluateJavascript("window.__minEnhanceSet&&window.__minEnhanceSet(${configFor(tabHost(w))})", null)
    }
    private fun injectFallback(w: WebView = web) { // main frame only, used if document-start scripts are unsupported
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
        MediaGlue.init(this) // device profile (re-measured after an app / system update), NPU pack list
        adblockOn = on("adblock"); adultOn = on("adult")
        if (android.os.Build.VERSION.SDK_INT >= 33)
            onBackInvokedDispatcher.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                onBack()
            }

        content = FrameLayout(this).apply { setBackgroundColor(Ui.BG) }
        column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        policies = SitePolicyStore.load(this)
        // tabs: the one on screen gets its WebView now, the others sleep until picked (first start after the update: the old page is tab 1)
        tabs = TabManager(java.io.File(filesDir, "tabs"), java.io.File(filesDir, "tabs.json"), ::newWebView, ::disposeWebView, ::addLog)
        tabs.limit = liveTabLimit()
        tabs.load(prefs.getString("sessUrl", null))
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
        content.addView(column, FrameLayout.LayoutParams(-1, -1))
        bottomBar = buildBottomBar()
        attachBar()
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
            when {
                restore != null -> go(restore) // renderer crash: reload that page (crash-loop guard picks the start page)
                link != null -> openLinkAtStart(link)
                safe -> openLinkAtStart(StartPage.URL)
                !restoreSession() -> go(StartPage.URL)
            }
        }
        // "clear on exit": the app was left (Home, swiped from recents, or killed) without a clean exit, so clear now, before any page loads
        if (prefs.getBoolean("clearPending", false) && on("clearOnExit")) {
            prefs.edit().putBoolean("clearPending", false).apply()
            try { clearSiteData { ui.post { start() } } } catch (e: Exception) { start() }
        } else { prefs.edit().putBoolean("clearPending", false).apply(); start() }
        // CI / adb: am start -n com.aib.browser/.MainActivity --ez aib_selftest true
        val selfTest = intent?.getBooleanExtra("aib_selftest", false) == true
        if (selfTest) openSelfTest()
        // adb: am start -n com.aib.browser/.MainActivity --es aib_framebridge <url>  (frame bridge measurement, logcat tag AIBFrameBridge)
        val bridge = intent?.getStringExtra(FrameBridgeProbe.EXTRA)?.also { startFrameBridge(it) }
        if (!selfTest && bridge == null) ui.postDelayed({ if (!isFinishing) startNotices(safe, restore != null) }, 700)
    }

    /**
     * Once the first page is on its way: the welcome sheet on the very first start, otherwise a short note when the last run
     * ended badly (crash, freeze, crash loop, page engine died), with «التفاصيل» opening the problems log.
     */
    private fun startNotices(safe: Boolean, pageRestarted: Boolean) {
        val seen = prefs.getLong("crashSeen", 0L)
        val severe = ActionLog.severeSince(seen)
        prefs.edit().putLong("crashSeen", System.currentTimeMillis()).apply()
        when {
            !prefs.getBoolean("welcomed", false) -> showWelcome()
            safe -> snack("أُغلق المتصفح مرتين بعد فتحه مباشرة، ففتحته بصفحة جديدة. صفحتك السابقة باقية في علامات التبويب.", "التفاصيل") { showProblems() }
            pageRestarted -> snack("توقفت الصفحة عن العمل فأعدت فتحها", "التفاصيل") { showProblems() }
            seen > 0 && severe.isNotEmpty() -> snack(
                if (severe.last().kind == ActionLog.Kind.FREEZE) "علِق المتصفح في المرة السابقة، وسُجّل السبب" else "أُغلق المتصفح بشكل غير متوقع في المرة السابقة، وسُجّل السبب",
                "التفاصيل") { showProblems() }
        }
    }

    /** First start: what the browser does, in four lines, and where everything is. */
    private fun showWelcome() {
        prefs.edit().putBoolean("welcomed", true).apply()
        Ui.sheet(this, "") { col, dlg ->
            col.addView(ImageView(this).apply { setImageBitmap(brandLogo); scaleType = ImageView.ScaleType.FIT_CENTER; contentDescription = "شعار AI Browser" },
                LinearLayout.LayoutParams(dp(84), dp(84)).apply { gravity = Gravity.CENTER_HORIZONTAL })
            col.addView(Ui.text(this, "أهلاً بك في AI Browser", 24f, bold = true).apply { gravity = Gravity.CENTER; setPadding(0, dp(12), 0, dp(4)) }, LinearLayout.LayoutParams(-1, -2))
            col.addView(Ui.text(this, "متصفح خفيف يحمي خصوصيتك ويحسّن الفيديو على جوالك.", 15f, Ui.SECONDARY).apply { gravity = Gravity.CENTER; setPadding(dp(12), 0, dp(12), dp(16)) }, LinearLayout.LayoutParams(-1, -2))
            fun feature(icon: Int, tint: Int, title: String, body: String) {
                val r = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPaddingRelative(dp(4), dp(10), dp(4), dp(10)) }
                r.addView(FrameLayout(this).apply { background = Ui.round(this@MainActivity, Ui.CARD, 14); addView(Ui.icon(this@MainActivity, icon, tint), FrameLayout.LayoutParams(-1, -1)) },
                    LinearLayout.LayoutParams(dp(44), dp(44)).apply { marginEnd = dp(14) })
                val t = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
                t.addView(Ui.text(this, title, 16f, bold = true).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
                t.addView(Ui.text(this, body, 13f, Ui.SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
                r.addView(t, LinearLayout.LayoutParams(0, -2, 1f))
                col.addView(r, LinearLayout.LayoutParams(-1, -2))
            }
            feature(R.drawable.ic_sparkle, Ui.AI, "فيديو أوضح بالذكاء الاصطناعي", "يرفع دقة الأفلام والصور على معالج جوالك، دون رفعها لأي خادم.")
            feature(R.drawable.ic_shield, Ui.BLUE, "بدون إعلانات ولا متتبعات", "يحظر الإعلانات والنوافذ المنبثقة والتحويلات على جهازك.")
            feature(R.drawable.ic_lock, Ui.LINK, "خصوصيتك لك", "لا إحصاءات ولا تقارير ولا معرّف. السجل والصور المصغّرة على جوالك فقط.")
            feature(R.drawable.ic_play, Ui.LABEL, "أكمل من حيث توقفت", "علامات التبويب والأفلام تعود كما تركتها، حتى لو أغلق Android التطبيق.")
            col.addView(Ui.text(this, "كل الأدوات في زر ✨ أسفل الشاشة، والضغط عليه مطوّلاً يفتح الإعدادات.", 13f, Ui.SECONDARY).apply { gravity = Gravity.CENTER; setPadding(dp(12), dp(14), dp(12), dp(14)) }, LinearLayout.LayoutParams(-1, -2))
            col.addView(Ui.text(this, "ابدأ التصفح", 17f, bold = true).apply {
                gravity = Gravity.CENTER; isClickable = true; contentDescription = "ابدأ التصفح"
                background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE),
                    android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND).apply { cornerRadius = dp(26).toFloat() }, null)
                setOnClickListener { dlg.dismiss() }
                Ui.liquidPress(this)
            }, LinearLayout.LayoutParams(-1, dp(52)))
        }.show()
    }

    /** Settings > عام > «قياس جسر الإطارات (تجريبي)»: measurement only (phase 3 step A), see FrameBridgeProbe. */
    private var frameBridge: FrameBridgeProbe? = null
    private fun startFrameBridge(url: String?) {
        if (url == null && !videoPlaying) { snack("شغّل فيديو أولاً"); return }
        frameBridge?.cancel(); frameBridge = FrameBridgeProbe(this, web, ::addLog) { load(it) }.also { it.start(url) }
    }

    /* ======================= tabs ======================= */
    private lateinit var pages: FrameLayout
    private var tabsSheet: Ui.Sheet? = null
    /** Live pages allowed at once, by the phone's memory (the rest sleep as saved state). */
    private fun liveTabLimit(): Int {
        val am = getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager
        val mi = android.app.ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
        return TabList.liveLimit(mi.totalMem, am.isLowRamDevice)
    }
    private fun newWebView(): WebView = WebView(this).apply { setBackgroundColor(Ui.BG) }.also { setupWebView(it); registerScript(it) }
    private fun disposeWebView(w: WebView) {
        scriptHandlers.remove(w)?.let { try { it.remove() } catch (e: Exception) { } }
        mediaByView.remove(w); subsByView.remove(w); upgradedUrl.remove(w)
        (w.parent as? ViewGroup)?.removeView(w)
        try { w.stopLoading(); w.destroy() } catch (e: Exception) { }
    }
    /** A link tapped in another app while the browser runs (through LinkActivity): it opens in a new tab, as at start. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent); setIntent(intent)
        val link = intent.dataString?.takeIf { intent.action == Intent.ACTION_VIEW && (it.startsWith("http://") || it.startsWith("https://")) } ?: return
        newTab(link) // back on its first page has nothing to step back to: the browser goes to the background and that app shows again
    }
    /** A link from another app opens in a new tab; the tabs that were open stay (the old page sleeps, nothing extra loads). */
    private fun openLinkAtStart(url: String) {
        val old = tabs.list.cur()!!
        if (tabs.list.size == 1 && old.url.isEmpty() && !sessFile.exists()) { go(url); return } // very first start
        tabs.adoptState(old.id, sessFile)
        val t = tabs.list.add(url, select = false)
        tabs.list.select(t.id)
        showTab(t)
        tabs.discardView(old.id) // its empty WebView goes; the tab keeps the saved page
        go(url); tabs.persist()
    }
    /** Puts tab [t] on screen. Returns true when it has nothing saved, so its address must be loaded. */
    private fun showTab(t: TabInfo): Boolean {
        val old = web
        val (w, restored) = tabs.open(t)
        hideFind()
        if (w !== old) {
            if (customView != null) exitFullscreen()
            old.onPause()
            pages.removeView(old)
            (w.parent as? ViewGroup)?.removeView(w)
            pages.addView(w, FrameLayout.LayoutParams(-1, -1))
            web = w
            w.onResume()
        }
        val host = Uri.parse(w.url ?: t.url).host
        pageHost = host; tabs.setHost(w, host); pageUrl = w.url; pageTitle = w.title ?: ""
        videoPlaying = false; keepScreenOn(false); updatePipParams()
        progress.visibility = View.GONE; refresher.isRefreshing = false
        if (urlEdit.visibility == View.VISIBLE) endEdit() else showAddress(w.url ?: t.url)
        setBarCollapsed(false); updateTabButton()
        return !restored
    }
    private fun switchTab(id: Long) {
        val t = tabs.list.byId(id) ?: return
        if (t.id != tabs.list.cur()?.id || !tabs.isLive(id)) {
            captureThumb() // the page being left keeps its current picture in the switcher
            tabs.list.select(id)
            if (showTab(t)) go(t.url.ifEmpty { StartPage.URL })
            tabs.enforceLimit()
        }
        tabs.persist()
    }
    /** New tab with [url] (null = start page). In the background it only sleeps until picked: nothing loads until then. */
    private fun newTab(url: String?, select: Boolean = true) {
        val t = tabs.list.add(url ?: "", select = false)
        if (select) switchTab(t.id)
        else { tabs.persist(); updateTabButton(); snack("فُتح في علامة تبويب في الخلفية", "عرض") { switchTab(t.id) } }
    }
    private fun closeTab(id: Long) {
        val gone = tabs.list.byId(id)?.copy()
        if (tabs.list.cur()?.id == id) {
            val i = tabs.list.indexOf(id)
            // the next tab takes its place (the one before if it was the last); closing the only tab leaves a new start page
            val next = tabs.list.tabs.getOrNull(i + 1) ?: tabs.list.tabs.getOrNull(i - 1) ?: tabs.list.add("", select = false)
            switchTab(next.id)
        }
        tabs.close(id); tabs.persist(); updateTabButton()
        // «تراجع» brings the page back (its address; the tab's back history went with it)
        if (gone != null && gone.url.isNotEmpty() && !StartPage.isStart(gone.url))
            snack("أُغلقت: ${gone.title.ifBlank { Uri.parse(gone.url).host ?: gone.url }}", "تراجع", over = tabsSheet?.dialog) {
                tabs.list.add(gone.url, gone.title, select = false); tabs.persist(); updateTabButton(); tabsSheet?.takeIf { it.dialog.isShowing }?.refresh()
            }
    }
    private fun closeAllTabs() {
        val keep = tabs.list.add("", select = false)
        switchTab(keep.id)
        for (t in tabs.list.tabs.toList()) if (t.id != keep.id) tabs.close(t.id)
        tabs.persist(); updateTabButton()
    }
    private fun updateTabButton() {
        if (!::tabBtn.isInitialized) return
        val n = tabs.list.size
        tabBtn.text = if (n > 99) "∞" else "$n"
        (tabBtn.parent as? View)?.contentDescription = "علامات التبويب: $n"
    }
    private fun showTabs() {
        captureThumb()
        var sheet: Ui.Sheet? = null
        sheet = BrowseSheets.tabs(this, { tabs.list.tabs.toList() }, { tabs.list.cur()?.id }, card = { t, cur, dismiss ->
            val fresh = t.url.isEmpty() || StartPage.isStart(t.url)
            val host = if (fresh) "" else Uri.parse(t.url).host?.removePrefix("www.") ?: ""
            pageCard(t.url.ifEmpty { StartPage.URL }, if (fresh) "صفحة جديدة" else t.title.ifBlank { host }, host.ifEmpty { "صفحة جديدة" }, histGen,
                onOpen = { dismiss(); switchTab(t.id) },
                onRemove = { closeTab(t.id); histGen++; sheet?.refresh() }, removeDesc = "إغلاق علامة التبويب", openDesc = "فتح علامة تبويب").also {
                if (cur) it.background = Ui.round(this, Ui.CARD, 18).apply { setStroke(dp(2), Ui.BLUE) }
            }
        }, onNew = { newTab(null) }, onCloseAll = { closeAllTabs() })
        sheet.dialog.setOnDismissListener { histGen++; tabsSheet = null }
        tabsSheet = sheet
        sheet.show()
    }
    /** Long press on a link (or a linked picture). */
    private fun showLinkMenu(url: String) {
        if (!url.startsWith("http")) return
        BrowseSheets.linkMenu(this, url, onNewTab = { newTab(url) }, onBackground = { newTab(url, select = false) }, onCopy = {
            (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("link", url))
            snack("تم نسخ الرابط")
        }).show()
    }

    /* ======================= bookmarks ======================= */
    private fun toggleBookmark() {
        val url = web.url
        if (url == null || !isWebPage(url)) { ActionLog.problem(ActionLog.Kind.NOOP, "إشارة مرجعية", "لا توجد صفحة ويب مفتوحة"); return }
        val added = Bookmarks.toggle(this, url, web.title ?: "")
        if (added) snack("أُضيفت إلى الإشارات المرجعية", "عرض") { showBookmarks() } else snack("أُزيلت من الإشارات المرجعية")
        updateStar()
    }
    private fun updateStar() {
        if (!::starBtn.isInitialized) return
        val on = Bookmarks.load(this).contains(web.url)
        starBtn.setImageResource(if (on) R.drawable.ic_star_fill else R.drawable.ic_star)
        starBtn.imageTintList = ColorStateList.valueOf(if (on) Ui.LINK else Ui.SECONDARY)
        starBtn.contentDescription = if (on) "إزالة من الإشارات المرجعية" else "إضافة إلى الإشارات المرجعية"
    }
    private fun showBookmarks() {
        BrowseSheets.bookmarks(this, { Bookmarks.load(this) }, onOpen = { load(it) }, onRemove = { Bookmarks.save(this, Bookmarks.load(this).remove(it)); updateStar() }).show()
    }

    /* ======================= site settings and permissions ======================= */
    private fun showSiteSettings() {
        val host = Uri.parse(web.url ?: "").host
        if (host == null || !isWebPage(web.url)) { snack("افتح موقعاً أولاً"); return }
        BrowseSheets.siteSettings(this, host.removePrefix("www."), get = { policy(host) }, g = BrowseSheets.Globals(adblockOn, on("enabled"), on("dark"))) { p, reload ->
            setPolicy(host, p)
            if (reload) web.reload()
        }.show()
    }
    private fun setPolicy(host: String?, p: SitePolicy) {
        policies = policies.with(host, p); SitePolicyStore.save(this, policies)
        registerScript() // page scripts read the site rules at document start
        for (w in liveViews()) applySite(w, tabHost(w))
    }
    private val gate by lazy {
        PermissionGate(this, { policies }, { p -> policies = p; SitePolicyStore.save(this, p) }) { host, what, decide -> showPermissionPrompt(host, what, decide) }
    }
    private fun showPermissionPrompt(host: String, what: String, decide: (Int) -> Unit) = BrowseSheets.permissionPrompt(this, host.removePrefix("www."), what, decide).show()
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        if (requestCode == STORAGE_REQ) onStorageResult(grantResults)
        else if (!gate.onResult(requestCode)) super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    }

    /** Settings > عام > «اختبار الذكاء الاصطناعي»: the built-in 360p clip through the native player, with a copyable report. */
    private fun openSelfTest() = startActivity(Intent(this, PlayerActivity::class.java).putExtra(PlayerActivity.EXTRA_SELFTEST, true))

    /**
     * Back with nothing left to go back to: the browser is left. Its own task (opened from the launcher or, through LinkActivity,
     * by a link) goes to the background with its tabs, like the system default, and Android shows what was there before: the
     * app a link came from. A copy that another app started inside its own task closes. With "clear on exit" on, cookies and
     * site data are cleared now (going to the background never runs onDestroy, so nothing was cleared before).
     */
    private fun leaveApp(toBackground: Boolean) {
        if (on("clearOnExit")) try {
            clearSiteData(); prefs.edit().putBoolean("clearPending", false).apply() // tabs and the session are kept, only what sites stored goes
        } catch (e: Exception) { }
        if (toBackground) moveTaskToBack(false) else finish()
    }

    private fun buildBottomBar(): LinearLayout {
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            // one floating glass slab over the page
            background = Ui.glass(this@MainActivity, 30); setPadding(dp(8), dp(8), dp(8), dp(4)) // same as placeBar(), so the first frame is already right
        }

        // address pill: lock + domain (centered, like Safari); tap = edit; swipe toward the back button = back, the other way = forward
        addressPill = FrameLayout(this).apply {
            background = Ui.round(this@MainActivity, Ui.FIELD, 24, 0x1AFFFFFF); clipToOutline = true // the loading line follows the rounded corners
            contentDescription = "شريط العنوان"; isClickable = true
            setOnClickListener { startEdit() } // TalkBack double-tap; touches are handled below
        }
        val shown = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(dp(44), 0, dp(44), 0) }
        lock = Ui.icon(this, R.drawable.ic_lock, Ui.SECONDARY, "اتصال آمن")
        addressText = Ui.text(this, "", 16f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textDirection = View.TEXT_DIRECTION_FIRST_STRONG
            hint = "ابحث أو اكتب عنواناً"; setHintTextColor(Ui.SECONDARY) }
        shown.addView(lock, LinearLayout.LayoutParams(dp(14), dp(14)).apply { marginEnd = dp(6) })
        shown.addView(addressText)
        urlEdit = EditText(this).apply {
            setSingleLine(); hint = "ابحث أو اكتب عنواناً"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f
            background = null; setPaddingRelative(dp(16), 0, dp(44), 0); visibility = View.GONE
            // direction follows what is typed: addresses run left-to-right, Arabic searches (and the empty field) right-to-left
            imeOptions = EditorInfo.IME_ACTION_GO; textDirection = View.TEXT_DIRECTION_FIRST_STRONG
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI
            setOnEditorActionListener { _, _, _ -> ActionLog.run("فتح العنوان") { go(text.toString()); endEdit() }; true }
            setOnFocusChangeListener { _, f -> if (!f) endEdit() }
            addTextChangedListener(object : android.text.TextWatcher {
                override fun afterTextChanged(e: android.text.Editable?) {
                    if (visibility != View.VISIBLE) return
                    clearBtn.visibility = if (e.isNullOrEmpty()) View.GONE else View.VISIBLE
                    updateSuggestions(e?.toString() ?: "")
                }
                override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
                override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            })
        }
        clearBtn = Ui.icon(this, R.drawable.ic_clear, Ui.SECONDARY, "مسح النص") { urlEdit.setText("") }.apply { visibility = View.GONE }
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100; visibility = View.GONE
            // the loading line in the logo's colours (blue -> violet), clipped to the progress
            progressDrawable = android.graphics.drawable.LayerDrawable(arrayOf(android.graphics.drawable.ColorDrawable(Color.TRANSPARENT),
                android.graphics.drawable.ClipDrawable(android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND),
                    Gravity.START, android.graphics.drawable.ClipDrawable.HORIZONTAL))).apply { setId(0, android.R.id.background); setId(1, android.R.id.progress) }
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        addressPill.addView(shown, FrameLayout.LayoutParams(-1, -1))
        addressPill.addView(urlEdit, FrameLayout.LayoutParams(-1, -1))
        addressPill.addView(clearBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.END or Gravity.CENTER_VERTICAL))
        addressPill.addView(progress, FrameLayout.LayoutParams(-1, dp(3), Gravity.BOTTOM))
        var x0 = 0f; var swiped = false
        addressPill.setOnTouchListener { v, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { x0 = e.x; swiped = false }
                MotionEvent.ACTION_MOVE -> if (!swiped && Math.abs(e.x - x0) > dp(60)) {
                    swiped = true
                    // the back button sits on the left in English and on the right in Arabic: swiping toward it goes back
                    val towardBack = (e.x > x0) != (v.layoutDirection == View.LAYOUT_DIRECTION_RTL)
                    if (towardBack) goBackOnce() else if (web.canGoForward()) web.goForward()
                }
                MotionEvent.ACTION_UP -> if (!swiped) v.performClick()
            }
            true
        }
        bar.addView(addressPill, LinearLayout.LayoutParams(-1, dp(48)))

        // site settings (start of the pill) and bookmark star (end); hidden while typing
        siteBtn = Ui.icon(this, R.drawable.ic_shield, Ui.SECONDARY, "إعدادات هذا الموقع") { showSiteSettings() }
        starBtn = Ui.icon(this, R.drawable.ic_star, Ui.SECONDARY, "إضافة إلى الإشارات المرجعية") { toggleBookmark() }.apply { setOnLongClickListener { showBookmarks(); true } }
        addressPill.addView(siteBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.START or Gravity.CENTER_VERTICAL))
        addressPill.addView(starBtn, FrameLayout.LayoutParams(dp(44), -1, Gravity.END or Gravity.CENTER_VERTICAL))
        // toolbar: back · forward · ✨ menu (long press: settings) · history · reload · tabs (48dp touch targets)
        val tools = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        backBtn = Ui.icon(this, R.drawable.ic_back, Ui.ACTION, "رجوع") { goBackOnce() }.apply { setOnLongClickListener { showHistory(); true } }
        fwdBtn = Ui.icon(this, R.drawable.ic_forward, Ui.ACTION, "تقدّم") { if (web.canGoForward()) web.goForward() }
        aiBtn = Ui.icon(this, R.drawable.ic_sparkle, Ui.ACTION, "القائمة") { showMenu() }.apply { setOnLongClickListener { showSettings(); true } }
        val hist = Ui.icon(this, R.drawable.ic_history, Ui.ACTION, "السجل") { showHistory() }
        val reload = Ui.icon(this, R.drawable.ic_reload, Ui.ACTION, "إعادة التحميل") { reloadPage() }
        // tab count in a rounded square; tap = the tabs, long press = new tab
        tabBtn = Ui.text(this, "1", 12f, Ui.ACTION, bold = true).apply {
            gravity = Gravity.CENTER; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = dp(6).toFloat(); setStroke(dp(2), Ui.ACTION) }
        }
        val tabsBox = FrameLayout(this).apply {
            contentDescription = "علامات التبويب"; tooltipText = "علامات التبويب"
            setOnClickListener { ActionLog.run("علامات التبويب") { showTabs() } }
            setOnLongClickListener { ActionLog.run("علامة تبويب جديدة") { newTab(null) }; true }
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@MainActivity, Color.WHITE, 24))
            Ui.liquidPress(this)
            addView(tabBtn, FrameLayout.LayoutParams(dp(22), dp(22), Gravity.CENTER))
        }
        for (v in listOf(backBtn, fwdBtn, aiBtn, hist, reload, tabsBox)) tools.addView(v, LinearLayout.LayoutParams(0, dp(48), 1f))
        bar.addView(tools, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(4) })
        return bar
    }

    /** The bar floats over the page; the small address capsule takes its place while it is tucked away. */
    private fun attachBar() {
        // right above the page (a fullscreen video added later still covers it)
        val at = content.indexOfChild(column) + 1
        content.addView(bottomBar, at, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        miniBar = Ui.text(this, "", 13f).apply {
            setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; maxWidth = dp(220); gravity = Gravity.CENTER
            textDirection = View.TEXT_DIRECTION_FIRST_STRONG; setPadding(dp(18), 0, dp(18), 0); minWidth = dp(96)
            background = Ui.glass(this@MainActivity, 18); visibility = View.GONE
            contentDescription = "إظهار شريط العنوان"; setOnClickListener { setBarCollapsed(false) }
            Ui.liquidPress(this)
        }
        content.addView(miniBar, at + 1, FrameLayout.LayoutParams(-2, dp(36), Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL))
        placeBar()
    }
    private fun placeBar() {
        (bottomBar.layoutParams as? FrameLayout.LayoutParams)?.let { it.setMargins(dp(10), 0, dp(10), insetBottom + dp(8)); bottomBar.layoutParams = it }
        miniBar?.let { m -> (m.layoutParams as FrameLayout.LayoutParams).let { it.bottomMargin = insetBottom + dp(6); m.layoutParams = it } }
        placeSuggestions()
    }
    /**
     * Scrolling down tucks the bar away and leaves a small address capsule (more page, nothing over a
     * film's controls); scrolling up, a new page or a tap on the capsule brings it back. One short property
     * animation (translation/alpha on the GPU), so it costs nothing while video plays.
     */
    private fun setBarCollapsed(c: Boolean) {
        val mini = miniBar ?: return
        if (c == barCollapsed || (c && (urlEdit.visibility == View.VISIBLE || isInPictureInPictureMode))) return
        barCollapsed = c
        bottomBar.animate().cancel(); mini.animate().cancel()
        if (c) {
            bottomBar.animate().translationY((bottomBar.height + dp(24)).toFloat()).alpha(0f).setDuration(240)
                .setInterpolator(android.view.animation.AccelerateInterpolator()).withEndAction { if (barCollapsed) bottomBar.visibility = View.GONE }.start()
            mini.visibility = View.VISIBLE; mini.alpha = 0f; mini.scaleX = 0.6f; mini.scaleY = 0.6f
            mini.animate().alpha(1f).scaleX(1f).scaleY(1f).setStartDelay(90).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(2f)).start()
        } else {
            bottomBar.visibility = View.VISIBLE
            bottomBar.animate().translationY(0f).alpha(1f).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(1.2f)).withEndAction(null).start()
            mini.animate().alpha(0f).scaleX(0.6f).scaleY(0.6f).setStartDelay(0).setDuration(160).withEndAction { if (!barCollapsed) mini.visibility = View.GONE }.start()
        }
    }
    private fun startEdit() {
        urlEdit.setText(web.url?.takeUnless { StartPage.isStart(it) || it == errorPageFor } ?: ""); urlEdit.visibility = View.VISIBLE; addressText.parent.let { (it as View).visibility = View.INVISIBLE }
        siteBtn.visibility = View.GONE; starBtn.visibility = View.GONE
        clearBtn.visibility = if (urlEdit.text.isEmpty()) View.GONE else View.VISIBLE
        urlEdit.requestFocus(); urlEdit.selectAll()
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(urlEdit, 0)
        hideFind(); editStart = urlEdit.text.toString(); updateSuggestions(editStart)
    }
    private fun endEdit() {
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(urlEdit.windowToken, 0)
        urlEdit.visibility = View.GONE; clearBtn.visibility = View.GONE; (addressText.parent as View).visibility = View.VISIBLE; urlEdit.clearFocus()
        hideSuggestions()
        showAddress(web.url) // a redirect may have landed while the field was open
    }
    private fun showAddress(url: String?) {
        val u = Uri.parse(url ?: "")
        addressText.text = when {
            StartPage.isStart(url) -> "" // the hint shows instead: «ابحث أو اكتب عنواناً»
            u.host == null -> url ?: ""
            u.host!!.contains("google.") && u.path == "/search" -> u.getQueryParameter("q") ?: u.host
            else -> u.host!!.removePrefix("www.")
        }
        lock.visibility = if (u.scheme == "https" && !StartPage.isStart(url)) View.VISIBLE else View.GONE
        val page = urlEdit.visibility != View.VISIBLE && (u.scheme == "https" || u.scheme == "http") && u.host != null && !StartPage.isStart(url)
        siteBtn.visibility = if (page) View.VISIBLE else View.INVISIBLE; starBtn.visibility = if (page) View.VISIBLE else View.INVISIBLE
        if (page) updateStar()
        miniBar?.text = if (StartPage.isStart(url)) "صفحة جديدة" else addressText.text
        backBtn.alpha = if (web.canGoBack()) 1f else 0.35f; backBtn.isEnabled = web.canGoBack() || customView != null
        fwdBtn.alpha = if (web.canGoForward()) 1f else 0.35f; fwdBtn.isEnabled = web.canGoForward()
    }

    /* ======================= snackbar, address suggestions, find in page ======================= */
    /**
     * A short message that rises above the bar, with an optional action («فتح», «تراجع»...). With [over] (an open sheet)
     * it shows on that sheet instead, where it can be seen and tapped.
     */
    private fun snack(msg: String, action: String? = null, over: Dialog? = null, onAction: (() -> Unit)? = null) {
        val decor = over?.takeIf { it.isShowing }?.window?.decorView as? FrameLayout
        if (decor != null) { Ui.snack(this, decor, msg, action, onAction = onAction); return }
        val bar = if (bottomBar.visibility == View.VISIBLE && !barCollapsed) bottomBar.height + dp(8) else dp(46)
        Ui.snack(this, content, msg, action, bottomPx = bar + insetBottom, ms = if (action != null) 5_000 else 3_000, onAction = onAction)
    }

    /** What was in the address field when editing began (the page's own address: no suggestions for it). */
    private var editStart = ""
    private var suggestBox: LinearLayout? = null
    private fun hideSuggestions() { suggestBox?.let { content.removeView(it) }; suggestBox = null }
    private fun placeSuggestions() {
        val box = suggestBox ?: return
        (box.layoutParams as? FrameLayout.LayoutParams)?.let { it.setMargins(dp(10), 0, dp(10), insetBottom + dp(8) + bottomBar.height + dp(8)); box.layoutParams = it }
    }
    /**
     * While typing in the address bar: open the address / search for the words, then pages from the history and bookmarks that
     * contain every typed word (most visited first). Untouched address of a page: copy or share it. All on the phone.
     */
    private fun updateSuggestions(typed: String) {
        val q = typed.trim()
        val page = web.url?.takeIf { isWebPage(it) }
        if (q.isEmpty() && page == null) { hideSuggestions(); return }
        val box = suggestBox ?: LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; background = Ui.glass(this@MainActivity, 22, 0xF2141B2E.toInt())
            setPadding(dp(6), dp(6), dp(6), dp(6)); elevation = dp(6).toFloat()
        }.also { suggestBox = it; content.addView(it, content.indexOfChild(bottomBar) + 1, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); placeSuggestions() }
        box.removeAllViews()
        // as many rows as fit above the bar and the keyboard (landscape leaves little room)
        val room = content.height - content.paddingTop - insetBottom - bottomBar.height - dp(40)
        val maxRows = if (content.height == 0) 6 else (room / dp(56)).coerceIn(1, 6)
        fun row(icon: View, title: String, sub: String?, desc: String, onClick: () -> Unit): LinearLayout {
            val r = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(52); setPaddingRelative(dp(10), dp(4), dp(6), dp(4))
                background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@MainActivity, Color.WHITE, 16))
                isClickable = true; contentDescription = desc
                setOnClickListener { ActionLog.run(desc) { onClick() } }
            }
            r.addView(icon, LinearLayout.LayoutParams(dp(32), dp(32)).apply { marginEnd = dp(12) })
            val t = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
            t.addView(Ui.text(this, title, 15f).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_FIRST_STRONG })
            if (!sub.isNullOrEmpty()) t.addView(Ui.text(this, sub, 12f, Ui.SECONDARY).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_LOCALE })
            r.addView(t, LinearLayout.LayoutParams(0, -2, 1f))
            box.addView(r, LinearLayout.LayoutParams(-1, -2))
            return r
        }
        fun glyph(res: Int, tint: Int = Ui.SECONDARY) = Ui.icon(this, res, tint).apply { background = Ui.round(this@MainActivity, Ui.CARD, 10) }
        if (q.isEmpty() || typed == editStart) {
            // the page's own address: copy / share (the field is selected, typing replaces it)
            val p = page ?: run { hideSuggestions(); return }
            val host = Uri.parse(p).host?.removePrefix("www.") ?: p
            val r = row(Ui.badge(this, host), web.title?.takeIf { it.isNotBlank() } ?: host, p, "الصفحة الحالية") { endEdit() }
            r.addView(Ui.icon(this, R.drawable.ic_copy, Ui.ACTION, "نسخ الرابط") {
                (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("link", p))
                endEdit(); snack("تم نسخ الرابط")
            }, LinearLayout.LayoutParams(dp(44), dp(44)))
            r.addView(Ui.icon(this, R.drawable.ic_share, Ui.ACTION, "مشاركة الرابط") { endEdit(); shareText(web.title ?: host, p) }, LinearLayout.LayoutParams(dp(44), dp(44)))
            return
        }
        val looksUrl = (q.contains(".") || q.startsWith("localhost")) && !q.contains(" ")
        if (looksUrl) {
            val host = Uri.parse(if (q.contains("://")) q else "https://$q").host ?: q
            row(Ui.badge(this, host), q, "فتح الموقع", "فتح $q") { go(q); endEdit() }
        } else row(glyph(R.drawable.ic_find, Ui.LABEL), q, "بحث في ${engineLabels[engine()]}", "بحث عن $q") { go(q); endEdit() }
        val words = q.lowercase().split(' ').filter { it.isNotBlank() }
        val seen = HashSet<String>()
        val marks = Bookmarks.load(this).items.filter { b -> words.all { b.url.lowercase().contains(it) || b.title.lowercase().contains(it) } }.take(2)
        for (b in marks) {
            if (box.childCount >= maxRows || !seen.add(hist.pageKey(b.url))) continue
            val host = Uri.parse(b.url).host?.removePrefix("www.") ?: ""
            row(glyph(R.drawable.ic_star_fill, Ui.LINK), b.title.ifBlank { host }, host, "إشارة مرجعية: ${b.title.ifBlank { host }}") { load(b.url); endEdit() }
        }
        for (p in hist.suggest(q, 6)) {
            if (box.childCount >= maxRows) break
            if (!seen.add(hist.pageKey(p.url))) continue
            row(Ui.badge(this, p.host), p.title, p.host, "من السجل: ${p.title}") { load(p.url); endEdit() }
        }
    }

    /** Find in page: a bar at the top (the keyboard covers the bottom), "3/12", previous / next. */
    private var findBar: LinearLayout? = null
    private fun showFind() {
        if (findBar != null) return
        if (!isWebPage(web.url) && !(web.url ?: "").startsWith("file")) { snack("افتح صفحة أولاً"); return }
        val count = Ui.text(this, "", 13f, Ui.SECONDARY).apply { textDirection = View.TEXT_DIRECTION_LTR; setPadding(dp(6), 0, dp(6), 0); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES }
        val field = EditText(this).apply {
            setSingleLine(); hint = "بحث في الصفحة"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; background = null
            textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH
            setOnEditorActionListener { _, _, _ -> web.findNext(true); true }
            addTextChangedListener(object : android.text.TextWatcher {
                override fun afterTextChanged(e: android.text.Editable?) { val t = e?.toString() ?: ""; if (t.isEmpty()) { web.clearMatches(); count.text = "" } else web.findAllAsync(t) }
                override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
                override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            })
        }
        web.setFindListener { active, total, done -> if (done) { count.text = if (total == 0) "0/0" else "${active + 1}/$total"; count.contentDescription = if (total == 0) "لا نتائج" else "${active + 1} من $total" } }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; background = Ui.glass(this@MainActivity, 24); elevation = dp(6).toFloat()
            setPaddingRelative(dp(12), 0, dp(4), 0)
        }
        bar.addView(Ui.icon(this, R.drawable.ic_find, Ui.SECONDARY).apply { scaleType = ImageView.ScaleType.FIT_CENTER }, LinearLayout.LayoutParams(dp(20), dp(20)).apply { marginEnd = dp(8) })
        bar.addView(field, LinearLayout.LayoutParams(0, -1, 1f))
        bar.addView(count)
        bar.addView(Ui.icon(this, R.drawable.ic_up, Ui.ACTION, "النتيجة السابقة") { web.findNext(false) }, LinearLayout.LayoutParams(dp(44), dp(44)))
        bar.addView(Ui.icon(this, R.drawable.ic_down, Ui.ACTION, "النتيجة التالية") { web.findNext(true) }, LinearLayout.LayoutParams(dp(44), dp(44)))
        bar.addView(Ui.icon(this, R.drawable.ic_clear, Ui.ACTION, "إغلاق البحث") { hideFind() }, LinearLayout.LayoutParams(dp(44), dp(44)))
        content.addView(bar, FrameLayout.LayoutParams(-1, dp(52), Gravity.TOP).apply { setMargins(dp(10), dp(8), dp(10), 0) })
        findBar = bar
        bar.alpha = 0f; bar.translationY = -dp(20).toFloat(); bar.animate().alpha(1f).translationY(0f).setDuration(220).start()
        field.requestFocus()
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(field, 0)
    }
    private fun hideFind() {
        val b = findBar ?: return
        findBar = null
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(b.windowToken, 0)
        web.clearMatches(); web.setFindListener(null)
        content.removeView(b)
    }

    /** Everything a page WebView needs; every tab's WebView goes through here (the tab on screen is [web]). */
    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    private fun setupWebView(w: WebView) {
        // a steady scroll down tucks the bar away, a scroll up (or the top of the page) brings it back
        var run = 0
        w.setOnScrollChangeListener { _, _, y, _, oy ->
            if (miniBar == null || w !== web) return@setOnScrollChangeListener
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
        w.addJavascriptInterface(Bridge(w), "AIBNative")
        w.setDownloadListener { url, ua, disposition, mime, _ -> download(url, ua, disposition, mime) }
        w.webChromeClient = Chrome()
        w.webViewClient = Client()
    }

    private inner class Chrome : WebChromeClient() {
        override fun onReceivedTitle(view: WebView, title: String?) { tabs.note(view, null, title); if (view === web) pageTitle = title ?: "" }
        override fun onProgressChanged(view: WebView, p: Int) {
            if (view !== web) return // a background tab loading
            progress.progress = p; progress.visibility = if (p in 1..99) View.VISIBLE else View.GONE
            if (p == 100) refresher.isRefreshing = false
        }
        override fun onShowCustomView(view: View, cb: CustomViewCallback) { // fullscreen video
            customView = view; customCallback = cb
            content.addView(view, FrameLayout.LayoutParams(-1, -1))
            content.setPadding(0, 0, 0, 0)
            Ui.immersive(window, true)
            requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
            keepScreenOn(true)
            if (on("brightness")) window.attributes = window.attributes.also { it.screenBrightness = 1f }
        }
        override fun onHideCustomView() { exitFullscreen() }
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
            gate.request(request.origin?.host, kinds) { ok ->
                val res = request.resources.filter {
                    (it == android.webkit.PermissionRequest.RESOURCE_VIDEO_CAPTURE && PermissionGate.Kind.CAMERA in ok) ||
                        (it == android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE && PermissionGate.Kind.MIC in ok)
                }
                try { if (res.isEmpty()) request.deny() else request.grant(res.toTypedArray()) } catch (e: Exception) { addLog("[AIB] permission answer failed: $e") }
            }
        }
        /** Location: before, geolocation was switched off for every page. Now the same per-site rule (ask by default). */
        override fun onGeolocationPermissionsShowPrompt(origin: String, cb: android.webkit.GeolocationPermissions.Callback) {
            gate.request(Uri.parse(origin).host, setOf(PermissionGate.Kind.LOCATION)) { ok -> cb.invoke(origin, PermissionGate.Kind.LOCATION in ok, false) }
        }
        override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            fileCallback?.onReceiveValue(null); fileCallback = cb
            return try { startActivityForResult(params.createIntent().apply { if (params.mode == FileChooserParams.MODE_OPEN_MULTIPLE) putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true) }, FILE_REQ); true }
            catch (e: Exception) { fileCallback = null; false }
        }
        override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: android.os.Message): Boolean {
            // Pop-ups: a tap-less pop-up is always an ad. Otherwise catch the first address in a hidden window and decide:
            // sign-in pages open as a real window, same-site links open here, ads and pop-unders to other sites are dropped.
            val strict = popupsFor(tabHost(view))
            if (strict && !isUserGesture) { popupsBlocked++; addLog("[AIB] blocked pop-up (no tap)"); return false }
            // the link the person tapped, if any: a window that opens exactly that address is a target=_blank link, not an ad
            // (a linked picture: hitTestResult holds the picture's address, the link's comes from the page)
            val hit = view.hitTestResult
            var tapped = hit.takeIf { it.type == WebView.HitTestResult.SRC_ANCHOR_TYPE }?.extra
            if (hit.type == WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE) view.requestFocusNodeHref(Handler(Looper.getMainLooper()) { m -> tapped = m.data.getString("url"); true }.obtainMessage())
            val pw = WebView(this@MainActivity)
            pw.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; userAgentString = web.settings.userAgentString; setSupportMultipleWindows(false) }
            CookieManager.getInstance().setAcceptThirdPartyCookies(pw, true)
            var decided = false
            pw.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    if (decided) return false
                    decided = true
                    val host = r.url.host; val u = r.url.toString(); val scheme = r.url.scheme
                    val link = tapped?.takeIf { sameLink(it, u) }
                    return when {
                        // never into the page (javascript: / data: would run in it); a tapped mailto: / tel: / intent: link opens its app
                        scheme != "http" && scheme != "https" -> {
                            if (link != null && scheme != null && scheme !in webSchemes) openInApp(u, view, gesture = true)
                            else { popupsBlocked++; addLog("[AIB] blocked pop-up ($scheme:)") }
                            ui.post { v.destroy() }; true
                        }
                        host in authHosts -> { showPopup(pw); false }
                        isAd(host) || isAdult(host) -> { popupsBlocked++; addLog("[AIB] blocked pop-up -> $host"); ui.post { v.destroy() }; true }
                        // target=_blank: a new tab, as in Chrome. Not to another site from a page with a video: movie sites lay a
                        // transparent target=_blank ad link over the player, so a tap on the film "taps" the ad (blocked below, «فتح» offered)
                        link != null && !(strict && site(host) != site(tabHost(view)) && hasVideo(view)) -> { ui.post { v.destroy(); if (view === web) newTab(u) else load(u, view) }; true }
                        strict && site(host) != site(tabHost(view)) -> {
                            popupsBlocked++; addLog("[AIB] blocked pop-up -> $host")
                            // not an ad host: the person may have wanted it (Chrome's "pop-up blocked" bar)
                            ui.post { v.destroy(); if (view === web && u.startsWith("http")) snack("حُظرت نافذة منبثقة: ${host?.removePrefix("www.") ?: ""}", "فتح") { newTab(u) } }
                            true
                        }
                        else -> { load(u, view); ui.post { v.destroy() }; true }
                    }
                }
                // without this a crash of the pop-up's page engine closes the whole browser
                override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean { addLog("[CRASH] pop-up renderer gone"); ui.post { v.destroy() }; return true }
            }
            // a window that never goes anywhere (about:blank pop-unders) is not kept alive
            ui.postDelayed({ if (!decided) { decided = true; addLog("[AIB] closed an empty pop-up"); pw.destroy() } }, 15_000)
            (resultMsg.obj as WebView.WebViewTransport).webView = pw
            resultMsg.sendToTarget()
            return true
        }
        override fun onConsoleMessage(m: ConsoleMessage): Boolean {
            val msg = m.message()
            val noise = msg.startsWith("Permissions policy violation") || msg.contains("VerifyEachNodeIsAssignedToAnEp") || msg.startsWith("ResizeObserver loop")
            htmlInsteadOfFile(msg)
            if (!noise && (msg.startsWith("[AIB]") || m.messageLevel() == ConsoleMessage.MessageLevel.ERROR)) addLog("[${m.messageLevel()}] $msg (${m.sourceId().substringAfterLast('/')}:${m.lineNumber()})")
            return true
        }
    }

    private fun sameLink(a: String, b: String) = a.substringBefore('#').trimEnd('/') == b.substringBefore('#').trimEnd('/')
    /** a video on the page in [w] (playing on screen, or a stream / file it loaded) */
    private fun hasVideo(w: WebView) = (w === web && videoPlaying) || mediaOf(w).isNotEmpty()
    /** Addresses a page handles itself; every other scheme (intent:, market:, mailto:, tel:, whatsapp: ...) belongs to an app. */
    private val webSchemes = setOf("http", "https", "about", "data", "blob", "javascript")
    /** Opens [url] in its app. An intent: link whose app is not installed carries the site's own web address for it
     *  (intent:...;S.browser_fallback_url=...;end), as Chrome does: that opens in [w] unless it is an ad host. */
    private fun openInApp(url: String, w: WebView, gesture: Boolean) {
        try {
            val it = Intent.parseUri(url, Intent.URI_INTENT_SCHEME)
            it.addCategory(Intent.CATEGORY_BROWSABLE); it.component = null; it.selector = null
            try { startActivity(it) } catch (e: android.content.ActivityNotFoundException) {
                val fb = it.getStringExtra("browser_fallback_url")?.takeIf { f -> f.startsWith("https://") || f.startsWith("http://") }
                if (fb != null && !isAd(Uri.parse(fb).host)) load(fb, w) else if (gesture && w === web) snack("لا يوجد تطبيق على جوالك يفتح هذا الرابط")
            }
        } catch (e: Exception) { }
    }
    /** An address the way both we and WebView write it: host case, a trailing "/" (WebView adds one to "https://a.com") and the
     *  #fragment do not count; the ?query only when asked. */
    private fun docKey(url: String?, query: Boolean = true): String {
        val u = Uri.parse((url ?: "").substringBefore('#'))
        return (u.host ?: "").lowercase() + (if (u.port >= 0) ":${u.port}" else "") + (u.encodedPath ?: "").trimEnd('/') +
            (if (query && u.encodedQuery != null) "?${u.encodedQuery}" else "")
    }

    /** A real pop-up window (sign-in with Google/Apple/...): shown as a sheet, closes itself when the page calls window.close(). */
    private fun showPopup(pw: WebView) {
        val dlg = Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Ui.SURFACE) /* full-screen page: opaque */ }
        // full-screen window on Android 15 is edge-to-edge: keep the header below the status bar
        col.setOnApplyWindowInsetsListener { v, i -> val b = Ui.bars(i); v.setPadding(b.left, b.top, b.right, b.bottom); Ui.consumed(i) }
        val head = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPaddingRelative(dp(16), 0, dp(4), 0) }
        head.addView(Ui.text(this, "تسجيل الدخول", 17f, bold = true).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START }, LinearLayout.LayoutParams(0, -2, 1f))
        head.addView(Ui.text(this, "إغلاق", 17f, Ui.BLUE).apply { gravity = Gravity.CENTER; setPadding(dp(12), 0, dp(12), 0); setOnClickListener { dlg.dismiss() } }, LinearLayout.LayoutParams(-2, dp(48)))
        col.addView(head, LinearLayout.LayoutParams(-1, dp(52)))
        (pw.parent as? ViewGroup)?.removeView(pw)
        col.addView(pw, LinearLayout.LayoutParams(-1, 0, 1f))
        pw.webChromeClient = object : WebChromeClient() { override fun onCloseWindow(w: WebView) { dlg.dismiss() } }
        pw.webViewClient = object : WebViewClient() { // sign-in pages load as usual; a crash of their page engine closes only this window
            override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean {
                ActionLog.problem(ActionLog.Kind.CRASH, "تسجيل الدخول", "محرك صفحة تسجيل الدخول توقف، أُغلقت النافذة"); ui.post { if (dlg.isShowing) dlg.dismiss() }; return true
            }
        }
        dlg.setOnDismissListener { pw.destroy() }
        // back steps back inside the sign-in pages first, then closes
        if (android.os.Build.VERSION.SDK_INT >= 33)
            dlg.onBackInvokedDispatcher.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT) { if (pw.canGoBack()) pw.goBack() else dlg.dismiss() }
        else dlg.setOnKeyListener { _, k, e -> if (k == KeyEvent.KEYCODE_BACK && e.action == KeyEvent.ACTION_UP && pw.canGoBack()) { pw.goBack(); true } else false }
        dlg.setContentView(col); dlg.show()
    }

    private inner class Client : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            val u = request.url
            // the adult filter for pages that never ask shouldOverrideUrlLoading (typed, history, links from other apps, restored
            // pages); right after a cold start it waits for the list (this is WebView's network thread, at most 3 s)
            if (request.isForMainFrame && adultOn) {
                if (adultReady.count > 0) try { adultReady.await(3, java.util.concurrent.TimeUnit.SECONDS) } catch (e: InterruptedException) { }
                if (isAdult(u.host)) { blocked++; return WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"), blockedHtml(u.host).byteInputStream()) }
            }
            val ph = tabHost(view); val ab = adblockFor(ph) // the rule of the page's site (site settings / «الموقع لا يعمل؟»)
            if (!(ab && isAd(u.host))) noteMedia(view, request)
            // anti-adblock libraries are often served from the site itself: answer them with a stand-in that says "no blocker"
            if (ab && !request.isForMainFrame && Stealth.isAntiAdblock(u.toString())) return fakeResponse(request)
            if (!request.isForMainFrame && ((ab && isAd(u.host) && !isAd(ph)) || isAdult(u.host))) {
                blocked++
                return fakeResponse(request)
            }
            if (u.host == "fonts.gstatic.com" && request.method == "GET") return proxyFont(request)
            if (u.host != ASSET_HOST) return null
            val path = u.path.orEmpty().trimStart('/')
            val cors = mapOf("Access-Control-Allow-Origin" to "*")
            // the start page is built for each load; only it may show the page pictures (another site asking for one gets nothing)
            if (path == "start" && request.isForMainFrame) return WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"),
                StartPage.html(this@MainActivity, hist, blockedTotal(), engineLabels[engine()]).byteInputStream())
            if (path.startsWith("thumb/")) {
                val f = java.io.File(hist.thumbDir, path.substringAfter("thumb/"))
                val fromStart = request.requestHeaders["Referer"]?.let { StartPage.isStart(it) } == true
                return if (fromStart && f.parentFile == hist.thumbDir && f.isFile) WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "no-store"), f.inputStream())
                    else WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream())
            }
            return try {
                val mime = when {
                    path.endsWith(".wasm") -> "application/wasm"
                    path.endsWith(".js") || path.endsWith(".mjs") -> "text/javascript"
                    path.endsWith(".webp") -> "image/webp"
                    else -> "application/octet-stream"
                }
                WebResourceResponse(mime, null, 200, "OK", cors, assets.open(path))
            } catch (e: FileNotFoundException) {
                WebResourceResponse("text/plain", "utf-8", 404, "Not Found", cors, "".byteInputStream())
            }
        }
        override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
            if (req.isForMainFrame || req.url.host == ASSET_HOST) addLog("[LOAD ERROR] ${req.url} -> ${err.description}")
            // a page that a button opened and that failed is that button's problem (pages failing on their own are not logged)
            if (req.isForMainFrame) ActionLog.recentAction(10_000)?.let { ActionLog.problem(ActionLog.Kind.FAIL, it, "الصفحة لم تفتح: ${err.description} (${err.errorCode})\n${req.url.host}") }
            // the site has no working https: open its plain http page (old sites, some movie mirrors)
            val host = req.url.host
            if (req.isForMainFrame && req.url.scheme == "https" && host != null && host in upgraded) {
                upgraded.remove(host); noHttps.add(host)
                addLog("[AIB] $host has no https, using http")
                load(req.url.buildUpon().scheme("http").build().toString(), view)
                return
            }
            // the tab on screen: a clear page with "try again" instead of WebView's grey error (Safe Browsing keeps its own warning)
            if (req.isForMainFrame && view === web && err.errorCode != WebViewClient.ERROR_UNSAFE_RESOURCE) {
                val (title, detail) = ErrorPage.reason(err.errorCode, online())
                showErrorPage(view, req.url.toString(), ErrorPage.html(req.url.toString(), title, detail, "${err.description} (${err.errorCode})"))
            }
        }
        /**
         * A certificate the phone does not trust: never "continue anyway"; the page says why (sub-resources are just refused).
         * But when WE turned the address into https (it was typed or linked as http), a certificate error on that very page means
         * the site simply has no working https: the http page it asked for opens, as it would have without the upgrade.
         */
        override fun onReceivedSslError(view: WebView, handler: android.webkit.SslErrorHandler, error: android.net.http.SslError) {
            handler.cancel()
            val up = upgradedUrl[view]; val host = Uri.parse(error.url).host
            if (up != null && host != null && docKey(error.url) == docKey(up)) {
                upgradedUrl.remove(view); upgraded.remove(host); noHttps.add(host)
                addLog("[AIB] $host has no valid https certificate, using http")
                load(Uri.parse(error.url).buildUpon().scheme("http").build().toString(), view)
                return
            }
            addLog("[AIB] certificate refused (${error.primaryError}): ${error.url}")
            if (view === web && error.url.trimEnd('/') == mainTarget?.trimEnd('/'))
                showErrorPage(view, error.url, ErrorPage.html(error.url, "اتصال غير آمن", "شهادة أمان هذا الموقع غير موثوقة (منتهية أو مزوّرة أو لموقع آخر)، فأوقف المتصفح الاتصال ليحمي بياناتك.", "SSL error ${error.primaryError}", retry = false))
        }
        override fun onReceivedHttpError(view: WebView, req: WebResourceRequest, resp: WebResourceResponse) {
            if (req.url.host == ASSET_HOST || req.isForMainFrame) addLog("[HTTP ${resp.statusCode}] ${req.url}")
            if (req.isForMainFrame && resp.statusCode >= 400) ActionLog.recentAction(10_000)?.let { ActionLog.problem(ActionLog.Kind.FAIL, it, "الموقع ردّ بخطأ ${resp.statusCode}\n${req.url.host}") }
        }
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            addLog("[CRASH] WebView renderer gone, didCrash=${detail.didCrash()}")
            // a background tab: only its page is dropped; it reopens from its address when picked
            if (view !== web) { tabs.dropDead(view); return true }
            ActionLog.problem(ActionLog.Kind.CRASH, ActionLog.recentAction(5_000) ?: "محرك الصفحة", (if (detail.didCrash()) "محرك الصفحة انهار" else "أغلق Android محرك الصفحة لنقص الذاكرة") + ", أُعيد فتح الصفحة\n${view.url?.let { Uri.parse(it).host }}")
            // the page engine died (out of memory or a crash): reopen the same page in a fresh screen instead of staying blank
            // a page that kills the renderer again right after a restore is not reopened (no endless crash loop)
            val again = System.currentTimeMillis() - prefs.getLong("restoreAt", 0) < 15_000
            prefs.edit().putString("restoreUrl", if (again) StartPage.URL else (view.url ?: StartPage.URL)).putLong("restoreAt", System.currentTimeMillis()).apply()
            ui.post { recreate() }
            return true
        }
        override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
            val scheme = req.url.scheme ?: ""
            if (req.url.toString() == StartPage.EDIT) { if (view === web && StartPage.isStart(view.url)) startEdit(); return true } // the start page's search capsule
            if (scheme !in webSchemes) {
                // intent://, market:// ... : ads use these to throw you into Chrome or the Play Store
                if (popupsFor(tabHost(view)) && (!req.hasGesture() || req.url.toString().contains("package=com.android.chrome"))) {
                    popupsBlocked++; addLog("[AIB] blocked app redirect $scheme://${req.url.host}"); return true
                }
                openInApp(req.url.toString(), view, req.hasGesture()); return true
            }
            if (req.isForMainFrame && isAdult(req.url.host)) { blockedPage(req.url.host, view); return true }
            if (req.isForMainFrame && on("protect")) { // tracking parameters off, http -> https: load() does both
                val upgrade = scheme == "http" && !req.isRedirect && req.url.host !in noHttps
                if (upgrade || UrlCleaner.cleanUrl(req.url) != null) { load(req.url.toString(), view, upgrade = !req.isRedirect); return true }
            }
            val ph = tabHost(view)
            // pop-under / redirect ads: a frame or the page jumping to an ad host is dropped
            if (adblockFor(ph) && isAd(req.url.host) && !isAd(ph)) { blocked++; addLog("[AIB] blocked ad redirect ${req.url.host}"); return true }
            // while a video page is open, a jump to another site that nobody tapped is an ad redirect
            if (popupsFor(ph) && req.isForMainFrame && !req.hasGesture() && !req.isRedirect && videoPlaying && view === web && site(req.url.host) != site(ph)) {
                popupsBlocked++; addLog("[AIB] blocked redirect -> ${req.url.host}"); return true
            }
            if (req.isForMainFrame) { applySite(view, req.url.host); if (view === web) mainTarget = req.url.toString() } // dark mode / cookies / desktop of the site about to open
            return false
        }
        override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
            val host = Uri.parse(url).host
            if (view === web) { htmlAsFiles = 0; errorPageFor = if (errorLoading) url else null; errorLoading = false; hideFind() }
            applySite(view, host)
            if (view !== web) { // a background tab: its own videos, nothing on screen changes
                if (site(host) != site(tabs.hostOf(view))) { mediaOf(view).clear(); subsOf(view).clear() }
                tabs.setHost(view, host)
                if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) injectFallback(view)
                return
            }
            if (site(host) != site(pageHost)) { videoPlaying = false; media.clear(); subs.clear(); keepScreenOn(false) }
            pageHost = host; tabs.setHost(view, host)
            // a new document: until its address is known (doUpdateVisitedHistory / onPageFinished) no film position is saved under the old one
            if (url != pageUrl) pageUrl = null
            if (!url.startsWith("file:")) view.settings.allowFileAccess = false
            if (!urlEdit.hasFocus()) showAddress(url)
            setBarCollapsed(false) // a new page starts with the bar in view
            if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) injectFallback(view)
            ui.removeCallbacks(loadTimeout)
            ActionLog.recentAction(3_000)?.let { loadBy = it; loadHost = host; ui.postDelayed(loadTimeout, 45_000) } // only loads a button started
        }
        override fun onPageFinished(view: WebView, url: String) {
            tabs.note(view, url, view.title)
            if (view.settings.cacheMode == WebSettings.LOAD_NO_CACHE) view.settings.cacheMode = WebSettings.LOAD_DEFAULT // back after a fresh reload
            if (view !== web) { // a background tab finished loading: it counts as a visit, nothing on screen changes
                Uri.parse(url).host?.let { upgraded.remove(it) }
                recordHistory(url, view.title)
                if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) injectFallback(view)
                return
            }
            ui.removeCallbacks(loadTimeout)
            refresher.isRefreshing = false
            Uri.parse(url).host?.let { upgraded.remove(it) } // https worked: no http fallback needed for this site
            if (!urlEdit.hasFocus()) showAddress(url)
            recordHistory(url, view.title); pageUrl = url; seekRestored(url)
            ui.removeCallbacks(captureLater); ui.postDelayed(captureLater, 1500) // after the first paint settles
            if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) injectFallback(view)
        }
        /** also called for pushState pages (m.youtube.com) where onPageFinished never comes again: each film keeps its own address */
        override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
            tabs.note(view, url, null)
            if (view === web) { pageUrl = url; if (!urlEdit.hasFocus()) showAddress(url) }
        }
    }

    /* ======================= stealth blocking: sites cannot tell that ads were blocked ======================= */
    /**
     * Known ad / tracking libraries are swapped for silent stand-ins that "work" (assets/surrogates).
     * A blocked request gets a normal-looking "200 OK" of the right kind instead of an error: scripts load (as harmless stand-ins
     * or empty), images are a transparent pixel, frames are an empty page. Anti-adblock checks that watch for failed loads see nothing.
     */
    private fun fakeResponse(req: WebResourceRequest): WebResourceResponse {
        val u = req.url.toString(); val path = (req.url.path ?: "").lowercase()
        val accept = req.requestHeaders["Accept"] ?: ""
        val h = mapOf("Access-Control-Allow-Origin" to (req.requestHeaders["Origin"] ?: "*"), "Access-Control-Allow-Credentials" to "true", "Cache-Control" to "no-store")
        fun ok(mime: String, body: ByteArray) = WebResourceResponse(mime, "utf-8", 200, "OK", h, java.io.ByteArrayInputStream(body))
        val sur = Stealth.surrogateFor(u)
        if (sur != null) return try { ok("application/javascript", assets.open("surrogates/$sur").use { it.readBytes() }) } catch (e: Exception) { ok("application/javascript", ByteArray(0)) }
        return Stealth.stubFor(path, accept).let { ok(it.mime, it.body) }
    }

    /** viewport meta: without it the page is laid out 980px wide and zoomed out (tiny text); the address bar shows the blocked host */
    private fun blockedHtml(host: String?): String {
        val h = android.text.TextUtils.htmlEncode(host ?: "")
        return "<!doctype html><html dir='rtl' lang='ar'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'></head>" +
            "<body style='margin:0;background:#0F1525;color:#fff;font-family:sans-serif;display:flex;align-items:center;justify-content:center;min-height:90vh;text-align:center'>" +
            "<div><div style='font-size:48px'>🛡️</div><p style='font-size:18px;margin:16px 0 8px'>هذا الموقع محجوب</p><p dir='ltr' style='color:#98989d;margin:0'>$h</p></div></body></html>"
    }
    private fun blockedPage(host: String?, w: WebView = web) =
        w.loadDataWithBaseURL(null, blockedHtml(host), "text/html", "utf-8", if (host != null) "https://$host/" else null)

    /**
     * Some Google font files (old /ea/ fonts) are served without CORS headers, so pages cannot use them: those are passed
     * through with the header added. Every font used to be fetched here first and, when it already had the header (almost
     * always), thrown away and downloaded a second time by WebView. Now the first file of each kind (/s/, /ea/, ...) is
     * answered from that one download, and kinds known to have the header load normally (with WebView's cache).
     */
    private val fontCors = java.util.concurrent.ConcurrentHashMap<String, Boolean>()
    private fun proxyFont(req: WebResourceRequest): WebResourceResponse? {
        val kind = req.url.pathSegments.firstOrNull() ?: ""
        if (fontCors[kind] == true) return null
        return try {
            val c = java.net.URL(req.url.toString()).openConnection() as java.net.HttpURLConnection
            c.connectTimeout = 8000; c.readTimeout = 15000
            for (h in listOf("User-Agent", "Accept", "Referer", "Origin"))
                req.requestHeaders.entries.firstOrNull { it.key.equals(h, true) }?.value?.let { c.setRequestProperty(h, it) }
            val code = c.responseCode
            if (code == 200) fontCors[kind] = c.getHeaderField("Access-Control-Allow-Origin") != null
            if (code != 200) { // font removed by Google: fail quietly, the page falls back to the phone font
                c.disconnect()
                WebResourceResponse("text/plain", "utf-8", 404, "Not Found", mapOf("Access-Control-Allow-Origin" to "*"), "".byteInputStream())
            } else WebResourceResponse(c.contentType?.substringBefore(';') ?: "font/woff2", null, 200, "OK",
                mapOf("Access-Control-Allow-Origin" to "*", "Cache-Control" to "public, max-age=31536000"), c.inputStream)
        } catch (e: Exception) { null }
    }

    /** A page opened by a button that is still loading after 45 s: that button "did not respond". */
    private var loadBy = ""; private var loadHost: String? = null
    private val loadTimeout = Runnable { ActionLog.problem(ActionLog.Kind.SLOW, loadBy, "الصفحة لم تكتمل خلال 45 ثانية (${web.progress}%)\n$loadHost") }

    /* ======================= downloads & uploads ======================= */
    private fun download(url: String, ua: String, disposition: String?, mime: String?) {
        if (url.startsWith("data:")) { saveDataUrl(url, disposition); return }
        if (url.startsWith("blob:")) { saveBlob(url, disposition, mime); return }
        if (!url.startsWith("http")) { ActionLog.problem(ActionLog.Kind.NOOP, "تحميل", "رابط لا يمكن تحميله: ${url.substringBefore(':')}:"); snack("لا يمكن تحميل هذا الملف"); return }
        // Android 8-9: DownloadManager writes into the public Downloads folder only with the storage permission (every download
        // failed there); it is asked once and the download goes on when it is granted
        if (android.os.Build.VERSION.SDK_INT < 29 && checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingDownload = { download(url, ua, disposition, mime) }
            requestPermissions(arrayOf(android.Manifest.permission.WRITE_EXTERNAL_STORAGE), STORAGE_REQ); return
        }
        try {
            val name = android.webkit.URLUtil.guessFileName(url, disposition, mime)
            val r = android.app.DownloadManager.Request(Uri.parse(url))
                .addRequestHeader("User-Agent", ua).addRequestHeader("Cookie", CookieManager.getInstance().getCookie(url) ?: "")
                .addRequestHeader("Referer", web.url ?: "")
                .setMimeType(mime).setTitle(name)
                .setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, name)
            ourDownloads.add((getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager).enqueue(r))
            listenDownloads()
            snack("بدأ التحميل: $name", "التحميلات") { showDownloads() }
        } catch (e: Exception) { addLog("[AIB] download failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", ActionLog.describe(e)); snack("فشل التحميل", "السبب") { showProblems() } }
    }
    /** the download waiting for the storage permission (Android 8-9) */
    private var pendingDownload: (() -> Unit)? = null
    private fun onStorageResult(grantResults: IntArray) {
        if (grantResults.isEmpty()) return // interrupted (another request while the dialog was open): its answer comes later
        val d = pendingDownload ?: return; pendingDownload = null
        if (grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) d()
        else { ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "رُفض إذن التخزين (Android 9 وما قبله)"); snack("لا يمكن التحميل بدون إذن التخزين") }
    }
    /* ---- files the page made itself (blob: / data:), see Saver ---- */
    private fun saved(t: Saver.Target, uri: Uri?) {
        addLog("[AIB] saved ${t.name} (${t.mime})")
        if (uri != null) snack("حُفظ في التحميلات: ${t.name}", "فتح") { openFile(uri, t.mime, t.name) }
        else snack("حُفظ: ${t.file?.path ?: t.name}")
    }
    private fun saveDataUrl(url: String, disposition: String?) = Thread {
        try {
            val (mime, bytes) = Saver.decodeDataUrl(url)
            val name = Saver.nameFor(android.webkit.URLUtil.guessFileName(null, disposition, mime).substringBeforeLast('.').ifBlank { "download" }, mime)
            val tg = Saver.create(this, name, mime)
            tg.out.write(bytes)
            val uri = Saver.finish(this, tg, true)
            ui.post { saved(tg, uri) }
        } catch (e: Exception) { ui.post { downloadFailed(e) } }
    }.start()
    /** blob: lives only inside the page: the page reads it and hands it over in pieces through the bridge, tied to a one-time key. */
    private class BlobJob(val name: String, val mime: String) { var target: Saver.Target? = null; var bytes = 0L }
    private val blobJobs = java.util.concurrent.ConcurrentHashMap<String, BlobJob>()
    private fun saveBlob(url: String, disposition: String?, mime: String?) {
        val key = java.util.UUID.randomUUID().toString()
        blobJobs[key] = BlobJob(android.webkit.URLUtil.guessFileName(url, disposition, mime), mime ?: "")
        val js = "(async function(){var N=window.AIBNative,K=${JSONObject.quote(key)};try{var b=await (await fetch(${JSONObject.quote(url)})).blob();" +
            "N.blobStart(K,b.size,b.type||'');for(var o=0;o<b.size;o+=1572864){var d=await new Promise(function(ok,no){var f=new FileReader();" +
            "f.onload=function(){ok(f.result)};f.onerror=no;f.readAsDataURL(b.slice(o,o+1572864))});N.blobChunk(K,d.substring(d.indexOf(',')+1))}N.blobEnd(K,true)}" +
            "catch(e){N.blobEnd(K,false)}})()"
        web.evaluateJavascript(js, null)
        ui.postDelayed({ blobJobs.remove(key)?.let { j -> j.target?.let { Saver.finish(this, it, false) }; if (j.target == null) downloadFailed(null) } }, 10 * 60_000L)
    }
    private fun downloadFailed(e: Exception?) {
        addLog("[AIB] page file not saved: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "ملف من الصفحة لم يُحفظ" + (e?.let { "\n" + ActionLog.describe(it) } ?: ""))
        snack("تعذّر حفظ الملف")
    }
    private fun openFile(uri: Uri, mime: String?, name: String) {
        try { startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime?.takeIf { it.isNotBlank() } ?: contentResolver.getType(uri)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)) }
        catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, name, "لا يوجد تطبيق يفتح هذا الملف ($mime)"); snack("لا يوجد تطبيق يفتح هذا الملف") }
    }
    /* ---- download finished: a snackbar with «فتح» (PDF, documents, videos open in the phone's app for them) ---- */
    private val ourDownloads = java.util.Collections.synchronizedSet(HashSet<Long>())
    private var downloadsReceiver: android.content.BroadcastReceiver? = null
    private fun listenDownloads() {
        if (downloadsReceiver != null) return
        val r = object : android.content.BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                val id = i.getLongExtra(android.app.DownloadManager.EXTRA_DOWNLOAD_ID, -1)
                if (!ourDownloads.remove(id)) return
                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager
                try {
                    dm.query(android.app.DownloadManager.Query().setFilterById(id)).use { cur ->
                        if (!cur.moveToFirst()) return
                        val name = cur.getString(cur.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TITLE)) ?: ""
                        if (cur.getInt(cur.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_STATUS)) == android.app.DownloadManager.STATUS_SUCCESSFUL) {
                            val uri = dm.getUriForDownloadedFile(id)
                            if (uri != null) snack("اكتمل التحميل: $name", "فتح") { openFile(uri, dm.getMimeTypeForDownloadedFile(id), name) }
                        } else { ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "التحميل لم يكتمل: $name"); snack("فشل تحميل $name", "التحميلات") { showDownloads() } }
                    }
                } catch (e: Exception) { addLog("[AIB] download result: $e") }
            }
        }
        val f = android.content.IntentFilter(android.app.DownloadManager.ACTION_DOWNLOAD_COMPLETE)
        if (android.os.Build.VERSION.SDK_INT >= 33) registerReceiver(r, f, Context.RECEIVER_EXPORTED) else @Suppress("UnspecifiedRegisterReceiverFlag") registerReceiver(r, f)
        downloadsReceiver = r
    }

    @Deprecated("plain Activity API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == PLAYER_REQ) {
            nativeOpen = false
            val failed = data?.getBooleanExtra("failed", false) == true
            val pos = (data?.getLongExtra("pos", 0L) ?: 0L) / 1000.0
            if (failed) {
                noNative.add(nativeHost)
                ActionLog.problem(ActionLog.Kind.FALLBACK, "المشغّل الأصلي", "لم يستطع تشغيل الفيديو، أُكمل في مشغّل الموقع\n$nativeHost\n" + synchronized(PlayerActivity.log) { PlayerActivity.log.takeLast(3).joinToString("\n") })
                snack("المشغّل الأصلي لم يستطع تشغيل هذا الفيديو، أكملته هنا", "السبب") { showProblems() }
            }
            // the page video continues from where the native player stopped (it plays again only if the native player failed)
            web.evaluateJavascript("window.__aibResume&&window.__aibResume($pos,$failed)", null)
            return
        }
        if (requestCode == FILE_REQ) { fileCallback?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data)); fileCallback = null; return }
        @Suppress("DEPRECATION") super.onActivityResult(requestCode, resultCode, data)
    }

    /* ======================= AI badge ======================= */
    /** The ✨ turns purple while a video is being enhanced; checked every 2 s only while the browser is on screen. */
    private val badgeTick = Runnable { pollBadge() }
    private fun pollBadge() {
        web.evaluateJavascript("(function(){var s=window.__minEnhance&&window.__minEnhance.state.stats;return JSON.stringify({a:(s&&s.active)||0})})()") { raw ->
            val j = try { JSONObject(org.json.JSONTokener(raw).nextValue() as String) } catch (e: Exception) { JSONObject() }
            aiActive = j.optInt("a")
            aiBtn.imageTintList = ColorStateList.valueOf(if (aiActive > 0) Ui.AI else Ui.ACTION)
        }
        ui.removeCallbacks(badgeTick); ui.postDelayed(badgeTick, 2000)
    }

    private fun go(input: String) {
        val t = input.trim()
        if (t.isEmpty()) return
        val url = when {
            t.startsWith("http://") || t.startsWith("https://") -> t
            // typed without a scheme ("neverssl.com", "192.168.1.1"): with protection on it is upgraded in load() like any http
            // address, so a site without working https still opens (http fallback); without it, https as before
            t.contains(".") && !t.contains(" ") -> if (on("protect")) "http://$t" else "https://$t"
            else -> engineSearch[engine()] + java.net.URLEncoder.encode(t, "UTF-8")
        }
        load(url)
    }

    private fun exitFullscreen() {
        customView?.let { content.removeView(it) }
        customView = null
        customCallback?.onCustomViewHidden(); customCallback = null
        Ui.immersive(window, false)
        window.attributes = window.attributes.also { it.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE }
        requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        keepScreenOn(videoPlaying)
        content.requestApplyInsets()
    }

    /* ======================= ✨ menu: the page's tools in one sheet ======================= */
    /** Videos being enhanced on the page on screen (from [pollBadge]). */
    @Volatile private var aiActive = 0
    private fun showMenu() {
        val url = web.url ?: ""
        val page = isWebPage(url)
        val host = if (page) Uri.parse(url).host else null
        Ui.sheet(this, host?.removePrefix("www.") ?: "AI Browser") { col, dlg ->
            fun then(block: () -> Unit): () -> Unit = { dlg.dismiss(); block() }
            if (page) {
                val g = Ui.Group(this, col, null, when {
                    aiActive > 0 -> "✨ يُحسَّن الآن فيديو في هذه الصفحة."
                    media.isNotEmpty() -> "في الصفحة فيديو؛ المشغّل الأصلي يحسّنه على المعالج العصبي."
                    else -> "يعمل التحسين عندما تشغّل فيديو أو تفتح صوراً."
                })
                g.toggle("تحسين الفيديو والصور في هذا الموقع", enhanceFor(host)) { v ->
                    setPolicy(host, policy(host).copy(enhance = if (v == on("enabled")) null else v)); applyConfig()
                }
                if (media.isNotEmpty()) g.link("فتح الفيديو في المشغّل الأصلي") { dlg.dismiss(); openNative("", 0.0) }
            }
            val marked = page && Bookmarks.load(this).contains(url)
            Ui.actionGrid(this, col, if (page) listOf(
                Ui.Action(R.drawable.ic_share, "مشاركة", onClick = then { shareText(web.title ?: url, url) }),
                Ui.Action(R.drawable.ic_find, "بحث في الصفحة", onClick = then { showFind() }),
                Ui.Action(R.drawable.ic_desktop, "نسخة سطح المكتب", on = policy(host).desktop == true, onClick = then { toggleDesktop() }),
                Ui.Action(if (marked) R.drawable.ic_star_fill else R.drawable.ic_star, if (marked) "في الإشارات" else "إشارة مرجعية", on = marked, onClick = then { toggleBookmark() }),
                Ui.Action(R.drawable.ic_save, "حفظ الصفحة", onClick = then { savePage() }),
                Ui.Action(R.drawable.ic_print, "طباعة / PDF", onClick = then { printPage() }),
                Ui.Action(R.drawable.ic_download, "التحميلات", onClick = then { showDownloads() }),
                Ui.Action(R.drawable.ic_history, "السجل", onClick = then { showHistory() }),
            ) else listOf(
                Ui.Action(R.drawable.ic_tab_new, "علامة جديدة", onClick = then { newTab(null) }),
                Ui.Action(R.drawable.ic_bookmarks, "الإشارات", onClick = then { showBookmarks() }),
                Ui.Action(R.drawable.ic_download, "التحميلات", onClick = then { showDownloads() }),
                Ui.Action(R.drawable.ic_history, "السجل", onClick = then { showHistory() }),
            ))
            Ui.Group(this, col, null).apply {
                if (page) link("إعدادات هذا الموقع") { dlg.dismiss(); showSiteSettings() }
                if (page) link("الإشارات المرجعية", Bookmarks.load(this@MainActivity).items.size.let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showBookmarks() }
                Resume.list(this@MainActivity).size.let { n -> if (n > 0) link("أكمل المشاهدة", "$n") { dlg.dismiss(); showContinue() } }
                (savedDir.listFiles()?.size ?: 0).let { n -> if (n > 0) link("الصفحات المحفوظة", "$n") { dlg.dismiss(); showSaved() } }
                ActionLog.count().let { n -> if (n > 0) link("سجل المشاكل", "$n", Ui.RED) { dlg.dismiss(); showProblems() } }
                link("الإعدادات") { dlg.dismiss(); showSettings() }
            }
        }.show()
    }

    /** Print or save as PDF: Android's print screen («حفظ بتنسيق PDF» is one of its printers). */
    private fun printPage() {
        val url = web.url
        if (url == null || !isWebPage(url)) { snack("افتح صفحة أولاً"); return }
        val name = (web.title?.takeIf { it.isNotBlank() } ?: Uri.parse(url).host ?: "page").replace(Regex("[\\/:*?\"<>|\n]"), " ").trim().take(60)
        try {
            (getSystemService(Context.PRINT_SERVICE) as android.print.PrintManager).print(name, web.createPrintDocumentAdapter(name), android.print.PrintAttributes.Builder().build())
        } catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, "طباعة / PDF", ActionLog.describe(e)); snack("تعذّرت الطباعة") }
    }

    /* ======================= settings sheet ======================= */
    private fun showSettings() {
        Ui.sheet(this, "الإعدادات", full = true) { col, dlg ->
            fun set(k: String, v: Boolean) { prefs.edit().putBoolean(k, v).apply() }
            Ui.Group(this, col, "تحسين الفيديو والصور بالذكاء الاصطناعي", "يعمل على جهازك بدون إنترنت إضافي.").apply {
                toggle("تفعيل التحسين على كل المواقع", on("enabled")) { set("enabled", it); applyConfig() }
                toggle("رفع الدقة العصبي (Real-ESRGAN)", on("neural")) { set("neural", it); applyConfig() }
                toggle("HDR ديناميكي لكل مشهد (فكرة HDR10+)", on("tone")) { set("tone", it); applyConfig() }
                toggle("تحسين الصور", on("images")) { set("images", it); applyConfig() }
            }
            Ui.Group(this, col, "الدقة المستهدفة").segmented(targetLabels, targets.indexOf(prefs.getInt("target", 0)).coerceAtLeast(0)) { i -> prefs.edit().putInt("target", targets[i]).apply(); applyConfig() }
            Ui.Group(this, col, "إزالة الضوضاء وتكسّر الضغط").segmented(denoiseLabels, denoise.indexOfFirst { it == prefs.getFloat("denoise", 0.35f) }.let { if (it < 0) 2 else it }) { i -> prefs.edit().putFloat("denoise", denoise[i]).apply(); applyConfig() }
            Ui.Group(this, col, "المشغّل", "المشغّل الأصلي يرفع الدقة على المعالج العصبي في جوالك.").apply {
                toggle("فتح الأفلام تلقائياً في المشغّل الأصلي", on("autoNative")) { set("autoNative", it); applyConfig() }
                toggle("أدوات إضافية فوق مشغّل الموقع (سرعة، قفل، إيماءات)", on("gestures")) { set("gestures", it); applyConfig() }
                toggle("سطوع أعلى في ملء الشاشة", on("brightness")) { set("brightness", it) }
                link("أكمل المشاهدة", "${Resume.list(this@MainActivity).size}") { dlg.dismiss(); showContinue() }
            }
            MediaGlue.settings(this, col) // player mode (heat / battery), device profile, NPU pack
            Ui.Group(this, col, "توفير الباقة", "يختار المشغّل الأصلي 360p تلقائياً، فقط إذا أثبت قياس جوالك أنه يحسّن 360p بالذكاء الاصطناعي في الوقت الحقيقي" +
                (if (MediaGlue.realtime360(this)) " (جوالك يستطيع)." else ". لم يثبت ذلك بعد على هذا الجوال، فيبقى المشغّل على الجودة التلقائية.")).apply {
                toggle("توفير الباقة", on("dataSaver")) { set("dataSaver", it) }
            }
            Ui.Group(this, col, "الخصوصية والحماية").apply {
                toggle("حظر الإعلانات والمتتبعات", on("adblock")) { set("adblock", it); adblockOn = it; registerScript() }
                toggle("منع النوافذ المنبثقة والتحويلات", on("popups")) { set("popups", it) }
                toggle("حماية متقدمة: تصفح آمن، HTTPS، إزالة روابط التتبع", on("protect")) { set("protect", it); for (w in liveViews()) applySafeBrowsing(w) }
                toggle("حجب المحتوى غير اللائق", on("adult")) { set("adult", it); adultOn = it; if (it && adultHosts.isEmpty()) Thread { adultHosts = loadList("adulthosts.txt") }.start() }
                web.url?.takeIf { isWebPage(it) }?.let { Uri.parse(it).host }?.let { h ->
                    link("إعدادات هذا الموقع", h.removePrefix("www.")) { dlg.dismiss(); showSiteSettings() }
                }
            }
            Ui.Group(this, col, "بياناتك", "التطبيق نفسه لا يرسل عنك أي شيء: لا إحصاءات ولا تقارير أعطال ولا معرّف للتطبيق. الحظر يعمل على جهازك بقوائم مدمجة.").apply {
                toggle("طلب «لا تبيعوا بياناتي» من المواقع (GPC)", on("gpc")) { set("gpc", it); registerScript() }
                toggle("إخفاء بصمة الجهاز عن المواقع", on("antiFp")) { set("antiFp", it); registerScript() }
                toggle("مسح الكوكيز وبيانات المواقع عند الخروج", on("clearOnExit")) { set("clearOnExit", it) }
                val at = prefs.getLong("listsAt", 0)
                link("تحديث قوائم الحظر الآن", if (at > 0) java.text.SimpleDateFormat("d/M", java.util.Locale.US).format(java.util.Date(at)) else "${adHosts.size}") { updateLists(true) }
                action("مسح الكوكيز وبيانات المواقع الآن", Ui.RED) {
                    android.app.AlertDialog.Builder(this@MainActivity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                        .setTitle("مسح بيانات المواقع؟").setMessage("ستخرج من حساباتك في المواقع، وتُحذف الكوكيز والبيانات المخزنة. السجل يبقى.")
                        .setNegativeButton("إلغاء", null)
                        .setPositiveButton("مسح") { _, _ -> clearSiteData { Toast.makeText(this@MainActivity, "تم مسح بيانات المواقع", Toast.LENGTH_SHORT).show() } }
                        .show()
                }
            }
            Ui.Group(this, col, "محرك البحث", "محرّكا DuckDuckGo و Startpage لا يبنيان ملفاً عن عمليات بحثك.").segmented(engineLabels, engine()) { i -> prefs.edit().putInt("engine", i).apply() }
            Ui.Group(this, col, "بدون إنترنت").apply {
                link("حفظ هذه الصفحة") { dlg.dismiss(); savePage() }
                media.lastOrNull { !it.hls }?.let { m -> link("تحميل الفيديو الحالي") { dlg.dismiss(); download(m.url, web.settings.userAgentString, null, "video/mp4") } }
                link("التحميلات") { dlg.dismiss(); showDownloads() }
                link("الصفحات المحفوظة", "${savedDir.listFiles()?.size ?: 0}") { dlg.dismiss(); showSaved() }
            }
            Ui.Group(this, col, "حجم النص في المواقع").segmented(zoomLabels, zooms.indexOf(prefs.getInt("textZoom", 0)).coerceAtLeast(0)) { i ->
                prefs.edit().putInt("textZoom", zooms[i]).apply(); for (w in liveViews()) w.settings.textZoom = textZoomNow()
            }
            Ui.Group(this, col, "عام").apply {
                toggle("الوضع الداكن لكل المواقع", on("dark")) { set("dark", it); applyDark(); web.reload() }
                toggle("إخفاء نوافذ الكوكيز", on("cookies")) { set("cookies", it); registerScript(); web.reload() }
                toggle("لا تشغّل الفيديو تلقائياً (توفير البيانات)", on("noAutoplay")) { set("noAutoplay", it); for (w in liveViews()) w.settings.mediaPlaybackRequiresUserGesture = it }
                link("الإشارات المرجعية", Bookmarks.load(this@MainActivity).items.size.let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showBookmarks() }
                link("السجل") { dlg.dismiss(); showHistory() }
            }
            Ui.Group(this, col, "التشخيص", "كل ما هنا محفوظ على جوالك فقط، وأنت من يقرر نسخه أو مشاركته.").apply {
                link("سجل المشاكل", ActionLog.count().let { if (it > 0) "$it" else "" }) { dlg.dismiss(); showProblems() }
                link("سجل الأخطاء (للنسخ)") { dlg.dismiss(); showLog() }
                link("اختبار الذكاء الاصطناعي") { dlg.dismiss(); openSelfTest() }
                link("قياس جسر الإطارات (تجريبي)") { dlg.dismiss(); startFrameBridge(null) }
            }
            Ui.Group(this, col, "حول").apply {
                link("AI Browser", try { packageManager.getPackageInfo(packageName, 0).versionName ?: "" } catch (e: Exception) { "" }) { dlg.dismiss(); showWelcome() }
            }
        }.show()
    }

    /** Dark mode for every site: sites with their own dark style use it, white sites are darkened by WebView. */
    private fun applyDark() { for (w in liveViews()) applySite(w, tabHost(w)) } // a site's own dark switch still wins
    /** Google Safe Browsing (a warning page before known phishing / malware sites) is part of "advanced protection": it was
     *  switched on for every page whatever that switch said. */
    private fun applySafeBrowsing(w: WebView) {
        if (WebViewFeature.isFeatureSupported(WebViewFeature.SAFE_BROWSING_ENABLE)) WebSettingsCompat.setSafeBrowsingEnabled(w.settings, on("protect"))
    }

    /* ======================= downloads list ======================= */
    private fun showDownloads() {
        val dm = getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager
        var sheet: Ui.Sheet? = null
        val tick = Runnable { if (sheet?.dialog?.isShowing == true) sheet?.refresh() }
        sheet = Ui.sheet(this, "التحميلات") { col, dlg ->
            data class D(val id: Long, val name: String, val status: Int, val done: Long, val total: Long)
            val items = ArrayList<D>()
            try {
                dm.query(android.app.DownloadManager.Query()).use { c ->
                    val iId = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_ID); val iT = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TITLE)
                    val iS = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_STATUS); val iD = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)
                    val iZ = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TOTAL_SIZE_BYTES)
                    while (c.moveToNext()) items.add(D(c.getLong(iId), c.getString(iT) ?: "", c.getInt(iS), c.getLong(iD), c.getLong(iZ)))
                }
            } catch (e: Exception) { addLog("[AIB] downloads query failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "التحميلات", "تعذّرت قراءة قائمة التحميلات\n" + ActionLog.describe(e)) }
            items.sortByDescending { it.id }
            if (items.isEmpty()) { Ui.empty(this, col, "ما تحمّله من المواقع يظهر هنا."); return@sheet }
            val g = Ui.Group(this, col, null, "اضغط لفتح الملف، ومطولاً لإلغائه أو حذفه من القائمة.")
            for (d in items) {
                val mb = { b: Long -> String.format(java.util.Locale.US, "%.1f MB", b / 1048576.0) }
                val state = when (d.status) {
                    android.app.DownloadManager.STATUS_SUCCESSFUL -> mb(d.total)
                    android.app.DownloadManager.STATUS_FAILED -> "فشل"
                    android.app.DownloadManager.STATUS_PAUSED -> "متوقف مؤقتاً"
                    else -> if (d.total > 0) "${d.done * 100 / d.total}%" else mb(d.done)
                }
                g.link(d.name, state) {
                    if (d.status != android.app.DownloadManager.STATUS_SUCCESSFUL) return@link
                    val uri = dm.getUriForDownloadedFile(d.id) ?: run { ActionLog.problem(ActionLog.Kind.FAIL, d.name, "الملف المحمّل لم يعد موجوداً"); Toast.makeText(this, "الملف غير موجود", Toast.LENGTH_SHORT).show(); return@link }
                    try { startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, dm.getMimeTypeForDownloadedFile(d.id)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)) }
                    catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, d.name, "لا يوجد تطبيق يفتح هذا الملف (${dm.getMimeTypeForDownloadedFile(d.id)})"); Toast.makeText(this, "لا يوجد تطبيق يفتح هذا الملف", Toast.LENGTH_SHORT).show() }
                }.setOnLongClickListener { ActionLog.run("${d.name} (ضغط مطوّل)") { dm.remove(d.id); sheet?.refresh() }; true }
            }
            // live progress while the sheet is open: the rows are redrawn in place (no close/reopen flicker)
            ui.removeCallbacks(tick)
            if (items.any { it.status == android.app.DownloadManager.STATUS_RUNNING || it.status == android.app.DownloadManager.STATUS_PENDING }) ui.postDelayed(tick, 2000)
        }
        sheet.dialog.setOnDismissListener { ui.removeCallbacks(tick) }
        sheet.show()
    }

    /* ======================= offline pages (web archives on the phone) ======================= */
    private val savedDir by lazy { java.io.File(filesDir, "saved").apply { mkdirs() } }
    private fun savePage() {
        val url = web.url
        if (url == null || !isWebPage(url)) {
            ActionLog.problem(ActionLog.Kind.NOOP, "حفظ هذه الصفحة", "لا توجد صفحة ويب مفتوحة للحفظ (${url?.substringBefore(':') ?: "فارغة"})")
            snack("لا توجد صفحة لحفظها"); return
        }
        val name = (web.title ?: Uri.parse(url).host ?: "page").replace(Regex("[\\/:*?\"<>|\n]"), " ").trim().take(60) + "_" + System.currentTimeMillis() + ".mht"
        web.saveWebArchive(java.io.File(savedDir, name).absolutePath, false) { path ->
            if (path == null) ActionLog.problem(ActionLog.Kind.FAIL, "حفظ هذه الصفحة", "WebView لم يحفظ الصفحة\n${Uri.parse(url).host}")
            if (path != null) snack("حُفظت الصفحة، تفتحها بدون إنترنت", "عرض") { showSaved() } else snack("تعذّر حفظ الصفحة")
        }
    }
    private fun showSaved() {
        var sheet: Ui.Sheet? = null
        sheet = Ui.sheet(this, "الصفحات المحفوظة") { col, dlg ->
            val files = savedDir.listFiles()?.sortedByDescending { it.lastModified() } ?: emptyList()
            if (files.isEmpty()) { Ui.empty(this, col, "احفظ أي صفحة من ✨ ← حفظ الصفحة، وتفتحها بعدها بدون إنترنت."); return@sheet }
            val g = Ui.Group(this, col, null, "اضغط مطولاً للحذف.")
            val when_ = java.text.SimpleDateFormat("d MMMM", java.util.Locale.forLanguageTag("ar-u-nu-latn")) // Arabic month names, same digits as the times
            for (f in files) {
                val title = f.name.substringBeforeLast('_')
                g.entry(title, "", when_.format(java.util.Date(f.lastModified()))) {
                    dlg.dismiss()
                    web.settings.allowFileAccess = true // only for saved pages; switched off again on the next web page
                    web.loadUrl(Uri.fromFile(f).toString())
                }.setOnLongClickListener { ActionLog.run("حذف صفحة محفوظة") { if (!f.delete()) ActionLog.problem(ActionLog.Kind.FAIL, "حذف صفحة محفوظة", "تعذّر حذف الملف ${f.name}"); sheet?.refresh() }; true } // long press = delete
            }
        }
        sheet.show()
    }

    /* ======================= continue watching ======================= */
    private fun showContinue() {
        Ui.sheet(this, "أكمل المشاهدة") { col, dlg ->
            val items = Resume.list(this)
            if (items.isEmpty()) { Ui.empty(this, col, "الأفلام التي لم تكملها تظهر هنا، في مشغّل الموقع أو في المشغّل الأصلي."); return@sheet }
            val g = Ui.Group(this, col, null, "افتح الفيلم وسيكمل من حيث توقفت.")
            for (it in items) {
                val left = (it.durMs - it.posMs) / 60000
                val host = (Uri.parse(it.page).host ?: "").removePrefix("www.")
                // the site's own player is put back at that spot once the page has loaded (the native player reads it itself)
                g.entry(it.title.ifBlank { host.ifEmpty { it.page } }, host, "باقي $left د") { dlg.dismiss(); pendingSeek = it.page to it.posMs / 1000.0; load(it.page) }
            }
        }.show()
    }

    /* ======================= browsing history and page thumbnails (on the phone only, see History) ======================= */
    private val hist by lazy { History(filesDir, ::addLog) }
    /** Pages that are not visits: the start page, error pages, ad hosts. */
    private fun recordHistory(url: String, title: String?) { if (!StartPage.isStart(url) && url != errorPageFor) hist.record(url, title, ::isAd) }
    private val captureLater = Runnable { captureThumb() }
    /**
     * Copies the top of the page as it is on screen (PixelCopy: the GPU scales it, nothing is re-drawn, so it costs about
     * a millisecond and does not touch the video upscaler). Pages still loading, video in full screen, PiP and the native player are skipped.
     */
    private fun captureThumb() {
        val url = web.url ?: return
        if (!isWebPage(url) || customView != null || nativeOpen || web.progress < 100 || web.width == 0 || web.height == 0) return
        if (isInPictureInPictureMode || isAd(Uri.parse(url).host)) return
        val loc = IntArray(2); web.getLocationInWindow(loc)
        var w = web.width; var h = (w * History.THUMB_RATIO).toInt()
        if (h > web.height) { h = web.height; w = (h / History.THUMB_RATIO).toInt() } // landscape: the middle of the page
        val x = loc[0] + (web.width - w) / 2; val y = loc[1]
        val bmp = try { Bitmap.createBitmap(History.THUMB_W, (History.THUMB_W * History.THUMB_RATIO).toInt(), Bitmap.Config.ARGB_8888) } catch (e: Throwable) { return }
        try {
            android.view.PixelCopy.request(window, android.graphics.Rect(x, y, x + w, y + h), bmp, { r ->
                if (r == android.view.PixelCopy.SUCCESS) hist.saveThumb(url, bmp) else bmp.recycle()
            }, ui)
        } catch (e: Exception) { bmp.recycle() }
    }
    /** Bumped when the history sheet is redrawn or closed: thumbnails still decoding for old cards are dropped. */
    private var histGen = 0

    private fun dayLabel(t: Long): String {
        val c = java.util.Calendar.getInstance()
        fun day(x: Long) = c.apply { timeInMillis = x }.let { it.get(java.util.Calendar.YEAR) * 400 + it.get(java.util.Calendar.DAY_OF_YEAR) }
        val today = day(System.currentTimeMillis()); val d = day(t)
        val yesterday = day(System.currentTimeMillis() - 86_400_000L)
        return when (d) {
            today -> "اليوم"
            yesterday -> "أمس"
            else -> java.text.SimpleDateFormat("EEEE d/M", java.util.Locale.forLanguageTag("ar")).format(java.util.Date(t)).replace(Regex("[٠-٩]")) { (it.value[0] - '٠').toString() }
        }
    }

    /** One small page: its picture (or the site's first letter until there is one), title, site and time; × removes it. */
    private fun pageCard(url: String, title: String, sub: String, gen: Int, onOpen: () -> Unit, onRemove: () -> Unit,
                         removeDesc: String = "إزالة من السجل", openDesc: String = "فتح صفحة من السجل"): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = Ui.round(this@MainActivity, Ui.CARD, 18, 0x1FFFFFFF)
            clipToOutline = true
            foreground = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), null, Ui.round(this@MainActivity, Color.WHITE, 18))
            setOnClickListener { ActionLog.run(openDesc) { onOpen() } }
            contentDescription = "$title، $sub"
        }
        val shot = Ui.Ratio(this, History.THUMB_RATIO).apply { setBackgroundColor(0x14FFFFFF) }
        val start = StartPage.isStart(url)
        val host = Uri.parse(url).host?.removePrefix("www.") ?: ""
        val letter = if (start) ImageView(this).apply { setImageBitmap(brandLogo); scaleType = ImageView.ScaleType.FIT_CENTER; setPadding(dp(28), dp(28), dp(28), dp(28)) }
            else Ui.text(this, host.take(1).uppercase(), 34f, Ui.SECONDARY, bold = true).apply { gravity = Gravity.CENTER }
        shot.addView(letter, FrameLayout.LayoutParams(-1, -1))
        val img = ImageView(this).apply { scaleType = ImageView.ScaleType.CENTER_CROP; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
        shot.addView(img, FrameLayout.LayoutParams(-1, -1))
        val close = ImageView(this).apply {
            setImageResource(R.drawable.ic_clear); imageTintList = ColorStateList.valueOf(Ui.LABEL)
            scaleType = ImageView.ScaleType.FIT_CENTER; setPadding(dp(6), dp(6), dp(6), dp(6))
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), Ui.round(this@MainActivity, 0x99000000.toInt(), 14), null)
            contentDescription = removeDesc; tooltipText = contentDescription
            setOnClickListener { ActionLog.run(removeDesc) { onRemove() } }
        }
        shot.addView(close, FrameLayout.LayoutParams(dp(28), dp(28), Gravity.TOP or Gravity.END).apply { setMargins(dp(6), dp(6), dp(6), dp(6)) })
        card.addView(shot, LinearLayout.LayoutParams(-1, -2))
        val txt = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPaddingRelative(dp(10), dp(8), dp(10), dp(10)) }
        txt.addView(Ui.text(this, title, 14f, bold = true).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START })
        txt.addView(Ui.text(this, sub, 12f, Ui.SECONDARY).apply { setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; textDirection = View.TEXT_DIRECTION_LOCALE })
        card.addView(txt)
        if (!start) hist.loadThumb(url, ui, wanted = { gen == histGen }) { b -> if (b != null && gen == histGen) { img.setImageBitmap(b); letter.visibility = View.GONE } }
        return card
    }

    private fun showHistory() {
        captureThumb() // the page under the sheet gets its current picture
        Ui.sheet(this, "السجل", full = true) { col, dlg ->
            dlg.setOnDismissListener { histGen++ }
            val search = EditText(this).apply {
                hint = "بحث في السجل"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; setSingleLine()
                textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH
                background = Ui.round(this@MainActivity, Ui.CARD, 20); setPaddingRelative(dp(16), 0, dp(16), 0)
            }
            col.addView(search, LinearLayout.LayoutParams(-1, dp(44)))
            val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            col.addView(list)
            val time = java.text.SimpleDateFormat("HH:mm", java.util.Locale.US)
            var limit = 40
            fun fill(q: String) {
                val gen = ++histGen
                list.removeAllViews()
                // each page once (its latest visit), newest first, grouped by day, two small pages per row
                val pages = hist.pages(q, limit + 1)
                var day = ""; var row: LinearLayout? = null
                fun closeRow() { row?.let { if (it.childCount == 1) it.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f)) }; row = null }
                for (p in pages.take(limit)) {
                    val label = dayLabel(p.time)
                    if (label != day) {
                        closeRow(); day = label
                        list.addView(Ui.text(this, label, 13f, Ui.SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(4), dp(20), dp(4), dp(8)) })
                    }
                    val r = row ?: LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }.also { row = it; list.addView(it, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) }) }
                    r.addView(pageCard(p.url, p.title, "${p.host} · ${time.format(java.util.Date(p.time))}", gen,
                        onOpen = { dlg.dismiss(); load(p.url) },
                        onRemove = { hist.remove(p.url); fill(q) }), LinearLayout.LayoutParams(0, -2, 1f).apply { if (r.childCount == 0) marginEnd = dp(12) })
                    if (r.childCount == 2) row = null
                }
                closeRow()
                if (pages.isEmpty()) Ui.empty(this, list, if (q.isEmpty()) "لم تزر أي صفحة بعد." else "لا نتائج لـ «$q».")
                if (pages.size > limit) Ui.Group(this, list, null).action("عرض المزيد") { limit += 40; fill(q) }
                if (hist.size() > 0) Ui.Group(this, list, null).action("مسح السجل", Ui.RED) {
                    // a one-tap wipe of 1,500 entries needs a confirmation
                    android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                        .setTitle("مسح السجل؟").setMessage("ستُحذف كل الصفحات المحفوظة في السجل وصورها المصغّرة من هذا الجوال.")
                        .setNegativeButton("إلغاء", null)
                        .setPositiveButton("مسح") { _, _ -> ActionLog.run("مسح السجل") { hist.clear(); fill("") } }
                        .show()
                }
            }
            search.addTextChangedListener(object : android.text.TextWatcher {
                override fun afterTextChanged(e: android.text.Editable?) { limit = 40; fill(e?.toString()?.trim() ?: "") }
                override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
                override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            })
            fill("")
        }.show()
    }

    private fun showLog() {
        Ui.sheet(this, "سجل الأخطاء", full = true) { col, _ ->
            val txt = Ui.text(this, logText(), 11f, 0xFFD0D0D0.toInt()).apply { setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE; textDirection = View.TEXT_DIRECTION_LTR }
            Ui.Group(this, col, null).apply {
                action("نسخ الكل") {
                    (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser log", logText()))
                    Toast.makeText(this@MainActivity, "تم النسخ", Toast.LENGTH_SHORT).show()
                }
                action("مسح", Ui.RED) { synchronized(logLines) { logLines.clear() }; txt.text = logText() }
            }
            col.addView(txt, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
        }.show()
    }

    /* ======================= problems log (buttons and actions that failed; never ordinary taps) ======================= */
    private val problemFilters = arrayOf("الكل", "أخطاء", "فشل", "لم يستجب")
    private fun problemMatch(f: Int, k: ActionLog.Kind) = when (f) {
        1 -> k == ActionLog.Kind.ERROR || k == ActionLog.Kind.CRASH || k == ActionLog.Kind.FREEZE
        2 -> k == ActionLog.Kind.FAIL || k == ActionLog.Kind.FALLBACK
        3 -> k == ActionLog.Kind.NOOP || k == ActionLog.Kind.SLOW
        else -> true
    }
    private fun problemsHeader() = "AI Browser ${try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "?" }} | " +
        "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} | Android ${android.os.Build.VERSION.RELEASE} (API ${android.os.Build.VERSION.SDK_INT})\n\n"
    private fun showProblems() {
        var filter = 0; var query = ""
        var sheet: Ui.Sheet? = null
        val fmt = java.text.SimpleDateFormat("d/M  HH:mm:ss", java.util.Locale.US)
        val refresh: () -> Unit = { if (sheet?.dialog?.isShowing == true) sheet?.refresh() } // a problem logged while the sheet is open shows at once
        sheet = Ui.sheet(this, "سجل المشاكل", full = true) { col, _ ->
            val all = ActionLog.list()
            val items = all.filter { problemMatch(filter, it.kind) && (query.isEmpty() || it.action.contains(query, true) || it.detail.contains(query, true)) }
            Ui.Group(this, col, null, "يُسجَّل هنا فقط ما فشل أو لم يستجب أو أغلق التطبيق، لا كل ضغطة. محفوظ على جوالك فقط ولا يُرسل لأي جهة (آخر ${ActionLog.MAX} مشكلة).")
                .segmented(problemFilters.mapIndexed { i, l -> val n = all.count { problemMatch(i, it.kind) }; if (n > 0) "$l $n" else l }.toTypedArray(), filter) { i -> filter = i; ui.post(refresh) }
            if (all.isEmpty()) { Ui.empty(this, col, "لا توجد مشاكل مسجّلة.\nإذا ضغطت زراً ولم يعمل، يظهر هنا سببه."); return@sheet }
            val search = EditText(this).apply {
                hint = "بحث باسم الزر أو الخطأ"; setHintTextColor(Ui.SECONDARY); setTextColor(Ui.LABEL); textSize = 16f; setSingleLine()
                textDirection = View.TEXT_DIRECTION_FIRST_STRONG; imeOptions = EditorInfo.IME_ACTION_SEARCH; setText(query)
                background = Ui.round(this@MainActivity, Ui.CARD, 12); setPaddingRelative(dp(16), 0, dp(16), 0)
                setOnEditorActionListener { v, _, _ -> query = v.text.toString().trim(); ui.post(refresh); true }
            }
            col.addView(search, LinearLayout.LayoutParams(-1, dp(44)).apply { topMargin = dp(16) })
            Ui.Group(this, col, null).apply {
                action("نسخ ${if (filter == 0 && query.isEmpty()) "الكل" else "المعروض"}") {
                    (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser problems", ActionLog.text(items, problemsHeader())))
                    Toast.makeText(this@MainActivity, "تم النسخ", Toast.LENGTH_SHORT).show()
                }
                action("مشاركة") {
                    // the person picks where it goes; the app itself never sends it
                    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, "AI Browser: سجل المشاكل")
                        .putExtra(Intent.EXTRA_TEXT, ActionLog.text(items, problemsHeader())), "مشاركة سجل المشاكل"))
                }
                action("مسح السجل", Ui.RED) {
                    android.app.AlertDialog.Builder(this@MainActivity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                        .setTitle("مسح سجل المشاكل؟").setMessage("ستُحذف كل المشاكل المسجّلة من هذا الجوال.")
                        .setNegativeButton("إلغاء", null)
                        .setPositiveButton("مسح") { _, _ -> ActionLog.run("مسح سجل المشاكل") { ActionLog.clear() } }
                        .show()
                }
            }
            if (items.isEmpty()) { Ui.empty(this, col, "لا نتائج لهذا الاختيار."); return@sheet }
            for (e in items.asReversed()) {
                val card = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL; setPaddingRelative(dp(16), dp(10), dp(16), dp(12))
                    isClickable = true
                    background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(Ui.RIPPLE), Ui.round(this@MainActivity, Ui.CARD, 12), null)
                    setOnClickListener { // tap = copy this one problem
                        (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("AI Browser problem", ActionLog.text(listOf(e), problemsHeader())))
                        Toast.makeText(this@MainActivity, "نُسخت المشكلة", Toast.LENGTH_SHORT).show()
                    }
                }
                val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
                top.addView(Ui.text(this, e.kind.ar, 12f, Color.BLACK, bold = true).apply {
                    background = Ui.round(this@MainActivity, e.kind.color, 6); setPadding(dp(8), dp(2), dp(8), dp(2))
                })
                top.addView(Ui.text(this, e.action, 16f, bold = true).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END; textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPaddingRelative(dp(10), 0, dp(8), 0) },
                    LinearLayout.LayoutParams(0, -2, 1f))
                top.addView(Ui.text(this, (if (e.count > 1) "×${e.count}  " else "") + fmt.format(java.util.Date(e.last)), 12f, Ui.SECONDARY).apply { textDirection = View.TEXT_DIRECTION_LTR })
                card.addView(top)
                // the reason in Arabic stays right-to-left; technical lines (exception, stack) read left-to-right
                card.addView(Ui.text(this, e.detail, 13f, 0xFFD0D0D0.toInt()).apply {
                    textDirection = View.TEXT_DIRECTION_FIRST_STRONG; textAlignment = View.TEXT_ALIGNMENT_TEXT_START; setPadding(0, dp(6), 0, 0)
                    if (e.detail.contains("\n  at ")) typeface = android.graphics.Typeface.MONOSPACE
                })
                card.contentDescription = "${e.kind.ar}: ${e.action}. ${e.detail.substringBefore('\n')}. ${if (e.count > 1) "تكرر ${e.count} مرات" else ""}"
                col.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
            }
        }
        ActionLog.listen(refresh)
        sheet.dialog.setOnDismissListener { ActionLog.unlisten(refresh) }
        sheet.show()
    }

    /* ======================= back navigation ======================= */
    /**
     * One back = one page. Pages (and ads) leave duplicate or redirect entries in the history, and some
     * phones deliver back twice; so: ignore a second back within 450 ms, and skip entries that are the
     * same address as the current page or an ad host.
     */
    private var lastBack = 0L
    private fun goBackOnce(): Boolean {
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
            val u = list.getItemAtIndex(i).url
            if (u.substringBefore('#') != here && !isAd(Uri.parse(u).host)) break
            i--
        }
        // only copies of this page (redirects) or ads behind it: nothing to go back to, so this press leaves the browser
        // (stepping to entry 0 anyway looked like a press that did nothing)
        if (i < 0) return false
        web.goBackOrForward(i - cur)
        return true
    }
    /** One back press: one step back, or the browser is left (see [leaveApp]). */
    private fun onBack() { if (!goBackOnce()) leaveApp(isTaskRoot) }
    // Back: Android 13+ delivers it through the back dispatcher registered in onCreate (from targetSdk 36 the old key /
    // onBackPressed path is gone there); Android 12 and older still call onBackPressed.
    @Deprecated("Android 12 and older only")
    @SuppressLint("GestureBackNavigation") // Android 13+ goes through onBackInvokedDispatcher (onCreate); this is the path before it
    override fun onBackPressed() { onBack() }

    /* ======================= stale page: the site's own files come back as HTML ======================= */
    // A page shown from the cache (a restored session, back/forward) whose session token or anti-bot cookie has expired:
    // the site answers its own .css/.js with an HTML page (login / challenge / error), so nothing works ("jQuery is not defined").
    // Two such files from the page's own site => reload it once from the network, bypassing the cache.
    private var htmlAsFiles = 0
    private var healedUrl: String? = null
    private val htmlAsFile = Regex("^Refused to (?:apply style|execute script) from '([^']+)' because its MIME type \\('text/html'\\)")
    private fun htmlInsteadOfFile(msg: String) {
        val f = htmlAsFile.find(msg)?.groupValues?.get(1) ?: return
        ui.post {
            val page = web.url ?: return@post
            if (site(Uri.parse(f).host) != site(Uri.parse(page).host) || ++htmlAsFiles < 2 || healedUrl == page) return@post
            healedUrl = page
            addLog("[AIB] the site sent HTML instead of its own files (expired page / session): reloading fresh from the network")
            web.settings.cacheMode = WebSettings.LOAD_NO_CACHE
            web.reload()
        }
    }

    /* ======================= session: Android may close the browser in the background; reopening continues ======================= */
    private val sessFile by lazy { java.io.File(filesDir, "session.bin") }
    private fun saveSession() {
        try { tabs.saveBackground(); tabs.persist() } catch (x: Exception) { addLog("[AIB] tabs save failed: $x") } // the other tabs; the one on screen below, as before
        try {
            val b = Bundle(); if (web.saveState(b) == null) return
            val p = android.os.Parcel.obtain(); try { b.writeToParcel(p, 0); sessFile.writeBytes(p.marshall()) } finally { p.recycle() }
            val e = prefs.edit().putString("sessUrl", web.url)
            if (sessPage != null && sessPage == web.url && sessPos > 0) e.putString("sessSeek", "${sessPos}|$sessPage") else e.remove("sessSeek")
            e.apply()
        } catch (x: Exception) { addLog("[AIB] session save failed: $x"); ActionLog.problem(ActionLog.Kind.FAIL, "حفظ الجلسة", ActionLog.describe(x)) }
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
                    if (web.restoreState(b) != null && web.copyBackForwardList().size > 0) { addLog("[AIB] session restored: ${web.url}"); return true }
                } finally { p.recycle() }
            }
        } catch (x: Exception) { addLog("[AIB] session restore failed: $x"); ActionLog.problem(ActionLog.Kind.FAIL, "استعادة الجلسة", ActionLog.describe(x)) }
        val u = prefs.getString("sessUrl", null) ?: return false
        go(u); return true
    }
    /** once the restored page has loaded: put its film back where it was (paused; the page or the native player continues on play) */
    private fun seekRestored(url: String) {
        val (page, t) = pendingSeek ?: return
        pendingSeek = null
        // only the first page that loads gets it: one that redirects elsewhere must not leave it waiting for a later visit (it
        // waited for an exact match before). Sites add or change the ?query and a trailing "/" on the way in, so host + path decide.
        if (docKey(url, query = false) != docKey(page, query = false)) return
        // the player may appear late (iframes, scripts): try for 30 s
        web.evaluateJavascript("(function(n){var f=function(){if(window.__aibResume){window.__aibResume($t,false,true)};if(--n>0)setTimeout(f,3000)};setTimeout(f,1500)})(10)", null)
        snack("أكمل من ${(t / 60).toInt()}:${"%02d".format((t % 60).toInt())}")
    }

    override fun onResume() { super.onResume(); resumed = true }
    override fun onPause() { resumed = false; ui.removeCallbacks(captureLater); captureThumb(); super.onPause() } // the page as it was left
    override fun onStop() { saveSession(); saveBlocked(); if (on("clearOnExit") && !isChangingConfigurations) prefs.edit().putBoolean("clearPending", true).apply(); super.onStop(); ui.removeCallbacks(badgeTick); if (!isInPictureInPictureMode && (nativeOpen || !videoPlaying)) { web.onPause(); web.pauseTimers() } }
    override fun onStart() { super.onStart(); prefs.edit().putBoolean("clearPending", false).apply(); web.onResume(); web.resumeTimers(); pollBadge() }
    private companion object {
        /** Safe start is done once per process (recreate() after a page crash must not open another new tab). */
        @Volatile var safeStartDone = false
    }
    /** This copy finished in onCreate (launcher icon over a task a link started): nothing was set up, so nothing to clear or close. */
    private var steppedAside = false

    override fun onDestroy() { if (steppedAside) { super.onDestroy(); return }; downloadsReceiver?.let { try { unregisterReceiver(it) } catch (e: Exception) { } }; downloadsReceiver = null; frameBridge?.cancel(); if (isFinishing && !isChangingConfigurations && on("clearOnExit")) try { clearSiteData() } catch (e: Exception) { }; ui.removeCallbacksAndMessages(null); try { tabs.destroyAll() } catch (e: Exception) { }; super.onDestroy() }
}
