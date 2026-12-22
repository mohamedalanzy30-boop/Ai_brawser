package com.aib.browser

import android.webkit.CookieManager
import java.net.CookieHandler
import java.net.URI

/**
 * java.net's cookie jar is the WebView's: HttpURLConnection (the native player's media3 stack, the playlist probe) asks it for
 * every request AND every redirect hop, and each host gets only the cookies that belong to it, Secure/HttpOnly rules included.
 * (The player used to be handed the stream host's cookies once and send them to every host it contacted: subtitle files named
 * by the page, CDN hops, redirects.) Nothing is stored back: a media request never sets a cookie in the browser.
 * The app's own requests (block-list update, NPU pack download, the daily update check) are not the browsing's: they run in
 * [without], and send no cookie at all. Per thread, so a film or a download on another thread keeps its cookies.
 */
internal object WebViewCookies : CookieHandler() {
    /** a private tab's cookies (its WebView profile's; [m] null = none at all) */
    class Private(val m: CookieManager?)
    /**
     * Whose cookies are sent: null = the browser's (WebView's default profile); set while the native player plays a film
     * from a private tab (PrivateTabs), so that film never carries the person's ordinary cookies.
     */
    @Volatile var private: Private? = null

    /** A player starting: a private tab's film with no cookie store set (Android recreated the player in a new process, before
     *  the browser) takes no cookies at all, never the browser's. */
    fun forFilm(privateFilm: Boolean) { if (privateFilm && private == null) private = Private(null) }

    private val none = ThreadLocal<Boolean>()
    /** [block] (and every request it makes on this thread, redirects included) sends no cookie; nothing is ever stored ([put]) */
    fun <T> without(block: () -> T): T {
        val was = none.get()
        none.set(true)
        try { return block() } finally { if (was == true) none.set(true) else none.remove() }
    }

    private class Owner(val cookies: Private?)
    private val fixed = ThreadLocal<Owner>()
    /**
     * [block]'s requests on this thread (redirects included) carry [cookies] (null: the browser's) whatever [private] says by
     * then: a film's playlist probes can outlive the tab switch, or the film, that started them.
     */
    fun <T> asOwner(cookies: Private?, block: () -> T): T {
        val was = fixed.get()
        fixed.set(Owner(cookies))
        try { return block() } finally { if (was != null) fixed.set(was) else fixed.remove() }
    }

    override fun get(uri: URI, requestHeaders: MutableMap<String, MutableList<String>>): MutableMap<String, MutableList<String>> {
        if (none.get() == true) return mutableMapOf() // the app's own request
        val owner = fixed.get()
        val p = if (owner != null) owner.cookies else private
        val c = try { (if (p != null) p.m else CookieManager.getInstance())?.getCookie(uri.toString()) } catch (e: Exception) { null }
        return if (c.isNullOrEmpty()) mutableMapOf() else mutableMapOf("Cookie" to mutableListOf(c))
    }
    override fun put(uri: URI, responseHeaders: MutableMap<String, MutableList<String>>) {}
}
