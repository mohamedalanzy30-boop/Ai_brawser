package com.aib.browser

import android.content.Context
import androidx.webkit.ProxyController
import androidx.webkit.WebViewFeature
import com.aib.browser.shield.AppProxySelector
import com.aib.browser.shield.AuthTries
import com.aib.browser.shield.KeystoreBox
import com.aib.browser.shield.ProxyAuthenticator
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import com.aib.browser.shield.ProxyStore
import com.aib.browser.shield.SecretBox
import java.net.Authenticator
import java.net.ProxySelector
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executor

/**
 * The person's proxy, process-wide (the screens come and go, WebView's override and java.net's defaults do not).
 *
 * Everything the app sends goes one of three ways while a proxy is wanted:
 *  - WebView pages and their sub-resources: ProxyController override for every scheme (this object), and nothing loads until it is
 *    confirmed ([gate]; PageClient / the pop-up clients answer every request with the explanation page until then);
 *  - the app's own java.net traffic (font passthrough, block-list update, playlist probes, NPU pack download, media3 in the native
 *    player, the daily update check): [AppProxySelector] + [ProxyAuthenticator], installed once by [install] (AibApp.onCreate, before any screen). Over
 *    an HTTP proxy only: Android's HTTP client resolves the target name locally before it talks SOCKS, so with SOCKS5 these
 *    are stopped ([appNote] says so where the person meets it);
 *  - what cannot be routed is switched off while the proxy is wanted: system DownloadManager downloads (MainActivity.download)
 *    and Safe Browsing (applySafeBrowsing: Google's check runs in Play services and would see the real address).
 * Nothing in here is ever logged: not the host, not the user, not the password.
 */
internal object ProxyNet {
    val gate = ProxyGate()
    /** the page's asset with the WebRTC guard (written by someone else); a proxy is refused without it (see [apply]) */
    const val GUARD_ASSET = "webrtc_guard.js"
    /** the address the explanation page's «إيقاف الوسيط» button points to (ProxyRuntime.confirmOff asks before it does anything) */
    const val OFF_URL = "aib:proxyoff"
    /** after this long without WebView's confirmation the proxy counts as failed (pages stay blocked) */
    const val CONFIRM_MS = 8_000L

    /** proxies being tested by «اختبار الاتصال» right now (their password is answered for the test only) */
    val testing = CopyOnWriteArrayList<ProxyConfig>()
    /** every answer to WebView's own proxy-password challenge counts here (at most 2 per proxy within 30 s, then cancel) */
    val webAuth = AuthTries()
    /** told on the main thread whenever the gate settles (ready, failed, off) */
    val listeners = CopyOnWriteArrayList<() -> Unit>()

    /** tests: another box (a software key), and another way to read the guard script */
    @Volatile var box: SecretBox? = null
    @Volatile var guardLoader: (Context) -> String? = { c -> try { c.assets.open(GUARD_ASSET).bufferedReader().use { it.readText() }.takeIf { it.isNotBlank() } } catch (e: Exception) { null } }

    @Volatile private var installed = false
    fun store(ctx: Context) = ProxyStore(ctx, box ?: KeystoreBox())

    /** Idempotent. Selector and authenticator first, so a failure reading the preferences can never leave the app connecting directly. */
    @Synchronized fun install(ctx: Context) {
        if (installed) return
        installed = true
        ProxySelector.setDefault(AppProxySelector(gate, ProxySelector.getDefault()))
        Authenticator.setDefault(ProxyAuthenticator(gate, { testing.toList() }, AuthTries()))
        try { load(ctx) } catch (e: Exception) { gate.broken(ProxyGate.Reason.BAD_CONFIG) } // a proxy may have been wanted: nothing connects
    }

    /** The wanted proxy from the preferences into the gate (APPLYING; [apply] makes it real). */
    fun load(ctx: Context) {
        val s = store(ctx); val n = s.active
        if (n == 0) { gate.off(); return }
        val slot = s.slot(n); val c = slot.config
        when {
            c == null -> gate.broken(ProxyGate.Reason.BAD_CONFIG)
            slot.passwordLost -> gate.broken(ProxyGate.Reason.NO_PASSWORD)
            else -> gate.want(c)
        }
    }

    /** tests only: back to a fresh process (the selector and authenticator are the caller's to restore) */
    fun reset() { installed = false; gate.off(); testing.clear(); webAuth.reset(); listeners.clear() }

    fun notifyListeners() { for (l in listeners) try { l() } catch (e: Exception) { android.util.Log.w("AIB", "[AIB] proxy state not shown: $e") } }

    /** Why the app's own connections (lists, playlist probes, the native player, NPU packs, the update check) are stopped now, in Arabic; null = they may go out. */
    fun appNote(): String? = when {
        !gate.blocksApp -> null
        gate.config == null -> "إعدادات الوسيط غير صالحة"
        else -> "مع SOCKS5 يحلّ أندرويد أسماء المواقع على جوالك فيكشفها، فتتوقف هذه الميزة. استعمل وسيط HTTP لها"
    }

    /**
     * Puts the wanted proxy into WebView: every scheme, no bypass. [gate] opens only when WebView confirms ([ex] runs its
     * listener); anything that cannot be checked or set is a failure, never a direct connection. [later] schedules the time limit.
     * Needs, besides the override itself, what keeps WebRTC from showing the real address: document-start scripts and the guard file.
     */
    fun apply(ctx: Context, ex: Executor, later: (Long, Runnable) -> Unit) {
        val c = gate.config ?: return
        val gen = gate.generation
        fun fail(why: ProxyGate.Reason) { if (gate.failed(gen, why)) notifyListeners() }
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)) return fail(ProxyGate.Reason.UNSUPPORTED)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return fail(ProxyGate.Reason.NO_SCRIPTS)
        if (guardLoader(ctx) == null) return fail(ProxyGate.Reason.NO_GUARD)
        try {
            val plan = c.plan(); val b = androidx.webkit.ProxyConfig.Builder()
            for (r in plan.rules) b.addProxyRule(r, androidx.webkit.ProxyConfig.MATCH_ALL_SCHEMES)
            for (x in plan.bypass) b.addBypassRule(x)
            if (plan.removeImplicitRules) b.removeImplicitRules()
            webAuth.reset()
            ProxyController.getInstance().setProxyOverride(b.build(), ex) { if (gate.applied(gen)) notifyListeners() }
        } catch (e: Exception) { return fail(ProxyGate.Reason.REJECTED) } // IllegalArgumentException (rule refused), UnsupportedOperationException: class only, never e.message
        later(CONFIRM_MS, Runnable { fail(ProxyGate.Reason.TIMEOUT) }) // no effect once the gate has left APPLYING
    }

    /** The person turned the proxy off: WebView goes back to direct. (Called after [ProxyGate.off].) */
    fun clear(ex: Executor, done: Runnable) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)) { ex.execute(done); return }
        try { ProxyController.getInstance().clearProxyOverride(ex, done) } catch (e: Exception) { ex.execute(done) }
    }
}
