import android.app.Activity
import android.content.ClipData
import android.content.Intent
import android.net.Uri
import android.webkit.ValueCallback
import android.webkit.WebChromeClient.FileChooserParams
import com.aib.browser.ActionLog
import com.aib.browser.MainActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper

/**
 * Uploads: a page's file button opens the picker the person chooses, which may be any app on the phone, and what it answers goes to
 * the page. The answer is that app's word: an address of a file (file:) is read with the browser's own rights, so one could name the
 * browser's cookies. Several files come in the answer's ClipData, not in its data.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class PickedFilesTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val a1 = Uri.parse("content://com.android.providers.media.documents/document/image%3A11")
    private val a2 = Uri.parse("content://com.android.providers.media.documents/document/image%3A12")
    private val a3 = Uri.parse("content://com.example.files/doc/3")

    @Before fun fresh() {
        App.forgetTabs()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
        ActionLog.init(app); App.set(ActionLog, "file", java.io.File(app.filesDir, "action-log.jsonl")); ActionLog.clear()
    }

    private class Params(val how: Int) : FileChooserParams() {
        override fun getMode() = how
        override fun getAcceptTypes() = arrayOf("*/*")
        override fun isCaptureEnabled() = false
        override fun getTitle(): CharSequence? = null
        override fun getFilenameHint(): String? = null
        override fun createIntent(): Intent = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
    }
    /** the page asks for files, the picker answers [data]: what the page got (one answer, always; null = nothing chosen) */
    private fun pick(a: MainActivity, data: Intent?, result: Int = Activity.RESULT_OK, many: Boolean = true): List<Uri>? {
        val got = ArrayList<List<Uri>?>(); val w = App.web(a)
        val cb = ValueCallback<Array<Uri>> { got.add(it?.toList()) }
        assertTrue(shadowOf(w).webChromeClient.onShowFileChooser(w, cb, Params(if (many) FileChooserParams.MODE_OPEN_MULTIPLE else FileChooserParams.MODE_OPEN)))
        val asked = shadowOf(a).nextStartedActivityForResult!!.intent
        assertEquals(many, asked.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE, false))
        shadowOf(a).receiveResult(asked, result, data); ShadowLooper.idleMainLooper()
        assertEquals("answers to the page (none = its file button stays dead)", 1, got.size)
        return got[0]
    }
    private fun clip(vararg u: Uri) = Intent().apply { clipData = ClipData(null, arrayOf("*/*"), ClipData.Item(u[0])).also { c -> u.drop(1).forEach { c.addItem(ClipData.Item(it)) } } }
    private fun problems() = ActionLog.list().filter { it.action == "رفع ملف" }

    @Test fun allTheFilesChosenReachThePage() {
        val a = App.start(scripts = true).get()
        assertEquals("three files, in the answer's ClipData alone", listOf(a1, a2, a3), pick(a, clip(a1, a2, a3)))
        assertEquals("a picker that names the first in its data too", listOf(a1, a2, a3), pick(a, clip(a1, a2, a3).setData(a1)))
        assertEquals("one file", listOf(a1), pick(a, Intent().setData(a1)))
        assertEquals("one file, a button for one", listOf(a1), pick(a, Intent().setData(a1), many = false))
    }

    @Test fun aPickerCannotHandThePageTheBrowsersOwnFiles() {
        val a = App.start(scripts = true).get()
        val cookies = java.io.File(app.dataDir, "app_webview/Default/Cookies")
        val bad = listOf(Uri.fromFile(cookies), Uri.parse("file:///proc/self/maps"), Uri.parse("FILE://" + cookies.path),
            Uri.parse("file:///sdcard/../data/data/com.aib.browser/shared_prefs/enhance.xml"), Uri.parse(cookies.path))
        for (u in bad) {
            assertEquals("$u, alone", null, pick(a, Intent().setData(u))); assertEquals("$u, a button for one", null, pick(a, Intent().setData(u), many = false))
            assertEquals("$u, between others", listOf(a1, a2), pick(a, clip(a1, u, a2)))
        }
    }

    @Test fun aRefusedFileIsSaidAndLoggedWithoutItsAddress() {
        val a = App.start(scripts = true).get()
        pick(a, Intent().setData(a1)); assertEquals("a file that went through", 0, problems().size)
        pick(a, Intent().setData(Uri.fromFile(java.io.File(app.dataDir, "app_webview/Default/Cookies"))))
        assertTrue("told: ${App.texts(a.window.decorView)}", App.texts(a.window.decorView).any { "لم يُرفع ملف" in it })
        val p = problems().single(); assertFalse("its address: ${p.detail}", "Cookies" in p.detail || "data/" in p.detail)
    }

    @Test fun nothingChosenIsNothingForThePage() {
        val a = App.start(scripts = true).get()
        assertEquals(null, pick(a, null, Activity.RESULT_CANCELED)); assertEquals(null, pick(a, null)); assertEquals(null, pick(a, Intent()))
        assertEquals("cancelled, whatever came with it", null, pick(a, clip(a1, a2), Activity.RESULT_CANCELED))
        assertEquals("text, no file", null, pick(a, Intent().apply { clipData = ClipData.newPlainText("", "مرحبا") }))
    }
}
