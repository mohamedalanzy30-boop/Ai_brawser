import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.webkit.ProxyStub
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.ProxyNet
import com.aib.browser.TabManager
import com.aib.browser.shield.AesGcmBox
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyType
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.net.Authenticator
import java.net.ProxySelector
import javax.crypto.KeyGenerator

/**
 * Android killed the browser in the background and a link from another app brings it back: Android recreates the screen
 * (savedInstanceState) and hands the link to onNewIntent right after onCreate. When the first page has to wait (a proxy
 * being put into WebView, or «مسح عند الخروج»), the session must not be put back over the link's tab: the link opens in
 * its own tab once the start runs, and the old page sleeps in its tab.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class LinkAfterKillTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val selector0 = ProxySelector.getDefault()
    private val auth0: Authenticator? = Authenticator.getDefault()
    private val loader0 = ProxyNet.guardLoader
    private val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()

    @Before fun before() {
        clean()
        ProxyNet.box = AesGcmBox { key }
        ProxyNet.guardLoader = { "/* guard */\nwindow.__aibGuard = 1;" }
        WebViewFeature.supported += listOf(WebViewFeature.PROXY_OVERRIDE, WebViewFeature.DOCUMENT_START_SCRIPT)
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).putString("sessUrl", "https://old.example/page").commit()
    }
    @After fun after() { clean(); ProxySelector.setDefault(selector0); Authenticator.setDefault(auth0) }
    private fun clean() {
        ProxyNet.reset(); ProxyNet.box = null; ProxyNet.guardLoader = loader0; ProxyStub.reset(); WebViewCompat.scripts.clear(); WebViewCompat.failing = false
        WebViewFeature.supported.clear(); WebViewFeature.supported += WebViewFeature.defaults
    }

    @Test fun aLinkThatCameWhileTheStartWaitedIsNotLoadedOver() {
        val s = ProxyNet.store(app); s.save(ProxyConfig(1, ProxyType.HTTP, "proxy1.example", 8080)); s.active = 1
        ProxyStub.hold = true // the proxy is being put into WebView: the first page waits for its confirmation
        val ctl = Robolectric.buildActivity(MainActivity::class.java).also {
            val a = it.get(); a.setTheme(android.R.style.Theme_DeviceDefault_NoActionBar)
            App.set(a, "cookieJs\$delegate", lazyOf("/* cookies */")); App.set(a, "bundle\$delegate", lazyOf("/* engine */"))
            App.set(a, "tapAsset\$delegate", lazyOf("/* tap */"))
        }
        ctl.setup(Bundle()) // recreated by Android: a saved state
        val a = ctl.get()
        val link = "https://news.example/story/7"
        ctl.newIntent(Intent(Intent.ACTION_VIEW, Uri.parse(link)))
        ProxyStub.release(); ShadowLooper.idleMainLooper()
        val tabs = App.get<TabManager>(a, "tabs")
        assertEquals("the link is what shows", link, shadowOf(App.web(a)).lastLoadedUrl)
        assertEquals(link, tabs.list.cur()!!.url)
        assertEquals("the old page sleeps in its own tab, once", listOf("https://old.example/page", link), tabs.list.tabs.map { it.url })
        ctl.pause().stop().destroy()
    }

    /** The same wait after a renderer crash (the crashed page is reloaded first) or for a web test: the link still opens,
     *  in its own tab, instead of being dropped. */
    @Test fun aLinkThatCameWhileACrashedPageWasReloadedStillOpens() {
        app.getSharedPreferences("enhance", 0).edit().putString("restoreUrl", "https://crashed.example/page").commit()
        val s = ProxyNet.store(app); s.save(ProxyConfig(1, ProxyType.HTTP, "proxy1.example", 8080)); s.active = 1
        ProxyStub.hold = true
        val ctl = Robolectric.buildActivity(MainActivity::class.java).also {
            val a = it.get(); a.setTheme(android.R.style.Theme_DeviceDefault_NoActionBar)
            App.set(a, "cookieJs\$delegate", lazyOf("/* cookies */")); App.set(a, "bundle\$delegate", lazyOf("/* engine */"))
            App.set(a, "tapAsset\$delegate", lazyOf("/* tap */"))
        }
        ctl.setup(Bundle()) // recreate() after the renderer crash
        val a = ctl.get()
        val link = "https://news.example/story/8"
        ctl.newIntent(Intent(Intent.ACTION_VIEW, Uri.parse(link)))
        ProxyStub.release(); ShadowLooper.idleMainLooper()
        val tabs = App.get<TabManager>(a, "tabs")
        val urls = tabs.list.tabs.map { it.url }
        assertEquals("the link is what shows", link, tabs.list.cur()!!.url)
        assertEquals("once", 1, urls.count { it == link })
        assertEquals("two tabs: the crashed page's and the link's", 2, urls.size)
        assertEquals("the crashed page was reloaded", true, tabs.liveViews().any { shadowOf(it).lastLoadedUrl == "https://crashed.example/page" })
        ctl.pause().stop().destroy()
    }
}
