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
    const val MULTI_PROFILE = "MULTI_PROFILE"
    const val DELETE_BROWSING_DATA = "DELETE_BROWSING_DATA"
    const val SERVICE_WORKER_BASIC_USAGE = "SERVICE_WORKER_BASIC_USAGE"
    const val SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST = "SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST"
    /** What every WebView of Android 7+ supports (the app needs 8): Safe Browsing and service worker requests. */
    val defaults = setOf(SAFE_BROWSING_ENABLE, SERVICE_WORKER_BASIC_USAGE, SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST)
    /** What the installed WebView supports. Tests of the proxy add PROXY_OVERRIDE / DOCUMENT_START_SCRIPT here. */
    val supported: MutableSet<String> = defaults.toMutableSet()
    @JvmStatic fun isFeatureSupported(f: String) = f in supported
}
object WebViewCompat {
    /** every document-start script that was added and not removed, per WebView (the real call hands the script to the WebView) */
    val scripts = java.util.WeakHashMap<WebView, MutableList<String>>()
    /** the origin rules of the last addDocumentStartJavaScript call */
    var lastOrigins: Set<String> = emptySet()
    /** tests: the call throws (a destroyed pop-up, a dead renderer) */
    @JvmField var failing = false
    /** was destroy() called on it? (App.start: Robolectric's shadow knows) */
    @JvmField var destroyed: (WebView) -> Boolean = { false }
    @JvmStatic fun addDocumentStartJavaScript(w: WebView, s: String, o: Set<String>): ScriptHandler {
        if (failing) throw IllegalStateException("renderer is gone")
        scripts.getOrPut(w) { ArrayList() }.add(s); lastOrigins = o
        return object : ScriptHandler { override fun remove() {
            if (destroyed(w)) throw InternalError("a script of a destroyed WebView removed: the real one ends the whole app (SIGSEGV in its own code)")
            scripts[w]?.remove(s)
        } }
    }
    @JvmStatic fun getCurrentWebViewPackage(c: Context): PackageInfo? = null
    /** the real call ties [w] to the profile for good; it must come before anything else is done with the WebView */
    @JvmStatic fun setProfile(w: WebView, name: String) {
        if (WebViewFeature.MULTI_PROFILE !in WebViewFeature.supported) throw UnsupportedOperationException("no MULTI_PROFILE")
        check(w !in ProfileStub.byView) { "setProfile twice" }
        if (name != Profile.DEFAULT_PROFILE_NAME) check(name in ProfileStub.profiles) { "no profile $name" }
        ProfileStub.byView[w] = name
    }
    @JvmStatic fun getProfile(w: WebView): Profile = ProfileStub.byView[w]?.let { ProfileStub.profiles[it] } ?: ProfileStub.default
}

/** androidx.webkit.Profile: the part the app uses (a profile's own cookie jar, site storage, location answers, service workers) */
interface Profile {
    val name: String
    val cookieManager: android.webkit.CookieManager
    val webStorage: android.webkit.WebStorage
    val geolocationPermissions: android.webkit.GeolocationPermissions
    val serviceWorkerController: android.webkit.ServiceWorkerController
    companion object { const val DEFAULT_PROFILE_NAME = "Default" }
}
/** androidx.webkit.ProfileStore (UI thread) */
interface ProfileStore {
    fun getOrCreateProfile(name: String): Profile
    fun getProfile(name: String): Profile?
    val allProfileNames: List<String>
    /** throws IllegalStateException for a profile this process loaded (getOrCreateProfile / getProfile), as the real one does */
    fun deleteProfile(name: String): Boolean
    companion object { @JvmStatic fun getInstance(): ProfileStore = ProfileStub }
}
/** What a test sees of WebView profiles: the ones that exist, which WebView got which, and the deleted ones. */
object ProfileStub : ProfileStore {
    val default: Profile = StubProfile(Profile.DEFAULT_PROFILE_NAME)
    val profiles = LinkedHashMap<String, StubProfile>()
    val byView = java.util.WeakHashMap<WebView, String>()
    val deleted = ArrayList<String>()
    /** a profile WebView will not delete yet (a test sets it from its WebViews: one not destroyed keeps it in use) */
    var inUse: (String) -> Boolean = { false }
    /** the profiles this "process" loaded: WebView deletes none of them before the process ends ([newProcess]) */
    val loaded = HashSet<String>()
    fun reset() { profiles.clear(); byView.clear(); deleted.clear(); loaded.clear(); inUse = { false } }
    /** the app's process ended: what it loaded is on disk only (a test of the next start) */
    fun newProcess() { loaded.clear(); byView.clear() }
    override fun getOrCreateProfile(name: String): Profile = profiles.getOrPut(name) { StubProfile(name) }.also { loaded += name }
    override fun getProfile(name: String): Profile? = if (name == Profile.DEFAULT_PROFILE_NAME) default else profiles[name]?.also { loaded += name }
    override val allProfileNames: List<String> get() = listOf(Profile.DEFAULT_PROFILE_NAME) + profiles.keys
    override fun deleteProfile(name: String): Boolean {
        require(name != Profile.DEFAULT_PROFILE_NAME) { "the default profile cannot be deleted" }
        if (name in loaded) throw IllegalStateException("Cannot delete profile $name: it was loaded in this process")
        if (inUse(name)) throw IllegalStateException("profile $name is in use")
        return (profiles.remove(name) != null).also { if (it) deleted += name }
    }
}
class StubProfile(override val name: String) : Profile {
    override val cookieManager = StubCookies(); override val serviceWorkerController = StubWorkers()
    override val webStorage = StubStorage(); override val geolocationPermissions = StubGeo()
}
/** a profile's site storage: whether it was wiped (deleteAllData, or WebStorageCompat.deleteBrowsingData) */
class StubStorage : android.webkit.WebStorage() {
    var wiped = 0; var browsingDataDeleted = 0
    override fun deleteAllData() { wiped++ }
}
/** a profile's location answers: whether they were cleared */
class StubGeo : android.webkit.GeolocationPermissions() {
    var cleared = 0
    override fun clearAll() { cleared++ }
}
object WebStorageCompat {
    @JvmStatic fun deleteBrowsingData(storage: android.webkit.WebStorage, done: Runnable) {
        check(WebViewFeature.DELETE_BROWSING_DATA in WebViewFeature.supported) { "no DELETE_BROWSING_DATA" }
        (storage as? StubStorage)?.let { it.browsingDataDeleted++ }; done.run()
    }
}
/** a profile's service worker controller: the client the app gave it (a test asks it as WebView would) */
class StubWorkers : android.webkit.ServiceWorkerController() {
    var client: android.webkit.ServiceWorkerClient? = null
    override fun setServiceWorkerClient(client: android.webkit.ServiceWorkerClient?) { this.client = client }
    override fun getServiceWorkerWebSettings(): android.webkit.ServiceWorkerWebSettings = throw UnsupportedOperationException("not used by the app")
}

/** androidx.webkit's service worker API for WebView's own profile: the client the app set (WorkerStub.client) */
abstract class ServiceWorkerClientCompat { abstract fun shouldInterceptRequest(request: android.webkit.WebResourceRequest): android.webkit.WebResourceResponse? }
abstract class ServiceWorkerControllerCompat {
    abstract fun setServiceWorkerClient(client: ServiceWorkerClientCompat?)
    companion object { @JvmStatic fun getInstance(): ServiceWorkerControllerCompat = WorkerStub }
}
object WorkerStub : ServiceWorkerControllerCompat() {
    var client: ServiceWorkerClientCompat? = null
    override fun setServiceWorkerClient(client: ServiceWorkerClientCompat?) { this.client = client }
}
/** a cookie jar per host ("a=1; b=2"), enough to see whose cookies a request got */
class StubCookies : android.webkit.CookieManager() {
    val jar = HashMap<String, String>()
    private fun host(u: String?) = u?.let { android.net.Uri.parse(it).host }
    override fun getCookie(url: String?): String? = host(url)?.let { jar[it] }
    override fun getCookie(url: String?, privateBrowsing: Boolean): String? = getCookie(url)
    override fun setCookie(url: String?, value: String?) { val h = host(url) ?: return; jar[h] = listOfNotNull(jar[h], value).joinToString("; ") }
    override fun setCookie(url: String?, value: String?, callback: android.webkit.ValueCallback<Boolean>?) { setCookie(url, value); callback?.onReceiveValue(true) }
    override fun setAcceptCookie(accept: Boolean) {}
    override fun acceptCookie() = true
    override fun setAcceptThirdPartyCookies(webview: WebView?, accept: Boolean) {}
    override fun acceptThirdPartyCookies(webview: WebView?) = true
    override fun removeSessionCookie() {}
    override fun removeSessionCookies(callback: android.webkit.ValueCallback<Boolean>?) { callback?.onReceiveValue(true) }
    override fun removeAllCookie() { jar.clear() }
    override fun removeAllCookies(callback: android.webkit.ValueCallback<Boolean>?) { jar.clear(); callback?.onReceiveValue(true) }
    override fun hasCookies() = jar.isNotEmpty()
    override fun hasCookies(privateBrowsing: Boolean) = hasCookies()
    override fun removeExpiredCookie() {}
    override fun flush() {}
    override fun allowFileSchemeCookiesImpl() = false
    override fun setAcceptFileSchemeCookiesImpl(accept: Boolean) {}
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
