import android.view.View
import android.view.ViewGroup
import android.webkit.WebView
import com.aib.browser.MainActivity
import com.aib.browser.StartPage
import com.aib.browser.TabManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * Saved pages (web archives in files/saved): WebView may read files only while a tab shows one of them, and that holds
 * however the page comes back on screen (a sleeping tab picked again, the session after Android closed the browser, back
 * and forward). Any other file: address never gets file access, and is never loaded as a web address ("http://file:///…").
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SavedPageTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)
    private val savedDir get() = File(app.filesDir, "saved").apply { mkdirs() }
    private fun saved(): File = File(savedDir, "Article_1.mht").apply { writeText("MIME-Version: 1.0\n") }
    private fun fileUrl(f: File) = android.net.Uri.fromFile(f).toString()

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete(); File(app.filesDir, "tabs").deleteRecursively()
        savedDir.listFiles()?.forEach { it.delete() }
        prefs.edit().clear().putBoolean("welcomed", true).commit()
    }

    private fun tabs(a: MainActivity) = App.get<TabManager>(a, "tabs")
    private fun started(w: WebView, url: String) { shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper() }
    private fun openFromSheet(a: MainActivity) {
        ShadowDialog.reset(); App.call(a, "showSaved"); ShadowLooper.idleMainLooper()
        fun find(v: View): View? = if (v.isClickable && v is ViewGroup && "Article" in App.texts(v) && v.childCount > 1) v
            else if (v is ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        find(ShadowDialog.getLatestDialog().window!!.decorView)!!.performClick(); ShadowLooper.idleMainLooper()
    }

    @Test fun aSavedPageStillOpensAfterItsTabSlept() {
        val f = saved(); val url = fileUrl(f)
        val a = App.start(scripts = true).get(); val tabs = tabs(a)
        openFromSheet(a)
        val w = App.web(a)
        assertEquals(url, shadowOf(w).lastLoadedUrl); assertTrue("file access for the saved page", w.settings.allowFileAccess)
        started(w, url) // (onPageStarted of the file itself keeps it)
        assertTrue(w.settings.allowFileAccess)
        shadowOf(w).webViewClient.onPageFinished(w, url); ShadowLooper.idleMainLooper()
        val id = tabs.list.cur()!!.id
        assertEquals(url, tabs.list.cur()!!.url)
        // another tab, and the saved page's tab sleeps (the live-tab limit)
        App.call(a, "newTab", null, true, false)
        assertFalse("a new page has no file access", App.web(a).settings.allowFileAccess)
        tabs.sleep(id)
        App.call(a, "switchTab", id)
        val back = App.web(a)
        assertTrue("its new WebView may read the saved file", back.settings.allowFileAccess)
        assertEquals("the file itself, not http://file:///…", url, shadowOf(back).lastLoadedUrl)
        // the next page from the web: no file access any more
        started(back, "https://news.example/")
        assertFalse(back.settings.allowFileAccess)
    }

    @Test fun backAndForwardSetFileAccessForThePageTheyGoTo() {
        val f = saved(); val url = fileUrl(f)
        val a = App.start().get(); val w = App.web(a)
        val s = shadowOf(w)
        s.pushEntryToHistory("https://news.example/"); s.pushEntryToHistory(url); s.pushEntryToHistory("https://other.example/")
        w.settings.allowFileAccess = false
        App.call(a, "historyGo", -1, w)
        assertTrue("back to the saved page", w.settings.allowFileAccess)
        App.call(a, "historyGo", 1, w)
        assertFalse("forward to a web page", w.settings.allowFileAccess)
    }

    @Test fun onlyFilesInsideTheSavedFolderGetFileAccess() {
        saved()
        val a = App.start().get(); val tabs = tabs(a)
        val outside = File(app.filesDir, "tabs.json.secret").apply { writeText("x") }
        for (u in listOf(fileUrl(outside), "file://" + savedDir.absolutePath + "/../tabs.json.secret", "file:///sdcard/Download/page.mht", "file://evil.example" + savedDir.absolutePath + "/Article_1.mht")) {
            val t = tabs.list.add(u, select = false)
            App.call(a, "switchTab", t.id)
            val w = App.web(a)
            assertFalse(u, w.settings.allowFileAccess)
            val loaded = shadowOf(w).lastLoadedUrl
            assertFalse("$u loaded as $loaded", loaded != null && (loaded.startsWith("file:") || loaded.contains("://file")))
            assertEquals(u, StartPage.URL, loaded)
        }
        // a link inside the folder to a file outside it
        File(savedDir, "out.mht").delete()
        val link = File(savedDir, "out.mht"); java.nio.file.Files.createSymbolicLink(link.toPath(), outside.toPath())
        assertFalse(App.call(a, "isSavedPage", fileUrl(link)) as Boolean)
        assertTrue(App.call(a, "isSavedPage", fileUrl(File(savedDir, "Article_1.mht"))) as Boolean)
        link.delete(); outside.delete()
    }

    /** the page engine died on a saved page: that page again, not a web search for the file's path */
    @Test fun aSavedPageComesBackAfterThePageEngineCrashed() {
        val url = fileUrl(saved())
        prefs.edit().putString("restoreUrl", url).commit()
        val w = App.web(App.start().get())
        assertEquals(url, shadowOf(w).lastLoadedUrl); assertTrue(w.settings.allowFileAccess)
    }
    /** an address only its own page could open (blob:, data:) never goes to the search engine */
    @Test fun anAddressThatIsGoneOpensTheStartPageNotASearch() {
        for (u in listOf("blob:https://bank.example/6f1c", "data:text/html,<p>my statement</p>", "about:blank")) {
            prefs.edit().putString("restoreUrl", u).commit()
            assertEquals(u, StartPage.URL, shadowOf(App.web(App.start().get())).lastLoadedUrl)
        }
    }

    @Test fun aSavedPageComesBackWithTheSession() {
        val f = saved(); val url = fileUrl(f)
        prefs.edit().putString("sessUrl", url).commit() // Android closed the browser on a saved page; session.bin could not be read
        val a = App.start().get(); val w = App.web(a)
        assertTrue(w.settings.allowFileAccess)
        assertEquals(url, shadowOf(w).lastLoadedUrl)
    }
}
