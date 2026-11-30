import com.aib.browser.ActionLog
import com.aib.browser.Ui
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper

/** Problems log: ordinary taps leave nothing, failures are kept (and survive a restart), a throwing button does not close the app. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], packageName = "com.aib.browser", manifest = "../../android/app/src/main/AndroidManifest.xml")
class ActionLogTest {
    private fun kind(n: String) = ActionLog.Kind.valueOf(n)

    @Test fun onlyProblemsAreLogged() {
        ActionLog.init(RuntimeEnvironment.getApplication()); ActionLog.clear()
        val a = Robolectric.buildActivity(android.app.Activity::class.java).setup().get()
        var taps = 0
        val ok = Ui.icon(a, android.R.drawable.ic_menu_add, desc = "زر سليم") { taps++ }
        repeat(50) { ok.performClick() }
        assertEquals(50, taps)
        assertEquals("ordinary taps are not logged", 0, ActionLog.count())

        val bad = Ui.icon(a, android.R.drawable.ic_menu_add, desc = "زر معطوب") { throw IllegalStateException("boom") }
        bad.performClick() // must not throw out of the click (the app would close)
        val e = ActionLog.list().single()
        assertEquals(kind("ERROR"), e.kind); assertEquals("زر معطوب", e.action); assertTrue(e.detail, e.detail.startsWith("IllegalStateException: boom"))
        bad.performClick()
        assertEquals("a repeat raises the count", 2, ActionLog.list().single().count)

        // a settings row: the row and its switch run nested handlers, a throw is logged once under the row title
        val col = android.widget.LinearLayout(a)
        Ui.Group(a, col, "قسم").toggle("مفتاح معطوب", false) { throw RuntimeException("x") }
        val card = col.getChildAt(1) as android.widget.LinearLayout
        card.getChildAt(0).performClick()
        assertEquals(kind("ERROR"), ActionLog.list().last().kind); assertEquals("مفتاح معطوب", ActionLog.list().last().action)

        // slow handler
        assertTrue(ActionLog.run("زر بطيء") { org.robolectric.shadows.ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(ActionLog.SLOW_MS + 50)) }) // Robolectric clock: does not move by itself
        assertEquals(kind("SLOW"), ActionLog.list().last().kind)
        assertFalse(ActionLog.run("فشل") { error("y") })
        ShadowLooper.idleMainLooper()
    }

    @Test fun keptOnThePhoneAcrossRestarts() {
        val app = RuntimeEnvironment.getApplication()
        ActionLog.init(app); ActionLog.clear()
        ActionLog.problem(kind("FAIL"), "تحميل", "رابط")
        Thread.sleep(300) // written on a background thread
        val f = java.io.File(app.filesDir, "action-log.jsonl")
        assertTrue(f.exists())
        val line = f.readLines().single()
        assertTrue(line, line.contains("\"k\":\"FAIL\"") && line.contains("تحميل"))
        val text = ActionLog.text(ActionLog.list())
        assertTrue(text, text.contains("FAIL  تحميل") && text.contains("رابط"))
    }
}
