import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.TextView
import com.aib.browser.BookmarkList
import com.aib.browser.Bookmarks
import com.aib.browser.IMPORT_HTML_REQ
import com.aib.browser.MainActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlertDialog
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * Bookmark folders and bookmarks from another browser (BrowseSheets.bookmarks, DataBackup.kt): through the sheet's own rows,
 * long presses and questions, and the phone's file picker answered with an exported file.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class BookmarkFoldersTest {
    @get:Rule val tmp = TemporaryFolder()

    private fun idle() = ShadowLooper.idleMainLooper()
    private fun all(v: View, p: (View) -> Boolean): List<View> =
        (if (p(v)) listOf(v) else emptyList()) + ((v as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { all(g.getChildAt(it), p) } } ?: emptyList())
    /** the sheet or question on top (the last one still showing) */
    private fun top(): View = ShadowDialog.getShownDialogs().last { it.isShowing }.window!!.decorView
    private fun title(): String = all(top()) { it is TextView && it !is EditText }.map { (it as TextView).text.toString() }.first { it.isNotBlank() && it != "تم" }
    private fun shown(): List<String> = all(top()) { it is TextView && it !is EditText }.map { (it as TextView).text.toString() }
    private fun row(text: String): View {
        var v: View = all(top()) { it is TextView && it !is EditText && it.text.toString() == text }.first()
        while (!v.isClickable) v = v.parent as View
        return v
    }
    private fun tap(text: String) { row(text).performClick(); idle() }
    private fun press(text: String) { row(text).performLongClick(); idle() }
    /** a choice in the list question on top */
    private fun choose(item: String) {
        val d = ShadowAlertDialog.getLatestAlertDialog()
        val items = shadowOf(d).items.map { it.toString() }
        assertTrue("$item in $items", item in items)
        shadowOf(d).clickOnItem(items.indexOf(item)); idle()
    }
    /** types [text] into the question on top and answers with its main button */
    private fun answer(text: String) {
        val d = ShadowAlertDialog.getLatestAlertDialog()
        (all(d.window!!.decorView) { it is EditText }.single() as EditText).setText(text)
        d.getButton(AlertDialog.BUTTON_POSITIVE).performClick(); idle()
    }
    private fun folders(a: MainActivity) = Bookmarks.load(a).items.associate { it.title to it.folder }

    private fun seed(a: MainActivity) = Bookmarks.save(a, BookmarkList().add("https://a.example/", "A", 1_000, "عمل")
        .add("https://b.example/", "B", 2_000, "عمل").add("https://c.example/", "C", 3_000))

    @Test fun foldersComeFirstAndOpenTheirOwnSheet() {
        val a = App.start().get(); seed(a)
        App.call(a, "showBookmarks")
        val s = shown()
        assertTrue(s.toString(), s.containsAll(listOf("المجلدات", "عمل", "2", "بلا مجلد", "C", "استيراد إشارات من متصفح آخر")))
        assertFalse("a folder's bookmarks are in its own sheet: $s", "A" in s || "B" in s)
        tap("عمل")
        assertEquals("عمل", title())
        assertTrue(shown().containsAll(listOf("B", "A", "إعادة تسمية المجلد", "حذف المجلد")))
        assertFalse(shown().contains("C"))
        // a page opened from a folder closes both sheets (the welcome sheet of a first start is under them)
        val sheets = ShadowDialog.getShownDialogs().filter { it.isShowing }.takeLast(2)
        tap("B"); idle()
        assertTrue(sheets.none { it.isShowing })
        assertEquals("https://b.example/", shadowOf(App.web(a)).lastLoadedUrl)
    }

    @Test fun aLongPressMovesRenamesAndRemoves() {
        val a = App.start().get(); seed(a)
        App.call(a, "showBookmarks")
        // C into a new folder, typed
        press("C"); choose("نقل إلى مجلد")
        assertEquals(listOf("عمل", "مجلد جديد…"), shadowOf(ShadowAlertDialog.getLatestAlertDialog()).items.map { it.toString() })
        choose("مجلد جديد…"); answer("  قراءة \n ")
        assertEquals(mapOf("A" to "عمل", "B" to "عمل", "C" to "قراءة"), folders(a))
        // the sheet shows it at once: two folders, nothing outside them
        App.call(a, "showBookmarks"); App.call(a, "showBookmarkFolder", "قراءة")
        assertTrue(shown().contains("C"))
        // C out of any folder again, from its folder's sheet
        press("C"); choose("نقل إلى مجلد")
        assertEquals(listOf("عمل", "بلا مجلد", "مجلد جديد…"), shadowOf(ShadowAlertDialog.getLatestAlertDialog()).items.map { it.toString() })
        choose("بلا مجلد")
        assertEquals("", folders(a)["C"])
        assertTrue("the emptied folder's sheet says so", shown().contains("لا شيء في هذا المجلد."))
        // renamed, then removed
        App.call(a, "showBookmarks"); press("C"); choose("إعادة تسمية"); answer("صفحة C")
        assertEquals(listOf("صفحة C", "B", "A"), Bookmarks.load(a).items.map { it.title })
        assertTrue(shown().contains("صفحة C"))
        press("صفحة C"); choose("حذف")
        assertEquals(listOf("B", "A"), Bookmarks.load(a).items.map { it.title })
        assertFalse(shown().contains("صفحة C"))
    }

    @Test fun aFolderIsRenamedMergedAndDropped() {
        val a = App.start().get(); seed(a)
        Bookmarks.save(a, Bookmarks.load(a).add("https://d.example/", "D", 4_000, "أخبار"))
        App.call(a, "showBookmarks")
        // from its own sheet: renamed into a folder that exists, the two become one, and the sheet under it shows that
        tap("أخبار"); tap("إعادة تسمية المجلد"); answer("عمل")
        assertEquals(mapOf("A" to "عمل", "B" to "عمل", "C" to "", "D" to "عمل"), folders(a))
        assertEquals("الإشارات المرجعية", title())
        assertTrue(shown().containsAll(listOf("عمل", "3"))); assertFalse(shown().contains("أخبار"))
        // a long press on the folder: dropped after a question, its bookmarks stay
        press("عمل"); choose("حذف المجلد")
        val q = ShadowAlertDialog.getLatestAlertDialog()
        assertEquals("تبقى إشاراته في الإشارات المرجعية خارج أي مجلد.", shadowOf(q).message.toString())
        q.getButton(AlertDialog.BUTTON_POSITIVE).performClick(); idle()
        assertEquals(mapOf("A" to "", "B" to "", "C" to "", "D" to ""), folders(a))
        assertFalse(shown().contains("المجلدات"))
    }

    private val export = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3 ADD_DATE="1700000000" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks bar</H3>
    <DL><p>
        <DT><A HREF="https://news.example/" ADD_DATE="1700000100">أخبار</A>
        <DT><H3 ADD_DATE="1700000000">عمل</H3>
        <DL><p>
            <DT><A HREF="https://tracker.example/board" ADD_DATE="1700000200">Board</A>
            <DT><A HREF="https://c.example/" ADD_DATE="1700000300">C again</A>
            <DT><A HREF="javascript:alert(1)" ADD_DATE="1700000400">bookmarklet</A>
        </DL><p>
    </DL><p>
</DL><p>
"""

    /** «استيراد إشارات من متصفح آخر»: the picker, the question with what the file holds, then the bookmarks with their folders */
    @Test fun bookmarksFromAnotherBrowsersFile() {
        val a = App.start().get(); seed(a)
        App.call(a, "showBookmarks"); tap("استيراد إشارات من متصفح آخر")
        val open = shadowOf(a).nextStartedActivityForResult
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, open.intent.action); assertEquals(IMPORT_HTML_REQ, open.requestCode)
        assertTrue(open.intent.getStringArrayExtra(Intent.EXTRA_MIME_TYPES)!!.contains("text/html"))
        val f = File(tmp.root, "bookmarks_19_12_2026.html").apply { writeText(export) }
        App.call(a, "onActivityResult", IMPORT_HTML_REQ, Activity.RESULT_OK, Intent().setData(Uri.fromFile(f)))
        val until = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until && ShadowAlertDialog.getLatestAlertDialog()?.isShowing != true) { idle(); Thread.sleep(20) }
        val q = ShadowAlertDialog.getLatestAlertDialog()
        assertEquals("استيراد الإشارات المرجعية؟", shadowOf(q).title.toString())
        val msg = shadowOf(q).message.toString()
        for (line in listOf("الإشارات في الملف: 3", "المجلدات: 1", "موجودة عندك من قبل: 1", "روابط ليست صفحات ويب ولا تُستورد: 1", "تُضاف: 2"))
            assertTrue("$line in $msg", msg.contains(line))
        q.getButton(AlertDialog.BUTTON_POSITIVE).performClick(); idle()
        // the file adds; what was here stays as it was (C keeps its title and no folder)
        val got = Bookmarks.load(a).items.associate { it.url to (it.title to it.folder) }
        assertEquals(mapOf("https://a.example/" to ("A" to "عمل"), "https://b.example/" to ("B" to "عمل"), "https://c.example/" to ("C" to ""),
            "https://news.example/" to ("أخبار" to ""), "https://tracker.example/board" to ("Board" to "عمل")), got)
        assertTrue(App.texts(a.window.decorView).contains("أُضيفت الإشارات: 2"))
        assertTrue((App.call(a, "logText") as String).contains("bookmarks import: 2 added of 3, 1 folders, 1 not web pages"))
        // the same file again adds nothing and asks nothing
        App.call(a, "onActivityResult", IMPORT_HTML_REQ, Activity.RESULT_OK, Intent().setData(Uri.fromFile(f)))
        val until2 = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until2 && !App.texts(a.window.decorView).contains("كل إشارات الملف موجودة عندك")) { idle(); Thread.sleep(20) }
        assertTrue(App.texts(a.window.decorView).contains("كل إشارات الملف موجودة عندك"))
        assertEquals(5, Bookmarks.load(a).items.size)
    }

    /** a saved web page is full of links: it is not a bookmarks file, and nothing comes from it */
    @Test fun aWebPageIsNotABookmarksFile() {
        val a = App.start().get(); seed(a)
        val f = File(tmp.root, "page.html").apply { writeText("<!DOCTYPE html><html><body><a href=\"https://x.example/\">x</a></body></html>") }
        App.call(a, "onActivityResult", IMPORT_HTML_REQ, Activity.RESULT_OK, Intent().setData(Uri.fromFile(f)))
        val until = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until && !App.texts(a.window.decorView).contains("هذا ليس ملف إشارات مرجعية من متصفح")) { idle(); Thread.sleep(20) }
        assertTrue(App.texts(a.window.decorView).contains("هذا ليس ملف إشارات مرجعية من متصفح"))
        assertEquals(3, Bookmarks.load(a).items.size)
    }
}
