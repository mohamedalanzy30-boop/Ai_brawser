import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import com.aib.browser.MainActivity
import com.aib.browser.StartPage
import com.aib.browser.TabManager
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * «إعدادات هذا الموقع»: «السماح بـJavaScript» and «إخفاء نوافذ الكوكيز» for one site (plan 4).
 * JavaScript is a WebView setting, so it must be right before a page of the site commits: set on every navigation that asks
 * shouldOverrideUrlLoading, and before the loads that ask nothing (back / forward, a restored tab or session).
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SiteSwitchesTest {
    // hosts of this test only: the site rules have a process-wide cache that outlives one test
    private val QUIET = "www.quiet.example"; private val LOUD = "loud.example"

    @Before fun clean() {
        val app = RuntimeEnvironment.getApplication()
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
    }
    @After fun forget() {
        val app = RuntimeEnvironment.getApplication()
        SitePolicyStore.save(app, listOf(QUIET, LOUD, StartPage.HOST, "accounts.google.com").fold(SitePolicyStore.load(app)) { p, h -> p.without(h) })
    }

    private fun start(): MainActivity = App.start().get().also { pageScripts(it); App.listsLoaded(it) }
    /** the harness serves no page scripts, and onPageStarted puts them in when WebView cannot at document start */
    private fun pageScripts(a: MainActivity) { App.set(a, "bundle\$delegate", lazyOf("/* engine */")); App.set(a, "cookieJs\$delegate", lazyOf("/* cookies */")) }
    private fun js(a: MainActivity) = App.web(a).settings.javaScriptEnabled
    private fun policy(a: MainActivity, host: String) = App.call(a, "policy", host) as SitePolicy
    /** [url] typed in the address bar opens in the tab on screen (WebView then starts it) */
    private fun open(a: MainActivity, url: String) {
        val w = App.web(a); App.call(a, "load", url, w, true)
        shadowOf(w).pushEntryToHistory(url); shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper()
    }
    /** the page on screen goes to [url] by itself (a link, location=...): WebView asks the app first */
    private fun follow(a: MainActivity, url: String) {
        val w = App.web(a)
        assertFalse("$url opens", shadowOf(w).webViewClient.shouldOverrideUrlLoading(w, App.req(url, gesture = false)))
        shadowOf(w).pushEntryToHistory(url); shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper()
    }
    /** taps the switch [label] in the site's sheet */
    private fun tapSwitch(a: MainActivity, label: String) {
        App.call(a, "showSiteSettings")
        val dlg = ShadowDialog.getLatestDialog()
        fun find(v: View): View? = if (v is TextView && v.text.toString() == label) v
            else (v as? ViewGroup)?.let { g -> (0 until g.childCount).firstNotNullOfOrNull { find(g.getChildAt(it)) } }
        var row: View = find(dlg.window!!.decorView) ?: throw AssertionError("the site's sheet has no «$label»")
        while (!row.isClickable) row = row.parent as View
        row.performClick(); ShadowLooper.idleMainLooper(); dlg.dismiss()
    }

    @Test fun theJavaScriptSwitchTurnsScriptsOffForThatSiteOnly() {
        val a = start()
        open(a, "https://$QUIET/a"); assertTrue("on by default", js(a))
        tapSwitch(a, "السماح بـJavaScript")
        assertEquals(false, policy(a, QUIET).javascript)
        assertFalse("off at once for the page on screen (it reloads)", js(a))
        open(a, "https://$LOUD/"); assertTrue("another site runs its scripts", js(a))
        follow(a, "https://news.quiet.example/b"); assertFalse("a link to the site's other hosts: off before the page commits", js(a))
        follow(a, "https://$LOUD/c"); assertTrue("and on again for a link away", js(a))
        assertNull(policy(a, LOUD).javascript)
        open(a, "https://$QUIET/d"); assertFalse(js(a))
        tapSwitch(a, "السماح بـJavaScript")
        assertNull("on again = no rule, as everywhere", policy(a, QUIET).javascript)
        assertTrue(js(a))
    }

    @Test fun theAppsOwnPagesAlwaysRunTheirScripts() {
        val a = start()
        App.call(a, "setPolicy", StartPage.HOST, SitePolicy(javascript = false)) // (an imported file could carry one)
        open(a, "https://$QUIET/"); App.call(a, "setPolicy", QUIET, SitePolicy(javascript = false)); assertFalse(js(a))
        App.call(a, "applySite", App.web(a), StartPage.HOST)
        assertTrue("the start page, the leak test and the licenses need theirs", js(a))
    }

    @Test fun backAndForwardSetTheRulesOfThePageThatComesBack() {
        val a = start()
        App.call(a, "setPolicy", QUIET, SitePolicy(javascript = false))
        open(a, "https://$QUIET/a"); assertFalse(js(a))
        open(a, "https://$LOUD/b"); assertTrue(js(a))
        assertEquals(true, App.call(a, "goBackOnce")) // (a history step asks no shouldOverrideUrlLoading)
        assertFalse("back to the quiet site: its rule before the page commits", js(a))
        App.call(a, "historyGo", 1, App.web(a))
        assertTrue("forward to the other site: scripts again", js(a))
        App.call(a, "historyGo", 1, App.web(a)); assertTrue("nothing ahead: nothing changes", js(a))
    }

    @Test fun backInTheSignInWindowSetsTheRuleOfThePageThatComesBack() {
        val a = start()
        App.call(a, "setPolicy", "accounts.google.com", SitePolicy(javascript = false))
        App.get<TabManager>(a, "tabs").setHost(App.web(a), LOUD)
        // the manifest's android:enableOnBackInvokedCallback, which Robolectric does not read: without it Android drops a window's back callback
        android.content.pm.ApplicationInfo::class.java.let { k -> val f = k.getDeclaredField("privateFlagsExt").apply { isAccessible = true }
            f.setInt(a.applicationInfo, f.getInt(a.applicationInfo) or k.getDeclaredField("PRIVATE_FLAG_EXT_ENABLE_ON_BACK_INVOKED_CALLBACK").getInt(null)) }
        val web = App.web(a); val t = web.WebViewTransport()
        assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, android.os.Message.obtain(android.os.Handler(android.os.Looper.getMainLooper())).apply { obj = t }))
        val pw = t.webView
        for (u in listOf("https://accounts.google.com/signin", "https://$LOUD/signed-in")) { // (the first page gives the window its own client)
            assertFalse(shadowOf(pw).webViewClient.shouldOverrideUrlLoading(pw, App.req(u))); shadowOf(pw).pushEntryToHistory(u); ShadowLooper.idleMainLooper()
        }
        assertTrue(pw.settings.javaScriptEnabled)
        val dlg = ShadowDialog.getLatestDialog(); assertTrue(dlg.isShowing)
        // Android 13+: the back callback the window was given, once shown held by its root's dispatcher (Robolectric delivers no back gesture)
        val dispatcher = dlg.window!!.decorView.viewRootImpl.onBackInvokedDispatcher
        (dispatcher.javaClass.getDeclaredMethod("getTopCallback").apply { isAccessible = true }.invoke(dispatcher) as android.window.OnBackInvokedCallback).onBackInvoked()
        ShadowLooper.idleMainLooper()
        assertEquals("https://accounts.google.com/signin", pw.url)
        assertFalse("back to the sign-in page whose site has scripts off: off before it commits", pw.settings.javaScriptEnabled)
    }

    @Test fun aTabThatComesBackFromSleepGetsItsSiteRule() {
        val a = start(); val tabs = App.get<TabManager>(a, "tabs")
        App.call(a, "setPolicy", QUIET, SitePolicy(javascript = false))
        App.call(a, "newTab", "https://$QUIET/a", true); shadowOf(App.web(a)).pushEntryToHistory("https://$QUIET/a")
        val quiet = tabs.list.cur()!!.id
        App.call(a, "newTab", "https://$LOUD/", true); assertTrue(js(a))
        tabs.sleep(quiet)
        App.call(a, "switchTab", quiet)
        assertEquals("https://$QUIET/a", App.web(a).url)
        assertFalse("a saved page loads again without asking the app: the rule is set before", js(a))
    }

    @Test fun theSessionRestoredAtStartGetsItsSiteRule() {
        val first = App.start(); val a = first.get(); pageScripts(a)
        App.call(a, "setPolicy", QUIET, SitePolicy(javascript = false))
        open(a, "https://$LOUD/"); open(a, "https://$QUIET/a")
        first.pause().stop().destroy() // (the session is saved on the way out)
        val b = App.start().get()
        assertEquals("https://$QUIET/a", App.web(b).url)
        assertFalse("the restored page loads without asking the app: the rule is set before", js(b))
    }

    @Test fun theCookieNoticeSwitchIsPerSite() {
        val a = start()
        open(a, "https://$QUIET/")
        tapSwitch(a, "إخفاء نوافذ الكوكيز") // on everywhere by default: off for this site
        assertEquals(false, policy(a, QUIET).cookieBanner)
        assertTrue("the page script reads it at document start", App.get<SitePolicies>(a, "policies").jsMap().contains("\"ck\":0"))
        assertEquals("another site keeps the global switch", null, policy(a, LOUD).cookieBanner)
        tapSwitch(a, "إخفاء نوافذ الكوكيز"); assertEquals(true, policy(a, QUIET).cookieBanner)
    }
}
