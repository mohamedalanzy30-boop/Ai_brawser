import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Rect
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.media3.exoplayer.ExoPlaybackException
import androidx.media3.exoplayer.ExoPlayer
import com.aib.browser.PlayerActivity
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/** The player's buttons on glass: readable over a white and a black picture, big enough for a finger, named, and on the screen at every size. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Player.MANIFEST)
class PlayerLookTest {
    private lateinit var c: ActivityController<PlayerActivity>
    private val a get() = c.get()
    @Before fun codecs() { Player.decoders(); org.robolectric.Shadows.shadowOf(org.robolectric.RuntimeEnvironment.getApplication().packageManager).setSystemFeature(android.content.pm.PackageManager.FEATURE_PICTURE_IN_PICTURE, true) }
    @After fun close() { c.pause().stop().destroy() }

    private fun light(p: Int) = listOf(Color.red(p) to 0.2126, Color.green(p) to 0.7152, Color.blue(p) to 0.0722).sumOf { (v, k) -> k * (v / 255.0).let { if (it <= 0.04045) it / 12.92 else ((it + 0.055) / 1.055).pow(2.4) } }
    private fun contrast(x: Int, y: Int) = (max(light(x), light(y)) + 0.05) / (min(light(x), light(y)) + 0.05)
    private fun box(v: View) = Rect(0, 0, v.width, v.height).also { (a.window.decorView as ViewGroup).offsetDescendantRectToMyCoords(v, it) }
    private fun shown(v: View): Boolean = v.visibility == View.VISIBLE && (v.parent as? View)?.let { it === a.window.decorView || shown(it) } != false
    private fun texts() = Player.views(Player.content(a)).filterIsInstance<TextView>().filter { shown(it) && it.text.isNotEmpty() && it.width > 0 }

    /** every text against the glass around its letters: the glass shines, so the lightest tenth of it counts */
    private fun readable(b: Bitmap, where: String) {
        for (t in texts()) {
            val r = Rect(); if (!t.getGlobalVisibleRect(r) || r.width() < t.width * 0.9f) continue // (scrolled away on a narrow window)
            val all = ArrayList<Int>()
            for (y in r.top + r.height() / 4 until r.bottom - r.height() / 4 step 2) for (x in r.left + r.height() / 4 until r.right - r.height() / 4 step 2) all.add(b.getPixel(x, y))
            val ground = all.map { contrast(it, t.currentTextColor) }.filter { it > 1.5 }.sorted() // (the rest are the letters)
            assertTrue("«${t.text}» cannot be seen on $where", ground.size * 2 > all.size)
            assertTrue("«${t.text}» on $where: ${ground[ground.size / 10]}", ground[ground.size / 10] >= 4.5)
        }
    }

    private fun look(name: String) {
        c = Player.open { putExtra("title", "الرحلة الطويلة إلى آخر الجزيرة") }
        val player: ExoPlayer = Player.get(a, "player")
        assertTrue(Player.until { player.isPlaying }); assertTrue(Player.until { Player.get<TextView>(a, "time").text.isNotEmpty() })
        val dp = a.resources.displayMetrics.density
        Player.call(a, "say", "✨ 640×360 → 1440p عصبي (NPU 8bit 640×360)  25ms"); Player.get<TextView>(a, "qualityBtn").text = "تلقائي 360p"
        Player.get<TextView>(a, "audioBtn").apply { visibility = View.VISIBLE; text = "العربية" } // (a film in two languages: the fullest row)
        ShadowLooper.idleMainLooper()
        assertTrue("CC is out of sight", Rect().let { r -> Player.get<View>(a, "ccBtn").let { it.getGlobalVisibleRect(r) && r.width() == it.width } })
        assertTrue(Regex("\\d:\\d\\d / 0:08").matches(Player.get<TextView>(a, "time").text)) // app-tour.py reads the film's place from it
        val all = Player.views(Player.content(a)).filter { it.isClickable && shown(it) }
        assertTrue(all.size >= 8)
        for (v in all.filterIsInstance<TextView>()) {
            assertTrue("«${v.text}» ${v.width / dp}x${v.height / dp}", v.width >= 48 * dp - 1 && v.height >= 48 * dp - 1)
            assertTrue("no name: «${v.text}»", v.text.any { it.isLetterOrDigit() } || v.contentDescription != null || v.text.toString() in listOf("⏸", "▶"))
        }
        for ((back, colour) in listOf("white" to Color.WHITE, "black" to Color.BLACK)) {
            val film = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888).apply { eraseColor(colour) }
            readable(Player.shot(a, "$name-$back", film), back)
        }
        val film = System.getenv("FILM")?.let { Player.picture(File(it)) }
        Player.shot(a, "$name-film", film)
        // an error in the middle of the film: why, and the way on
        player.createMessage { _, _ -> throw ExoPlaybackException.createForUnexpected(IllegalStateException("decoder gone")) }.send()
        val notice: View = Player.get(a, "notice")
        assertTrue(Player.until { notice.visibility == View.VISIBLE })
        ShadowLooper.idleMainLooper()
        assertTrue("the message is cut", box(notice).let { it.left >= 0 && it.right <= a.window.decorView.width && it.top >= 0 && it.bottom <= a.window.decorView.height })
        readable(Player.shot(a, "$name-error", film), "error")
        texts().first { it.text == "إعادة المحاولة" }.performClick()
        assertTrue("it did not go on", Player.until(8000) { player.isPlaying }); assertEquals(View.GONE, notice.visibility)
    }

    @Config(qualifiers = "ar-ldrtl-w892dp-h412dp-land-xxhdpi") @Test fun wide412() = look("land412")
    @Config(qualifiers = "w800dp-h360dp-land-xxhdpi") @Test fun wide360() = look("land360")
    @Config(qualifiers = "ar-ldrtl-w412dp-h892dp-port-xxhdpi") @Test fun narrow412() = look("port412")
    @Config(qualifiers = "w360dp-h740dp-port-xxhdpi") @Test fun narrow360() = look("port360")

    @Config(qualifiers = "ar-ldrtl-w892dp-h412dp-land-xxhdpi") @Test fun theMenuOverAFilmIsNotBlurredFrameByFrame() {
        c = Player.open(); assertTrue(Player.until { Player.get<ExoPlayer>(a, "player").isPlaying })
        Player.call(a, "pickSubSize"); ShadowLooper.idleMainLooper()
        val w = ShadowDialog.getLatestDialog().window!!
        assertEquals(0, w.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_BLUR_BEHIND)
        Player.shot(a, "menu", null, w)
    }
    @Config(qualifiers = "w892dp-h412dp-land-xxhdpi") @Test fun theAiButtonGlowsOnlyWhileAModelDraws() {
        c = Player.open(); val ai: TextView = Player.get(a, "aiBtn")
        Player.call(a, "say", "640×360  تجهيز النموذج العصبي 640×360…"); assertEquals(null, ai.background)
        Player.call(a, "say", "✨ 640×360 → 1440p عصبي (NPU 8bit 640×360)  25ms"); assertTrue(ai.background != null)
        Player.call(a, "say", "640×360  AI مطفأ"); assertEquals(null, ai.background)
    }
}
