import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.webkit.ProfileStub
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.Reader
import com.aib.browser.StartPage
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.security.MessageDigest

/**
 * Reading mode (✨ menu > «وضع القراءة», plan phase 4 B). The extractor is engine-tests/reader.js (real Chromium); here the app's side:
 * what it accepts from the page as data (Reader.parse), the page it builds from it (escaping, the Content-Security-Policy that names
 * its one script and one style by hash), who may be served it (the tab's main frame, by a random id), and the menu row that opens it
 * in the same tab with the address bar saying so.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class ReaderTest {
    private val repo = System.getProperty("repo")
    private val ORIGIN = "https://news.example/story?id=7&x=1"
    private val extractor = File(repo, "android/app/src/main/assets/reader_extract.js").readText()
    private val NEWS = "www.reading.example"
    @After fun forget() {
        WebViewFeature.supported -= WebViewFeature.MULTI_PROFILE; ProfileStub.reset()
        Reader.clear()
        val app = RuntimeEnvironment.getApplication()
        SitePolicyStore.save(app, SitePolicyStore.load(app).without(NEWS))
    }

    private val LONG = "This sentence is long enough to be a real paragraph of an article about a bridge and a river. "
    private fun p(x: String, k: String = "p") = JSONObject().put("k", k).put("x", x)
    private fun json(title: String = "A bridge", lang: String = "en", extra: List<JSONObject> = emptyList(), base: Boolean = true): String =
        JSONObject().put("v", 1).put("title", title).put("lang", lang).put("b", JSONArray().also { arr -> if (base) arr.put(p(LONG.repeat(3))); extra.forEach { arr.put(it) } }).toString()
    private fun article(vararg extra: JSONObject, title: String = "A bridge") = Reader.parse(json(title, "en", extra.toList()), ORIGIN)!!
    private fun kinds(a: Reader.Article) = a.blocks.joinToString(" ") { when (it) {
        is Reader.Block.Text -> it.kind; is Reader.Block.Heading -> "h${it.level}"; is Reader.Block.Items -> if (it.ordered) "ol" else "ul"
        is Reader.Block.Image -> "img"; is Reader.Block.Table -> "t" } }

    /* ---------------- what the app accepts from the page ---------------- */
    @Test fun theArticleIsReadBlockByBlock() {
        val a = article(
            JSONObject().put("k", "h").put("l", 3).put("x", "Costs"), p("A wise quote.", "q"), p("A caption.", "c"), p("step 1\n  step 2\n", "pre"),
            JSONObject().put("k", "ul").put("i", JSONArray(listOf("one", "", "two"))), JSONObject().put("k", "ol").put("i", JSONArray(listOf("first"))),
            JSONObject().put("k", "img").put("s", "https://news.example/a.png").put("x", "A photo"),
            JSONObject().put("k", "t").put("r", JSONArray(listOf(listOf("Weight", "Dose"), listOf("10 kg", "5 mg")))))
        assertEquals("p h3 q c pre ul ol img t", kinds(a))
        assertEquals("A bridge", a.title); assertEquals("en", a.lang); assertEquals(ORIGIN, a.origin)
        assertEquals("code keeps its lines and indentation, without the trailing newline", "step 1\n  step 2", (a.blocks[4] as Reader.Block.Text).text)
        assertEquals("an empty item is dropped", listOf("one", "two"), (a.blocks[5] as Reader.Block.Items).items)
        assertEquals(listOf("Weight", "Dose"), (a.blocks[8] as Reader.Block.Table).rows[0])
        assertEquals("https://news.example/a.png", (a.blocks[7] as Reader.Block.Image).src)
    }

    @Test fun onlyWebAddressesPassForPictures() {
        fun img(s: String) = JSONObject().put("k", "img").put("s", s).put("x", "x")
        val a = article(img("https://ok.example/a.png"), img("http://ok.example/b.png"), img("javascript:alert(1)"), img("data:image/png;base64,AAAA"), img("file:///etc/passwd"),
            img("blob:https://ok.example/1"), img("ftp://ok.example/a.png"), img("//ok.example/a.png"), img("/relative.png"), img(""), img("https://appassets.min.local/brand/logo.webp"),
            img("https://user:secret@ok.example/a.png"), img("https://ok.example/a b.png"), img("https://ok.example/a\u0000.png"), img("https://" + "a".repeat(2100)))
        assertEquals(listOf("https://ok.example/a.png", "http://ok.example/b.png"), a.blocks.filterIsInstance<Reader.Block.Image>().map { it.src })
        for (origin in listOf("javascript:alert(1)", "https://appassets.min.local/start", "about:blank", "file:///etc/hosts", "https://u:p@x.example/", ""))
            assertNull("the origin $origin is not a page of a site", Reader.parse(json(), origin))
    }

    @Test fun textIsCleanedOfWhatCouldSpoofOrBreakLayout() {
        val a = article(p("a\u202Eb\u2066c\u2069d\u0000e\u0007f\u200Fg\u200Ch\ni"), title = "T\u202Eitle")
        assertEquals("direction overrides, isolates and control characters go; the plain marks and joiners stay, a line break is a space", "abcdef\u200Fg\u200Ch i", (a.blocks[1] as Reader.Block.Text).text)
        assertEquals("Title", a.title)
        assertEquals(500, ((article(JSONObject().put("k", "h").put("x", "h".repeat(900))).blocks[1]) as Reader.Block.Heading).text.length)
        assertEquals("a heading level outside 2 to 4 is moved into it", listOf(2, 4, 2), listOf(1, 9, 0).map { l -> (article(JSONObject().put("k", "h").put("l", l).put("x", "H")).blocks[1] as Reader.Block.Heading).level })
        assertEquals("a paragraph is cut at 20000 characters", 20_000, (article(p("x".repeat(60_000))).blocks[1] as Reader.Block.Text).text.length)
    }

    @Test fun sizesAreCapped() {
        val many = Array(3000) { p("Paragraph number $it of a very long page, with enough words in it to count.") }
        val a = Reader.parse(json("Long", "en", many.toList()), ORIGIN)!!
        assertTrue("at most 2500 blocks, whatever the page sends", a.blocks.size <= 2500)
        val images = Array(100) { JSONObject().put("k", "img").put("s", "https://ok.example/$it.png").put("x", "") }
        assertEquals("at most 60 pictures", 60, Reader.parse(json("Pics", "en", images.toList()), ORIGIN)!!.blocks.count { it is Reader.Block.Image })
        val big = Array(30) { p("y".repeat(20_000)) }
        val chars = Reader.parse(json("Big", "en", big.toList()), ORIGIN)!!.blocks.sumOf { (it as? Reader.Block.Text)?.text?.length ?: 0 }
        assertTrue("about 400,000 characters at most ($chars)", chars <= 400_000)
        val cells = JSONObject().put("k", "t").put("r", JSONArray(List(100) { r -> JSONArray(List(20) { c -> "c$r$c".repeat(200) }) }))
        val t = article(cells).blocks.filterIsInstance<Reader.Block.Table>().single()
        assertEquals("a table keeps 60 rows of 10 cells of 400 characters", Triple(60, 10, 400), Triple(t.rows.size, t.rows[0].size, t.rows[0][0].length))
        assertNull("a text over 3 MB is not even read", Reader.parse(json("Huge", "en", listOf(p("z".repeat(3_100_000)))), ORIGIN))
    }

    @Test fun whatIsNotAnArticleIsRefused() {
        assertNull(Reader.parse("not json", ORIGIN)); assertNull(Reader.parse("[]", ORIGIN)); assertNull(Reader.parse("{}", ORIGIN))
        assertNull("another version of the format", Reader.parse(json().replace("\"v\":1", "\"v\":2"), ORIGIN))
        assertNull("no blocks", Reader.parse("""{"v":1,"title":"x","b":[]}""", ORIGIN))
        assertNull("too little to read", Reader.parse(json(base = false, extra = listOf(p("Short."))), ORIGIN))
        assertNull("only pictures and headings", Reader.parse(json(base = false, extra = listOf(JSONObject().put("k", "img").put("s", "https://ok.example/a.png"), JSONObject().put("k", "h").put("x", "H".repeat(400)))), ORIGIN))
        assertNull("a language that is not one is dropped, the article stays", Reader.parse(json(lang = "ar\"><script>"), ORIGIN)!!.lang.takeIf { it.isNotEmpty() })
        assertEquals("a title that is empty becomes the site", "news.example", Reader.parse(json(title = " \u202E "), ORIGIN)!!.title)
        assertEquals("ar-SA", Reader.parse(json(lang = "ar-SA"), ORIGIN)!!.lang)
    }

    @Test fun evaluateJavascriptsAnswerIsAJsonStringOrNull() {
        val text = json()
        assertNotNull(Reader.fromCallback(JSONObject.quote(text), ORIGIN))
        assertNull(Reader.fromCallback(null, ORIGIN)); assertNull(Reader.fromCallback("null", ORIGIN)); assertNull(Reader.fromCallback("", ORIGIN))
        assertNull("a number, an object and an array are not the extractor's answer", Reader.fromCallback("42", ORIGIN))
        assertNull(Reader.fromCallback(text, ORIGIN)); assertNull(Reader.fromCallback("[" + JSONObject.quote(text) + "]", ORIGIN))
        assertNull("a broken literal", Reader.fromCallback("\"{\\\"v\\\":1", ORIGIN))
        assertNull("a literal over the size limit is not parsed", Reader.fromCallback("\"" + "a".repeat(3_200_000) + "\"", ORIGIN))
    }

    @Test fun theExtractorTouchesNeitherTheNetworkNorTheAppNorStorage() {
        for (word in listOf("AIBNative", "fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "sessionStorage", "document.cookie", "indexedDB", "eval(", "new Function", "Function(", "importScripts", "postMessage", "window.open", ".src =", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"))
            assertFalse("reader_extract.js must not use $word: it only reads the page", extractor.contains(word))
    }

    /* ---------------- the page ---------------- */
    private val HOSTILE = "</title><script>alert(1)</script><img src=x onerror=alert(2)>\"'&<b>"

    /** every attribute of every tag in [html] as (tag, name, value); a quoted value is read as a value, so words inside it are not attributes */
    private fun attributes(html: String): List<Triple<String, String, String>> {
        val tag = Regex("<([a-zA-Z][a-zA-Z0-9]*)((?:\\s+[^\\s=>/\"']+(?:\\s*=\\s*(?:\"[^\"]*\"|'[^']*'|[^\\s>\"']+))?)*)\\s*/?>")
        val attr = Regex("\\s+([^\\s=>/\"']+)(?:\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>\"']+)))?")
        return tag.findAll(html).flatMap { t -> attr.findAll(t.groupValues[2]).map { Triple(t.groupValues[1], it.groupValues[1].lowercase(), it.groupValues[2] + it.groupValues[3] + it.groupValues[4]) } }.toList()
    }

    @Test fun everythingTheArticleSaysIsEscaped() {
        val a = Reader.parse(json(HOSTILE, "en", listOf(p(HOSTILE), p(HOSTILE, "q"), p(HOSTILE, "c"), p(HOSTILE, "pre"), JSONObject().put("k", "h").put("l", 2).put("x", HOSTILE),
            JSONObject().put("k", "ul").put("i", JSONArray(listOf(HOSTILE))), JSONObject().put("k", "img").put("s", "https://ok.example/a.png?x=\"><script>alert(3)</script>").put("x", HOSTILE),
            JSONObject().put("k", "t").put("r", JSONArray(listOf(listOf(HOSTILE, "b"), listOf("c", "d")))))), "https://news.example/s?a=\"><script>alert(4)</script>&b='1'")!!
        val html = Reader.html(a)
        assertEquals("one script element: the app's own", 1, Regex("<script").findAll(html).count())
        assertEquals("one style element", 1, Regex("<style").findAll(html).count())
        assertEquals("one picture", 1, Regex("<img").findAll(html).count())
        assertFalse("nothing the article said became markup", html.contains("alert(2)</") || html.contains("<img src=x") || html.contains("<b>") || html.contains("</title><script>"))
        assertTrue("the words are there, escaped", html.contains("&lt;/title&gt;&lt;script&gt;alert(1)&lt;/script&gt;&lt;img src=x onerror=alert(2)&gt;&quot;&#39;&amp;&lt;b&gt;"))
        assertEquals("the page's address and the picture's stay inside their attributes", 1, Regex("href=\"https://news.example/s\\?a=&quot;&gt;&lt;script&gt;alert\\(4\\)&lt;/script&gt;&amp;b=&#39;1&#39;\"").findAll(html).count())
        assertTrue(html.contains("src=\"https://ok.example/a.png?x=&quot;&gt;&lt;script&gt;alert(3)&lt;/script&gt;\""))
        val attrs = attributes(html)
        assertTrue("the scan found the page's tags", attrs.size > 30 && attrs.any { it.first == "img" && it.second == "alt" } && attrs.any { it.first == "a" && it.second == "href" })
        assertEquals("no tag has an event handler", emptyList<String>(), attrs.map { it.second }.filter { it.startsWith("on") })
        assertEquals("no address is javascript:", emptyList<String>(), attrs.filter { it.second == "href" || it.second == "src" }.map { it.third }.filter { it.trim().lowercase().startsWith("javascript:") })
        assertEquals("the picture's alt kept the hostile words as words", HOSTILE, attrs.first { it.first == "img" && it.second == "alt" }.third.let { android.text.Html.fromHtml(it, 0).toString() })
        assertTrue("every block reads in its own direction", Regex("dir=\"auto\"").findAll(html).count() >= 8)
    }

    @Test fun theCspNamesTheOneScriptAndTheOneStyleByTheirHash() {
        val html = Reader.html(article())
        fun hash(s: String) = "'sha256-" + java.util.Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(s.toByteArray())) + "'"
        val script = Regex("<script>(.*?)</script>", RegexOption.DOT_MATCHES_ALL).find(html)!!.groupValues[1]
        val style = Regex("<style>(.*?)</style>", RegexOption.DOT_MATCHES_ALL).find(html)!!.groupValues[1]
        val csp = Reader.CSP
        assertTrue("script-src is the hash of the script in the page", csp.contains("script-src ${hash(script)};"))
        assertTrue("style-src is the hash of the style in the page", csp.contains("style-src ${hash(style)};"))
        assertTrue(csp.startsWith("default-src 'none'; img-src https: http:;")); assertTrue(csp.contains("base-uri 'none'")); assertTrue(csp.contains("form-action 'none'")); assertTrue(csp.contains("frame-ancestors 'none'"))
        assertFalse("never 'unsafe-inline' or 'unsafe-eval'", csp.contains("unsafe"))
        assertTrue("the same policy is also in the page, for a WebView that ignores the header", html.contains("<meta http-equiv=\"Content-Security-Policy\" content=\"${Reader.CSP_META}\">"))
        assertFalse("a meta tag cannot carry frame-ancestors (Chromium logs an error for it); the header keeps it", Reader.CSP_META.contains("frame-ancestors"))
        assertEquals("the page's copy is the header's policy and nothing else removed", csp.replace("; frame-ancestors 'none'", ""), Reader.CSP_META)
        assertTrue(html.contains("<meta name=\"referrer\" content=\"no-referrer\">"))
        assertTrue("the buttons carry names", html.contains("aria-label=\"تكبير الخط\"") && html.contains("aria-label=\"تصغير الخط\"") && html.contains("aria-label=\"تغيير المظهر"))
        assertTrue("a way back to the page", html.contains("<a href=\"https://news.example/story?id=7&amp;x=1\" rel=\"noreferrer\">الصفحة الأصلية</a>"))
        assertFalse("the script reads no address and talks to nobody", Regex("fetch|XMLHttpRequest|location|AIBNative|document\\.write|innerHTML").containsMatchIn(script))
    }

    /* ---------------- who is served it ---------------- */
    @Test fun theMainFrameOfTheTabIsServedItByItsRandomIdAndNobodyElse() {
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        val id = Reader.put(article()); assertTrue("16 hex digits from a secure random", Regex("[0-9a-f]{16}").matches(id))
        assertNotEquals(id, Reader.put(article()))
        val ok = client.shouldInterceptRequest(w, App.req(Reader.url(id), main = true))!!
        assertEquals(200, ok.statusCode); assertEquals("text/html", ok.mimeType); assertEquals("utf-8", ok.encoding)
        assertEquals("no-store", ok.responseHeaders["Cache-Control"]); assertEquals(Reader.CSP, ok.responseHeaders["Content-Security-Policy"])
        assertEquals("no-referrer", ok.responseHeaders["Referrer-Policy"]); assertEquals("nosniff", ok.responseHeaders["X-Content-Type-Options"])
        assertTrue(ok.data.readBytes().toString(Charsets.UTF_8).contains("<h1 dir=\"auto\">A bridge</h1>"))
        assertEquals("a frame of any page (an ad, an embed) is not served it: the file list says 404", 404, client.shouldInterceptRequest(w, App.req(Reader.url(id), main = false))!!.statusCode)
        val gone = client.shouldInterceptRequest(w, App.req(Reader.url("0123456789abcdef"), main = true))!!
        assertEquals("an id that is not in memory: a note that it is gone", 410, gone.statusCode)
        val note = gone.data.readBytes().toString(Charsets.UTF_8)
        assertTrue(note.contains("انتهت صلاحية") && !note.contains("<script")); assertEquals(Reader.CSP, gone.responseHeaders["Content-Security-Policy"])
        for (bad in listOf("reader/", "reader", "reader/$id/", "reader/${id.uppercase()}", "reader/${id.dropLast(1)}", "reader/${id}0", "reader/../start", "reader/%2e%2e/start", "reader/$id/x", "reader//$id"))
            assertEquals("$bad is not a reading page", 404, Reader.response(bad).statusCode)
        assertEquals("the page is found at its address only", id, Reader.idOf(Reader.url(id)))
        for (not in listOf("http://appassets.min.local/reader/$id", "https://other.example/reader/$id", "https://appassets.min.local.evil.example/reader/$id", "https://appassets.min.local/reader/$id/", "https://appassets.min.local/x/reader/$id", null))
            assertNull("$not is not it", Reader.idOf(not))
    }

    @Test fun theLastSixArticlesStayInMemoryAndClearForgetsThem() {
        val ids = (1..8).map { Reader.put(article(title = "Story $it")) }
        assertNull("the oldest are dropped", Reader.get(ids[0])); assertNull(Reader.get(ids[1])); assertEquals("Story 8", Reader.get(ids[7])!!.title)
        Reader.clear(); assertNull(Reader.get(ids[7]))
    }

    /* ---------------- the menu row, the tab, the address bar ---------------- */
    private fun start(): MainActivity = App.start().get().also {
        App.set(it, "readerJs\$delegate", lazyOf(extractor)); App.set(it, "bundle\$delegate", lazyOf("/* engine */")); App.set(it, "cookieJs\$delegate", lazyOf("/* cookies */")); App.listsLoaded(it)
    }
    private fun open(a: MainActivity, url: String) {
        val w = App.web(a); App.call(a, "load", url, w, true)
        shadowOf(w).pushEntryToHistory(url); shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper()
    }
    private fun menuRow(label: String): View? {
        fun find(v: View): View? = if (v.isClickable && v is ViewGroup && App.texts(v).firstOrNull() == label) v
            else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        return ShadowDialog.getLatestDialog()?.window?.decorView?.let { find(it) }
    }
    private fun onScreen(a: MainActivity) = App.texts(a.window.decorView)
    private fun menuOn(a: MainActivity): Boolean { ShadowDialog.reset(); App.call(a, "showMenu"); ShadowLooper.idleMainLooper(); return menuRow("وضع القراءة") != null }

    @Test fun theMenuOffersReadingModeOnASitesPageOnly() {
        val a = start()
        assertFalse("the start page has no article", menuOn(a))
        open(a, "https://news.example/story"); assertTrue("a site's page has", menuOn(a))
        open(a, "https://appassets.min.local/licenses"); assertFalse("the app's own pages are not sites", menuOn(a))
        open(a, StartPage.URL); assertFalse(menuOn(a))
    }

    @Test fun tappingTheRowRunsTheExtractorAndOpensTheArticleInTheSameTab() {
        val a = start(); val w = App.web(a); val tabs = App.get<com.aib.browser.TabManager>(a, "tabs")
        open(a, "https://news.example/story"); val before = tabs.list.size
        assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        val s = shadowOf(w)
        assertEquals("the page's own text is what runs, and nothing else", extractor, s.lastEvaluatedJavascript)
        assertEquals("nothing opens before the answer", "https://news.example/story", s.lastLoadedUrl)
        s.lastEvaluatedJavascriptCallback.onReceiveValue(JSONObject.quote(json("A bridge", "en", listOf(p(LONG.repeat(2))))))
        ShadowLooper.idleMainLooper()
        val url = s.lastLoadedUrl!!; val id = Reader.idOf(url)
        assertNotNull("the tab loaded the reading page: $url", id)
        assertEquals("the same tab, not a new one", before, tabs.list.size)
        assertEquals("A bridge", Reader.get(id!!)!!.title); assertEquals("https://news.example/story", Reader.get(id)!!.origin)
        assertFalse("an app page is not a site's page: no bookmark, site settings, saved copy, history", a.isWebPage(url))
        assertTrue(a.isAppPage(url))
        App.call(a, "showAddress", url)
        assertEquals("وضع القراءة · news.example", App.get<TextView>(a, "addressText").text.toString())
        assertFalse("no lock on the app's own page", App.get<View>(a, "lock").visibility == View.VISIBLE)
        App.call(a, "showMenu")
        org.robolectric.shadows.ShadowDialog.getLatestDialog().let { d ->
            assertFalse("the menu offers no star for the app's own page", App.names(d.window!!.decorView).any { "الإشارات المرجعية" in it && "إضافة" in it })
            d.dismiss()
        }
        assertFalse("the reading page's menu has no reading mode", run { open(a, url); menuOn(a) })
    }

    @Test fun noArticleANavigationAndNoScriptAreSaidAndOpenNothing() {
        val a = start(); val w = App.web(a); val s = shadowOf(w)
        open(a, "https://news.example/menu"); assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        s.lastEvaluatedJavascriptCallback.onReceiveValue("null"); ShadowLooper.idleMainLooper()
        assertTrue("the user is told", onScreen(a).any { it == "لا أجد مقالاً يصلح للقراءة في هذه الصفحة" })
        assertEquals("and nothing opened", "https://news.example/menu", s.lastLoadedUrl)

        // the page changes while the extractor runs: the answer is for the old page and is dropped
        assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        val callback = s.lastEvaluatedJavascriptCallback
        open(a, "https://other.example/")
        callback.onReceiveValue(JSONObject.quote(json())); ShadowLooper.idleMainLooper()
        assertEquals("the page the user moved to stays", "https://other.example/", s.lastLoadedUrl)

        // JavaScript off for the site: the extractor cannot run, and the row says why instead of doing nothing
        App.call(a, "setPolicy", NEWS, (App.call(a, "policy", NEWS) as SitePolicy).copy(javascript = false)); ShadowLooper.idleMainLooper()
        open(a, "https://$NEWS/story"); val ran = s.lastEvaluatedJavascript
        assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        assertEquals("no script was run", ran, s.lastEvaluatedJavascript)
        assertTrue(onScreen(a).any { it.startsWith("وضع القراءة يحتاج تشغيل JavaScript") })
    }

    @Test fun readingPagesAreNotVisitsAndLicensesNeitherButSitesAre() {
        val a = start(); val w = App.web(a)
        val id = Reader.put(article())
        for (url in listOf(Reader.url(id), "https://appassets.min.local/licenses", "https://appassets.min.local/rtcleak", StartPage.URL)) App.call(a, "recordHistory", w, url, "T")
        assertTrue("none of the app's pages is in the history", a.hist.topSites(20).none { it.host == "appassets.min.local" })
        App.call(a, "recordHistory", w, "https://news.example/story", "Story")
        assertTrue("a site's page still is", a.hist.topSites(20).any { it.url == "https://news.example/story" })
        for (url in listOf(StartPage.URL, "https://appassets.min.local/x", Reader.url(id))) assertTrue("$url is the app's", a.isAppPage(url))
        for (url in listOf("https://appassets.min.local.evil.example/", "https://evil.example/appassets.min.local", "https://news.example/", null, "about:blank")) assertFalse("$url is not", a.isAppPage(url))
    }
    @Test fun whatWasReadInPrivateTabsIsForgottenWithThemAndNothingOutlivesTheTabs() {
        val a = Reader.put(article(), private = true); val b = Reader.put(article()); val c = Reader.put(article(), private = true)
        Reader.clearPrivate()
        assertNull(Reader.get(a)); assertNull(Reader.get(c)); assertNotNull("an ordinary tab's article stays", Reader.get(b))
        // a private article pushed out of the six by newer ones leaves nothing behind that a later clear could take from another
        val old = Reader.put(article(), private = true); val newer = (1..6).map { Reader.put(article()) }
        assertNull("the oldest fell out of the six", Reader.get(old))
        Reader.clearPrivate()
        assertTrue("the six ordinary ones are all still there", newer.all { Reader.get(it) != null })
        repeat(10) { Reader.put(article(), private = true) }
        val ids = Reader::class.java.getDeclaredField("privateIds").also { it.isAccessible = true }.get(null) as Set<*>
        assertTrue("the private list never holds an article that left the six (${ids.size})", ids.size <= 6)
        Reader.clear()
        assertTrue("clear forgets every one", newer.all { Reader.get(it) == null } && ids.isEmpty())
    }

    @Test fun closingThePrivateTabForgetsItsArticlesAndClosingAllTabsForgetsEveryArticle() {
        WebViewFeature.supported += WebViewFeature.MULTI_PROFILE; ProfileStub.reset()
        val a = start(); val tabs = App.get<com.aib.browser.TabManager>(a, "tabs"); tabs.limit = 8
        // an ordinary tab reads an article
        open(a, "https://news.example/story"); val plain = App.web(a); val plainTab = tabs.list.cur()!!.id
        shadowOf(plain).webViewClient.onPageFinished(plain, "https://news.example/story"); ShadowLooper.idleMainLooper()
        assertEquals("https://news.example/story", tabs.list.byId(plainTab)!!.url)
        assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        shadowOf(plain).lastEvaluatedJavascriptCallback.onReceiveValue(JSONObject.quote(json()))
        ShadowLooper.idleMainLooper()
        val plainId = Reader.idOf(shadowOf(plain).lastLoadedUrl)!!
        shadowOf(plain).webViewClient.onPageFinished(plain, Reader.url(plainId)); ShadowLooper.idleMainLooper()
        assertEquals("the tab keeps the page the article came from, not the reading page", "https://news.example/story", tabs.list.byId(plainTab)!!.url)
        // so does a private tab
        App.call(a, "newPrivateTab"); val priv = App.web(a); val privTab = tabs.list.cur()!!.id
        open(a, "https://private.example/story")
        assertTrue(menuOn(a)); menuRow("وضع القراءة")!!.performClick(); ShadowLooper.idleMainLooper()
        shadowOf(priv).lastEvaluatedJavascriptCallback.onReceiveValue(JSONObject.quote(json("Private one")))
        ShadowLooper.idleMainLooper()
        val privId = Reader.idOf(shadowOf(priv).lastLoadedUrl)!!
        assertEquals("Private one", Reader.get(privId)!!.title)
        // the private tab closes: its article is gone, the ordinary tab's is not
        App.call(a, "closeTab", privTab); ShadowLooper.idleMainLooper()
        assertNull(Reader.get(privId)); assertNotNull(Reader.get(plainId))
        App.call(a, "closeAllTabs"); ShadowLooper.idleMainLooper()
        assertNull("no tab is left to show it", Reader.get(plainId))
    }
}
