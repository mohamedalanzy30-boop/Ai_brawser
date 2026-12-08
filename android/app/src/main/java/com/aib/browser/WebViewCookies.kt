package com.aib.browser

import android.webkit.CookieManager
import java.net.CookieHandler
import java.net.URI

/**
 * java.net's cookie jar is the WebView's: HttpURLConnection (the native player's media3 stack, the playlist probe) asks it for
 * every request AND every redirect hop, and each host gets only the cookies that belong to it, Secure/HttpOnly rules included.
 * (The player used to be handed the stream host's cookies once and send them to every host it contacted: subtitle files named
 * by the page, CDN hops, redirects.) Nothing is stored back: a media request never sets a cookie in the browser.
 */
internal object WebViewCookies : CookieHandler() {
    override fun get(uri: URI, requestHeaders: MutableMap<String, MutableList<String>>): MutableMap<String, MutableList<String>> {
        val c = try { CookieManager.getInstance().getCookie(uri.toString()) } catch (e: Exception) { null }
        return if (c.isNullOrEmpty()) mutableMapOf() else mutableMapOf("Cookie" to mutableListOf(c))
    }
    override fun put(uri: URI, responseHeaders: MutableMap<String, MutableList<String>>) {}
}
