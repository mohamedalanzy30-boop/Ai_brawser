package com.aib.browser

import android.annotation.SuppressLint
import android.content.SharedPreferences
import android.webkit.CookieManager
import android.webkit.WebView
import androidx.webkit.ProfileStore
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

/**
 * Private tabs (plan 4): their pages, and pop-ups opened from them, use a WebView profile of their own (cookies, site
 * storage, cache, service workers), deleted when the last private tab closes, or at the next start if the browser was
 * closed first. Each run of private tabs gets a new profile name, so a profile that could not be deleted yet is never
 * used again. Nothing about their pages is kept by the app: no history, page pictures, saved tab or session,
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
                prefs.edit().putBoolean("privateLeft", true).commit()
                // its service workers: the lists and the proxy gate of the normal profile (Workers)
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

    /** The last private tab closed: the profile is deleted by [sweep] once its WebViews are gone. */
    fun end() { name = null }

    /**
     * Deletes every private profile not in use now. Main thread; does nothing unless one may be left (a flag in prefs).
     * Returns false when one is still there (in use: WebView lets go of a profile only once its WebViews are gone).
     */
    fun sweep(): Boolean {
        if (!prefs.getBoolean("privateLeft", false)) return true
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) return true
        var left = name != null
        try {
            val store = ProfileStore.getInstance()
            for (n in store.allProfileNames) if (n.startsWith(PREFIX) && n != name) {
                try { store.deleteProfile(n); log("[AIB] private profile deleted") }
                catch (e: IllegalStateException) { left = true; log("[AIB] private profile still in use, deleted later: $e") }
            }
        } catch (e: Exception) { left = true; log("[AIB] private profiles: $e") }
        if (!left) prefs.edit().remove("privateLeft").apply()
        return !left
    }

    companion object { const val PREFIX = "aib-private-" }
}
