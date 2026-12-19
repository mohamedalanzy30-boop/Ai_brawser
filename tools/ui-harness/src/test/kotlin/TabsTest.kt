import android.Manifest
import android.app.Activity
import android.webkit.WebView
import com.aib.browser.MainActivity
import com.aib.browser.PermissionGate
import com.aib.browser.TabManager
import com.aib.browser.shield.Perm
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File

/** Tabs (one live page per tab up to the limit, the old single page becomes tab 1), and the permission gate. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class TabsTest {
    private fun call(a: Activity, name: String, vararg args: Any?): Any? = App.call(a, name, *args)
    private fun <T> field(a: Activity, n: String): T = a.javaClass.getDeclaredField(n).let { it.isAccessible = true; @Suppress("UNCHECKED_CAST") (it.get(a) as T) }

    @Test fun oldSinglePageSessionBecomesTabOne() {
        val app = RuntimeEnvironment.getApplication()
        File(app.filesDir, "tabs.json").delete()
        app.getSharedPreferences("enhance", 0).edit().putString("sessUrl", "https://example.com/page").commit()
        val a = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        val tabs = field<TabManager>(a, "tabs")
        assertEquals(1, tabs.list.size)
        assertEquals("https://example.com/page", tabs.list.cur()!!.url)
        assertEquals(tabs.list.cur()!!.id, tabs.tabOf(field<WebView>(a, "web"))?.id) // the page on screen is the current tab's
    }

    @Test fun newSwitchCloseAndMemoryLimit() {
        val app = RuntimeEnvironment.getApplication()
        File(app.filesDir, "tabs.json").delete()
        val ctl = Robolectric.buildActivity(MainActivity::class.java).setup()
        val a = ctl.get()
        val tabs = field<TabManager>(a, "tabs")
        tabs.limit = 2
        val first = field<WebView>(a, "web")
        call(a, "newTab", "https://a.example/", true)
        val second = field<WebView>(a, "web")
        assertNotSame(first, second)
        assertEquals(2, tabs.list.size)
        val pages = field<android.widget.FrameLayout>(a, "pages")
        assertEquals("only the tab on screen is in the layout", 1, pages.childCount); assertSame(second, pages.getChildAt(0))
        call(a, "newTab", "https://b.example/", false) // background: sleeps until picked
        assertEquals(3, tabs.list.size); assertSame(second, field<WebView>(a, "web"))
        call(a, "newTab", "https://c.example/", true)
        assertTrue("at most limit live pages", tabs.liveViews().size <= 2)
        // pick the first tab again: it comes back (from its saved state or address)
        call(a, "switchTab", tabs.list.tabs[0].id)
        assertEquals(tabs.list.tabs[0].id, tabs.list.cur()!!.id)
        assertEquals(tabs.list.tabs[0].id, tabs.tabOf(field<WebView>(a, "web"))?.id)
        assertTrue(tabs.liveViews().size <= 2)
        // close the tab on screen: its neighbour takes its place
        val closing = tabs.list.cur()!!.id
        call(a, "closeTab", closing)
        assertEquals(3, tabs.list.size); assertTrue(tabs.list.byId(closing) == null)
        assertEquals(tabs.list.cur()!!.id, tabs.tabOf(field<WebView>(a, "web"))?.id)
        // closing everything leaves one start page
        call(a, "closeAllTabs")
        assertEquals(1, tabs.list.size)
        assertTrue(File(app.filesDir, "tabs.json").readText().contains("\"tabs\""))
        ctl.pause().stop().destroy()
    }

    @Test fun lowMemorySignalPutsThePagesNotOnScreenToSleep() {
        val app = RuntimeEnvironment.getApplication()
        File(app.filesDir, "tabs.json").delete()
        val ctl = Robolectric.buildActivity(MainActivity::class.java).setup()
        val a = ctl.get()
        val tabs = field<TabManager>(a, "tabs")
        tabs.limit = 4
        call(a, "newTab", "https://a.example/", true); call(a, "newTab", "https://b.example/", true); call(a, "newTab", "https://c.example/", true)
        val onScreen = tabs.list.cur()!!.id
        assertTrue("several pages live", tabs.liveViews().size >= 3)
        a.onTrimMemory(android.content.ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN) // the app left the screen: no shortage, nothing sleeps
        assertTrue(tabs.liveViews().size >= 3)
        a.onTrimMemory(android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW)
        assertEquals("only the page on screen stays live", 1, tabs.liveViews().size)
        assertEquals(onScreen, tabs.list.cur()!!.id); assertEquals(onScreen, tabs.tabOf(field<WebView>(a, "web"))?.id)
        assertEquals("the sleeping tabs are still in the list", 4, tabs.list.size)
        assertEquals("the limit is back to what it was", 4, tabs.limit)
        // a sleeping tab comes back when picked
        call(a, "switchTab", tabs.list.tabs[0].id)
        assertEquals(tabs.list.tabs[0].id, tabs.tabOf(field<WebView>(a, "web"))?.id)
        ctl.pause().stop().destroy()
    }

    @Test fun permissionGateAsksRemembersAndBlocks() {
        val app = RuntimeEnvironment.getApplication()
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO)
        val a = Robolectric.buildActivity(Activity::class.java).setup().get()
        var pol = SitePolicies()
        var prompts = 0; var answer = 1
        val gate = PermissionGate(a, { pol }, { pol = it }) { _, _, _, decide -> prompts++; decide(answer) }
        var got: Set<PermissionGate.Kind>? = null
        val both = setOf(PermissionGate.Kind.CAMERA, PermissionGate.Kind.MIC)
        gate.request("meet.example.com", both) { got = it }
        assertEquals(1, prompts); assertEquals(both, got)
        assertEquals(Perm.ALLOW, pol.lookup("meet.example.com").camera) // "always": remembered for the site
        gate.request("www.example.com", both) { got = it }
        assertEquals("allowed sites are not asked again", 1, prompts); assertEquals(both, got)
        answer = 2 // block
        gate.request("other.org", setOf(PermissionGate.Kind.MIC)) { got = it }
        assertEquals(emptySet<PermissionGate.Kind>(), got); assertEquals(Perm.BLOCK, pol.lookup("other.org").mic)
        gate.request("other.org", setOf(PermissionGate.Kind.MIC)) { got = it }
        assertEquals("blocked sites are not asked again", 3 - 1, prompts)
        answer = 0 // this time only
        gate.request("once.net", setOf(PermissionGate.Kind.CAMERA)) { got = it }
        assertEquals(setOf(PermissionGate.Kind.CAMERA), got); assertEquals(Perm.ASK, pol.lookup("once.net").camera)
        answer = -1 // closed without an answer: denied this time, still asked next time
        gate.request("once.net", setOf(PermissionGate.Kind.CAMERA)) { got = it }
        assertEquals(emptySet<PermissionGate.Kind>(), got)
        gate.request(null, both) { got = it }
        assertEquals(emptySet<PermissionGate.Kind>(), got)
    }

    @Test fun siteRuleTurnsAdBlockingOffForThatSiteOnly() {
        val app = RuntimeEnvironment.getApplication()
        val a = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        call(a, "setPolicy", "www.broken.example", SitePolicy().relaxed())
        assertEquals(false, call(a, "adblockFor", "m.broken.example"))
        assertEquals(true, call(a, "adblockFor", "fine.example"))
        assertEquals(false, call(a, "popupsFor", "broken.example"))
        // saved for the next start
        assertTrue(app.getSharedPreferences("sites", 0).getString("policies", "")!!.contains("broken.example"))
        call(a, "setPolicy", "broken.example", SitePolicy())
        assertEquals(true, call(a, "adblockFor", "broken.example"))
    }
}
