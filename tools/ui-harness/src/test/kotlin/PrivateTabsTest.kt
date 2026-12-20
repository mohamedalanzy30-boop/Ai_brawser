import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.webkit.WebView
import androidx.webkit.ProfileStub
import androidx.webkit.StubCookies
import androidx.webkit.WebViewFeature
import com.aib.browser.BrowseSheets
import com.aib.browser.MainActivity
import com.aib.browser.PermissionGate
import com.aib.browser.PlayerActivity
import com.aib.browser.Resume
import com.aib.browser.TabManager
import com.aib.browser.WebViewCookies
import com.aib.browser.shield.Perm
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Private tabs (plan 4): their pages use a WebView profile of their own, deleted when the last private tab closes (or at the
 * next start); nothing about their pages is kept by the app. The WebView profile API is a stand-in here (stubs/androidx/webkit):
 * what it shows is which profile each WebView got and which profiles were deleted, not that WebView keeps them apart.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class PrivateTabsTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)

    @Before fun fresh() {
        WebViewFeature.supported += WebViewFeature.MULTI_PROFILE
        ProfileStub.reset()
        // as in WebView: a profile cannot be deleted while one of its WebViews is not destroyed
        ProfileStub.inUse = { n -> ProfileStub.byView.entries.any { it.value == n && !shadowOf(it.key).wasDestroyCalled() } }
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        prefs.edit().clear().putBoolean("welcomed", true).commit(); app.getSharedPreferences("resume", 0).edit().clear().commit()
    }
    @After fun done() { WebViewFeature.supported -= WebViewFeature.MULTI_PROFILE; ProfileStub.reset(); WebViewCookies.private = null }

    private fun finished(w: WebView, url: String) { shadowOf(w).webViewClient.onPageFinished(w, url); ShadowLooper.idleMainLooper() }
    private fun tabs(a: MainActivity) = App.get<TabManager>(a, "tabs")

    @Test fun aPrivateTabKeepsNoHistoryTabSessionOrFilm() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        val normal = App.web(a)
        finished(normal, "https://open.example/")
        App.call(a, "newPrivateTab")
        val w = App.web(a)
        assertNotSame(normal, w); assertTrue(tabs(a).list.cur()!!.private); assertTrue(a.isPrivate(w)); assertFalse(a.isPrivate(normal))
        val profile = ProfileStub.byView[w]
        assertTrue("its own WebView profile: $profile", profile != null && profile.startsWith("aib-private-"))
        assertNull("the ordinary tab keeps WebView's own profile", ProfileStub.byView[normal])
        assertTrue("written before the profile exists: a kill right after still finds it", prefs.getBoolean("privateLeft", false))

        val secret = "https://secret.example/watch/7"
        finished(w, secret)
        assertTrue("an ordinary visit is kept", a.hist.pages().any { it.url.startsWith("https://open.example") })
        assertFalse("a private one is not", a.hist.pages().any { it.url.contains("secret") })
        App.bridge(a).position(600.0, 3600.0, a.tapNonce) // the page player reports where the film is
        assertEquals("its film is not remembered", 0L, Resume.position(app, secret))
        assertTrue(Resume.list(app).isEmpty())

        // a private tab put to sleep keeps only its address, in memory: no state file
        App.call(a, "newTab", null, true, false)
        val id = tabs(a).list.tabs.first { it.private }.id
        tabs(a).sleep(id)
        assertFalse(File(app.filesDir, "tabs/$id.bin").exists())
        // picked again: a new WebView, in the same profile
        App.call(a, "switchTab", id)
        assertEquals(profile, ProfileStub.byView[App.web(a)])

        // the browser goes to the background: the tab list and the session keep only the ordinary pages
        ctl.pause().stop()
        val saved = File(app.filesDir, "tabs.json").readText()
        assertFalse(saved, saved.contains("secret")); assertTrue(saved, saved.contains("open.example"))
        assertFalse(prefs.getString("sessUrl", "")!!.contains("secret"))
        ctl.destroy()
    }

    @Test fun theProfileGoesWithTheLastPrivateTab() {
        val ctl = App.start(); val a = ctl.get(); val tabs = tabs(a)
        tabs.limit = 8
        App.call(a, "newPrivateTab"); val p1 = App.web(a); val id1 = tabs.list.cur()!!.id
        val name = ProfileStub.byView[p1]!!
        // a link opened from a private tab opens in a private tab, in the same profile
        App.call(a, "newTab", "https://b.example/", true); val p2 = App.web(a); val id2 = tabs.list.cur()!!.id
        assertTrue(tabs.list.cur()!!.private); assertEquals(name, ProfileStub.byView[p2])
        // a pop-up from it too, set before anything else is done with it
        val t = p2.WebViewTransport()
        assertTrue(shadowOf(p2).webChromeClient.onCreateWindow(p2, false, true, Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }))
        assertEquals(name, ProfileStub.byView[t.webView]); assertTrue(a.isPrivate(t.webView))
        // «علامة تبويب جديدة» is an ordinary tab, even when asked from a private one
        App.call(a, "newTab", null, true, false); val plain = App.web(a)
        assertFalse(tabs.list.cur()!!.private); assertNull(ProfileStub.byView[plain])

        App.call(a, "closeTab", id1)
        assertTrue("another private tab still uses it", name in ProfileStub.profiles); assertEquals(name, a.privateTabs.name)
        App.call(a, "closeTab", id2)
        ShadowLooper.idleMainLooper(2, TimeUnit.SECONDS)
        assertTrue("the pop-up still holds it", name in ProfileStub.profiles); assertTrue(prefs.getBoolean("privateLeft", false))
        t.webView.destroy() // (the app closes an empty pop-up after 15 s)
        ShadowLooper.idleMainLooper(10, TimeUnit.SECONDS)
        assertEquals("deleted once WebView let go of it", listOf(name), ProfileStub.deleted)
        assertFalse(prefs.contains("privateLeft")); assertNull(a.privateTabs.name)
        assertFalse("no «تراجع» for a private page", App.texts(a.window.decorView).contains("تراجع"))

        App.call(a, "newPrivateTab")
        assertNotEquals("a new run gets a new profile", name, ProfileStub.byView[App.web(a)])
        App.call(a, "closeAllTabs"); ShadowLooper.idleMainLooper(11, TimeUnit.SECONDS)
        assertEquals(2, ProfileStub.deleted.size); assertFalse(tabs.list.tabs.any { it.private })
        ctl.pause().stop().destroy()
    }

    @Test fun aProfileLeftBehindIsDeletedAtTheNextStart() {
        ProfileStub.getOrCreateProfile("aib-private-1-1"); ProfileStub.getOrCreateProfile("someone-else")
        prefs.edit().putBoolean("privateLeft", true).commit()
        ProfileStub.inUse = { true } // WebView still holds it (the old screen not gone yet): kept for later
        App.start().pause().stop().destroy()
        assertTrue(ProfileStub.deleted.isEmpty()); assertTrue(prefs.getBoolean("privateLeft", false))
        ProfileStub.inUse = { false }
        val ctl = App.start()
        assertEquals(listOf("aib-private-1-1"), ProfileStub.deleted)
        assertTrue("not ours: left alone", "someone-else" in ProfileStub.profiles)
        assertFalse(prefs.contains("privateLeft"))
        ctl.pause().stop().destroy()
    }

    @Test fun withoutWebViewProfilesNothingPretendsToBePrivate() {
        WebViewFeature.supported -= WebViewFeature.MULTI_PROFILE
        val ctl = App.start(); val a = ctl.get(); val n = tabs(a).list.size
        App.call(a, "newPrivateTab")
        assertEquals("no tab opened", n, tabs(a).list.size); assertFalse(tabs(a).list.tabs.any { it.private })
        val d = ShadowDialog.getLatestDialog() as AlertDialog
        assertEquals("العلامات الخاصة غير متاحة على هذا الهاتف", shadowOf(d).title.toString())
        assertTrue(shadowOf(d).message.toString().contains("Android System WebView"))
        assertTrue(ProfileStub.profiles.isEmpty())
        ctl.pause().stop().destroy()
    }

    @Test fun aPrivateTabsAnswerToASiteIsForThisTimeOnly() {
        shadowOf(app).grantPermissions(Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO)
        val act = Robolectric.buildActivity(Activity::class.java).setup().get()
        var pol = SitePolicies().with("meet.example.com", SitePolicy(camera = Perm.ALLOW)).with("bad.example", SitePolicy(mic = Perm.BLOCK))
        var prompts = 0; var remembered: Boolean? = null; var answer = 0
        val gate = PermissionGate(act, { pol }, { pol = it }) { _, _, r, decide -> prompts++; remembered = r; decide(answer) }
        var got: Set<PermissionGate.Kind>? = null
        gate.request("meet.example.com", setOf(PermissionGate.Kind.CAMERA), remember = false) { got = it }
        assertEquals("a site's «always allow» asks again", 1, prompts); assertEquals(false, remembered)
        assertEquals(setOf(PermissionGate.Kind.CAMERA), got)
        answer = 2
        gate.request("new.example", setOf(PermissionGate.Kind.MIC), remember = false) { got = it }
        assertEquals(emptySet<PermissionGate.Kind>(), got); assertEquals("«منع» there is not saved", Perm.ASK, pol.lookup("new.example").mic)
        answer = 1
        gate.request("new.example", setOf(PermissionGate.Kind.MIC), remember = false) { got = it }
        assertEquals(Perm.ASK, pol.lookup("new.example").mic)
        gate.request("bad.example", setOf(PermissionGate.Kind.MIC), remember = false) { got = it }
        assertEquals("a blocked site stays blocked, without asking", 3, prompts); assertEquals(emptySet<PermissionGate.Kind>(), got)
        // the prompt: no «always», and it says the answer is not kept
        val s = BrowseSheets.permissionPrompt(act, "meet.example.com", "الكاميرا", false) { }; s.show(); ShadowLooper.idleMainLooper()
        val texts = App.texts(s.dialog.window!!.decorView)
        assertFalse(texts.toString(), texts.any { it.contains("دائماً") }); assertTrue(texts.toString(), texts.any { it.contains("لهذه المرة فقط") })
        // and the browser asks with remember = false from a private tab only
        val ctl = App.start(); val a = ctl.get()
        App.call(a, "newPrivateTab"); val w = App.web(a)
        shadowOf(w).webChromeClient.onGeolocationPermissionsShowPrompt("https://maps.example", android.webkit.GeolocationPermissions.Callback { _, _, _ -> })
        ShadowLooper.idleMainLooper()
        val asked = App.texts(ShadowDialog.getLatestDialog().window!!.decorView)
        assertTrue(asked.toString(), asked.any { it.contains("لهذه المرة فقط") }); assertFalse(asked.any { it.contains("دائماً") })
        ctl.pause().stop().destroy()
    }

    @Test fun theNativePlayerAndDownloadsOfAPrivateTabCarryItsCookiesOnly() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        android.webkit.CookieManager.getInstance().setCookie("https://films.example/", "id=ordinary")
        App.call(a, "newPrivateTab"); val w = App.web(a)
        val jar = ProfileStub.profiles[ProfileStub.byView[w]]!!.cookieManager as StubCookies
        jar.setCookie("https://films.example/", "id=private")
        finished(w, "https://films.example/watch/1")
        // the native player: java.net asks WebViewCookies; the player is told the film is private
        App.call(a, "launchNative", com.aib.browser.Media("https://films.example/v.mp4", "https://films.example/", false), "https://films.example/v.mp4", 0.0)
        val started = shadowOf(a).nextStartedActivityForResult?.intent
        assertTrue("the player opened", started != null); assertTrue(started!!.getBooleanExtra(PlayerActivity.EXTRA_PRIVATE, false))
        val sent = WebViewCookies.get(java.net.URI("https://films.example/seg1.ts"), HashMap())["Cookie"]
        assertEquals(listOf("id=private"), sent)
        // the last private tab closes while the film plays (picture in picture): no cookies at all, never the ordinary ones
        App.call(a, "closeTab", tabs(a).list.cur()!!.id)
        assertEquals(null, WebViewCookies.get(java.net.URI("https://films.example/seg2.ts"), HashMap())["Cookie"])
        // the player returns, having failed: the browser's own cookies again, and the problems log names no site (plan 5.9)
        shadowOf(a).receiveResult(started, Activity.RESULT_OK, Intent().putExtra("failed", true))
        assertEquals(listOf("id=ordinary"), WebViewCookies.get(java.net.URI("https://films.example/seg3.ts"), HashMap())["Cookie"])
        val fell = com.aib.browser.ActionLog.list().last { it.action == "المشغّل الأصلي" }
        assertTrue(fell.detail, fell.detail.contains("علامة خاصة") && !fell.detail.contains("films.example"))

        // a download from a private tab: its cookies, not the browser's
        App.call(a, "newPrivateTab"); val w2 = App.web(a)
        (ProfileStub.profiles[ProfileStub.byView[w2]]!!.cookieManager as StubCookies).setCookie("https://files.example/", "s=private2")
        android.webkit.CookieManager.getInstance().setCookie("https://files.example/", "s=ordinary")
        App.call(a, "download", "https://files.example/a.zip", "UA", null, "application/zip", true)
        val dm = app.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val req = shadowOf(dm).getRequest(a.ourDownloads.max())
        val headers = shadowOf(req).requestHeaders.associate { it.first to it.second }
        assertEquals("s=private2", headers["Cookie"])
        App.call(a, "download", "https://files.example/b.zip", "UA", null, "application/zip", false)
        assertEquals("s=ordinary", shadowOf(shadowOf(dm).getRequest(a.ourDownloads.max())).requestHeaders.associate { it.first to it.second }["Cookie"])
        ctl.pause().stop().destroy()
    }
}
