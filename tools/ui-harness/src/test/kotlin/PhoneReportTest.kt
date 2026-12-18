import android.content.Intent
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.TextView
import com.aib.browser.ActionLog
import com.aib.browser.PhoneReport
import com.aib.browser.PlayerActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper

/** The phone report (Settings > Diagnostics > «مشاركة تقرير الهاتف»): every section, the newest part of each, one tap to share. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class PhoneReportTest {
    private fun s(title: String, body: String?, newestFirst: Boolean = false) = PhoneReport.Section(title, body, newestFirst)

    @Test fun aShortReportIsWholeAndInOrder() {
        assertEquals("== أ ==\n1\n2\n\n== ب ==\n${PhoneReport.NONE}\n\n== ج ==\n${PhoneReport.NONE}",
            PhoneReport.compose(listOf(s("أ", "1\n2\n"), s("ب", null), s("ج", "  \n"))))
    }

    @Test fun aLongReportKeepsTheNewestLinesOfEachLongSection() {
        val log = (1..3000).joinToString("\n") { "line $it" }                   // a log: newest last
        val problems = (3000 downTo 1).joinToString("\n") { "problem $it" }     // a list: newest first
        val r = PhoneReport.compose(listOf(s("device", "phone X"), s("problems", problems, newestFirst = true), s("log", log)), limit = 4000)
        assertTrue("${r.length}", r.length <= 4000)
        assertTrue("a short section stays whole", r.startsWith("== device ==\nphone X\n\n"))
        val p = r.substringAfter("== problems ==\n").substringBefore("\n\n== log ==")
        assertTrue(p, p.startsWith("problem 3000\nproblem 2999\n") && p.endsWith("\n" + PhoneReport.CUT))
        val l = r.substringAfter("== log ==\n")
        assertTrue(l, l.startsWith(PhoneReport.CUT + "\n") && l.endsWith("\nline 2999\nline 3000"))
        assertTrue("whole lines only", (p.lines().dropLast(1) + l.lines().drop(1)).all { it.matches(Regex("(problem|line) \\d+")) })
        assertTrue("the two long sections share the room: ${p.length} / ${l.length}", kotlin.math.abs(p.length - l.length) < 40)
    }

    @Test fun theReportHasEverySectionWithTheLatestOfEach() {
        val a = App.start().get()
        synchronized(PlayerActivity.log) { PlayerActivity.log.clear() }
        ActionLog.clear() // no init: one log object for every test (see NavTests.aSitesErrorIsLoggedUnderTheSite)
        ActionLog.problem(ActionLog.Kind.FAIL, "example.com", "الموقع ردّ بخطأ 403")
        java.io.File(a.filesDir, "selftest.txt").writeText("AIBSelfTest PASS: npu 25 ms")
        java.io.File(a.filesDir, "player-last.txt").writeText("12:00:01 [player] SR 640x360 npu")
        java.io.File(a.filesDir, "films.txt").writeText("2026-12-18 12:00 640x360 @24.0fps, 2400 frames: neural 97.0% (640x360 NPU)\n")
        java.io.File(a.filesDir, "mem-last.txt").writeText("12:00:02 trim 15, app java 40, native 300, graphics 120, pss 610 MB")
        val r = App.call(a, "phoneReport") as String
        val titles = listOf("الجهاز", "الذكاء الاصطناعي", "المتصفح", "آخر اختبار ذاتي", "سجل المشاكل (الأحدث أولاً)", "المشغّل (آخر تشغيل)", "آخر التشغيلات (الأحدث آخراً)", "الذاكرة", "السجل التقني")
        assertEquals("every section, in order", titles, Regex("== (.+) ==").findAll(r).map { it.groupValues[1] }.toList())
        for (part in listOf("Android 14 (API 34)", "(ci 0123456789ab) |", "soc=test htp=0", "config={", "الوسيط: إيقاف", "AIBSelfTest PASS", "FAIL  example.com\nالموقع ردّ بخطأ 403",
            "[player] SR 640x360", "2400 frames: neural 97.0%", "graphics 120"))
            assertTrue(part, r.contains(part))
        assertFalse("no address of the page in view", r.contains("url="))

        synchronized(PlayerActivity.log) { PlayerActivity.log.addLast("[player] closed") }
        val live = App.call(a, "phoneReport") as String
        assertTrue("the player of this session wins over the file", live.contains("== المشغّل (هذه الجلسة) ==\n[player] closed"))
        synchronized(PlayerActivity.log) { PlayerActivity.log.clear() }
    }

    @Test fun oneTapInSettingsSharesTheReport() {
        val a = App.start().get()
        App.call(a, "showSettings")
        var v: View = all(ShadowDialog.getLatestDialog().window!!.decorView) { it is TextView && it !is EditText && it.text.toString() == "مشاركة تقرير الهاتف" }.single()
        while (!v.isClickable) v = v.parent as View
        v.performClick(); ShadowLooper.idleMainLooper()
        val chooser = shadowOf(a).nextStartedActivity
        assertEquals(Intent.ACTION_CHOOSER, chooser.action)
        @Suppress("DEPRECATION") val send = chooser.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)!!
        assertEquals(Intent.ACTION_SEND, send.action)
        assertEquals("text/plain", send.type)
        val text = send.getStringExtra(Intent.EXTRA_TEXT)!!
        assertTrue(text.take(40), text.startsWith("== الجهاز ==\n") && text.contains("== السجل التقني =="))
    }

    /** Settings > About says which build this is (run · channel · commit, from BuildConfig) and a tap copies it for a report. */
    @Test fun aboutShowsWhichBuildThisIs() {
        val a = App.start().get()
        App.call(a, "showSettings")
        val decor = ShadowDialog.getLatestDialog().window!!.decorView
        var v: View = all(decor) { it is TextView && it.text.toString() == "البناء" }.single()
        while (!v.isClickable) v = v.parent as View
        assertTrue(all(v) { it is TextView && it.text.toString() == "1234 · ci · 0123456" }.size == 1)
        v.performClick(); ShadowLooper.idleMainLooper()
        val clip = (a.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager).primaryClip!!
        val copied = clip.getItemAt(0).text.toString()
        assertTrue(copied, copied.startsWith("AI Browser") && copied.endsWith("(ci 0123456789ab)"))
        assertEquals(1, all(decor) { it is TextView && it.text.toString() == "نُسخ رقم البناء" }.size)
    }

    private fun all(v: View, p: (View) -> Boolean): List<View> =
        (if (p(v)) listOf(v) else emptyList()) + ((v as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { all(g.getChildAt(it), p) } } ?: emptyList())
}
