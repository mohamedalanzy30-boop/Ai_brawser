import android.app.DownloadManager
import android.content.Context
import android.webkit.WebView
import com.aib.browser.ActionLog
import com.aib.browser.MainActivity
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File

/** A tab that is not on screen can still start a download (a site's countdown, a report being built): it is that tab's. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class DownloadTest {
    private val app get() = RuntimeEnvironment.getApplication()

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
    }

    private fun fire(w: WebView, url: String) { shadowOf(w).downloadListener.onDownloadStart(url, "UA", "", "application/zip", 10); ShadowLooper.idleMainLooper() }
    private fun reads(w: WebView) = shadowOf(w).lastEvaluatedJavascript?.contains("blobStart") == true
    /** two live tabs; the second is on screen */
    private fun twoTabs(): Triple<MainActivity, WebView, WebView> {
        val a = App.start().get(); val first = App.web(a)
        shadowOf(first).pushEntryToHistory("https://files.example/page")
        App.call(a, "newTab", "https://other.example/", true); val second = App.web(a)
        shadowOf(second).pushEntryToHistory("https://other.example/")
        return Triple(a, first, second)
    }

    @Test fun aFileAPageMadeIsReadFromThatPage() {
        val (_, first, second) = twoTabs()
        fire(first, "blob:https://files.example/1")
        assertTrue("the page that has the blob reads it", reads(first))
        assertFalse("not the tab on screen, which cannot", reads(second))
    }

    @Test fun theRefererIsThePageThatStartedTheDownload() {
        val (a, first, _) = twoTabs()
        fire(first, "https://cdn.example/a.zip")
        val dm = app.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val headers = shadowOf(shadowOf(dm).getRequest(a.ourDownloads.max())).requestHeaders.associate { it.first to it.second }
        assertTrue("$headers", headers["Referer"]!!.startsWith("https://files.example"))
    }

    /** the page went away half way (a link was tapped): the part is deleted after ten minutes, and the person is told */
    @Test fun aPageFileThatNeverFinishesIsSaidToHaveFailed() {
        val a = App.start().get(); ActionLog.clear()
        fire(App.web(a), "blob:https://files.example/1")
        val key = a.blobJobs.keys.single()
        App.bridge(a).blobStart(key, 100.0, "text/csv"); App.bridge(a).blobChunk(key, "YSxiCg==")
        ShadowLooper.idleMainLooper(11, java.util.concurrent.TimeUnit.MINUTES)
        assertTrue("the job is over", a.blobJobs.isEmpty())
        assertTrue("and it is written down", ActionLog.list().any { it.action == "تحميل" })
    }
}
