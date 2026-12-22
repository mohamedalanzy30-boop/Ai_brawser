import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.view.View
import android.view.ViewGroup
import com.aib.browser.MainActivity
import com.aib.browser.ProxyNet
import com.aib.browser.TabManager
import com.aib.browser.UpdateCheck
import com.aib.browser.WebViewCookies
import com.aib.browser.checkForUpdate
import com.aib.browser.snack
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyType
import com.sun.net.httpserver.HttpServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowNetworkCapabilities
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.URL
import java.util.concurrent.TimeUnit

/**
 * The daily update check (UpdateCheck.kt, PLAN phase B): who asks (the phone download only, switch on), how often (once a day,
 * a clock set back does not block it), when nothing goes out (offline, SOCKS5: and then nothing is recorded), what is sent
 * (a fixed User-Agent, no cookies), what is read (the run number of the real notes line), and what the person sees.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
@LooperMode(LooperMode.Mode.PAUSED)
class UpdateCheckTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val yml by lazy { File(System.getProperty("repo"), ".github/workflows/android.yml").readText() }
    private val sha = "0123456789abcdef0123456789abcdef01234567"
    /** the notes line exactly as the release job writes it (android.yml), with this run */
    private fun notes(run: Int): String {
        val line = Regex("""NOTES="(Debug build[^"\n]*)"""").find(yml)!!.groupValues[1]
        return line.replace("\$TAG", "latest").replace("\$GITHUB_REF_NAME", "main").replace("\$GITHUB_RUN_NUMBER", "$run").replace("\$GITHUB_SHA", sha) +
            "\nai-browser-debug.apk: 61.2 MB, SHA-256 ${"ab".repeat(32)}\n\nChanges since the previous build:\n- Fix, run 99999, commit ${"f".repeat(40)}. (#41)"
    }
    private fun reply(run: Int) = org.json.JSONObject().put("tag_name", "latest").put("html_url", "https://evil.example/").put("body", notes(run)).toString()

    /** what the fake connection was asked, and what it answers */
    private val asked = mutableListOf<FakeConn>()
    private var answer: () -> FakeConn.Reply = { FakeConn.Reply(200, reply(2000)) }
    class FakeConn(u: URL, val r: Reply) : HttpURLConnection(u) {
        class Reply(val code: Int, val body: String = "", val fail: Exception? = null)
        override fun connect() { r.fail?.let { throw it } }
        override fun disconnect() {}
        override fun usingProxy() = false
        override fun getResponseCode(): Int { connect(); return r.code }
        override fun getInputStream(): InputStream = ByteArrayInputStream(r.body.toByteArray())
        fun header(k: String): String? = getRequestProperty(k)
    }

    private val now0 = 1_800_000_000_000L
    private var clock = now0

    @Before fun fake() {
        UpdateCheck.channel = "latest"; UpdateCheck.debug = true; UpdateCheck.run = 1500
        UpdateCheck.now = { clock }
        UpdateCheck.open = { u -> FakeConn(u, answer()).also { asked += it } }
        UpdateCheck.online = { true }
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).putLong("listsAt", System.currentTimeMillis()).commit() // (no list update)
    }
    @After fun restore() {
        UpdateCheck.channel = com.aib.browser.BuildConfig.CHANNEL; UpdateCheck.debug = com.aib.browser.BuildConfig.DEBUG; UpdateCheck.run = com.aib.browser.BuildConfig.RUN
        UpdateCheck.now = System::currentTimeMillis
        UpdateCheck.open = { it.openConnection() as HttpURLConnection }
        UpdateCheck.online = UpdateCheck::isOnline
        ProxyNet.gate.off()
        java.net.CookieHandler.setDefault(null)
    }

    private fun prefs() = app.getSharedPreferences("enhance", 0)
    /** each test runs the check itself; a start notice (an old WebView's, say) is cleared first */
    private fun start(): MainActivity = App.start().also { it.windowFocusChanged(true) }.get().also { it.ui.removeCallbacks(it.updateTask); hideSnack(it) } // (on a phone the browser in front has its window's focus; Robolectric gives none)
    /** the check, and its request's thread to the end */
    private fun check(a: MainActivity) {
        a.checkForUpdate(); ShadowLooper.idleMainLooper()
        val until = System.currentTimeMillis() + 10_000
        while (a.updateAsking && System.currentTimeMillis() < until) { Thread.sleep(10); ShadowLooper.idleMainLooper() }
        assertFalse("the request ended", a.updateAsking)
    }
    private fun snackOf(a: MainActivity): View? = a.window.decorView.findViewWithTag("aib-snack")
    private fun snackText(a: MainActivity) = snackOf(a)?.let { App.texts(it) } ?: emptyList()
    private fun hideSnack(a: MainActivity) { snackOf(a)?.let { (it.parent as ViewGroup).removeView(it) } }

    @Test fun onlyThePhoneDownloadAsksAndOnlyWithTheSwitchOn() {
        val a = start()
        for ((ch, dbg) in listOf("ci" to true, "preview" to true, "local" to true, "latest" to false)) {
            UpdateCheck.channel = ch; UpdateCheck.debug = dbg
            check(a)
            assertEquals("$ch debug=$dbg: nothing asked", 0, asked.size)
        }
        UpdateCheck.channel = "latest"; UpdateCheck.debug = true
        prefs().edit().putBoolean("updateCheck", false).commit()
        check(a)
        assertEquals("switched off: nothing asked", 0, asked.size)
        assertFalse(prefs().contains("updateAt"))
        prefs().edit().putBoolean("updateCheck", true).commit()
        check(a)
        assertEquals(1, asked.size)
        assertEquals("https://api.github.com/repos/mohamedalanzy30-boop/Ai_brawser/releases/tags/latest", asked[0].url.toString())
        assertEquals(now0, prefs().getLong("updateAt", 0))
        assertEquals(2000, prefs().getInt("updateRun", 0))
    }

    @Test fun onStartAsksAFewSecondsLater() {
        val a = App.start().get()
        assertEquals("not at once: the first page goes first", 0, asked.size)
        ShadowLooper.idleMainLooper(UpdateCheck.DELAY_MS, TimeUnit.MILLISECONDS)
        val until = System.currentTimeMillis() + 10_000
        while ((asked.isEmpty() || a.updateAsking) && System.currentTimeMillis() < until) { Thread.sleep(10); ShadowLooper.idleMainLooper() }
        assertEquals(1, asked.size)
    }

    @Test fun theRequestSaysNothingAboutThePhone() {
        check(start())
        assertEquals("AI-Browser", asked[0].header("User-Agent"))
        assertEquals("application/vnd.github+json", asked[0].header("Accept"))
        assertEquals(10_000, asked[0].connectTimeout); assertEquals(15_000, asked[0].readTimeout)
    }

    @Test fun onceADayAndAClockSetBackDoesNotBlockIt() {
        val a = start()
        check(a); assertEquals(1, asked.size)
        clock = now0 + 3_600_000L; check(a)
        assertEquals("an hour later: not again", 1, asked.size)
        clock = now0 + UpdateCheck.DAY_MS - 1; check(a)
        assertEquals(1, asked.size)
        clock = now0 + UpdateCheck.DAY_MS; check(a)
        assertEquals("a day later: again", 2, asked.size)
        clock = now0 - 10 * UpdateCheck.DAY_MS; check(a) // the phone's clock went back ten days
        assertEquals("a clock set back asks again", 3, asked.size)
        assertEquals(clock, prefs().getLong("updateAt", 0))
        clock += 3_600_000L; check(a)
        assertEquals("and then once a day from there", 3, asked.size)
        // a failed request counts too: one request a day, not one per start
        answer = { FakeConn.Reply(500) }
        clock += UpdateCheck.DAY_MS; check(a); check(a)
        assertEquals(4, asked.size)
        assertTrue(App.call(a, "logText") as String, (App.call(a, "logText") as String).contains("update check failed: HTTP 500"))
    }

    @Test fun offlineOrSocks5SendsAndRecordsNothing() {
        // the real test of the network first: Robolectric's phone is online, then without a network it is not
        val cm = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        UpdateCheck.online = UpdateCheck::isOnline
        shadowOf(cm).setNetworkCapabilities(cm.activeNetwork, ShadowNetworkCapabilities.newInstance().also { shadowOf(it).addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) })
        assertTrue("online", UpdateCheck.online(app))
        shadowOf(cm).setActiveNetworkInfo(null); shadowOf(cm).clearAllNetworks()
        assertFalse("offline", UpdateCheck.online(app))
        val a = start()
        check(a)
        assertEquals("offline: nothing asked", 0, asked.size)
        assertFalse("and nothing recorded, so the next start asks", prefs().contains("updateAt"))
        UpdateCheck.online = { true }
        ProxyNet.gate.want(ProxyConfig(1, ProxyType.SOCKS5, "socks.example", 1080))
        assertTrue(ProxyNet.appNote() != null)
        check(a)
        assertEquals("SOCKS5: nothing asked", 0, asked.size)
        assertFalse(prefs().contains("updateAt"))
        ProxyNet.gate.want(ProxyConfig(1, ProxyType.HTTP, "proxy.example", 8080)) // an HTTP proxy: the request goes, through it
        check(a)
        assertEquals(1, asked.size)
    }

    @Test fun failuresAreSilentAndLogOnlyAStatusOrAClass() {
        val a = start()
        for ((n, r) in listOf(FakeConn.Reply(0, fail = java.io.IOException("proxy.secret.example:8080 refused")), FakeConn.Reply(403),
                FakeConn.Reply(200, "not json"), FakeConn.Reply(200, """{"body":"no line here"}"""), FakeConn.Reply(200, " ".repeat(UpdateCheck.MAX_BYTES + 10))).withIndex()) {
            answer = { r }; clock = now0 + n * UpdateCheck.DAY_MS
            check(a)
            assertEquals(n + 1, asked.size)
            assertNull("nothing on screen", snackOf(a))
        }
        val log = App.call(a, "logText") as String
        assertFalse("never the message", log.contains("proxy.secret.example"))
        for (s in listOf("update check failed: IOException", "update check failed: HTTP 403", "update check failed: JSONException",
                "update check failed: no run number in the notes", "update check failed: reply over 512 KB")) assertTrue(s, log.contains(s))
        assertFalse(prefs().contains("updateRun"))
    }

    /** The format the app reads is the one the release job writes, for the APK this build is. */
    @Test fun theNotesLineAndTheApkAreTheReleaseJobs() {
        assertEquals(1234, UpdateCheck.parseRun(notes(1234)))
        assertEquals("the first line, not a pull request title further down", 7, UpdateCheck.parseRun(notes(7)))
        assertNull(UpdateCheck.parseRun("Debug build for Android. Channel preview, branch x, run 5, commit $sha."))
        assertNull(UpdateCheck.parseRun("run 5, commit $sha"))
        val step = yml.substringAfter("- name: Publish APK as a release").substringBefore("\n      - name:")
        // the update check runs in builds with DEBUG on only, because `latest` carries the debug APK (PLAN 6.3 changes that: then here too)
        assertTrue("latest publishes ai-browser-debug.apk", step.contains("APK=\"\$RUNNER_TEMP/apk/ai-browser-debug.apk\""))
        assertTrue(step.contains("gh release create \"\$TAG\" \"\$APK\""))
        // the repository the app asks is the one the release goes to
        val repoExpr = Regex("""\n\s+REPO: (\$\{\{.*}})""").find(step)!!.groupValues[1]
        val built = Regex("""ORG_GRADLE_PROJECT_releaseRepo: (\$\{\{.*}})""").find(yml)!!.groupValues[1]
        assertEquals(repoExpr, built)
        assertEquals("the latest tag", "\${{ github.ref == 'refs/heads/main' && 'latest' || 'preview' }}", Regex("""\n\s+TAG: (\$\{\{.*}})""").find(step)!!.groupValues[1])
        val gradle = File(System.getProperty("repo"), "android/app/build.gradle.kts").readText()
        assertTrue(gradle.contains("?: \"mohamedalanzy30-boop/Ai_brawser\"") && gradle.contains("buildConfigField(\"String\", \"RELEASE_REPO\""))
        assertEquals("https://github.com/mohamedalanzy30-boop/Ai_brawser/releases/tag/latest", UpdateCheck.PAGE)
    }

    /** java.net's cookie jar is the WebView's: the app's own requests must not carry the person's cookies (a real connection). */
    @Test fun theAppsOwnRequestsCarryNoCookies() {
        val seen = mutableListOf<String?>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0).apply {
            createContext("/") { x ->
                synchronized(seen) { seen += x.requestHeaders.getFirst("Cookie") }
                val b = reply(2000).toByteArray()
                x.responseHeaders.add("Set-Cookie", "tracker=1; Path=/"); x.sendResponseHeaders(200, b.size.toLong()); x.responseBody.use { it.write(b) }
            }
            start()
        }
        try {
            val base = "http://127.0.0.1:${server.address.port}/"
            java.net.CookieHandler.setDefault(WebViewCookies)
            android.webkit.CookieManager.getInstance().setCookie(base, "sid=secret")
            // a request outside the app's own (the native player's, say) still gets the site's cookies
            (URL(base + "film").openConnection(java.net.Proxy.NO_PROXY) as HttpURLConnection).apply { responseCode; disconnect() }
            assertEquals("sid=secret", seen.last())
            UpdateCheck.open = { u -> asked += FakeConn(u, FakeConn.Reply(0)); URL(base + "repos/x/releases/tags/latest").openConnection(java.net.Proxy.NO_PROXY) as HttpURLConnection }
            val r = UpdateCheck.fetch()
            assertTrue(r is UpdateCheck.Answer.Run && r.n == 2000)
            assertNull("the update check sends no cookie", seen.last())
            assertEquals("and keeps none", "sid=secret", android.webkit.CookieManager.getInstance().getCookie(base))
            // the switch is per thread and ends with the block
            WebViewCookies.without { WebViewCookies.without { } ; (URL(base + "list").openConnection(java.net.Proxy.NO_PROXY) as HttpURLConnection).apply { responseCode; disconnect() } }
            assertNull("nested: still none", seen.last())
            (URL(base + "film").openConnection(java.net.Proxy.NO_PROXY) as HttpURLConnection).apply { responseCode; disconnect() }
            assertEquals("after it, cookies again", "sid=secret", seen.last())
        } finally { server.stop(0) }
        // the block-list update and the NPU pack download run in the same switch
        val src = File(System.getProperty("repo"), "android/app/src/main/java/com/aib/browser")
        assertTrue(File(src, "Blocking.kt").readText().contains("Thread { WebViewCookies.without {"))
        assertTrue(Regex("""WebViewCookies\.without \{[^}]*\n\s*PackInstaller\.download\(""").containsMatchIn(File(src, "MediaGlue.kt").readText()))
        assertFalse("the list update logs no message", File(src, "Blocking.kt").readText().contains("list update failed: \${src.substringAfterLast('/')} \$e\""))
    }

    @Test fun oneSnackbarForEachNewerBuildAndItOpensTheReleasePage() {
        val a = start()
        val tabs = App.get<TabManager>(a, "tabs"); val before = tabs.list.size
        check(a)
        assertEquals(listOf("نسخة أحدث من AI Browser متاحة (البناء 2000)", "عرض"), snackText(a))
        fun f(v: View): View? = if (v is android.widget.TextView && v.text == "عرض") v else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { f(v.getChildAt(it)) } else null
        f(snackOf(a)!!)!!.performClick()
        ShadowLooper.idleMainLooper()
        assertEquals("the page built in, not the reply's html_url", UpdateCheck.PAGE, shadowOf(App.web(a)).lastLoadedUrl)
        assertEquals("in a new tab", before + 1, tabs.list.size)
        assertFalse(a.isPrivate(App.web(a)))
        hideSnack(a)
        // the same build again the next day: told already
        clock += UpdateCheck.DAY_MS; check(a)
        assertEquals(2, asked.size); assertNull(snackOf(a))
        // a newer one, while another snackbar shows: not over it, and the next start tries again
        answer = { FakeConn.Reply(200, reply(2100)) }
        a.snack("رسالة أخرى")
        clock += UpdateCheck.DAY_MS; check(a)
        assertEquals(listOf("رسالة أخرى"), snackText(a))
        assertEquals(2000, prefs().getInt("updateTold", 0))
        hideSnack(a)
        a.checkForUpdate(); ShadowLooper.idleMainLooper() // the next start: no request (a day has not passed), the news is told
        assertEquals(3, asked.size)
        assertEquals("نسخة أحدث من AI Browser متاحة (البناء 2100)", snackText(a).first())
        // this build is that one or newer: nothing
        hideSnack(a); UpdateCheck.run = 2100; prefs().edit().remove("updateTold").commit()
        a.checkForUpdate(); ShadowLooper.idleMainLooper()
        assertNull(snackOf(a))
    }

    @Test fun theNewsIsToldOnlyWhereItCanBeSeen() {
        val ctl = App.start(); val a = ctl.get(); a.ui.removeCallbacks(a.updateTask); hideSnack(a)
        // a sheet or dialog over the browser when the answer comes: nothing is marked told, the next start tells it
        ctl.windowFocusChanged(false)
        check(a)
        assertNull(snackOf(a)); assertEquals(0, prefs().getInt("updateTold", 0))
        ctl.windowFocusChanged(true)
        a.checkForUpdate(); ShadowLooper.idleMainLooper()
        assertEquals("نسخة أحدث من AI Browser متاحة (البناء 2000)", snackText(a).first()); assertEquals(2000, prefs().getInt("updateTold", 0))
        hideSnack(a)
        // the browser behind the player (stopped) when a newer one is known: kept for when it is in front again
        answer = { FakeConn.Reply(200, reply(2100)) }; clock += UpdateCheck.DAY_MS
        ctl.pause().stop()
        check(a)
        assertNull(snackOf(a)); assertEquals(2000, prefs().getInt("updateTold", 0))
        ctl.restart().resume(); a.ui.removeCallbacks(a.updateTask)
        a.checkForUpdate(); ShadowLooper.idleMainLooper()
        assertEquals("نسخة أحدث من AI Browser متاحة (البناء 2100)", snackText(a).first()); assertEquals(2100, prefs().getInt("updateTold", 0))
        ctl.pause().stop().destroy()
    }

    private fun about(a: MainActivity): List<String> {
        App.call(a, "showSettings"); ShadowLooper.idleMainLooper()
        val t = App.texts(ShadowDialog.getLatestDialog().window!!.decorView)
        return t.subList(t.indexOf("حول"), t.size)
    }
    private fun tapRow(title: String) {
        fun find(v: View): View? = if (v.isClickable && v is ViewGroup && App.texts(v).firstOrNull() == title) v
            else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        find(ShadowDialog.getLatestDialog().window!!.decorView)!!.performClick(); ShadowLooper.idleMainLooper()
    }

    @Test fun aboutShowsTheNewerBuildAndTheSwitch() {
        val a = start()
        var t = about(a)
        assertTrue(t.contains("البحث عن نسخة أحدث مرة في اليوم")); assertFalse(t.contains("نسخة أحدث متاحة"))
        ShadowDialog.getLatestDialog().dismiss()
        check(a); hideSnack(a)
        t = about(a)
        assertEquals("البناء 2000", t[t.indexOf("نسخة أحدث متاحة") + 1])
        val tabs = App.get<TabManager>(a, "tabs"); val before = tabs.list.size
        tapRow("نسخة أحدث متاحة")
        assertEquals(UpdateCheck.PAGE, shadowOf(App.web(a)).lastLoadedUrl); assertEquals(before + 1, tabs.list.size)
        // switched off: no row, no request, no snackbar
        about(a); tapRow("البحث عن نسخة أحدث مرة في اليوم")
        assertFalse(prefs().getBoolean("updateCheck", true))
        ShadowDialog.getLatestDialog().dismiss()
        assertFalse(about(a).contains("نسخة أحدث متاحة")); ShadowDialog.getLatestDialog().dismiss()
        clock += UpdateCheck.DAY_MS; check(a)
        assertEquals(1, asked.size)
        // a build that never asks shows neither
        UpdateCheck.channel = "ci"; prefs().edit().putBoolean("updateCheck", true).commit()
        t = about(a)
        assertFalse(t.contains("البحث عن نسخة أحدث مرة في اليوم")); assertFalse(t.contains("نسخة أحدث متاحة"))
    }
}
