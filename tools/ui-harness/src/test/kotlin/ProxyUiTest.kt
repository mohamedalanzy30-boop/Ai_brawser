import android.app.AlertDialog
import android.view.View
import android.view.ViewGroup
import android.webkit.HttpAuthHandler
import android.webkit.WebResourceResponse
import android.widget.EditText
import android.widget.TextView
import androidx.webkit.ProxyStub
import androidx.webkit.WebSettingsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.Media
import com.aib.browser.ProxyNet
import com.aib.browser.ProxyRuntime
import com.aib.browser.StartPage
import com.aib.browser.Ui
import com.aib.browser.shield.AesGcmBox
import com.aib.browser.shield.ProxyCheck
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import com.aib.browser.shield.ProxyType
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
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlertDialog
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.net.Authenticator
import java.net.InetAddress
import java.net.ProxySelector
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import javax.crypto.KeyGenerator

/**
 * The person's own proxy in the real MainActivity: fail closed (a proxy that is wanted but not in force means no page goes out),
 * the override set before the first page, switching and turning off, the WebRTC guard, the indicator, the settings rows and the
 * editor, the password's storage, and what is switched off because it cannot be routed. The WebView calls are the stand-ins
 * in stubs/androidx/webkit (ProxyStub holds, refuses or confirms the override).
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class ProxyUiTest {
    private val selector0 = ProxySelector.getDefault()
    private val auth0: Authenticator? = Authenticator.getDefault()
    private val loader0 = ProxyNet.guardLoader
    private val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()

    @Before fun before() {
        clean()
        ProxyNet.box = AesGcmBox { key } // the phone's Keystore does not exist here: a software key of the same kind
        ProxyNet.guardLoader = { "/* guard */\nwindow.__aibGuard = 1;" }
        WebViewFeature.supported += listOf(WebViewFeature.PROXY_OVERRIDE, WebViewFeature.DOCUMENT_START_SCRIPT)
    }
    @After fun after() { clean(); ProxySelector.setDefault(selector0); Authenticator.setDefault(auth0) }
    /** the proxy is process-wide state: every test starts and leaves the process as a fresh one (other test classes share it) */
    private fun clean() {
        ProxyNet.reset(); ProxyNet.box = null; ProxyNet.guardLoader = loader0; ProxyStub.reset(); WebViewCompat.scripts.clear(); WebViewCompat.failing = false
        WebViewFeature.supported.clear(); WebViewFeature.supported += WebViewFeature.defaults
    }

    private fun app() = RuntimeEnvironment.getApplication()
    /** both slots stored (only «الوسيط 1» may have an account); [active] 0 = off */
    private fun stored(active: Int = 0, user: String = "", pw: String = "") {
        val s = ProxyNet.store(app())
        s.save(ProxyConfig(1, ProxyType.HTTP, "proxy1.example", 8080, user, pw)); s.save(ProxyConfig(2, ProxyType.HTTP, "proxy2.example", 3128)); s.active = active
    }
    private fun isLabel(v: View) = v is TextView && v !is EditText
    /** the texts a person can read (typed values in fields do not count) */
    private fun shown(root: View) = App.all(root) { isLabel(it) }.map { (it as TextView).text.toString() }
    private fun tap(root: View, text: String, nth: Int = 0) {
        var v: View = App.all(root) { isLabel(it) && (it as TextView).text.toString() == text }[nth]
        while (!v.isClickable) v = v.parent as View
        v.performClick(); ShadowLooper.idleMainLooper()
    }
    private fun top(): View = ShadowDialog.getLatestDialog().window!!.decorView
    private fun field(root: View, name: String) = App.all(root) { it is EditText && it.contentDescription == name }.single() as EditText
    private fun client(a: MainActivity) = shadowOf(App.web(a)).webViewClient
    private fun intercept(a: MainActivity, url: String, main: Boolean = true): WebResourceResponse? = client(a).shouldInterceptRequest(App.web(a), App.req(url, main))
    private fun body(r: WebResourceResponse?) = r!!.data.readBytes().toString(Charsets.UTF_8)
    private fun log(a: MainActivity) = App.call(a, "logText") as String
    private val gate get() = ProxyNet.gate

    /* ------------------------------------------------ fail closed ------------------------------------------------ */

    @Test fun offByDefaultNothingIsBlockedAndThereIsNoIndicator() {
        val a = App.start(scripts = true).get(); App.listsLoaded(a)
        assertEquals(ProxyGate.Phase.OFF, gate.phase)
        assertNull(intercept(a, "https://example.com/"))
        assertEquals(View.GONE, a.proxyTag!!.visibility)
        assertTrue("WebView was never touched", ProxyStub.calls.isEmpty())
        assertEquals("إيقاف", a.proxy.statusLabel())
    }

    @Test fun anOverrideTheWebViewDoesNotKnowFailsClosedWithTheExplanationPage() {
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE); stored(active = 1)
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Phase.FAILED, gate.phase); assertEquals(ProxyGate.Reason.UNSUPPORTED, gate.reason)
        assertTrue("no override was ever tried", ProxyStub.calls.isEmpty())
        val r = intercept(a, "https://example.com/")!!
        assertEquals(503, r.statusCode); assertEquals("1", r.responseHeaders["X-AIB-Proxy"])
        val html = body(r)
        assertTrue(html.contains("الوسيط غير مدعوم هنا")); assertTrue(html.contains("href=\"aib:proxyoff\"")); assertTrue(html.contains("إيقاف الوسيط"))
        assertEquals("plain http as well", 503, intercept(a, "http://example.com/")!!.statusCode)
        assertEquals("ftp as well", 503, intercept(a, "ftp://example.com/f")!!.statusCode)
        val sub = intercept(a, "https://cdn.example/x.js", main = false)!!
        assertEquals(503, sub.statusCode); assertEquals("a sub-resource gets no page", "", body(sub))
        assertEquals("the app's own start page never needs the network", 200, intercept(a, StartPage.URL)!!.statusCode)
        assertEquals(StartPage.URL, shadowOf(App.web(a)).lastLoadedUrl)
        assertEquals("الوسيط 1 (متعذّر)", a.proxy.statusLabel())
    }

    @Test fun theFirstPageWaitsUntilWebViewConfirmsTheOverride() {
        stored(active = 1); ProxyStub.hold = true
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Phase.APPLYING, gate.phase)
        assertEquals(1, ProxyStub.calls.size); assertTrue(ProxyStub.calls[0], ProxyStub.calls[0].contains("*>http://proxy1.example:8080"))
        assertTrue("every scheme and nothing around the proxy except what removeImplicitRules adds", ProxyStub.calls[0].endsWith("bypass=[<-loopback>]"))
        assertNull("nothing loads before the override is confirmed", shadowOf(App.web(a)).lastLoadedUrl)
        val wait = intercept(a, "https://example.com/")!!
        assertEquals("what reaches the network layer meanwhile is answered, not sent", 503, wait.statusCode)
        val html = body(wait) // a response body can be read once
        assertTrue(html.contains("جارٍ تشغيل الوسيط 1")); assertTrue("it tries again by itself", html.contains("http-equiv=\"refresh\""))
        ProxyStub.release(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.READY, gate.phase)
        assertEquals("the start waited and now goes on", StartPage.URL, shadowOf(App.web(a)).lastLoadedUrl)
        App.listsLoaded(a); assertNull(intercept(a, "https://example.com/"))
    }

    @Test fun noConfirmationInTimeFailsClosedAndALateOneChangesNothing() {
        stored(active = 1); ProxyStub.hold = true
        val a = App.start(scripts = true).get()
        ShadowLooper.idleMainLooper(9, TimeUnit.SECONDS)
        assertEquals(ProxyGate.Phase.FAILED, gate.phase); assertEquals(ProxyGate.Reason.TIMEOUT, gate.reason)
        assertTrue(body(intercept(a, "https://example.com/")).contains("تأخر تشغيل الوسيط 1"))
        ProxyStub.release(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.FAILED, gate.phase)
        assertEquals(StartPage.URL, shadowOf(App.web(a)).lastLoadedUrl) // the start (the app's own page) is not held back for ever
    }

    @Test fun aRuleWebViewRefusesFailsClosed() {
        ProxyStub.throwOnSet = IllegalArgumentException("bad rule"); stored(active = 1)
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Phase.FAILED, gate.phase); assertEquals(ProxyGate.Reason.REJECTED, gate.reason)
        assertTrue(body(intercept(a, "https://example.com/")).contains("تعذّر تشغيل الوسيط 1"))
        assertFalse("the reason is only a class, never the exception's text", log(a).contains("bad rule"))
    }

    @Test fun withoutTheGuardFileNoPageGoesThroughTheProxy() {
        ProxyNet.guardLoader = { null }; stored(active = 1)
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Reason.NO_GUARD, gate.reason); assertTrue("not even tried", ProxyStub.calls.isEmpty())
        assertTrue(body(intercept(a, "https://example.com/")).contains("ملف حماية WebRTC مفقود"))
    }

    @Test fun withoutDocumentStartScriptsNoPageGoesThroughTheProxy() {
        WebViewFeature.supported.remove(WebViewFeature.DOCUMENT_START_SCRIPT); stored(active = 1)
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Reason.NO_SCRIPTS, gate.reason); assertTrue(ProxyStub.calls.isEmpty())
        assertEquals(503, intercept(a, "https://example.com/")!!.statusCode)
    }

    @Test fun brokenStoredSettingsStopPagesAndTheAppsOwnConnections() {
        app().getSharedPreferences("proxy", 0).edit().putString("s1", "garbage").putInt("active", 1).commit()
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Reason.BAD_CONFIG, gate.reason); assertTrue(gate.blocksApp)
        assertTrue(body(intercept(a, "https://example.com/")).contains("إعدادات الوسيط تالفة"))
        App.call(a, "launchNative", Media("https://v.example/a.m3u8", null, true), "src", 0.0)
        assertNull("the native player does not start", shadowOf(a).nextStartedActivityForResult)
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("المشغّل متوقف") })
        App.call(a, "updateLists", true)
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("القوائم لم تُحدَّث") })
        assertFalse("nothing was sent: the list update did not start", log(a).contains("block lists"))
    }

    @Test fun overSocks5PagesWorkAndTheAppsOwnConnectionsAreStoppedWithANote() {
        ProxyNet.store(app()).apply { save(ProxyConfig(1, ProxyType.SOCKS5, "socks.example", 1080)); active = 1 }
        val a = App.start(scripts = true).get(); App.listsLoaded(a)
        assertEquals(ProxyGate.Phase.READY, gate.phase); assertTrue(ProxyStub.calls.single().contains("*>socks5://socks.example:1080"))
        assertNull("pages go (WebView resolves at the proxy)", intercept(a, "https://example.com/"))
        App.call(a, "launchNative", Media("https://v.example/a.m3u8", null, true), "src", 0.0)
        assertNull(shadowOf(a).nextStartedActivityForResult)
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("المشغّل متوقف: مع SOCKS5 يحلّ أندرويد أسماء المواقع") })
        App.call(a, "updateLists", true)
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("القوائم لم تُحدَّث: مع SOCKS5") })
        App.call(a, "showProxy")
        assertTrue("the sheet says what is stopped and why", shown(top()).any { it.contains("متوقف: قوائم الحظر والمشغّل الأصلي وحزم المعالج العصبي") })
        ShadowDialog.getLatestDialog().dismiss()
        assertEquals("a font is fetched by WebView itself, through the proxy", null, App.call(a, "proxyFont", App.req("https://fonts.gstatic.com/s/a/v1/x.woff2", main = false)))
        // an HTTP proxy carries them all
        a.proxy.activate(ProxyNet.store(app()).slot(1).config!!.copy(type = ProxyType.HTTP)); ShadowLooper.idleMainLooper()
        assertNull(gate.config!!.let { ProxyNet.appNote() })
    }

    @Test fun aPasswordThatCannotBeReadAnyMoreIsAskedAgain() {
        stored(active = 1, user = "alice", pw = "pw-1")
        ProxyNet.box = AesGcmBox { KeyGenerator.getInstance("AES").apply { init(256) }.generateKey() } // the key was lost: another one now
        val a = App.start(scripts = true).get()
        assertEquals(ProxyGate.Reason.NO_PASSWORD, gate.reason)
        assertTrue(body(intercept(a, "https://example.com/")).contains("كلمة مرور الوسيط غير متاحة"))
    }

    /* ------------------------------------------------ switching, off, indicator ------------------------------------------------ */

    @Test fun switchingSlotsAppliesTheOtherProxyAndReloadsTheLivePage() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); val w = App.web(a)
        assertEquals(ProxyGate.Phase.READY, gate.phase); assertEquals(1, ProxyStub.calls.size)
        val n0 = shadowOf(w).reloadInvocations
        App.call(a, "showProxy"); tap(top(), "الوسيط 2")
        assertEquals(ProxyGate.Phase.READY, gate.phase); assertEquals(2, gate.config!!.slot)
        assertEquals(2, ProxyStub.calls.size); assertTrue(ProxyStub.calls[1], ProxyStub.calls[1].contains("*>http://proxy2.example:3128"))
        assertTrue("the live page loads again, through the new proxy", shadowOf(w).reloadInvocations > n0)
        assertEquals("وسيط 2", a.proxyTag!!.text.toString())
        assertEquals(2, ProxyNet.store(app()).active)
    }

    @Test fun whileTheOtherProxyIsBeingSetPagesAreHeldNotSentDirectly() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); ProxyStub.hold = true
        a.proxy.activate(ProxyNet.store(app()).slot(2).config!!)
        assertEquals(ProxyGate.Phase.APPLYING, gate.phase)
        assertEquals(503, intercept(a, "https://example.com/")!!.statusCode)
        ProxyStub.release(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.READY, gate.phase)
        App.listsLoaded(a); assertNull(intercept(a, "https://example.com/"))
    }

    @Test fun turningOffClearsTheOverrideReloadsAndKeepsTheRestOfTheBrowser() {
        stored(active = 2)
        val a = App.start(scripts = true).get(); val w = App.web(a); App.listsLoaded(a)
        val tabs = (App.get<Any>(a, "tabs") as com.aib.browser.TabManager).list.size
        val n0 = shadowOf(w).reloadInvocations
        App.call(a, "showProxy"); tap(top(), "إيقاف")
        assertEquals(ProxyGate.Phase.OFF, gate.phase); assertEquals("clear", ProxyStub.calls.last()); assertNull(ProxyStub.current)
        assertEquals(0, ProxyNet.store(app()).active)
        assertTrue(shadowOf(w).reloadInvocations > n0)
        assertEquals(View.GONE, a.proxyTag!!.visibility)
        assertNull(intercept(a, "https://example.com/"))
        assertEquals("tabs stay", tabs, (App.get<Any>(a, "tabs") as com.aib.browser.TabManager).list.size)
        assertEquals("both slots stay stored", "proxy2.example", ProxyNet.store(app()).slot(2).config!!.host)
    }

    @Test fun theIndicatorShowsWhileAProxyIsWantedAndTurnsRedWhenItIsNotWorking() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); val tag = a.proxyTag!!
        assertEquals(View.VISIBLE, tag.visibility); assertEquals("وسيط 1", tag.text.toString()); assertEquals(Ui.GLASS_AI, tag.currentTextColor)
        assertTrue(tag.contentDescription.toString().contains("يعمل"))
        val lp = tag.layoutParams as android.widget.LinearLayout.LayoutParams
        assertTrue("start/end margins: the order follows the screen direction", lp.marginEnd > 0 && lp.marginStart == 0)
        assertTrue("before the lock and the address", (tag.parent as ViewGroup).indexOfChild(tag) == 0)
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE)
        a.proxy.activate(ProxyNet.store(app()).slot(2).config!!); ShadowLooper.idleMainLooper()
        assertEquals("وسيط 2", tag.text.toString()); assertEquals(Ui.GLASS_RED, tag.currentTextColor)
        assertTrue(tag.contentDescription.toString().contains("لا يعمل"))
        assertTrue("a tap on it opens the proxy sheet", tag.isClickable)
        tag.performClick(); ShadowLooper.idleMainLooper()
        assertTrue(shown(top()).contains("الوسيط (Proxy)") || shown(top()).any { it.startsWith("إصدار Android System WebView") })
    }

    @Test fun settingsAndMenuRowsShowTheState() {
        val a = App.start(scripts = true).get()
        App.call(a, "showSettings")
        assertTrue(shown(top()).containsAll(listOf("الخصوصية والحماية", "الوسيط (Proxy)", "إيقاف")))
        assertFalse(shown(top()).any { it.startsWith("الوسيط يعمل") })
        ShadowDialog.getLatestDialog().dismiss()
        stored(); a.proxy.activate(ProxyNet.store(app()).slot(2).config!!); ShadowLooper.idleMainLooper()
        App.call(a, "showSettings")
        assertTrue(shown(top()).contains("الوسيط 2"))
        assertTrue("what is switched off meanwhile is said", shown(top()).any { it.startsWith("الوسيط يعمل: التصفح الآمن من Google متوقف") })
        ShadowDialog.getLatestDialog().dismiss()
        App.call(a, "showMenu")
        assertTrue(shown(top()).containsAll(listOf("الوسيط (Proxy)", "الوسيط 2")))
    }

    /* ------------------------------------------------ the sheet and the editor ------------------------------------------------ */

    @Test fun theSheetListsBothSlotsWithoutAccountDetails() {
        stored(user = "alice", pw = "pw-9")
        val a = App.start(scripts = true).get()
        App.call(a, "showProxy")
        val t = shown(top())
        assertTrue(t.containsAll(listOf("إيقاف", "الوسيط 1", "الوسيط 2", "HTTP proxy1.example:8080", "HTTP proxy2.example:3128")))
        assertTrue("it says nothing is suggested", t.any { it.contains("المتصفح لا يقترح وسيطاً ولا يجلب قائمة وسطاء") })
        assertFalse(t.any { it.contains("alice") || it.contains("pw-9") })
    }

    @Test fun theEditorChecksWhatWasTypedAndStoresOnlyAValidProxy() {
        val a = App.start(scripts = true).get()
        App.call(a, "editProxy", 1); val s = top()
        field(s, "العنوان").setText("http://bad"); field(s, "المنفذ").setText("8080"); tap(s, "تشغيل")
        val badHost = (ProxyConfig.validate(1, ProxyType.HTTP, "http://bad", "8080", "", "") as ProxyCheck.Bad).message
        assertTrue(shown(s).contains(badHost)); assertEquals(ProxyGate.Phase.OFF, gate.phase); assertNull(ProxyNet.store(app()).slot(1).config)
        field(s, "العنوان").setText("proxy.example"); field(s, "المنفذ").setText("70000"); tap(s, "تشغيل")
        assertTrue(shown(s).contains("المنفذ رقم بين 1 و65535")); assertNull(ProxyNet.store(app()).slot(1).config)
        tap(s, "SOCKS5"); field(s, "المنفذ").setText("1080"); field(s, "اسم المستخدم").setText("u"); tap(s, "تشغيل")
        assertTrue("SOCKS5 with an account cannot work in WebView", shown(s).any { it.startsWith("SOCKS5 مع اسم مستخدم غير مدعوم") }); assertNull(ProxyNet.store(app()).slot(1).config)
        field(s, "اسم المستخدم").setText(""); tap(s, "تشغيل")
        assertEquals(ProxyConfig(1, ProxyType.SOCKS5, "proxy.example", 1080), ProxyNet.store(app()).slot(1).config)
        assertEquals(1, ProxyNet.store(app()).active); assertEquals(ProxyGate.Phase.READY, gate.phase)
        assertTrue(ProxyStub.calls.single().contains("*>socks5://proxy.example:1080"))
        assertEquals("وسيط 1", a.proxyTag!!.text.toString())
    }

    @Test fun theEditorTurnsItsOwnProxyOffAndDeletesASlot() {
        stored(active = 1)
        val a = App.start(scripts = true).get()
        App.call(a, "editProxy", 1); var s = top()
        assertTrue("this slot is the one in use: the button is «إيقاف»", shown(s).contains("إيقاف") && !shown(s).contains("تشغيل"))
        tap(s, "إيقاف"); assertEquals(ProxyGate.Phase.OFF, gate.phase); assertEquals(0, ProxyNet.store(app()).active)
        App.call(a, "editProxy", 2); s = top(); assertTrue(shown(s).contains("تشغيل"))
        tap(s, "حذف هذا الوسيط"); assertNull(ProxyNet.store(app()).slot(2).config)
        assertEquals("slot 1 stays", "proxy1.example", ProxyNet.store(app()).slot(1).config!!.host)
    }

    @Test fun thePasswordIsStoredSealedAndNeverShownOrLogged() {
        val a = App.start(scripts = true).get()
        App.call(a, "editProxy", 1); var s = top()
        field(s, "العنوان").setText("proxy.example"); field(s, "المنفذ").setText("8080"); field(s, "اسم المستخدم").setText("alice"); field(s, "كلمة المرور").setText("s3cret-Pw")
        assertEquals("the field hides it", android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD, field(s, "كلمة المرور").inputType and android.text.InputType.TYPE_MASK_VARIATION)
        assertEquals(View.IMPORTANT_FOR_AUTOFILL_NO, field(s, "كلمة المرور").importantForAutofill)
        assertTrue("no screenshots of the editor", ShadowDialog.getLatestDialog().window!!.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0)
        tap(s, "تشغيل")
        val p = a.getSharedPreferences("proxy", 0).all
        assertTrue(p.containsKey("pw1")); assertFalse("only the ciphertext is stored", p.values.any { it.toString().contains("s3cret-Pw") })
        assertEquals(ProxyConfig(1, ProxyType.HTTP, "proxy.example", 8080, "alice", "").encodePublic(), p["s1"])
        assertFalse(log(a).contains("s3cret-Pw")); assertFalse(log(a).contains("alice"))
        assertFalse("not on any screen", App.texts(a.window.decorView).any { it.contains("s3cret-Pw") })
        assertEquals("s3cret-Pw", ProxyNet.store(app()).slot(1).config!!.password)
        App.call(a, "editProxy", 1); s = top(); assertEquals("the editor gets it back (masked)", "s3cret-Pw", field(s, "كلمة المرور").text.toString())
        assertFalse(app().getSharedPreferences("enhance", 0).all.values.any { it.toString().contains("s3cret-Pw") })
    }

    @Test fun aKeystoreThatFailsMeansNoStoredPasswordNoProxyWithOneAndTheyAreTold() {
        ProxyNet.box = AesGcmBox { null }
        val a = App.start(scripts = true).get()
        App.call(a, "editProxy", 1); val s = top()
        field(s, "العنوان").setText("proxy.example"); field(s, "المنفذ").setText("8080"); field(s, "اسم المستخدم").setText("alice"); field(s, "كلمة المرور").setText("pw-1")
        tap(s, "حفظ")
        assertTrue(shown(s).any { it.startsWith("تعذّر حفظ كلمة المرور بأمان على هذا الهاتف") })
        assertFalse(a.getSharedPreferences("proxy", 0).contains("pw1")); assertFalse("nothing is written: no slot with the right address and no password", a.getSharedPreferences("proxy", 0).contains("s1"))
        tap(s, "تشغيل")
        assertEquals("not turned on with a password that could not be kept", ProxyGate.Phase.OFF, gate.phase); assertEquals(0, ProxyNet.store(app()).active)
        assertTrue(ProxyStub.calls.isEmpty())
    }

    @Test fun theConnectionTestRunsOffTheMainThreadAndShowsNoCredentials() {
        val srv = ServerSocket(0, 1, InetAddress.getLoopbackAddress()); val held = AtomicReference<Socket?>(null)
        Thread { try { held.set(srv.accept()) } catch (e: Exception) { } }.apply { isDaemon = true }.start() // takes the connection, never answers
        try {
            val a = App.start(scripts = true).get()
            App.call(a, "editProxy", 1); val s = top()
            field(s, "العنوان").setText("127.0.0.1"); field(s, "المنفذ").setText("${srv.localPort}"); field(s, "اسم المستخدم").setText("alice"); field(s, "كلمة المرور").setText("pw-zzz")
            val t0 = System.nanoTime(); tap(s, "اختبار الاتصال"); val ms = (System.nanoTime() - t0) / 1_000_000
            assertTrue("the screen did not wait for the proxy ($ms ms)", ms < 1500)
            assertTrue(shown(s).contains("جارٍ الاختبار (حتى 10 ثوانٍ)..."))
            val until = System.currentTimeMillis() + 5_000
            while (held.get() == null && System.currentTimeMillis() < until) Thread.sleep(20)
            held.get()?.close() // the proxy hangs up: the test ends with a result
            while (shown(s).any { it.startsWith("جارٍ الاختبار") } && System.currentTimeMillis() < until + 5_000) { Thread.sleep(50); ShadowLooper.idleMainLooper() }
            val t = shown(s)
            assertFalse("a result arrived", t.any { it.startsWith("جارٍ الاختبار") })
            assertTrue(t.any { it == "تعذّر إكمال الاختبار." || it.startsWith("تعذّر الاتصال بالوسيط") || it.startsWith("انتهت المهلة") })
            assertFalse("no credentials, address or port in the result", t.any { it.contains("alice") || it.contains("pw-zzz") || it.contains("127.0.0.1") || it.contains("${srv.localPort}") })
            assertFalse(log(a).contains("pw-zzz"))
            assertTrue("the password was answered for the test only", ProxyNet.testing.isEmpty())
            assertEquals("a test does not turn the proxy on", ProxyGate.Phase.OFF, gate.phase)
        } finally { srv.close() }
    }

    /* ------------------------------------------------ what is routed, what is switched off ------------------------------------------------ */

    @Test fun theWebRtcGuardGetsTheRelayFlagInEveryFrameAndFollowsTheState() {
        stored(active = 1)
        val a = App.start(scripts = true).get()
        fun mine(w: android.webkit.WebView) = WebViewCompat.scripts[w].orEmpty().filter { it.contains("__AIB_RELAY_ONLY") }
        val w = App.web(a)
        assertEquals(1, mine(w).size); assertTrue(mine(w)[0].startsWith("const __AIB_RELAY_ONLY = true;\n")); assertTrue(mine(w)[0].contains("window.__aibGuard = 1;"))
        assertEquals("all frames", setOf("*"), WebViewCompat.lastOrigins)
        App.call(a, "newTab", "https://other.example/", true)
        val w2 = App.web(a); assertTrue("a new tab gets it before its first page", mine(w2).single().startsWith("const __AIB_RELAY_ONLY = true;"))
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        assertTrue("registered again with the new state, not stacked", mine(w).single().startsWith("const __AIB_RELAY_ONLY = false;"))
        assertTrue(mine(w2).single().startsWith("const __AIB_RELAY_ONLY = false;"))
        a.proxy.activate(ProxyNet.store(app()).slot(1).config!!); ShadowLooper.idleMainLooper()
        assertTrue(mine(w).single().startsWith("const __AIB_RELAY_ONLY = true;"))
    }

    @Test fun guardScriptReplacesItsOwnDeclarationInsteadOfDeclaringTwice() {
        assertEquals("const __AIB_RELAY_ONLY = true;\nvar x=1;", ProxyRuntime.guardScript("var x=1;", true))
        assertEquals("const __AIB_RELAY_ONLY = false;\nrest", ProxyRuntime.guardScript("const __AIB_RELAY_ONLY = true;\nrest", false))
        assertEquals("const __AIB_RELAY_ONLY = true;\nrest", ProxyRuntime.guardScript("  var __AIB_RELAY_ONLY=false;\nrest", true))
        assertEquals("a mention further down is not a declaration", "const __AIB_RELAY_ONLY = true;\n(function(){})();\nvar __AIB_RELAY_ONLY2 = 1;",
            ProxyRuntime.guardScript("(function(){})();\nvar __AIB_RELAY_ONLY2 = 1;", true))
    }

    @Test fun popUpsAreAnsweredAndGuardedLikeTabs() {
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE); stored(active = 1)
        val a = App.start(scripts = true).get(); val web = App.web(a)
        val t = web.WebViewTransport()
        val msg = android.os.Message.obtain(android.os.Handler(android.os.Looper.getMainLooper())).apply { obj = t }
        assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, msg))
        val pw: android.webkit.WebView = t.webView
        assertTrue("the guard is in the pop-up too", WebViewCompat.scripts[pw].orEmpty().any { it.startsWith("const __AIB_RELAY_ONLY = true;") })
        assertEquals(503, shadowOf(pw).webViewClient.shouldInterceptRequest(pw, App.req("https://x.example/"))!!.statusCode)
        App.call(a, "showPopup", pw)
        assertEquals("the sign-in window is held back as well", 503, shadowOf(pw).webViewClient.shouldInterceptRequest(pw, App.req("https://accounts.example/"))!!.statusCode)
    }

    /** A guard left registered on a destroyed window crashed the app (native code) at the next proxy switch. */
    @Test fun aClosedPopUpGivesUpItsGuardBeforeItIsDestroyed() {
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE); stored(active = 1)
        val a = App.start(scripts = true).get(); val web = App.web(a)
        fun popUp(): android.webkit.WebView {
            val t = web.WebViewTransport()
            val msg = android.os.Message.obtain(android.os.Handler(android.os.Looper.getMainLooper())).apply { obj = t }
            assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, msg))
            return t.webView!!.also { assertTrue(WebViewCompat.scripts[it].orEmpty().isNotEmpty()) }
        }
        fun assertGone(pw: android.webkit.WebView, how: String) {
            assertTrue("$how: destroyed", shadowOf(pw).wasDestroyCalled())
            assertTrue("$how: no script left on it", WebViewCompat.scripts[pw].orEmpty().isEmpty())
        }
        val empty = popUp() // never goes anywhere: closed after 15 s
        shadowOf(android.os.Looper.getMainLooper()).idleFor(java.time.Duration.ofSeconds(16))
        assertGone(empty, "empty pop-up")
        val refused = popUp() // an address it may not open
        shadowOf(refused).webViewClient.shouldOverrideUrlLoading(refused, App.req("mailto:x@y.example"))
        shadowOf(android.os.Looper.getMainLooper()).idle()
        assertGone(refused, "refused pop-up")
        val signIn = popUp()
        App.call(a, "showPopup", signIn)
        org.robolectric.shadows.ShadowDialog.getLatestDialog().dismiss()
        shadowOf(android.os.Looper.getMainLooper()).idle()
        assertGone(signIn, "sign-in window")
    }

    /** the emulator's app tour: a pop-up opened and closed before, then the proxy turned on or off, and the whole app was gone */
    @Test fun turningTheProxyOnAfterAPopUpClosedLeavesTheClosedWindowAlone() {
        stored()
        val a = App.start(scripts = true).get(); val web = App.web(a)
        fun popUp(): android.webkit.WebView {
            val t = web.WebViewTransport()
            shadowOf(web).webChromeClient.onCreateWindow(web, false, true, android.os.Message.obtain(android.os.Handler(android.os.Looper.getMainLooper())).apply { obj = t })
            return t.webView
        }
        val empty = popUp(); ShadowLooper.idleMainLooper(16, java.util.concurrent.TimeUnit.SECONDS) // it never went anywhere
        val link = popUp(); shadowOf(link).webViewClient.shouldOverrideUrlLoading(link, App.req("https://other.example/")); ShadowLooper.idleMainLooper()
        val signIn = popUp(); App.call(a, "showPopup", signIn); ShadowDialog.getLatestDialog().dismiss(); ShadowLooper.idleMainLooper()
        for (w in listOf(empty, link, signIn)) assertTrue("closed", shadowOf(w).wasDestroyCalled())
        a.proxy.activate(ProxyNet.store(app()).slot(1).config!!); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.READY, gate.phase)
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.OFF, gate.phase)
    }

    @Test fun webViewAnswersOnlyThisProxysPasswordAndAtMostTwice() {
        stored(active = 1, user = "alice", pw = "pw-secret")
        val a = App.start(scripts = true).get()
        class H : HttpAuthHandler() {
            var proceeded = 0; var cancelled = 0; var user: String? = null; var pass: String? = null
            override fun proceed(u: String?, p: String?) { proceeded++; user = u; pass = p }
            override fun cancel() { cancelled++ }
            override fun useHttpAuthUsernamePassword() = false
        }
        val c = client(a); val w = App.web(a)
        val site = H(); c.onReceivedHttpAuthRequest(w, site, "site.example", "realm")
        assertEquals("a site's own login is never answered with the proxy's account", 0, site.proceeded); assertEquals(1, site.cancelled)
        val h1 = H(); c.onReceivedHttpAuthRequest(w, h1, "proxy1.example", "realm")
        assertEquals(1, h1.proceeded); assertEquals("alice", h1.user); assertEquals("pw-secret", h1.pass)
        val h2 = H(); c.onReceivedHttpAuthRequest(w, h2, "PROXY1.example:8080", "realm"); assertEquals(1, h2.proceeded)
        val h3 = H(); c.onReceivedHttpAuthRequest(w, h3, "proxy1.example", "realm")
        assertEquals("a third ask is cancelled", 0, h3.proceeded); assertEquals(1, h3.cancelled)
        assertTrue(App.texts(a.window.decorView).any { it == "الوسيط رفض اسم المستخدم أو كلمة المرور" })
        assertFalse(log(a).contains("pw-secret"))
    }

    @Test fun downloadsAreStoppedWhileAProxyIsWantedAndWorkAgainAfterwards() {
        stored(active = 1)
        val a = App.start(scripts = true).get()
        App.call(a, "download", "https://example.com/f.zip", "UA", null, "application/zip")
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("التحميل متوقف أثناء تشغيل الوسيط") })
        assertFalse(App.texts(a.window.decorView).any { it.startsWith("بدأ التحميل") })
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        App.call(a, "download", "https://example.com/f.zip", "UA", null, "application/zip")
        assertTrue(App.texts(a.window.decorView).any { it.startsWith("بدأ التحميل") })
    }

    @Test fun safeBrowsingIsOffWhileAProxyIsWantedAndBackAfterwards() {
        val a = App.start(scripts = true).get(); val s = App.web(a).settings
        assertEquals(true, WebSettingsCompat.safeBrowsing[s])
        stored(); a.proxy.activate(ProxyNet.store(app()).slot(1).config!!); ShadowLooper.idleMainLooper()
        assertEquals("Google's check runs outside the proxy", false, WebSettingsCompat.safeBrowsing[s])
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        assertEquals(true, WebSettingsCompat.safeBrowsing[s])
    }

    @Test fun theExplanationPageButtonOnlyAsksAndOnlyWhileAProxyIsWanted() {
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE); stored(active = 1)
        val a = App.start(scripts = true).get(); val c = client(a); val w = App.web(a)
        w.loadUrl("https://example.com/"); assertEquals("the explanation page is what this view shows", 503, intercept(a, "https://example.com/")!!.statusCode)
        assertTrue(c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")))
        val d: AlertDialog = ShadowAlertDialog.getLatestAlertDialog()
        assertTrue(d.isShowing); assertEquals("asking changes nothing", ProxyGate.Phase.FAILED, gate.phase)
        d.getButton(AlertDialog.BUTTON_NEGATIVE).performClick(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.FAILED, gate.phase)
        c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")); ShadowAlertDialog.getLatestAlertDialog().getButton(AlertDialog.BUTTON_POSITIVE).performClick(); ShadowLooper.idleMainLooper()
        assertEquals(ProxyGate.Phase.OFF, gate.phase); assertEquals(0, ProxyNet.store(app()).active)
        App.listsLoaded(a); assertNull(intercept(a, "https://example.com/"))
        val shown = ShadowDialog.getShownDialogs().size
        assertTrue("nothing wanted: the link does nothing", c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")))
        assertEquals(shown, ShadowDialog.getShownDialogs().size)
    }

    @Test fun aSitesOwnProxyOffLinkNeverPutsTheQuestion() {
        WebViewFeature.supported.remove(WebViewFeature.PROXY_OVERRIDE); stored(active = 1)
        val a = App.start(scripts = true).get(); val c = client(a); val w = App.web(a)
        val before = ShadowDialog.getShownDialogs().size
        w.loadUrl("https://evil.example/")
        assertTrue("a page this view never got from the explanation page: ignored", c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")))
        assertEquals(before, ShadowDialog.getShownDialogs().size)
        assertEquals(503, intercept(a, "https://evil.example/")!!.statusCode)
        assertTrue("a frame of the page (not the main frame): ignored", c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff", main = false)))
        assertEquals(before, ShadowDialog.getShownDialogs().size)
        w.loadUrl("https://other.example/")
        assertTrue("another address than the one the explanation page was shown for: ignored", c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")))
        assertEquals(before, ShadowDialog.getShownDialogs().size)
        w.loadUrl("https://evil.example/"); assertTrue(c.shouldOverrideUrlLoading(w, App.req("aib:proxyoff")))
        assertEquals("the page's own address again: the explanation page's button", before + 1, ShadowDialog.getShownDialogs().size)
    }

    @Test fun aViewWhoseGuardCouldNotBeRegisteredLoadsNothingWhileAProxyIsWanted() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); ShadowLooper.idleMainLooper(); App.listsLoaded(a)
        assertEquals(ProxyGate.Phase.READY, gate.phase); assertNull("guarded and in force: pages load", intercept(a, "https://example.com/"))
        WebViewCompat.failing = true; a.proxy.refresh()
        val r = intercept(a, "https://example.com/")!!
        assertEquals(503, r.statusCode); assertTrue("it says why", body(r).contains("حماية WebRTC لم تعمل في هذه النافذة"))
        WebViewCompat.failing = false; a.proxy.refresh()
        assertNull("registered again: pages load", intercept(a, "https://example.com/"))
        a.proxy.deactivate(); ShadowLooper.idleMainLooper(); WebViewCompat.failing = true; a.proxy.refresh()
        assertNull("no proxy wanted: the guard is not what protects the person", intercept(a, "https://example.com/"))
    }

    @Test fun aSavedPageIsNotOpenedWhileAProxyIsWanted() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); ShadowLooper.idleMainLooper(); App.listsLoaded(a)
        assertEquals(503, intercept(a, "file:///sdcard/Download/page.mht")!!.statusCode)
        assertNull("its pieces are not what is blocked (the document is)", intercept(a, "file:///sdcard/Download/a.png", main = false))
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        assertNull(intercept(a, "file:///sdcard/Download/page.mht"))
    }

    @Test fun whileAProxyIsWantedAPageCannotStartAnotherApp() {
        stored(active = 1)
        val a = App.start(scripts = true).get(); ShadowLooper.idleMainLooper(); App.listsLoaded(a); val c = client(a); val w = App.web(a)
        val app = "intent://x.example/p#Intent;scheme=https;package=com.example.app;end"
        shadowOf(a).clearNextStartedActivities()
        assertTrue(c.shouldOverrideUrlLoading(w, App.req(app))); assertNull("no app is started: it would fetch the page from the real address", shadowOf(a).nextStartedActivity)
        assertTrue(c.shouldOverrideUrlLoading(w, App.req("market://details?id=com.example.app"))); assertNull(shadowOf(a).nextStartedActivity)
        assertTrue(c.shouldOverrideUrlLoading(w, App.req("whatsapp://send?text=hi"))); assertNull(shadowOf(a).nextStartedActivity)
        assertTrue("mail and phone never reach the network", c.shouldOverrideUrlLoading(w, App.req("mailto:x@example.com"))); assertNotNull(shadowOf(a).nextStartedActivity)
        assertTrue(c.shouldOverrideUrlLoading(w, App.req("tel:123"))); assertNotNull(shadowOf(a).nextStartedActivity)
        a.proxy.deactivate(); ShadowLooper.idleMainLooper()
        // no proxy wanted: as before, for the app link the person tapped (an app address the page opens on its own is the click-hijack guard's: AdClickTest)
        shadowOf(w).setHitTestResult(org.robolectric.shadows.ShadowWebView.createHitTestResult(android.webkit.WebView.HitTestResult.SRC_ANCHOR_TYPE, app))
        assertTrue(c.shouldOverrideUrlLoading(w, App.req(app))); assertNotNull("no proxy wanted: as before", shadowOf(a).nextStartedActivity)
    }

    @Test fun theProxyFileIsOutOfEveryBackup() {
        val res = java.io.File(System.getProperty("repo"), "android/app/src/main/res/xml")
        val rules = java.io.File(res, "data_extraction_rules.xml").readText()
        val ex = "<exclude domain=\"sharedpref\" path=\"proxy.xml\" />"
        assertEquals("cloud backup and device transfer", 2, Regex(Regex.escape(ex)).findAll(rules).count())
        assertTrue(rules.indexOf("<cloud-backup>") in 0 until rules.indexOf(ex) && rules.lastIndexOf(ex) > rules.indexOf("<device-transfer>"))
        assertTrue(java.io.File(res, "backup_rules.xml").readText().contains(ex))
        val manifest = java.io.File(System.getProperty("repo"), "android/app/src/main/AndroidManifest.xml").readText()
        assertTrue(manifest.contains("android:allowBackup=\"false\"")); assertTrue(manifest.contains("android:dataExtractionRules=\"@xml/data_extraction_rules\""))
        assertTrue(manifest.contains("android:fullBackupContent=\"@xml/backup_rules\""))
    }
}
