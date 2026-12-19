import android.view.View
import android.view.View.MeasureSpec
import android.view.ViewGroup
import android.widget.ScrollView
import android.widget.TextView
import com.aib.browser.Ui
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config

/**
 * A sheet is a dialog at the bottom of the screen. With a field open (the proxy editor, a folder's name) the window is only as tall as
 * the room above the keyboard, and the list inside used to measure itself at 86% of the screen whatever room it was offered: the part
 * below the keyboard was cut off and could not be scrolled to (found by the app tour: «اختبار الاتصال» stayed out of reach). The list
 * now takes the room it is offered, up to the old limit.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SheetRoomTest {
    private fun all(v: View, p: (View) -> Boolean): List<View> =
        (if (p(v)) listOf(v) else emptyList()) + ((v as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { all(g.getChildAt(it), p) } } ?: emptyList())

    /** a sheet with [rows] rows of text and the view the dialog's window would measure (the sheet's own column of grabber, title and list) */
    private fun sheet(rows: Int): Triple<android.app.Activity, ViewGroup, ScrollView> {
        val a = App.start().get()
        val s = Ui.sheet(a, "sheet") { col, _ -> repeat(rows) { i -> col.addView(TextView(a).apply { text = "row $i"; textSize = 18f; setPadding(0, 40, 0, 40) }) } }
        val outer = s.dialog.window!!.decorView.findViewById<ViewGroup>(android.R.id.content).getChildAt(0) as ViewGroup
        return Triple(a, outer, all(outer) { it is ScrollView }.single() as ScrollView)
    }
    private fun measure(outer: ViewGroup, mode: Int, height: Int) {
        outer.measure(MeasureSpec.makeMeasureSpec(1080, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(height, mode))
        outer.layout(0, 0, outer.measuredWidth, outer.measuredHeight)
    }

    @Test fun withTheKeyboardUpTheListFitsTheWindowAndIsScrollable() {
        val (a, outer, list) = sheet(rows = 60)
        val screen = a.resources.displayMetrics.heightPixels
        val above = screen * 6 / 10 // the room above a keyboard that takes about 40% of the screen
        measure(outer, MeasureSpec.AT_MOST, above)
        assertTrue("the sheet is no taller than its window (${outer.measuredHeight} of $above)", outer.measuredHeight <= above)
        assertTrue("the list ends inside the sheet, not below the keyboard (bottom ${list.bottom}, sheet ${outer.measuredHeight})", list.bottom <= outer.measuredHeight)
        assertTrue("and it has more rows than it shows, so a swipe reaches them", list.getChildAt(0).measuredHeight > list.measuredHeight)
    }

    @Test fun withAllTheRoomTheListKeepsItsOldLimit() {
        val (a, outer, list) = sheet(rows = 60)
        val screen = a.resources.displayMetrics.heightPixels
        val old = (screen * 0.86).toInt() - Ui.dp(a, 93)
        measure(outer, MeasureSpec.AT_MOST, screen)
        assertEquals("a tall list stops at 86% of the screen less the header, as before", old.toFloat(), list.measuredHeight.toFloat(), 2f)
        measure(outer, MeasureSpec.UNSPECIFIED, 0)
        assertEquals("a parent that offers no limit gets the same list", old.toFloat(), list.measuredHeight.toFloat(), 2f)
    }

    @Test fun aShortListStaysShort() {
        val (a, outer, list) = sheet(rows = 2)
        measure(outer, MeasureSpec.AT_MOST, a.resources.displayMetrics.heightPixels)
        assertEquals("two rows are as tall as their own content, not stretched to the limit", list.getChildAt(0).measuredHeight, list.measuredHeight)
    }
}
