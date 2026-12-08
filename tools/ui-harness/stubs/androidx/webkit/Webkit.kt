package androidx.webkit
import android.content.Context
import android.content.pm.PackageInfo
import android.webkit.WebSettings
import android.webkit.WebView
interface ScriptHandler { fun remove() }
object WebViewFeature {
    const val DOCUMENT_START_SCRIPT = "DOCUMENT_START_SCRIPT"
    const val SAFE_BROWSING_ENABLE = "SAFE_BROWSING_ENABLE"
    const val ALGORITHMIC_DARKENING = "ALGORITHMIC_DARKENING"
    const val REQUESTED_WITH_HEADER_ALLOW_LIST = "REQUESTED_WITH_HEADER_ALLOW_LIST"
    const val USER_AGENT_METADATA = "USER_AGENT_METADATA"
    /** Safe Browsing only: what the app asked for is recorded (WebSettingsCompat.safeBrowsing) */
    @JvmStatic fun isFeatureSupported(f: String) = f == SAFE_BROWSING_ENABLE
}
object WebViewCompat {
    @JvmStatic fun addDocumentStartJavaScript(w: WebView, s: String, o: Set<String>): ScriptHandler = object : ScriptHandler { override fun remove() {} }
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
