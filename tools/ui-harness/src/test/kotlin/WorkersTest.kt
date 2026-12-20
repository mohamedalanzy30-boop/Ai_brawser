import android.webkit.WebResourceResponse
import androidx.webkit.ProfileStub
import androidx.webkit.ProxyStub
import androidx.webkit.StubWorkers
import androidx.webkit.WebViewFeature
import androidx.webkit.WorkerStub
import com.aib.browser.MainActivity
import com.aib.browser.ProxyNet
import com.aib.browser.shield.AesGcmBox
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyType
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.io.File
import java.net.Authenticator
import java.net.ProxySelector
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import javax.crypto.KeyGenerator

/**
 * Service workers (plan 5.2): a site's worker fetches apart from its pages, and WebView asks the profile's ServiceWorkerClient
 * about those requests, never the page's WebViewClient. They get the rules of a page's files: the ad and adult lists, the
 * proxy gate, no app files. WebView is a stand-in here (stubs/androidx/webkit): the test asks the client the app set, as
 * WebView would; that WebView really sends a worker's requests there is checked on the phone.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class WorkersTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val selector0 = ProxySelector.getDefault()
    private val auth0: Authenticator? = Authenticator.getDefault()

    @Before fun fresh() {
        WorkerStub.client = null
        SitePolicyStore.save(app, SitePolicies()) // (site rules are cached across tests: none from before, none left after)
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
    }
    @After fun done() {
        WebViewFeature.supported.clear(); WebViewFeature.supported += WebViewFeature.defaults; ProfileStub.reset(); SitePolicyStore.save(app, SitePolicies())
        ProxyNet.reset(); ProxyNet.box = null; ProxyStub.reset(); ProxySelector.setDefault(selector0); Authenticator.setDefault(auth0)
    }

    private fun start(): MainActivity {
        val a = App.start(scripts = true).get(); App.listsLoaded(a)
        App.set(a, "adHosts", setOf("known-ads.example"))
        return a
    }
    private fun ask(c: (android.webkit.WebResourceRequest) -> WebResourceResponse?, url: String, referer: String?) =
        c(App.req(url, main = false, gesture = false, headers = referer?.let { mapOf("Referer" to it) } ?: emptyMap()))
    /** a request of a worker of the normal profile, as WebView asks about it */
    private fun worker(url: String, referer: String? = "https://news.example/sw.js") = ask({ WorkerStub.client!!.shouldInterceptRequest(it) }, url, referer)
    private fun counters(a: MainActivity) = (App.call(a, "browserText") as String).substringAfter("workers=").substringBefore('\n')

    @Test fun aWorkersAdsAndAntiAdblockAreBlockedLikeAPagesFiles() {
        val a = start()
        assertNotNull("the normal profile has the filter (set before the first WebView)", WorkerStub.client)
        val before = a.blocked
        val ad = worker("https://known-ads.example/pixel.gif")
        assertNotNull("an ad host: answered by the app, nothing goes out", ad)
        assertEquals("a stand-in that looks normal, as for a page's files", 200, ad!!.statusCode)
        assertNotNull("a host under an ad host as well", worker("https://cdn.known-ads.example/tag.js"))
        assertNotNull("an anti-adblock library from the site itself", worker("https://news.example/js/blockadblock.js"))
        assertEquals("counted with the page blocks", before + 3, a.blocked)
        assertNull("the site's own files go out", worker("https://news.example/api/feed.json"))
        assertNull("other sites' files too", worker("https://cdn.other.example/app.js"))
        assertNull("a request without a Referer that is no ad", worker("https://news.example/offline.html", referer = null))
        assertEquals("seen/blocked in the phone report", "6/3", counters(a))
    }

    @Test fun theSitesOwnSwitchComesFromTheWorkersAddress() {
        val a = start()
        App.call(a, "setPolicy", "news.example", SitePolicy(adblock = false)) // «الموقع لا يعمل؟» on this site
        assertNull("blocking off for this site: its worker's ad requests go out", worker("https://known-ads.example/ad.js"))
        assertNotNull("another site's worker: the global switch", worker("https://known-ads.example/ad.js", "https://other.example/sw.js"))
        assertNotNull("no Referer (WebView left it out or the site dropped it): the global switch, never fewer rules",
            worker("https://known-ads.example/ad.js", referer = null))
        App.call(a, "setPolicy", "other.example", SitePolicy(adblock = false))
        assertNotNull("an ad host's worker gets no exception (a page on an ad host does)",
            worker("https://known-ads.example/ad.js", "https://known-ads.example/sw.js"))
    }

    @Test fun adultSitesAreBlockedForWorkersWhateverTheSiteRule() {
        val a = start()
        App.set(a, "adultOn", true); App.set(a, "adultHosts", setOf("adult.example"))
        App.call(a, "setPolicy", "news.example", SitePolicy(adblock = false))
        assertNotNull(worker("https://adult.example/v/1.mp4"))
        assertNotNull("its own worker as well", worker("https://www.adult.example/page", "https://www.adult.example/sw.js"))
        App.set(a, "adultOn", false)
        assertNull("the filter off: nothing of it is blocked", worker("https://adult.example/v/1.mp4"))
    }

    @Test fun theAppsOwnFilesAreNotForASitesWorker() {
        start()
        for (path in listOf("start", "thumb/0123456789abcdef.jpg", "engine.js")) {
            val r = worker("https://appassets.min.local/$path", "https://appassets.min.local/start")
            assertEquals(path, 404, r!!.statusCode)
        }
        assertNull("other schemes are WebView's (data:, blob:)", worker("data:text/plain,x"))
    }

    @Test fun aWantedProxyThatIsNotInForceStopsWorkersToo() {
        val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        ProxyNet.reset(); ProxyNet.box = AesGcmBox { key }
        // a proxy is wanted and this WebView cannot take it (no PROXY_OVERRIDE): failed, closed
        ProxyNet.store(app).apply { save(ProxyConfig(1, ProxyType.HTTP, "proxy1.example", 8080)); active = 1 }
        val a = start()
        for (u in listOf("https://news.example/api/feed.json", "http://news.example/x", "https://cdn.other.example/app.js")) {
            val r = worker(u)
            assertNotNull(u, r); assertEquals(u, 503, r!!.statusCode); assertEquals(u, "1", r.responseHeaders["X-AIB-Proxy"])
        }
        assertEquals("the app's files still never go out", 404, worker("https://appassets.min.local/start")!!.statusCode)
        assertEquals("4/3", counters(a))
    }

    @Test fun privateProfilesGetTheSameFilter() {
        WebViewFeature.supported += WebViewFeature.MULTI_PROFILE; ProfileStub.reset()
        val a = start(); val normal = WorkerStub.client
        App.call(a, "newPrivateTab")
        val name = ProfileStub.byView[App.web(a)]!!
        val c = (ProfileStub.profiles[name]!!.serviceWorkerController as StubWorkers).client
        assertNotNull("its profile's workers are filtered before its first page", c)
        fun priv(url: String, referer: String? = "https://news.example/sw.js") = ask({ c!!.shouldInterceptRequest(it) }, url, referer)
        assertNotNull(priv("https://known-ads.example/ad.js"))
        assertNull(priv("https://news.example/api/feed.json"))
        assertEquals(404, priv("https://appassets.min.local/start")!!.statusCode)
        assertTrue("the normal profile keeps its filter", normal != null && WorkerStub.client === normal)
        assertNotNull(worker("https://known-ads.example/ad.js"))
    }

    @Test fun withNoBrowserScreenNothingGoesOut() {
        val ctl = App.start(scripts = true); val a = ctl.get(); App.listsLoaded(a)
        val c = WorkerStub.client!!
        assertNull(worker("https://news.example/api/feed.json"))
        ctl.pause().stop().destroy()
        val r = c.shouldInterceptRequest(App.req("https://news.example/api/feed.json", main = false))
        assertEquals("the screen is closed: no lists, no proxy gate, so nothing", 503, r!!.statusCode)
    }

    @Test fun aWorkersRequestRightAfterAColdStartWaitsForTheAdList() {
        val a = start()
        val latch = CountDownLatch(1)
        App.set(a, "adHosts", emptySet<String>()); App.set(a, "adsReady", latch); App.set(a, "adListUntil", System.nanoTime() + 3_000_000_000L)
        val out = AtomicReference<WebResourceResponse?>(); val done = CountDownLatch(1)
        // WebView asks on one of its own threads (the wait is never on the main thread)
        val t = Thread { try { out.set(worker("https://known-ads.example/ad.js")) } finally { done.countDown() } }
        t.start()
        assertFalse("held while the list is being read", done.await(300, TimeUnit.MILLISECONDS))
        App.set(a, "adHosts", setOf("known-ads.example")); latch.countDown()
        assertTrue(done.await(5, TimeUnit.SECONDS)); t.join()
        assertNotNull("blocked once the list is there, not let through", out.get())
    }
}
