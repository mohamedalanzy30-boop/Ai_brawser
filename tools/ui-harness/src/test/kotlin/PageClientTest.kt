import android.webkit.WebResourceError
import android.webkit.WebViewClient
import com.aib.browser.StartPage
import com.aib.browser.docKey
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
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

    @Test fun theStartPageIsBuiltForTheMainFrameOnly() {
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        val page = client.shouldInterceptRequest(w, App.req(StartPage.URL, main = true))!!
        assertEquals(200, page.statusCode); assertEquals("text/html", page.mimeType)
        assertTrue(page.data.reader().readText().contains("<html", ignoreCase = true))
        assertEquals("a frame asking for it gets no start page", 404, client.shouldInterceptRequest(w, App.req(StartPage.URL, main = false))!!.statusCode)
    }

    /** the tab on screen: the app's page with the reason instead of WebView's grey error; Safe Browsing keeps its own warning */
    @Test fun aPageThatCannotOpenShowsTheReason() {
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        client.onReceivedError(w, App.req("https://down.example/"), error(WebViewClient.ERROR_HOST_LOOKUP, "net::ERR_NAME_NOT_RESOLVED"))
        ShadowLooper.idleMainLooper()
        val shown = shadowOf(w).lastLoadDataWithBaseURL!!
        assertEquals("https://down.example/", shown.baseUrl)
        val (title, _) = com.aib.browser.ErrorPage.reason(WebViewClient.ERROR_HOST_LOOKUP, App.call(a, "online") as Boolean)
        assertTrue(shown.data.contains(title) && shown.data.contains("ERR_NAME_NOT_RESOLVED"))

        val b = App.start().get(); val wb = App.web(b)
        shadowOf(wb).webViewClient.onReceivedError(wb, App.req("https://phish.example/"), error(WebViewClient.ERROR_UNSAFE_RESOURCE, "unsafe"))
        assertEquals(null, shadowOf(wb).lastLoadDataWithBaseURL)
        // a picture that failed is not the page: nothing replaces the page
        shadowOf(wb).webViewClient.onReceivedError(wb, App.req("https://cdn.example/a.png", main = false), error(WebViewClient.ERROR_HOST_LOOKUP, "x"))
        assertFalse(shadowOf(wb).lastLoadDataWithBaseURL != null)
    }
}
