import android.webkit.WebResourceError
import android.webkit.WebViewClient
import com.aib.browser.StartPage
import com.aib.browser.assetMime
import com.aib.browser.assetResponse
import com.aib.browser.docKey
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotSame
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper

/** Decisions of the page client (PageClient.kt) that no other test covers: the app's own pages and pictures, the error page. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class PageClientTest {
    private fun error(code: Int, text: String) = object : WebResourceError() {
        override fun getErrorCode() = code
        override fun getDescription(): CharSequence = text
    }

    @Test fun anAddressIsTheSamePageWhateverItsCaseTrailingSlashOrFragment() {
        assertEquals(docKey("https://a.example/p"), docKey("https://A.Example/p/#top"))
        assertNotEquals(docKey("https://a.example/p?x=1"), docKey("https://a.example/p?x=2"))
        assertEquals(docKey("https://a.example/p?x=1", query = false), docKey("https://a.example/p?x=2", query = false))
        assertNotEquals(docKey("https://a.example:8443/p"), docKey("https://a.example/p"))
        assertEquals("", docKey(null))
    }

    /** the start page shows page pictures; any other page (a site embedding the address) gets nothing, and no path leaves the folder */
    @Test fun pagePicturesGoOnlyToTheStartPage() {
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        a.hist.thumbDir.mkdirs()
        val f = a.hist.thumbFile("https://x.example/").apply { writeText("jpeg") }
        java.io.File(a.filesDir, "secret.txt").writeText("secret")
        fun get(path: String, referer: String?) = client.shouldInterceptRequest(w, App.req("https://appassets.min.local/$path", main = false,
            headers = referer?.let { mapOf("Referer" to it) } ?: emptyMap()))!!
        val ok = get("thumb/${f.name}", StartPage.URL)
        assertEquals(200, ok.statusCode); assertEquals("image/jpeg", ok.mimeType); assertEquals("jpeg", ok.data.reader().readText())
        assertEquals(404, get("thumb/${f.name}", null).statusCode)
        assertEquals(404, get("thumb/${f.name}", "https://evil.example/").statusCode)
        assertEquals(404, get("thumb/../secret.txt", StartPage.URL).statusCode)
        assertEquals(404, get("thumb/%2e%2e/secret.txt", StartPage.URL).statusCode)
    }

    /** plan 5.5: a page gets only the listed app files; the page scripts, the ad stand-ins, the self-test film and the NPU models are 404 */
    @Test fun onlyTheListedAppFilesGoToPages() {
        // the answer with the app's real files behind it (Robolectric serves no app files: through the page client everything would be 404)
        val dir = java.io.File(System.getProperty("repo"), "android/app/src/main/assets"); val opened = ArrayList<String>()
        fun get(p: String) = assetResponse(p) { opened += it; java.io.File(dir, it).inputStream() }
        val logo = get("brand/logo.webp")
        assertEquals(200, logo.statusCode); assertEquals("image/webp", logo.mimeType); assertEquals("*", logo.responseHeaders["Access-Control-Allow-Origin"])
        assertArrayEquals(java.io.File(dir, "brand/logo.webp").readBytes(), logo.data.readBytes())
        val refused = listOf("engine.js", "tapguard.js", "webrtc_guard.js", "cookies.js", "framebridge.js", "surrogates/gpt.js", "selftest/clip360.mp4",
            "ort/ort.webgpu.min.js", "model/realesr-x4v3-640x360-w8a8qat.onnx", "webtest.html", "brand/../engine.js", "brand/logo.webp/../../engine.js",
            "BRAND/LOGO.WEBP", "ort/ort-wasm-../../engine.js", "ort/ort-wasm-/../../tapguard.js", "ort/ort-wasm-/../../x.wasm", "ort/ort-wasm-a/b.mjs")
        for (p in refused) assertEquals(p, 404, get(p).statusCode)
        assertEquals("only the logo was ever opened", listOf("brand/logo.webp"), opened)
        assertTrue("(the refused files are there to be served)", java.io.File(dir, "engine.js").isFile && java.io.File(dir, "brand/../tapguard.js").isFile)
        // the engine's own files: the build fetches them (not in the repository); a listed file that is missing is 404, not a crash
        assertEquals("text/javascript", assetMime("ort/ort-wasm-simd-threaded.asyncify.mjs"))
        assertEquals("application/wasm", assetMime("ort/ort-wasm-simd-threaded.asyncify.wasm"))
        assertEquals("application/octet-stream", assetMime("model/realesr-general-x4v3.onnx"))
        assertEquals(404, assetResponse("model/realesr-general-x4v3.onnx") { throw java.io.FileNotFoundException(it) }.statusCode)
        for (p in listOf("ort/ort.webgpu.min.js", "ort/sub/ort-wasm-x.wasm", "ort/ort-wasm-a/b.wasm", "ort/ort-wasm-x.js", "model/realesr-x4v3-640x360-w8a8qat.onnx", "engine.js", ""))
            assertNull(p, assetMime(p))
        // the page client hands every other path of the app's host to that answer, in frames and as pages (with %2F decoded first)
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        for (p in listOf("engine.js", "ort/ort-wasm-%2F..%2F..%2Fengine.js")) for (main in listOf(false, true))
            assertEquals("$p main=$main", 404, client.shouldInterceptRequest(w, App.req("https://appassets.min.local/$p", main = main))!!.statusCode)
        val src = java.io.File(System.getProperty("repo"), "android/app/src/main/java/com/aib/browser/PageClient.kt").readText()
        assertEquals("one place opens app files by a page's path", listOf("assetResponse(path) { a.assets.open(it) }"),
            Regex("""[^\n]*assets\.open\((?!")[^\n]*""").findAll(src).map { it.value.trim().removePrefix("return ") }.toList())
    }

    @Test fun theStartPageIsBuiltForTheMainFrameOnly() {
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        val page = client.shouldInterceptRequest(w, App.req(StartPage.URL, main = true))!!
        assertEquals(200, page.statusCode); assertEquals("text/html", page.mimeType)
        assertTrue(page.data.reader().readText().contains("<html", ignoreCase = true))
        assertEquals("a frame asking for it gets no start page", 404, client.shouldInterceptRequest(w, App.req(StartPage.URL, main = false))!!.statusCode)
    }

    /** the tab on screen: the app's page with the reason instead of WebView's grey error; Safe Browsing keeps its own warning */
    @Test fun aPageThatCannotOpenShowsTheReason() {
        val a = App.start(scripts = true).get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        client.onReceivedError(w, App.req("https://down.example/"), error(WebViewClient.ERROR_HOST_LOOKUP, "net::ERR_NAME_NOT_RESOLVED"))
        client.onPageFinished(w, "https://down.example/"); ShadowLooper.idleMainLooper()
        assertNull("not before WebView's own error page is in: it would cover this one", shadowOf(w).lastLoadDataWithBaseURL)
        client.doUpdateVisitedHistory(w, "https://down.example/", false)
        val shown = shadowOf(w).lastLoadDataWithBaseURL!!
        assertEquals("https://down.example/", shown.baseUrl)
        val (title, _) = com.aib.browser.ErrorPage.reason(WebViewClient.ERROR_HOST_LOOKUP, App.call(a, "online") as Boolean)
        assertTrue(shown.data.contains(title) && shown.data.contains("ERR_NAME_NOT_RESOLVED"))

        val b = App.start().get(); val wb = App.web(b)
        val cb = shadowOf(wb).webViewClient
        cb.onReceivedError(wb, App.req("https://phish.example/"), error(WebViewClient.ERROR_UNSAFE_RESOURCE, "unsafe"))
        cb.doUpdateVisitedHistory(wb, "https://phish.example/", false)
        assertEquals(null, shadowOf(wb).lastLoadDataWithBaseURL)
        // a picture that failed is not the page: nothing replaces the page
        cb.onReceivedError(wb, App.req("https://cdn.example/a.png", main = false), error(WebViewClient.ERROR_HOST_LOOKUP, "x"))
        cb.doUpdateVisitedHistory(wb, "https://cdn.example/a.png", false)
        assertFalse(shadowOf(wb).lastLoadDataWithBaseURL != null)
    }

    private fun httpsFails(c: WebViewClient, w: android.webkit.WebView, url: String) {
        c.onPageStarted(w, url, null)
        c.onReceivedError(w, App.req(url), error(WebViewClient.ERROR_FAILED_SSL_HANDSHAKE, "net::ERR_SSL_PROTOCOL_ERROR"))
        c.onPageFinished(w, url); ShadowLooper.idleMainLooper()
    }

    /** a site without https: its http page opens once WebView's own error page is in, not before (started earlier it was lost to that page, 6 of 29 on the emulator) */
    @Test fun theHttpPageWaitsForWebViewsErrorPage() {
        val a = App.start(scripts = true).get(); val w = App.web(a); val c = shadowOf(w).webViewClient
        App.call(a, "go", "http://old.example/p?x=1")
        assertEquals("https://old.example/p?x=1", shadowOf(w).lastLoadedUrl)
        httpsFails(c, w, "https://old.example/p?x=1")
        assertEquals("WebView's error page is still on its way", "https://old.example/p?x=1", shadowOf(w).lastLoadedUrl)
        c.doUpdateVisitedHistory(w, "https://before.example/#step", false) // the page still on screen changes its own address
        assertEquals("https://old.example/p?x=1", shadowOf(w).lastLoadedUrl)
        c.doUpdateVisitedHistory(w, "https://old.example/p?x=1", false)
        assertEquals("http://old.example/p?x=1", shadowOf(w).lastLoadedUrl)
        assertNull("no error page for it", shadowOf(w).lastLoadDataWithBaseURL)
    }

    /** something else was opened while the error page was on its way: it stays */
    @Test fun whatWasOpenedSinceTheFailureStays() {
        val a = App.start(scripts = true).get(); val w = App.web(a); val c = shadowOf(w).webViewClient
        App.call(a, "go", "http://old.example/"); httpsFails(c, w, "https://old.example/")
        App.call(a, "go", "https://other.example/")
        c.doUpdateVisitedHistory(w, "https://old.example/", false)
        assertEquals("an address typed since", "https://other.example/", shadowOf(w).lastLoadedUrl)
        App.call(a, "go", "http://older.example/"); httpsFails(c, w, "https://older.example/")
        c.onPageStarted(w, "https://third.example/", null) // a link tapped since
        c.doUpdateVisitedHistory(w, "https://older.example/", false)
        assertEquals("https://older.example/", shadowOf(w).lastLoadedUrl)
    }

    /** a tab in the background that fails leaves the tab on screen alone */
    @Test fun aBackgroundTabsErrorPageIsNotShownOverThePage() {
        val ctl = App.start(scripts = true); val a = ctl.get(); val first = App.web(a); val c = shadowOf(first).webViewClient
        App.call(a, "go", "https://down.example/"); httpsFails(c, first, "https://down.example/")
        ctl.newIntent(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("https://front.example/"))); ShadowLooper.idleMainLooper()
        assertNotSame(first, App.web(a))
        c.doUpdateVisitedHistory(first, "https://down.example/", false)
        assertNull(shadowOf(first).lastLoadDataWithBaseURL)
        assertEquals(false, App.get<Boolean>(a, "errorLoading"))
    }
}
