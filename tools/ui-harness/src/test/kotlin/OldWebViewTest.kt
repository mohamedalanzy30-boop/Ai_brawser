import android.app.AlertDialog
import android.content.DialogInterface
import android.content.Intent
import android.widget.TextView
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.WEBVIEW_NEEDS
import com.aib.browser.deviceText
import com.aib.browser.webViewGaps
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
import java.io.File

/**
 * An old «Android System WebView» (plan 5.6): what does not work with it is said at start, once for each WebView version,
 * with the store; the phone report names the missing calls. The stand-in WebView (stubs/androidx/webkit) has what every
 * WebView of Android 7+ has, and tests add the rest.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class OldWebViewTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prefs get() = app.getSharedPreferences("enhance", 0)
    private val note = "نسخة WebView على هاتفك قديمة: بعض الحماية لا تعمل"

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        prefs.edit().clear().putBoolean("welcomed", true).commit()
        WebViewFeature.supported.clear(); WebViewFeature.supported += WebViewFeature.defaults
    }
    @After fun done() { WebViewFeature.supported.clear(); WebViewFeature.supported += WebViewFeature.defaults }

    /** a browser screen once the start notices had their turn (700 ms after start) */
    private fun start(): MainActivity { val a = App.start(scripts = true).get(); ShadowLooper.idleMainLooper(); return a }
    private fun noted(a: MainActivity) = App.texts(a.window.decorView).contains(note)
    private fun log(a: MainActivity) = App.call(a, "logText") as String
    private fun clickAction(a: MainActivity, text: String) {
        fun find(v: android.view.View): TextView? =
            if (v is TextView && v.text.toString() == text && v.isClickable) v
            else if (v is android.view.ViewGroup) (0 until v.childCount).firstNotNullOfOrNull { find(v.getChildAt(it)) } else null
        val b = find(a.window.decorView); assertNotNull("no «$text» on screen: ${App.texts(a.window.decorView)}", b); b!!.performClick()
        ShadowLooper.idleMainLooper()
    }

    @Test fun whatAnOldWebViewLacksIsSaidOnceForEachVersionWithTheStore() {
        val a = start()
        assertTrue("the note at start: ${App.texts(a.window.decorView)}", noted(a))
        assertEquals("(the stand-in names no WebView package)", "?", prefs.getString("webViewWarned", null))
        assertTrue(log(a).contains("[AIB] old WebView ?: missing DOCUMENT_START_SCRIPT, PROXY_OVERRIDE, MULTI_PROFILE"))

        clickAction(a, "التفاصيل")
        val d = ShadowAlertDialog.getLatestAlertDialog()
        val text = shadowOf(d).message.toString()
        for (gap in listOf("• حماية الصفحات من داخلها: حارس النقر وإخفاء نوافذ الكوكيز وزر AI ▶ في الصفحة", "• الوسيط", "• العلامات الخاصة"))
            assertTrue("$gap in: $text", text.contains(gap))
        assertFalse("service workers are filtered on this one", text.contains("service workers"))
        d.getButton(DialogInterface.BUTTON_POSITIVE).performClick(); ShadowLooper.idleMainLooper()
        val store = shadowOf(a).nextStartedActivity
        assertEquals(Intent.ACTION_VIEW, store.action)
        assertEquals("the store page of the WebView in use (Google's when the phone names none)", "market://details?id=com.google.android.webview", store.dataString)

        assertTrue("the phone report", a.deviceText().contains("\nwebview missing=DOCUMENT_START_SCRIPT, PROXY_OVERRIDE, MULTI_PROFILE\n"))

        val again = start()
        assertFalse("the same WebView: said once", noted(again))
        prefs.edit().putString("webViewWarned", "119.0.6045.193").commit()
        assertTrue("another WebView version (updated, still old): said again", noted(start()))
    }

    @Test fun aWebViewWithEverythingSaysNothing() {
        WebViewFeature.supported += WEBVIEW_NEEDS
        val a = start()
        assertFalse(noted(a))
        assertNull(prefs.getString("webViewWarned", null))
        assertFalse(a.deviceText().contains("webview missing"))
        assertFalse(log(a).contains("old WebView"))
    }

    @Test fun theWelcomeAndProblemNotesComeFirstAndTheWebViewNoteWaits() {
        prefs.edit().putBoolean("welcomed", false).commit()
        val a = start()
        assertTrue("the welcome sheet", App.texts(ShadowDialog.getLatestDialog().window!!.decorView).isNotEmpty())
        assertFalse("one note at a time", noted(a))
        assertNull("not marked as said", prefs.getString("webViewWarned", null))
        ShadowDialog.getLatestDialog().dismiss()
        assertTrue("the next start says it", noted(start()))
    }

    @Test fun eachMissingCallNamesWhatStopsWorking() {
        val all = WEBVIEW_NEEDS.toSet()
        fun gaps(vararg missing: String) = webViewGaps { it in all - missing.toSet() }
        assertEquals(emptyList<String>(), gaps())
        assertEquals(listOf("حماية الصفحات من داخلها: حارس النقر وإخفاء نوافذ الكوكيز وزر AI ▶ في الصفحة", "الوسيط"), gaps(WebViewFeature.DOCUMENT_START_SCRIPT))
        assertEquals(listOf("الوسيط"), gaps(WebViewFeature.PROXY_OVERRIDE))
        assertEquals(listOf("العلامات الخاصة"), gaps(WebViewFeature.MULTI_PROFILE))
        for (sw in listOf(WebViewFeature.SERVICE_WORKER_BASIC_USAGE, WebViewFeature.SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST))
            assertEquals(listOf("حجب الإعلانات في طلبات عمّال الخدمة (service workers)"), gaps(sw))
        assertEquals(4, webViewGaps { false }.size)
    }
}
