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
import com.aib.browser.OpenPlayers
import com.aib.browser.PermissionGate
import com.aib.browser.PlayerActivity
import com.aib.browser.PrivateTabs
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
        PrivateTabs.loaded.clear()
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        prefs.edit().clear().putBoolean("welcomed", true).commit(); app.getSharedPreferences("resume", 0).edit().clear().commit()
    }
    @After fun done() { WebViewFeature.supported -= listOf(WebViewFeature.MULTI_PROFILE, WebViewFeature.DELETE_BROWSING_DATA); ProfileStub.reset(); PrivateTabs.loaded.clear(); WebViewCookies.private = null }
    /** the app's process ends: the next start is a new one (WebView forgets which profiles it loaded) */
    private fun newProcess() { ProfileStub.newProcess(); PrivateTabs.loaded.clear() }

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
        WebViewFeature.supported += WebViewFeature.DELETE_BROWSING_DATA
        val ctl = App.start(); val a = ctl.get(); val tabs = tabs(a)
        tabs.limit = 8
        android.webkit.CookieManager.getInstance().setCookie("https://bank.example/", "ordinary=1")
        App.call(a, "newPrivateTab"); val p1 = App.web(a); val id1 = tabs.list.cur()!!.id
        val name = ProfileStub.byView[p1]!!
        val profile = ProfileStub.profiles[name]!!
        (profile.cookieManager as StubCookies).setCookie("https://bank.example/", "session=secret")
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
        assertTrue("another private tab still uses it", (profile.cookieManager as StubCookies).hasCookies()); assertEquals(name, a.privateTabs.name)
        App.call(a, "closeTab", id2)
        ShadowLooper.idleMainLooper(11, TimeUnit.SECONDS)
        // WebView refuses to delete a profile this process loaded: what the sites stored in it goes now, in place
        assertFalse("its cookies are gone", (profile.cookieManager as StubCookies).hasCookies())
        assertEquals("its site storage", 1, profile.webStorage.wiped); assertEquals(1, profile.webStorage.browsingDataDeleted)
        assertEquals("its location answers", 1, profile.geolocationPermissions.cleared)
        val cleaner = ProfileStub.byView.keys.filter { ProfileStub.byView[it] == name && shadowOf(it).wasDestroyCalled() && it !== p1 && it !== p2 && it !== t.webView }
        assertTrue("its cache, through a WebView of that profile", cleaner.any { shadowOf(it).wasClearCacheCalled() })
        assertEquals("never the browser's own cookies", "ordinary=1", android.webkit.CookieManager.getInstance().getCookie("https://bank.example/"))
        assertEquals("nor its site storage", 0, (ProfileStub.default as androidx.webkit.StubProfile).webStorage.wiped)
        assertTrue("not deleted in this process (it would throw)", ProfileStub.deleted.isEmpty())
        assertFalse((App.call(a, "logText") as String).contains("still in use"))
        assertTrue(prefs.getBoolean("privateLeft", false)); assertNull(a.privateTabs.name)
        assertFalse("no «تراجع» for a private page", App.texts(a.window.decorView).contains("تراجع"))

        App.call(a, "newPrivateTab")
        val name2 = ProfileStub.byView[App.web(a)]
        assertNotEquals("a new run gets a new profile", name, name2)
        App.call(a, "closeAllTabs"); ShadowLooper.idleMainLooper(11, TimeUnit.SECONDS)
        assertFalse(tabs.list.tabs.any { it.private })
        assertFalse((ProfileStub.profiles[name2]!!.cookieManager as StubCookies).hasCookies())
        ctl.pause().stop().destroy()
        // the next start of the app (a new process): both empty profiles are deleted
        newProcess()
        App.start().pause().stop().destroy()
        assertEquals(listOf(name, name2), ProfileStub.deleted)
        assertFalse(prefs.contains("privateLeft"))
    }

    /** A language or font size change (or a swipe from Recents) destroys the browser screen, and its private tabs with it:
     *  what their sites stored goes then, not only at the next start of the app. */
    @Test fun aDestroyedScreenWipesItsPrivateProfile() {
        val ctl = App.start(); val a = ctl.get()
        App.call(a, "newPrivateTab")
        val name = ProfileStub.byView[App.web(a)]!!
        (ProfileStub.profiles[name]!!.cookieManager as StubCookies).setCookie("https://bank.example/", "session=secret")
        ctl.pause().stop().destroy()
        assertFalse("its cookies are gone", (ProfileStub.profiles[name]!!.cookieManager as StubCookies).hasCookies())
        assertEquals("its site storage", 1, ProfileStub.profiles[name]!!.webStorage.wiped)
    }

    @Test fun aPrivateTabOnScreenIsKeptOutOfRecentsAndScreenshots() {
        val ctl = App.start(); val a = ctl.get(); val tabs = tabs(a)
        fun secure() = a.window.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0
        assertFalse("an ordinary tab: as usual", secure())
        val plain = tabs.list.cur()!!.id
        App.call(a, "newPrivateTab"); val priv = tabs.list.cur()!!.id
        assertTrue("a private tab on screen", secure())
        App.call(a, "switchTab", plain); assertFalse(secure())
        App.call(a, "switchTab", priv); assertTrue(secure())
        App.call(a, "closeTab", priv); assertFalse("closed: the ordinary tab again", secure())
        // a sign-in window is a window of its own: a private tab's one is secure too, an ordinary one is not
        App.call(a, "newPrivateTab")
        for ((private, what) in listOf(true to "a private tab's sign-in window", false to "an ordinary sign-in window")) {
            val pw = android.webkit.WebView(a)
            if (private) a.privateTabs.attach(pw)
            org.robolectric.shadows.ShadowDialog.reset()
            App.call(a, "showPopup", pw); ShadowLooper.idleMainLooper()
            val flags = org.robolectric.shadows.ShadowDialog.getLatestDialog().window!!.attributes.flags
            assertEquals(what, private, flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0)
            org.robolectric.shadows.ShadowDialog.getLatestDialog().dismiss(); ShadowLooper.idleMainLooper()
        }
        ctl.pause().stop().destroy()
    }

    @Test fun aProfileLeftBehindIsDeletedAtTheNextStart() {
        ProfileStub.getOrCreateProfile("aib-private-1-1"); ProfileStub.getOrCreateProfile("someone-else")
        newProcess() // (made by an earlier run of the app)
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

    /** A film's cookies may be freed before its result comes (Android 13: closed in its small window, then any call that
     *  finds it closed): the problems log still names no private site. */
    @Test fun aLateFailureOfAPrivateFilmStillNamesNoSite() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        App.call(a, "newPrivateTab"); val w = App.web(a)
        finished(w, "https://films.example/watch/1")
        App.call(a, "launchNative", com.aib.browser.Media("https://films.example/v.mp4", "https://films.example/", false), "https://films.example/v.mp4", 0.0)
        val started = shadowOf(a).nextStartedActivityForResult!!.intent
        OpenPlayers.opened(); OpenPlayers.closed()
        assertFalse(App.call(a, "playerOpen") as Boolean); assertNull(WebViewCookies.private)
        App.call(a, "onActivityResult", 42, Activity.RESULT_OK, Intent().putExtra("failed", true).putExtra("launch", started.getLongExtra("launch", 0L)))
        val fell = com.aib.browser.ActionLog.list().last { it.action == "المشغّل الأصلي" }
        assertTrue(fell.detail, fell.detail.contains("علامة خاصة") && !fell.detail.contains("films.example"))
        ctl.pause().stop().destroy()
    }

    /** A private tab's film playlists still being read after the tab is left (and after anything gave the browser its own
     *  cookies back) are asked for with that tab's cookies, never the browser's. */
    @Test fun aPrivateTabsPlaylistReadsKeepItsCookies() {
        val sent = java.util.Collections.synchronizedList(ArrayList<String>())
        val arrived = java.util.concurrent.CountDownLatch(1); val release = java.util.concurrent.CountDownLatch(1)
        val pool = java.util.concurrent.Executors.newCachedThreadPool()
        val server = com.sun.net.httpserver.HttpServer.create(java.net.InetSocketAddress("127.0.0.1", 0), 0)
        server.executor = pool
        server.createContext("/") { x ->
            val path = x.requestURI.path
            sent.add("$path ${x.requestHeaders.getFirst("Cookie")}")
            if (path == "/a.m3u8") { arrived.countDown(); release.await(5, TimeUnit.SECONDS) }
            val list = (if (path == "/a.m3u8") "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nv.m3u8\n" else "#EXTM3U\n#EXTINF:100.0,\ns.ts\n#EXT-X-ENDLIST\n").toByteArray()
            x.sendResponseHeaders(200, list.size.toLong()); x.responseBody.use { it.write(list) }
        }
        server.start()
        val was = java.net.CookieHandler.getDefault(); java.net.CookieHandler.setDefault(WebViewCookies)
        try {
            val base = "http://127.0.0.1:${server.address.port}"
            android.webkit.CookieManager.getInstance().setCookie("http://127.0.0.1/", "id=ordinary")
            val ctl = App.start(scripts = true); val a = ctl.get()
            App.call(a, "newPrivateTab"); val w = App.web(a)
            (ProfileStub.profiles[ProfileStub.byView[w]]!!.cookieManager as StubCookies).setCookie("http://127.0.0.1/", "id=private")
            App.call(a, "load", "$base/watch", w, true)
            for (p in listOf("a.m3u8", "b.m3u8")) App.call(a, "noteMedia", w, App.req("$base/$p", main = false))
            App.call(a, "openNative", "blob:$base/1", 0.0, 100.0)
            assertTrue("the first list was asked for", arrived.await(10, TimeUnit.SECONDS))
            App.call(a, "newTab", null, true, false) // an ordinary tab, and its cookies are the process's again
            WebViewCookies.private = null
            release.countDown()
            val until = System.currentTimeMillis() + 20_000
            while (App.get<Boolean>(a, "picking") && System.currentTimeMillis() < until) { Thread.sleep(50); ShadowLooper.idleMainLooper() }
            assertEquals(listOf("/a.m3u8 id=private", "/b.m3u8 id=private", "/v.m3u8 id=private"), sent.sorted())
            ctl.pause().stop().destroy()
        } finally {
            server.stop(0); pool.shutdownNow(); java.net.CookieHandler.setDefault(was)
            android.webkit.CookieManager.getInstance().removeAllCookies(null)
        }
    }
}
