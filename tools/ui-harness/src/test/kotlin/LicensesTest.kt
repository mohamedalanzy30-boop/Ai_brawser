import android.text.TextUtils
import android.view.View
import android.view.ViewGroup
import com.aib.browser.Licenses
import com.aib.browser.TabManager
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
 * The open-source licenses (plan 6.1): Settings > حول > «تراخيص المصادر المفتوحة» opens the app's page in a new tab. It names each
 * third-party part with its license and copyright line, every full text it links is there as a page of its own (text, never
 * markup), every file of assets/licenses is linked, and the versions it names are the ones the build ships.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
@LooperMode(LooperMode.Mode.PAUSED)
class LicensesTest {
    private val repo = System.getProperty("repo")
    private val dir = java.io.File(repo, "android/app/src/main/assets/licenses")
    private fun get(path: String) = Licenses.response(path) { java.io.File(dir, it).inputStream() }
    private fun html(path: String) = get(path).let { r ->
        assertEquals(path, 200, r.statusCode); assertEquals(path, "text/html", r.mimeType); assertEquals("no-store", r.responseHeaders["Cache-Control"])
        r.data.readBytes().toString(Charsets.UTF_8)
    }

    @Test fun theAboutRowOpensThePageInANewTab() {
        val a = App.start().get()
        val before = App.get<TabManager>(a, "tabs").list.size
        App.call(a, "showSettings"); ShadowLooper.idleMainLooper()
        fun find(v: View): View? = if (v.isClickable && v is ViewGroup && App.texts(v).firstOrNull() == "تراخيص المصادر المفتوحة") v
            else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        find(ShadowDialog.getLatestDialog().window!!.decorView)!!.performClick(); ShadowLooper.idleMainLooper()
        assertEquals(Licenses.URL, shadowOf(App.web(a)).lastLoadedUrl)
        assertEquals("a new tab, the page that was open stays", before + 1, App.get<TabManager>(a, "tabs").list.size)
        assertFalse("a normal tab, never a private one", a.isPrivate(App.web(a)))
    }

    @Test fun everyLinkedTextIsThereAndEveryFileIsLinked() {
        val page = html("licenses")
        val linked = Regex("""href="/licenses/([^"]*)"""").findAll(page).map { it.groupValues[1] }.toSet()
        assertEquals("the page links each text of the list, and only those", Licenses.TEXTS.keys, linked)
        assertEquals("every file of assets/licenses is the page or one of its texts", Licenses.TEXTS.keys.map { "$it.txt" }.toSet() + "index.html", dir.list()!!.toSet())
        for ((id, title) in Licenses.TEXTS) {
            val text = html("licenses/$id")
            assertTrue("$id: the whole file, escaped", text.contains("<pre dir=\"ltr\" lang=\"en\">" + TextUtils.htmlEncode(java.io.File(dir, "$id.txt").readText()) + "</pre>"))
            assertTrue("$id: its title", text.contains("<title>${TextUtils.htmlEncode(title)}</title>"))
            assertTrue("$id: a way back to the list", text.contains("<a href=\"/licenses\">"))
        }
    }

    @Test fun aTextIsTextNeverMarkup() {
        val gpl = html("licenses/gpl-3.0")
        assertTrue("the GPL names its site in angle brackets", gpl.contains("&lt;https://fsf.org/&gt;") && !gpl.contains("<https://fsf.org/>"))
        for (id in Licenses.TEXTS.keys) {
            val tags = Regex("<([A-Za-z][A-Za-z0-9]*)").findAll(html("licenses/$id")).map { it.groupValues[1].lowercase() }.toSet()
            assertEquals("$id: only the page's own tags", setOf("html", "head", "meta", "title", "style", "body", "main", "a", "h1", "pre"), tags)
        }
    }

    @Test fun eachPartHasItsLicenseAndCopyright() {
        val page = html("licenses")
        for (s in listOf("ONNX Runtime", "Copyright (c) Microsoft Corporation", "Qualcomm QNN Runtime", "Qualcomm Technologies, Inc.", "Real-ESRGAN",
                "Copyright (c) 2021, Xintao Wang", "Apache License 2.0", "StevenBlack hosts", "Copyright © 2026 Steven Black", "HaGeZi DNS Blocklists",
                "GNU GPL v3.0", "EasyPrivacy", "The EasyList authors (https://easylist.to/)", "Liste AR", "CC BY-SA 3.0",
                "<bdi>https://creativecommons.org/licenses/by-sa/3.0/</bdi>", "Big Buck Bunny"))
            assertTrue(s, page.contains(s))
        // the copyright lines are the license files' own
        for ((file, line) in listOf("mit-onnxruntime.txt" to "Copyright (c) Microsoft Corporation", "bsd-3-real-esrgan.txt" to "Copyright (c) 2021, Xintao Wang",
                "mit-stevenblack.txt" to "Copyright © 2026 Steven Black"))
            assertTrue(file, java.io.File(dir, file).readText().contains(line))
        assertTrue("the Qualcomm notices file is the AAR's (CI compares it byte for byte)", java.io.File(dir, "qualcomm-notice.txt").readText()
            .startsWith("This Notice.txt file contains certain notices Qualcomm Technologies, Inc. (\"QTI\") is required to provide"))
    }

    /** a new ONNX Runtime or QNN fails here until the page and the notices that come with it are brought up to date */
    @Test fun theVersionsOnThePageAreTheOnesTheBuildShips() {
        val gradle = java.io.File(repo, "android/media-engine/build.gradle.kts").readText()
        val ort = Regex("""onnxruntime-android-qnn:([0-9.]+)""").find(gradle)!!.groupValues[1]
        val qnn = Regex("""qnn-runtime:([0-9.]+)""").find(gradle)!!.groupValues[1]
        val web = Regex("""onnxruntime-web@([0-9.]+)""").find(java.io.File(repo, ".github/workflows/android.yml").readText())!!.groupValues[1]
        val page = html("licenses")
        assertTrue("ONNX Runtime is now $ort: its version on the page, and licenses/onnxruntime-notices.txt must cover it", page.contains("<bdi>$ort</bdi>"))
        assertTrue("ONNX Runtime Web is now $web: its version on the page, and the ThirdPartyNotices.txt of tag v$web in licenses/onnxruntime-notices.txt",
            page.contains("<bdi>$web</bdi>") && Licenses.TEXTS.getValue("onnxruntime-notices").endsWith("(v$web)"))
        assertTrue("QNN is now $qnn: its version on the page, and the NOTICE.txt of its AAR in licenses/qualcomm-notice.txt",
            page.contains("<bdi>$qnn</bdi>") && Licenses.TEXTS.getValue("qualcomm-notice").contains(" $qnn:"))
    }

    @Test fun onlyTheListedTextsAndOnlyForATabsMainFrame() {
        for (p in listOf("licenses/", "licenses/index", "licenses/index.html", "licenses/apache-2.0.txt", "licenses/APACHE-2.0", "licenses/../engine.js",
                "licenses/../licenses/apache-2.0", "licenses/apache-2.0/", "licenses/apache-2.0/x", "licenses/mit-onnxruntime/../gpl-3.0", "licensesx"))
            assertEquals(p, 404, get(p).statusCode)
        assertEquals("a listed text whose file is missing is 404, not a crash", 404, Licenses.response("licenses/gpl-3.0") { throw java.io.FileNotFoundException(it) }.statusCode)
        // the page client hands a tab's main frame to Licenses, with %2F decoded first; a frame gets the app-file list's 404. Robolectric
        // serves none of the app's files, so the main frame's answer here is Licenses' own 404 for a missing file (no CORS header)
        val a = App.start().get(); val w = App.web(a); val client = shadowOf(w).webViewClient
        fun cors(u: String, main: Boolean) = client.shouldInterceptRequest(w, App.req(u, main = main))!!.let { assertEquals("$u main=$main", 404, it.statusCode); it.responseHeaders.containsKey("Access-Control-Allow-Origin") }
        for (u in listOf(Licenses.URL, "${Licenses.URL}/gpl-3.0", "https://appassets.min.local/licenses%2F..%2Fengine.js")) {
            assertFalse("$u is a page of Licenses", cors(u, true))
            assertTrue("$u in a frame is an app file, refused", cors(u, false))
        }
        val src = java.io.File(repo, "android/app/src/main/java/com/aib/browser/PageClient.kt").readText()
        assertTrue("Licenses opens only files of assets/licenses", src.contains("Licenses.response(path) { a.assets.open(\"licenses/\$it\") }"))
    }
}
