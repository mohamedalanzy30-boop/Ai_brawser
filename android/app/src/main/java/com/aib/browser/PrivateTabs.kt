package com.aib.browser

import android.annotation.SuppressLint
import android.content.SharedPreferences
import android.webkit.CookieManager
import android.webkit.WebView
import androidx.webkit.Profile
import androidx.webkit.ProfileStore
import androidx.webkit.WebStorageCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

/**
 * Private tabs (plan 4): their pages, and pop-ups opened from them, use a WebView profile of their own (cookies, site
 * storage, cache, service workers). When the last private tab closes, what the sites stored in it is wiped in place ([end]);
 * the profile itself is deleted at the next start of the app: WebView refuses to delete a profile this process has loaded
 * (ProfileStore.deleteProfile: IllegalStateException). Each run of private tabs gets a new profile name, so a profile left
 * for the next start is never used again. Nothing about their pages is kept by the app: no history, page pictures, saved tab or session,
 * «أكمل المشاهدة», remembered site permissions, or site names in the problems log.
 *
 * Needs WebView's multi-profile support (a recent Android System WebView); without it the browser says so and offers
 * nothing that would only look private.
 */
internal class PrivateTabs(private val prefs: SharedPreferences, private val log: (String) -> Unit) {
    val supported: Boolean get() = WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)
    /** the profile of the private tabs open now (null = none) */
    var name: String? = null; private set
    /** the WebViews of private tabs and of pop-ups opened from them (any thread: the page bridge asks too) */
    private val views = java.util.Collections.synchronizedSet(java.util.Collections.newSetFromMap(java.util.WeakHashMap<WebView, Boolean>()))
    fun owns(w: WebView) = w in views
    private var made = 0
    fun drop(w: WebView) { views.remove(w) }

    /** A new WebView of a private tab or pop-up: before anything else is done with it. Throws without WebView profiles. */
    @SuppressLint("ApplySharedPref") // commit(): on disk before the profile exists, so a kill right after still finds it at the next start
    fun attach(w: WebView) {
        if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) {
            val n = name ?: (PREFIX + System.currentTimeMillis() + "-" + (++made)).also {
                if (!prefs.edit().putBoolean("privateLeft", true).commit()) log("[AIB] private profile not noted on the disk: a kill now leaves it for a later start")
                // its service workers: the lists and the proxy gate of the normal profile (Workers)
                loaded += it // (from here on WebView will not delete it in this process)
                ProfileStore.getInstance().getOrCreateProfile(it).serviceWorkerController.setServiceWorkerClient(Workers.client); name = it
            }
            WebViewCompat.setProfile(w, n)
            views.add(w)
        } else throw IllegalStateException("no WebView profiles")
    }

    /** The private pages' cookies (for the native player and downloads opened from a private tab); main thread. */
    fun cookies(): CookieManager? {
        val n = name ?: return null
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) return null
        return try { ProfileStore.getInstance().getProfile(n)?.cookieManager } catch (e: Exception) { log("[AIB] private cookies: $e"); null }
    }

    /**
     * The last private tab closed: the cookies, site storage, location answers and cache of its profile go now (never the
     * browser's own profile); the empty profile is deleted by [sweep] at the next start. [cache] clears the HTTP cache of
     * the named profile (WebView.clearCache on a WebView of that profile). Main thread.
     */
    fun end(cache: (String) -> Unit) {
        val n = name ?: return
        name = null
        if (!n.startsWith(PREFIX) || !WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) return
        try {
            val p = ProfileStore.getInstance().getProfile(n)
            if (p == null || p.name != n || p.name == Profile.DEFAULT_PROFILE_NAME) return
            p.cookieManager.removeAllCookies(null); p.cookieManager.flush()
            p.webStorage.deleteAllData()
            p.geolocationPermissions.clearAll()
            if (WebViewFeature.isFeatureSupported(WebViewFeature.DELETE_BROWSING_DATA)) WebStorageCompat.deleteBrowsingData(p.webStorage) { }
            cache(n)
            log("[AIB] private profile wiped (deleted at the next start)")
        } catch (e: Exception) { log("[AIB] private profile wipe: $e") }
    }

    /**
     * Deletes every private profile left by an earlier run of the app. Main thread; does nothing unless one may be left (a
     * flag in prefs). Profiles this process loaded are kept for the next start (WebView refuses them). Returns false when
     * one is still there.
     */
    fun sweep(): Boolean {
        if (!prefs.getBoolean("privateLeft", false)) return true
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) return true
        var left = name != null
        try {
            val store = ProfileStore.getInstance()
            for (n in store.allProfileNames) if (n.startsWith(PREFIX) && n != name) {
                if (n in loaded) { left = true; continue }
                try { store.deleteProfile(n); log("[AIB] private profile deleted") }
                catch (e: IllegalStateException) { left = true; log("[AIB] private profile still in use, deleted later: $e") }
            }
        } catch (e: Exception) { left = true; log("[AIB] private profiles: $e") }
        if (!left) prefs.edit().remove("privateLeft").apply()
        return !left
    }

    companion object {
        const val PREFIX = "aib-private-"
        /** the private profiles this process has loaded: WebView deletes none of them before the process ends */
        internal val loaded: MutableSet<String> = java.util.Collections.synchronizedSet(HashSet())
    }
}
