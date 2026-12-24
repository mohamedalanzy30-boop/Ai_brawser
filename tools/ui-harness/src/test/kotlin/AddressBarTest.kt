import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import com.aib.browser.BookmarkList
import com.aib.browser.Bookmarks
import com.aib.browser.MainActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper

/** The address bar in the app: what a typed text opens is what its first suggestion says, and the rows under it (the rules themselves: SearchTextTest). */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class AddressBarTest {
    private val google = "https://www.google.com/search?q="
    private fun type(a: MainActivity, text: String): List<View> {
        App.call(a, "startEdit"); App.get<EditText>(a, "urlEdit").setText(text); ShadowLooper.idleMainLooper()
        val box: LinearLayout = App.get(a, "suggestBox")
        return (0 until box.childCount).map { box.getChildAt(it) }
    }

    @Test fun aTypedTextOpensWhatItsFirstSuggestionSays() {
        val a = App.start().get()
        for ((typed, opened) in listOf(
            "\u200Ehttps://example.com/a\u200F" to "https://example.com/a", "Https://example.com/b" to "https://example.com/b", "example.com/c" to "https://example.com/c",
            "موقع.السعودية" to null, // (the host may be shown in either form)
            "انتهى.ثم" to google + "%D8%A7%D9%86%D8%AA%D9%87%D9%89.%D8%AB%D9%85", "3.14" to google + "3.14", "me@example.com" to google + "me%40example.com",
            "javascript:alert(document.cookie)" to google + "javascript%3Aalert%28document.cookie%29", "file:///sdcard/a.html" to google + "file%3A%2F%2F%2Fsdcard%2Fa.html",
            "a & b=c+d" to google + "a+%26+b%3Dc%2Bd")) {
            val row = type(a, typed)[0]
            val opens = opened == null || !opened.startsWith(google)
            assertEquals(typed, opens, row.contentDescription.startsWith("فتح")); assertEquals(typed, !opens, row.contentDescription.startsWith("بحث عن"))
            row.performClick(); ShadowLooper.idleMainLooper()
            if (opened != null) assertEquals(typed, opened, shadowOf(App.web(a)).lastLoadedUrl)
        }
    }

    @Test fun aSavedPageIsOfferedOnce() {
        val a = App.start().get()
        Bookmarks.save(a, BookmarkList().add("https://www.shop.example/", "المكتبة"))
        a.hist.record("http://shop.example", "المكتبة", { false }); a.hist.record("https://other.example/", "مكتبةُ الحي", { false })
        val rows = type(a, "مكتبه").map { it.contentDescription.toString() }
        assertEquals(listOf("بحث عن مكتبه", "إشارة مرجعية: المكتبة", "من السجل: مكتبةُ الحي"), rows)
        assertFalse(type(a, "لا شيء").any { it.contentDescription.startsWith("من السجل") }); assertTrue(type(a, "shop.ex").size == 2)
    }
}
