package com.aib.browser

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.net.Uri
import android.view.View
import android.view.ViewGroup
import android.webkit.WebView
import android.widget.FrameLayout
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore

/* Tabs, bookmarks and per-site settings as the person uses them (the tab list itself: TabManager / TabList). */

/** Live pages allowed at once, by the phone's memory (the rest sleep as saved state). */
internal fun MainActivity.liveTabLimit(): Int {
    val am = getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager
    val mi = android.app.ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
    return TabList.liveLimit(mi.totalMem, am.isLowRamDevice)
}

/** A link from another app opens in a new tab; the tabs that were open stay (the old page sleeps, nothing extra loads). */
internal fun MainActivity.openLinkAtStart(url: String) {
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
internal fun MainActivity.showTab(t: TabInfo): Boolean {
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
    if (restored) { applySite(w, host); fileAccessFor(w, w.url ?: t.url) } // a saved page loads again without shouldOverrideUrlLoading: its site's rules (JavaScript) before it commits
    pageHost = host; tabs.setHost(w, host); pageUrl = w.url; pageTitle = w.title ?: ""
    videoPlaying = false; keepScreenOn(false); updatePipParams()
    // a private tab on screen: no picture of it in Recents (Android keeps the task's snapshot on disk) and no screenshots; an ordinary tab: as usual
    window.setFlags(if (t.private) android.view.WindowManager.LayoutParams.FLAG_SECURE else 0, android.view.WindowManager.LayoutParams.FLAG_SECURE)
    progress.visibility = View.GONE; refresher.isRefreshing = false
    if (urlEdit.visibility == View.VISIBLE) endEdit() else showAddress(w.url ?: t.url)
    setBarCollapsed(false); updateTabButton()
    return !restored
}

internal fun MainActivity.switchTab(id: Long) {
    val t = tabs.list.byId(id) ?: return
    if (t.id != tabs.list.cur()?.id || !tabs.isLive(id)) {
        captureThumb() // the page being left keeps its current picture in the switcher
        tabs.list.select(id)
        if (showTab(t)) openAddress(t.url.ifEmpty { StartPage.URL }) // (a saved page opens as its file again)
        tabs.enforceLimit()
    }
    tabs.persist()
}

/**
 * New tab with [url] (null = start page). In the background it only sleeps until picked: nothing loads until then.
 * A link opened from a private tab opens in a private tab ([newTab] with private = true).
 */
internal fun MainActivity.newTab(url: String?, select: Boolean = true) = newTab(url, select, isPrivate(web))

internal fun MainActivity.newTab(url: String?, select: Boolean, private: Boolean) {
    if (private && !privateTabs.supported) { noPrivateTabs(); return }
    val t = tabs.list.add(url ?: "", select = false, private = private)
    if (select) switchTab(t.id)
    else { tabs.persist(); updateTabButton(); snack(if (private) "فُتح في علامة خاصة في الخلفية" else "فُتح في علامة تبويب في الخلفية", "عرض") { switchTab(t.id) } }
}

/** «علامة خاصة جديدة» (PrivateTabs): without WebView profiles on this phone it says so, and opens nothing that would only look private. */
internal fun MainActivity.newPrivateTab() = newTab(null, true, true)

private fun MainActivity.noPrivateTabs() {
    addLog("[AIB] private tabs: this WebView has no profiles (${androidx.webkit.WebViewCompat.getCurrentWebViewPackage(this)?.let { "${it.packageName} ${it.versionName}" } ?: "?"})")
    android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
        .setTitle("العلامات الخاصة غير متاحة على هذا الهاتف")
        .setMessage("تحتاج نسخة أحدث من «Android System WebView» تفصل ملفات تعريف الارتباط وبيانات المواقع لكل علامة خاصة. لن يفتح المتصفح علامة تبدو خاصة وهي ليست كذلك.\n\nحدّث WebView من متجر Play ثم أعد فتح المتصفح.")
        .setNegativeButton("حسناً", null)
        .setPositiveButton("فتح المتجر") { _, _ -> openWebViewStore() }.show()
}

/** After a tab closed: when no private tab is left, what their sites stored goes now (cookies, site storage, cache); the empty
 *  profile is deleted at the next start (PrivateTabs). */
private fun MainActivity.privateEnded() {
    if (!tabs.hasPrivate()) wipePrivate()
}

/** What the private tabs' sites stored goes (no private tab is left, or the screen that had them is being destroyed). */
internal fun MainActivity.wipePrivate() {
    if (privateTabs.name == null) return
    // a film of a private tab still playing (picture in picture): no cookies at all from now on, never the browser's
    if (WebViewCookies.private != null) WebViewCookies.private = WebViewCookies.Private(null)
    privateTabs.end { n -> // the cache: through a WebView of that profile, made for this and gone at once
        WebView(this).also { androidx.webkit.WebViewCompat.setProfile(it, n) }.apply { clearCache(true); destroy() }
    }
    Reader.clearPrivate()
}

internal fun MainActivity.closeTab(id: Long) {
    val gone = tabs.list.byId(id)?.copy()
    if (tabs.list.cur()?.id == id) {
        val i = tabs.list.indexOf(id)
        // the next tab takes its place (the one before if it was the last); closing the only tab leaves a new start page
        val next = tabs.list.tabs.getOrNull(i + 1) ?: tabs.list.tabs.getOrNull(i - 1) ?: tabs.list.add("", select = false)
        switchTab(next.id)
    }
    tabs.close(id); tabs.persist(); updateTabButton()
    if (gone?.private == true) { privateEnded(); return } // no «تراجع»: the page is not kept anywhere, by design
    // «تراجع» brings the page back (its address; the tab's back history went with it)
    if (gone != null && gone.url.isNotEmpty() && !StartPage.isStart(gone.url))
        snack("أُغلقت: ${gone.title.ifBlank { Uri.parse(gone.url).host ?: gone.url }}", "تراجع", over = tabsSheet?.dialog) {
            tabs.list.add(gone.url, gone.title, select = false); tabs.persist(); updateTabButton(); tabsSheet?.takeIf { it.dialog.isShowing }?.refresh()
        }
}

internal fun MainActivity.closeAllTabs() {
    val keep = tabs.list.add("", select = false)
    switchTab(keep.id)
    for (t in tabs.list.tabs.toList()) if (t.id != keep.id) tabs.close(t.id)
    tabs.persist(); updateTabButton(); Reader.clear(); privateEnded()
}

internal fun MainActivity.updateTabButton() {
    if (!tabBtnReady) return
    val n = tabs.list.size
    val priv = tabs.list.cur()?.private == true // a private tab on screen: the button in the AI colour
    tabBtn.text = if (n > 99) "∞" else "$n"
    tabBtn.setTextColor(if (priv) Ui.AI else Ui.ACTION)
    (tabBtn.background as? android.graphics.drawable.GradientDrawable)?.setStroke(dp(2), if (priv) Ui.AI else Ui.ACTION)
    (tabBtn.parent as? View)?.contentDescription = if (priv) "علامات التبويب: $n، أنت في علامة خاصة" else "علامات التبويب: $n"
}

internal fun MainActivity.showTabs() {
    captureThumb()
    var sheet: Ui.Sheet? = null
    sheet = BrowseSheets.tabs(this, { tabs.list.tabs.toList() }, { tabs.list.cur()?.id }, card = { t, cur, dismiss ->
        val fresh = t.url.isEmpty() || StartPage.isStart(t.url)
        val host = if (fresh) "" else Uri.parse(t.url).host?.removePrefix("www.") ?: ""
        val sub = host.ifEmpty { "صفحة جديدة" }.let { if (t.private) "خاصة · $it" else it }
        pageCard(t.url.ifEmpty { StartPage.URL }, if (fresh) "صفحة جديدة" else t.title.ifBlank { host }, sub, histGen,
            onOpen = { dismiss(); switchTab(t.id) },
            onRemove = { closeTab(t.id); histGen++; sheet?.refresh() }, removeDesc = if (t.private) "إغلاق العلامة الخاصة" else "إغلاق علامة التبويب",
            openDesc = if (t.private) "فتح علامة خاصة" else "فتح علامة تبويب").also {
            // the tab on screen: outlined; a private tab: in the AI colour
            if (cur || t.private) it.background = Ui.round(this, Ui.CARD, 18).apply { setStroke(dp(if (cur) 2 else 1), if (t.private) Ui.AI else Ui.BLUE) }
        }
    }, onNew = { newTab(null, true, false) }, onNewPrivate = { newPrivateTab() }, onCloseAll = { closeAllTabs() })
    sheet.dialog.setOnDismissListener { histGen++; tabsSheet = null }
    tabsSheet = sheet
    sheet.show()
}

/** Long press on a link (or a linked picture). */
internal fun MainActivity.showLinkMenu(url: String) {
    if (!url.startsWith("http")) return
    BrowseSheets.linkMenu(this, url, onNewTab = { newTab(url) }, onBackground = { newTab(url, select = false) }, onCopy = { // (from a private tab: private tabs)
        (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("link", url))
        snack("تم نسخ الرابط")
    }).show()
}

/* ======================= bookmarks ======================= */
internal fun MainActivity.toggleBookmark() {
    val url = web.url
    if (url == null || !isWebPage(url)) { ActionLog.problem(ActionLog.Kind.NOOP, "إشارة مرجعية", "لا توجد صفحة ويب مفتوحة"); return }
    val added = Bookmarks.toggle(this, url, web.title ?: "")
    if (added) snack("أُضيفت إلى الإشارات المرجعية", "عرض") { showBookmarks() } else snack("أُزيلت من الإشارات المرجعية")
    updateStar()
}

internal fun MainActivity.updateStar() {
    if (!starBtnReady) return
    val on = Bookmarks.load(this).contains(web.url)
    starBtn.setImageResource(if (on) R.drawable.ic_star_fill else R.drawable.ic_star)
    starBtn.imageTintList = ColorStateList.valueOf(if (on) Ui.LINK else Ui.SECONDARY)
    starBtn.contentDescription = if (on) "إزالة من الإشارات المرجعية" else "إضافة إلى الإشارات المرجعية"
}

internal fun MainActivity.showBookmarks() { bookmarkSheet("").show() }
/** one folder's sheet on its own */
internal fun MainActivity.showBookmarkFolder(folder: String) { bookmarkSheet(folder).show() }
private fun MainActivity.bookmarkSheet(folder: String) = BrowseSheets.bookmarks(this, { Bookmarks.load(this) },
    save = { Bookmarks.save(this, it); updateStar() }, onOpen = { load(it) }, importFile = { importBookmarks() }, folder = folder)

/* ======================= site settings and permissions ======================= */
internal fun MainActivity.showSiteSettings() {
    val host = Uri.parse(web.url ?: "").host
    if (host == null || !isWebPage(web.url)) { snack("افتح موقعاً أولاً"); return }
    BrowseSheets.siteSettings(this, host.removePrefix("www."), get = { policy(host) }, g = BrowseSheets.Globals(adblockOn, on("enabled"), on("dark"), on("popups"), on("cookies"))) { p, reload ->
        setPolicy(host, p)
        if (reload) web.reload()
    }.show()
}

internal fun MainActivity.setPolicy(host: String?, p: SitePolicy) {
    policies = policies.with(host, p); SitePolicyStore.save(this, policies)
    registerScript() // page scripts read the site rules at document start
    for (w in liveViews()) applySite(w, tabHost(w))
}

internal fun MainActivity.showPermissionPrompt(host: String, what: String, remember: Boolean, decide: (Int) -> Unit) = BrowseSheets.permissionPrompt(this, host.removePrefix("www."), what, remember, decide).show()
