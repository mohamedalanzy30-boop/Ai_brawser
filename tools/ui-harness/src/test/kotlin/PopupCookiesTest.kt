import android.graphics.Bitmap
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.webkit.CookieManager
import android.webkit.RoboCookieManager
import android.webkit.WebView
import com.aib.browser.MainActivity
import com.aib.browser.TabManager
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/** WebView's cookie manager that keeps each WebView's third-party switch (Robolectric's own forgets it and says false). */
@Implements(CookieManager::class)
class ShadowThirdPartyCookies {
    companion object {
        val third = java.util.WeakHashMap<WebView, Boolean>()
        private val manager = object : RoboCookieManager() {
            override fun setAcceptThirdPartyCookies(w: WebView, accept: Boolean) { third[w] = accept }
            override fun acceptThirdPartyCookies(w: WebView) = third[w] ?: false
        }
        @JvmStatic @Implementation fun getInstance(): CookieManager = manager
    }
}

/**
 * Pop-up windows (plan 5.6): third-party cookies follow the site rules, as in a tab. Before, every pop-up allowed them,
 * whatever the person had set: a sign-in window from a site set to block them still let a third party in.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml", shadows = [ShadowThirdPartyCookies::class])
class PopupCookiesTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val third get() = ShadowThirdPartyCookies.third

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
        third.clear()
        // the opening site and one sign-in service are set to block third-party cookies; the other services have no rule (allowed)
        SitePolicyStore.save(app, SitePolicies().with("news.example", SitePolicy(thirdPartyCookies = false)).with("appleid.apple.com", SitePolicy(thirdPartyCookies = false)))
    }
    @After fun done() { SitePolicyStore.save(app, SitePolicies()); third.clear() }

    /** a window the page at news.example opens after a tap, as WebView does */
    private fun window(a: MainActivity): WebView {
        val web = App.web(a); val t = web.WebViewTransport()
        assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }))
        return t.webView
    }

    @Test fun popUpWindowsFollowTheSiteRulesForThirdPartyCookies() {
        val a = App.start().get(); App.listsLoaded(a)
        val tabs: TabManager = App.get(a, "tabs"); tabs.setHost(App.web(a), "www.news.example")
        val pw = window(a)
        assertEquals("the opener's rule while the window has no address yet (it was always allowed)", false, third[pw])

        // the first address is a sign-in service: the window shows, under that service's own rule
        assertFalse(shadowOf(pw).webViewClient.shouldOverrideUrlLoading(pw, App.req("https://accounts.google.com/o/oauth2/auth")))
        ShadowLooper.idleMainLooper(); assertTrue(ShadowDialog.getLatestDialog().isShowing)
        assertEquals("accounts.google.com has no rule: allowed", true, third[pw])

        // inside the sign-in window each page gets its site's rule, as a tab does
        val client = shadowOf(pw).webViewClient
        assertFalse(client.shouldOverrideUrlLoading(pw, App.req("https://appleid.apple.com/auth/authorize")))
        assertEquals("appleid.apple.com is set to block them", false, third[pw])
        assertFalse(client.shouldOverrideUrlLoading(pw, App.req("https://accounts.google.com/signin")))
        assertEquals(true, third[pw])
        assertFalse("pieces of a page change nothing", client.shouldOverrideUrlLoading(pw, App.req("https://www.news.example/x.js", main = false)))
        assertEquals(true, third[pw])
        assertFalse("back to the opening site", client.shouldOverrideUrlLoading(pw, App.req("https://www.news.example/signed-in")))
        assertEquals(false, third[pw])
        client.onPageStarted(pw, "https://accounts.google.com/back", null as Bitmap?)
        assertEquals("a page that never asked (back, reload)", true, third[pw])
        assertTrue("a refused site changes nothing", client.shouldOverrideUrlLoading(pw, App.req("https://phish.example/login")))
        assertEquals(true, third[pw])
    }

    @Test fun aTabFollowsItsRuleAsBefore() {
        val a = App.start().get(); val web = App.web(a)
        // (navigations without a tap: a tap that is not on a link would be held by the tap guard)
        assertFalse(shadowOf(web).webViewClient.shouldOverrideUrlLoading(web, App.req("https://www.news.example/page", gesture = false)))
        assertEquals(false, third[web])
        assertFalse(shadowOf(web).webViewClient.shouldOverrideUrlLoading(web, App.req("https://other.example/page", gesture = false)))
        assertEquals(true, third[web])
    }
}
