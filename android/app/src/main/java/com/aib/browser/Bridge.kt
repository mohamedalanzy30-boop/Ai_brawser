package com.aib.browser

import android.content.Context
import android.webkit.WebView

/**
 * Small bridge for the in-page player controls (plan 5.4). Every frame of every site (ads in iframes too) can reach this
 * object, so every call but the blob: download's (keyed per download) carries the secret the app put into its own scripts
 * (MainActivity.tapNonce: engine.js, tapguard.js, the pull and share snippets) and a call without it is ignored. Those
 * scripts take the bridge and its functions at document start, before any page script, so a page that replaces them later
 * never gets the secret. Embedded players live in frames of other sites: the engine there calls with the secret too
 * (MainActivity.NONCE_JS: the top page and a frame of another origin than its parent's get it, other frames send '').
 * Each method stays limited to what the engine needs.
 */
class Bridge(private val a: MainActivity, private val owner: WebView) {
    /** pages in background tabs cannot open the player, keep the screen on or enter PiP */
    private fun front() = owner === a.web
    /** the call came from the app's own script */
    private fun ours(nonce: String) = a.tapNonceOk(nonce)
    @android.webkit.JavascriptInterface fun openNative(src: String, pos: Double, dur: Double, nonce: String) {
        // a tap in the last 4 s: the engine's button was pressed; a frame's script alone (an ad) cannot open the player
        if (ours(nonce) && front() && a.touchedWithin(4_000) && a.nativeAllowed(pressed = true)) a.ui.post { if (front()) a.openNative(src, pos, dur) }
    }
    /** auto mode: only switches when a real video address is known; otherwise the page keeps playing */
    @android.webkit.JavascriptInterface fun autoNative(src: String, pos: Double, dur: Double, nonce: String): Boolean {
        if (!ours(nonce) || !front() || !a.touchedWithin(30_000) || !a.on("autoNative") || a.pageHost in a.noNative) return false // the tap that started the film
        if (!src.startsWith("http") && a.media.isEmpty()) return false
        if (!a.nativeAllowed()) return false
        a.ui.post { a.openNative(src, pos, dur) }
        return true
    }
    /** true when openNative would find a real address for this video (an http source, or a stream the page loaded) */
    @android.webkit.JavascriptInterface fun canNative(src: String, nonce: String): Boolean = ours(nonce) && (src.startsWith("http") || a.mediaOf(owner).isNotEmpty())
    /** page engine (top frame): WebView has (or lacks) a WebGPU adapter -> device profile */
    @android.webkit.JavascriptInterface fun webgpu(ok: Boolean, nonce: String) { if (ours(nonce)) MediaGlue.webGpu(a, ok) }
    @android.webkit.JavascriptInterface fun playing(playing: Boolean, w: Int, h: Int, nonce: String) {
        if (!ours(nonce) || !front()) return
        a.videoPlaying = playing; if (playing) a.playingAt = android.os.SystemClock.uptimeMillis()
        if (w > 0 && h > 0) { val r = w.toDouble() / h; a.videoAspect = if (r > 2.39) android.util.Rational(239, 100) else if (r < 0.42) android.util.Rational(42, 100) else android.util.Rational(w, h) }
        a.ui.post { a.keepScreenOn(playing); a.updatePipParams(); a.updateGlass(); if (playing) a.setBarCollapsed(true) } // the bar steps aside for the film
    }
    /*
     * assets/tapguard.js, the three calls below: from the tab on screen only. The script reports what it saw on TRUSTED events (a real finger,
     * a real key), nothing a page script made up.
     */
    /** A tap landed on an invisible link / window: a NOTICE («حُظر انتقال إلى …» with «فتح»), and that address stops counting as a tapped link for a few seconds. Needs a real touch in the last 3 s. */
    @android.webkit.JavascriptInterface fun tapBlocked(url: String, nonce: String) {
        if (ours(nonce) && front() && a.touchedWithin(3_000)) a.tapNotice(owner, url)
    }
    /** The person submitted a GET form (a trusted submit after a tap on its button / Enter, the soft keyboard's Go key included): that form's site may be opened by the one navigation that follows, for 5 s. */
    @android.webkit.JavascriptInterface fun tapForm(action: String, nonce: String) {
        if (ours(nonce) && front() && action.length <= 2000) a.tapGuard.noteForm(action)
    }
    /** The finger (or Enter / TalkBack's double tap) was on this link, or on no link (""): what the hit test cannot tell for a linked picture. */
    @android.webkit.JavascriptInterface fun tapLink(href: String, nonce: String) {
        if (ours(nonce) && front() && href.length <= 4000) a.tapGuard.noteLink(href)
    }
    /** brightness / volume belong to the swipe gestures of the extra player tools: nothing happens unless those are on, a
     *  film plays in the tab on screen and the browser is in front; one call moves at most [MAX_STEP] */
    private fun gestureOk() = a.resumed && front() && a.videoPlaying && a.on("gestures")
    private val MAX_STEP = 0.2f
    @android.webkit.JavascriptInterface fun brightness(delta: Float, nonce: String): Float {
        if (!ours(nonce)) return 0f // (not even the current value)
        val lp = a.window.attributes
        val cur = if (lp.screenBrightness < 0) try { android.provider.Settings.System.getInt(a.contentResolver, android.provider.Settings.System.SCREEN_BRIGHTNESS) / 255f } catch (e: Exception) { 0.5f } else lp.screenBrightness
        if (!gestureOk() || delta.isNaN()) return cur
        val v = (cur + delta.coerceIn(-MAX_STEP, MAX_STEP)).coerceIn(0.02f, 1f)
        a.ui.post { a.window.attributes = a.window.attributes.also { it.screenBrightness = v } }
        return v
    }
    @android.webkit.JavascriptInterface fun volume(delta: Float, nonce: String): Float {
        if (!ours(nonce)) return 0f
        val am = a.getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
        val max = am.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC)
        val cur = am.getStreamVolume(android.media.AudioManager.STREAM_MUSIC)
        if (max <= 0) return 0f
        if (!gestureOk() || delta.isNaN()) return cur.toFloat() / max
        val next = (cur + Math.round(delta.coerceIn(-MAX_STEP, MAX_STEP) * max)).coerceIn(0, max)
        if (next != cur) am.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, next, 0)
        return next.toFloat() / max
    }
    /** the engine's PiP button: a tap in the last 4 s (a page clicking the button by script gets nothing), browser in front */
    @android.webkit.JavascriptInterface fun pip(nonce: String) { if (!ours(nonce) || !a.resumed || !front() || !a.touchedWithin(4_000)) return; a.ui.post { if (front() && a.resumed) a.enterPip() } }
    /** pull to refresh may start (the touched document is scrolled to its top). "No" needs no secret: it can only stop a refresh (as
     *  a page's CSS can in Chrome), and a frame of the page's own site, which gets no secret, must still stop it while it scrolls */
    @android.webkit.JavascriptInterface fun pullOk(ok: Boolean, nonce: String) { if (!ok || ours(nonce)) a.pullOk = ok }
    /* blob: downloads (saveBlob): only with the one-time key the app gave the page for a download the person started */
    @android.webkit.JavascriptInterface fun blobStart(key: String, size: Double, type: String) {
        val j = a.blobJobs[key] ?: return
        if (size > 2e9) { a.blobJobs.remove(key); a.ui.post { a.downloadFailed(java.io.IOException("file over 2 GB")) }; return }
        val mime = type.ifBlank { j.mime }
        try { j.target = Saver.create(a, Saver.nameFor(j.name, mime), mime) } catch (e: Exception) { a.blobJobs.remove(key); a.ui.post { a.downloadFailed(e) } }
    }
    @android.webkit.JavascriptInterface fun blobChunk(key: String, b64: String) {
        val j = a.blobJobs[key] ?: return; val tg = j.target ?: return
        try { val b = android.util.Base64.decode(b64, android.util.Base64.DEFAULT); tg.out.write(b); j.bytes += b.size }
        catch (e: Exception) { a.blobJobs.remove(key); Saver.finish(a, tg, false); a.ui.post { a.downloadFailed(e) } }
    }
    @android.webkit.JavascriptInterface fun blobEnd(key: String, ok: Boolean) {
        val j = a.blobJobs.remove(key) ?: return; val tg = j.target
        if (tg == null || !ok) { tg?.let { Saver.finish(a, it, false) }; a.ui.post { a.downloadFailed(null) }; return }
        val uri = try { Saver.finish(a, tg, true) } catch (e: Exception) { a.ui.post { a.downloadFailed(e) }; return }
        a.ui.post { a.saved(tg, uri) }
    }
    /** navigator.share() for sites (WebView has none): the phone's share sheet, where the person picks or cancels. The
     *  app's stand-in (SHARE_JS) calls only during a user gesture, read with the getter it took at document start. */
    @android.webkit.JavascriptInterface fun share(title: String, text: String, url: String, nonce: String) {
        val now = android.os.SystemClock.uptimeMillis()
        if (!ours(nonce) || !front() || now - a.lastShare < 2_000) return // one sheet at a time; background tabs cannot pop it up
        a.lastShare = now
        a.ui.post { a.shareText(title, listOf(text, url).filter { it.isNotBlank() }.joinToString("\n")) }
    }
    /**
     * Position of the film playing in the tab on screen (any frame, every 1.5 s; its end from the 'ended' event): restores
     * the session after Android closed the app, and fills «أكمل المشاهدة» for films watched in the site's own player too,
     * under the page's current address (pushState sites change it without a new page). Every frame reports here, so the
     * longest video of the page is the film: a shorter ad or widget clip cannot overwrite or end it. The last 20 s clear
     * both: reopening must not jump to the credits.
     */
    @android.webkit.JavascriptInterface fun position(t: Double, dur: Double, nonce: String) {
        if (!ours(nonce) || !front() || a.isPrivate(owner)) return // a private tab's films are not remembered (PrivateTabs)
        val page = a.pageUrl?.takeIf { it.startsWith("http") } ?: return
        if (!t.isFinite() || !dur.isFinite() || dur <= 0) return // live streams
        if (page != a.trackPage) { a.trackPage = page; a.trackDur = 0.0 }
        if (dur < a.trackDur - 1) return
        a.trackDur = Math.max(a.trackDur, dur)
        if (dur - t <= 20) { // finished
            if (a.sessPage == page) { a.sessPos = 0.0; a.sessPage = null }
            if (dur >= 300) Resume.remove(a, page) // entries exist only for films of 5 min or more (Resume.save)
            return
        }
        if (t > 5) { a.sessPos = t; a.sessPage = page }
        // players report from second 0: below 30 s Resume.save would delete the saved spot before the seek to it lands
        if (t < 30) return
        val now = android.os.SystemClock.elapsedRealtime()
        if (page == a.lastResumePage && now - a.lastResumeAt < 10_000) return
        a.lastResumeAt = now; a.lastResumePage = page
        Resume.save(a, page, a.pageTitle, (t * 1000).toLong(), (dur * 1000).toLong())
    }
}
