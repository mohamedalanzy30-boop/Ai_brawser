package androidx.webkit
import android.content.Context
import android.content.pm.PackageInfo
import android.webkit.WebSettings
import android.webkit.WebView
import java.util.concurrent.Executor
interface ScriptHandler { fun remove() }
object WebViewFeature {
    const val DOCUMENT_START_SCRIPT = "DOCUMENT_START_SCRIPT"
    const val SAFE_BROWSING_ENABLE = "SAFE_BROWSING_ENABLE"
    const val ALGORITHMIC_DARKENING = "ALGORITHMIC_DARKENING"
    const val REQUESTED_WITH_HEADER_ALLOW_LIST = "REQUESTED_WITH_HEADER_ALLOW_LIST"
    const val USER_AGENT_METADATA = "USER_AGENT_METADATA"
    const val PROXY_OVERRIDE = "PROXY_OVERRIDE"
    /** What the installed WebView supports: Safe Browsing only, as before. Tests of the proxy add PROXY_OVERRIDE / DOCUMENT_START_SCRIPT here. */
    val supported: MutableSet<String> = mutableSetOf(SAFE_BROWSING_ENABLE)
    @JvmStatic fun isFeatureSupported(f: String) = f in supported
}
object WebViewCompat {
    /** every document-start script that was added and not removed, per WebView (the real call hands the script to the WebView) */
    val scripts = java.util.WeakHashMap<WebView, MutableList<String>>()
    /** the origin rules of the last addDocumentStartJavaScript call */
    var lastOrigins: Set<String> = emptySet()
    /** tests: the call throws (a destroyed pop-up, a dead renderer) */
    @JvmField var failing = false
    @JvmStatic fun addDocumentStartJavaScript(w: WebView, s: String, o: Set<String>): ScriptHandler {
        if (failing) throw IllegalStateException("renderer is gone")
        scripts.getOrPut(w) { ArrayList() }.add(s); lastOrigins = o
        return object : ScriptHandler { override fun remove() { scripts[w]?.remove(s) } }
    }
    @JvmStatic fun getCurrentWebViewPackage(c: Context): PackageInfo? = null
}
object WebSettingsCompat {
    val safeBrowsing = java.util.WeakHashMap<WebSettings, Boolean>()
    @JvmStatic fun setSafeBrowsingEnabled(s: WebSettings, b: Boolean) { safeBrowsing[s] = b }
    @JvmStatic fun setAlgorithmicDarkeningAllowed(s: WebSettings, b: Boolean) {}
    @JvmStatic fun setRequestedWithHeaderOriginAllowList(s: WebSettings, o: Set<String>) {}
    @JvmStatic fun getUserAgentMetadata(s: WebSettings): UserAgentMetadata = UserAgentMetadata()
    @JvmStatic fun setUserAgentMetadata(s: WebSettings, m: UserAgentMetadata) {}
}
class UserAgentMetadata {
    class Builder(m: UserAgentMetadata? = null) {
        fun setMobile(b: Boolean) = this; fun setPlatform(p: String) = this; fun setPlatformVersion(v: String) = this; fun setModel(m: String) = this
        fun build() = UserAgentMetadata()
    }
}

/** androidx.webkit.ProxyConfig: the rules the app passes (what the real class hands to the WebView), nothing else. */
class ProxyConfig private constructor(val rules: List<Pair<String, String>>, val bypass: List<String>) {
    companion object {
        const val MATCH_ALL_SCHEMES = "*"
        const val MATCH_HTTP = "http"
        const val MATCH_HTTPS = "https"
        const val DIRECT = "direct://"
    }
    class Builder {
        private val r = ArrayList<Pair<String, String>>(); private val b = ArrayList<String>()
        fun addProxyRule(proxyUrl: String): Builder { r += proxyUrl to MATCH_ALL_SCHEMES; return this }
        fun addProxyRule(proxyUrl: String, schemeFilter: String): Builder { r += proxyUrl to schemeFilter; return this }
        fun addDirect(): Builder { r += DIRECT to MATCH_ALL_SCHEMES; return this }
        fun addBypassRule(bypassRule: String): Builder { b += bypassRule; return this }
        /** the real one adds the Chromium rule "<-loopback>" */
        fun removeImplicitRules(): Builder { b += "<-loopback>"; return this }
        fun build() = ProxyConfig(r.toList(), b.toList())
    }
}

/** What a test can do to the proxy override of the stand-in WebView: watch it, hold its confirmation, make it fail. */
object ProxyStub {
    var current: ProxyConfig? = null
    /** "set <rule>" / "clear" in the order they happened */
    val calls = ArrayList<String>()
    /** true: the listener is kept until [release] (the override is "not yet applied") */
    var hold = false
    var throwOnSet: RuntimeException? = null
    private var pending: (() -> Unit)? = null
    fun release() { pending?.invoke(); pending = null }
    fun reset() { current = null; calls.clear(); hold = false; throwOnSet = null; pending = null }
    internal fun run(e: Executor, l: Runnable) { if (hold) pending = { e.execute(l) } else e.execute(l) }
}

class ProxyController private constructor() {
    companion object {
        private val inst = ProxyController()
        @JvmStatic fun getInstance(): ProxyController = inst
    }
    fun setProxyOverride(c: ProxyConfig, e: Executor, l: Runnable) {
        ProxyStub.throwOnSet?.let { throw it }
        ProxyStub.current = c; ProxyStub.calls += "set " + c.rules.joinToString { it.second + ">" + it.first } + " bypass=" + c.bypass
        ProxyStub.run(e, l)
    }
    fun clearProxyOverride(e: Executor, l: Runnable) { ProxyStub.current = null; ProxyStub.calls += "clear"; ProxyStub.run(e, l) }
}
