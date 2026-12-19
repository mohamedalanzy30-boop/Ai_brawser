import android.content.ComponentName
import android.content.Intent
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import com.aib.browser.MainActivity
import com.aib.browser.ProxyNet
import com.aib.browser.RTCLEAK_URL
import com.aib.browser.SHELL_START
import com.aib.browser.TabManager
import com.aib.browser.WEBTEST_URL
import com.aib.browser.rtcLeakPage
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyType
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper

/**
 * The WebRTC leak test (plan 5.1): Settings > التشخيص > «فحص تسريب WebRTC» opens assets/rtcleak.html in a new tab, served with the
 * proxy's state written in; its result lines go to the app's log, and only from that page (any page can print "[AIB] rtcleak").
 * The page itself (five places, verdicts) is engine-tests/rtcleak.js; the real WebView, the emulator in CI.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
@LooperMode(LooperMode.Mode.PAUSED)
class RtcLeakTest {
    private val repo = System.getProperty("repo")
    private fun file(name: String) = java.io.File(repo, "android/app/src/main/assets/$name").inputStream()
    @After fun proxyOff() = ProxyNet.gate.off()

    @Test fun theSettingsRowOpensThePageInANewTab() {
        val a = App.start().get()
        val before = App.get<TabManager>(a, "tabs").list.size
        App.call(a, "showSettings"); ShadowLooper.idleMainLooper()
        fun find(v: View): View? = if (v.isClickable && v is ViewGroup && App.texts(v).firstOrNull() == "فحص تسريب WebRTC") v
            else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        find(ShadowDialog.getLatestDialog().window!!.decorView)!!.performClick(); ShadowLooper.idleMainLooper()
        assertEquals(RTCLEAK_URL, shadowOf(App.web(a)).lastLoadedUrl)
        assertEquals("a new tab, the page that was open stays", before + 1, App.get<TabManager>(a, "tabs").list.size)
        assertFalse("a normal tab, never a private one", a.isPrivate(App.web(a)))
    }

    @Test fun thePageLearnsTheProxyState() {
        fun page() = rtcLeakPage { file("rtcleak.html") }.let { r -> assertEquals(200, r.statusCode); assertEquals("no-store", r.responseHeaders["Cache-Control"]); r.data.readBytes().toString(Charsets.UTF_8) }
        val raw = file("rtcleak.html").readBytes().toString(Charsets.UTF_8)
        assertEquals("the placeholder is in the file once", 1, Regex("'AIB_PROXY_STATE'").findAll(raw).count())
        assertTrue(page().contains("const PROXY = 'off';"))
        val gen = ProxyNet.gate.want(ProxyConfig(1, ProxyType.HTTP, "proxy.example.com", 3128))
        assertTrue(page().contains("const PROXY = 'applying';"))
        ProxyNet.gate.applied(gen); assertTrue(page().contains("const PROXY = 'ready';"))
        assertEquals("only the placeholder changes", raw.replace("'AIB_PROXY_STATE'", "'ready'"), page())
        assertEquals("no file: 404, not a crash", 404, rtcLeakPage { throw java.io.FileNotFoundException("rtcleak.html") }.statusCode)
        // the page client: the main frame gets it (Robolectric has no app files: 404 from rtcLeakPage, not the files list); a frame
        // asking for it is a request for an app file, which is not on the list
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        assertEquals(404, client.shouldInterceptRequest(w, App.req(RTCLEAK_URL, main = false))!!.statusCode)
        val src = java.io.File(repo, "android/app/src/main/java/com/aib/browser/PageClient.kt").readText()
        assertTrue(src.contains("if (path == \"rtcleak\" && request.isForMainFrame) return rtcLeakPage { a.assets.open(\"rtcleak.html\") }"))
    }

    @Test fun onlyThePageItselfWritesTheResultIntoTheLog() {
        val a = App.start().get(); val w = App.web(a); val chrome = shadowOf(w).webChromeClient
        fun say(msg: String, source: String) = chrome.onConsoleMessage(ConsoleMessage(msg, source, 3, ConsoleMessage.MessageLevel.LOG))
        fun log() = synchronized(a.logLines) { a.logLines.toList() }
        // another site prints the same words: they stay its own line, with its file, never the app's
        w.loadUrl("https://evil.example/"); say("[AIB] rtcleak result proxy=ready strict=true protected=5/5 leaks=0", "https://evil.example/a.js")
        assertTrue(log().none { "WebRTC leak test:" in it }); assertTrue(log().any { it.endsWith("[LOG] [AIB] rtcleak result proxy=ready strict=true protected=5/5 leaks=0 (a.js:3)") })
        // the app's page in a frame of that site does not count either (the tab is not the test page)
        say("[AIB] rtcleak result proxy=ready strict=true protected=5/5 leaks=0", RTCLEAK_URL)
        assertTrue(log().none { "WebRTC leak test:" in it })
        // the test page in its tab, but the words come from another file (a frame or a script of another site): not trusted
        w.loadUrl(RTCLEAK_URL)
        say("[AIB] rtcleak result proxy=ready strict=true protected=5/5 leaks=0", "https://evil.example/a.js")
        assertTrue(log().none { "WebRTC leak test:" in it })
        // the test page's own lines: one clean line each
        say("[AIB] rtcleak page policy=relay open=0 real=-", RTCLEAK_URL)
        say("[AIB] rtcleak result proxy=ready strict=true protected=5/5 leaks=0", RTCLEAK_URL)
        val ours = log().filter { "WebRTC leak test:" in it }
        assertEquals(2, ours.size)
        assertTrue(ours[0].endsWith("[AIB] WebRTC leak test: page policy=relay open=0 real=-"))
        assertTrue(ours[1].endsWith("[AIB] WebRTC leak test: result proxy=ready strict=true protected=5/5 leaks=0"))
    }

    @Test fun theEmulatorOpensItThroughTheDoor() {
        fun first(i: Intent) = shadowOf(App.web(App.start(i).get())).lastLoadedUrl
        fun door() = Intent().setComponent(ComponentName("com.aib.browser", SHELL_START)).putExtra("aib_webtest", true)
        assertEquals(RTCLEAK_URL, first(door().putExtra("aib_rtcleak", true)))
        assertEquals(WEBTEST_URL, first(door()))
        // without the door the switch does nothing (another app cannot pick the first page this way)
        val other = Intent(org.robolectric.RuntimeEnvironment.getApplication(), MainActivity::class.java).putExtra("aib_webtest", true).putExtra("aib_rtcleak", true)
        assertFalse(first(other) == RTCLEAK_URL)
    }
}
