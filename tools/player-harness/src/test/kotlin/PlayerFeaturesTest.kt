import android.app.PictureInPictureParams
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.view.MotionEvent
import android.view.View
import android.widget.TextView
import androidx.media3.exoplayer.ExoPlayer
import com.aib.browser.PlayerActivity
import com.aib.browser.Resume
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.util.concurrent.TimeUnit

/** Every button and gesture of the app's own player does its work in it, on a film that plays (not only over the site's player). */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w892dp-h412dp-land-xxhdpi", manifest = Player.MANIFEST)
class PlayerFeaturesTest {
    private lateinit var c: ActivityController<PlayerActivity>
    private val a get() = c.get()
    private val player: ExoPlayer get() = Player.get(a, "player")
    private val prefs get() = RuntimeEnvironment.getApplication().getSharedPreferences("enhance", Context.MODE_PRIVATE)
    @Before fun codecs() { Player.decoders(); shadowOf(RuntimeEnvironment.getApplication().packageManager).setSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE, true) }
    @After fun close() { c.pause().stop().destroy() }

    private fun play(extras: Intent.() -> Unit = {}) { c = Player.open(extras = extras); assertTrue("the film did not play", Player.until { player.isPlaying }) }
    private fun button(name: String): TextView = Player.get(a, name)
    private fun named(d: String) = Player.views(Player.content(a)).first { it.contentDescription == d }
    private val controls: View get() = Player.get(a, "controls")
    private val root get() = Player.content(a).getChildAt(0)
    private fun touch(e: Int, x: Float, y: Float) = root.dispatchTouchEvent(MotionEvent.obtain(0, 0, e, root.width * x, root.height * y, 0))
    private fun tap(x: Float) { touch(MotionEvent.ACTION_DOWN, x, 0.45f); touch(MotionEvent.ACTION_UP, x, 0.45f) }
    private fun swipeUp(x: Float) { touch(MotionEvent.ACTION_DOWN, x, 0.7f); for (y in listOf(0.6f, 0.5f, 0.4f)) touch(MotionEvent.ACTION_MOVE, x, y); touch(MotionEvent.ACTION_UP, x, 0.4f) }
    private fun later(ms: Long) = ShadowLooper.idleMainLooper(ms, TimeUnit.MILLISECONDS)

    @Test fun speedSoundAndAiButtons() {
        play()
        button("speedBtn").performClick(); assertEquals(1.25f, player.playbackParameters.speed); assertEquals("1.25×", button("speedBtn").text)
        val sound = button("eqBtn").text; button("eqBtn").performClick()
        assertTrue(button("eqBtn").text != sound); assertEquals("kept for the next film", 1, prefs.getInt("sound", 0))
        assertEquals("AI ✓", button("aiBtn").text); button("aiBtn").performClick()
        assertEquals("AI ✗", button("aiBtn").text); assertFalse(Player.get(a, "aiWanted"))
    }

    @Test fun pauseAndPlay() {
        play(); button("playBtn").performClick(); assertTrue(Player.until { !player.isPlaying }); assertEquals("▶", button("playBtn").text)
        button("playBtn").performClick(); assertTrue(Player.until { player.isPlaying }); assertEquals("⏸", button("playBtn").text)
    }

    @Test fun doubleTapsAndSwipes() {
        play(); button("playBtn").performClick(); assertTrue(Player.until { !player.isPlaying })
        player.seekTo(3000); tap(0.9f); tap(0.9f); assertTrue("+10 s (to the end of a short clip): ${player.currentPosition}", player.currentPosition > 7000)
        later(1000); tap(0.1f); tap(0.1f); assertEquals("-10 s", 0L, player.currentPosition)
        later(1000)
        val am = a.getSystemService(Context.AUDIO_SERVICE) as AudioManager; am.setStreamVolume(AudioManager.STREAM_MUSIC, 3, 0)
        swipeUp(0.9f); assertTrue("volume ${am.getStreamVolume(AudioManager.STREAM_MUSIC)}", am.getStreamVolume(AudioManager.STREAM_MUSIC) > 3)
        assertTrue(a.window.attributes.screenBrightness < 0f)
        swipeUp(0.1f); assertTrue("brightness ${a.window.attributes.screenBrightness}", a.window.attributes.screenBrightness > 0.6f)
    }

    @Test fun subtitlesOfThePageAreShown() {
        val vtt = File.createTempFile("film", ".vtt").apply { writeText("WEBVTT\n\n00:00:00.000 --> 00:00:08.000\nمرحبا\n") }
        play { putStringArrayListExtra("subs", arrayListOf(vtt.toURI().toString())) }
        button("ccBtn").performClick(); ShadowLooper.idleMainLooper()
        val menu = ShadowDialog.getLatestDialog() as android.app.AlertDialog
        val rows = (0 until menu.listView.adapter.count).map { menu.listView.adapter.getItem(it).toString() }
        assertEquals("بدون ترجمة", rows.first()); assertTrue("$rows", rows.any { it.startsWith("حجم الخط") } && rows.any { it.startsWith("الخلفية") } && rows.any { it.startsWith("التوقيت") })
        menu.listView.performItemClick(null, 1, 1)
        val sub: TextView = Player.get(a, "subView")
        assertTrue("no line on the film", Player.until(8000) { sub.visibility == View.VISIBLE && sub.text.toString() == "مرحبا" })
    }

    /** PGS (Blu-ray rips; DVB and VobSub are pictures too) has no text: the line is a picture, and it was never drawn. */
    @Test fun pictureSubtitlesAreDrawnInTheirPlace() {
        c = Player.open(url = File(javaClass.getResource("/pgs-film.mkv")!!.toURI()).toURI().toString())
        assertTrue("the film did not play", Player.until { player.isPlaying })
        var pictures = 0
        player.addListener(object : androidx.media3.common.Player.Listener {
            override fun onCues(cueGroup: androidx.media3.common.text.CueGroup) { pictures = cueGroup.cues.count { it.bitmap != null } }
        })
        button("ccBtn").performClick(); ShadowLooper.idleMainLooper()
        (ShadowDialog.getLatestDialog() as android.app.AlertDialog).listView.performItemClick(null, 1, 1)
        button("playBtn").performClick(); player.seekTo(1000) // (the film may have run past the line while the menu opened)
        assertTrue("the player got no picture cue", Player.until(8000) { pictures == 1 })
        Player.call(a, "bars", false); later(100)
        // the film is 16:9 in a wider window: its height fills it, the box sits where the plane puts it
        val shot = Player.shot(a, "pgs", null)
        val h = shot.height.toFloat(); val w = h * 16 / 9; val left = (shot.width - w) / 2
        fun white(x: Float, y: Float) = shot.getPixel((left + w * x).toInt(), (h * y).toInt()).let { android.graphics.Color.red(it) > 200 && android.graphics.Color.green(it) > 200 && android.graphics.Color.blue(it) > 200 }
        assertTrue("middle of the box", white(0.5f, 930 / 1080f))
        assertTrue("its corners", white(665 / 1920f, 885 / 1080f) && white(1255 / 1920f, 975 / 1080f))
        assertFalse("outside it", white(640 / 1920f, 930 / 1080f) || white(0.5f, 860 / 1080f) || white(0.5f, 1000 / 1080f))
        // with the buttons up it goes above the bottom ones
        Player.call(a, "showControls"); later(100)
        val up = Player.shot(a, "pgs-buttons", null); val bottom = up.height - (70 * a.resources.displayMetrics.density).toInt()
        assertTrue("above the buttons", android.graphics.Color.red(up.getPixel((left + w * 0.5f).toInt(), bottom - 20)) > 200)
        // subtitles off: the picture goes
        button("ccBtn").performClick(); ShadowLooper.idleMainLooper()
        (ShadowDialog.getLatestDialog() as android.app.AlertDialog).listView.performItemClick(null, 0, 0)
        assertTrue("it stayed", Player.until(8000) { pictures == 0 })
    }

    /** A film whose sound this phone cannot decode plays silent: the line that says why stays under the pipeline's own words. */
    @Test fun theSilentFilmKeepsItsReason() {
        c = Player.open(url = File(javaClass.getResource("/ac3-film.mp4")!!.toURI()).toURI().toString())
        assertTrue("the film did not play", Player.until { player.isPlaying })
        val status = button("status")
        assertTrue("never said: ${status.text}", Player.until(8000) { "غير مدعوم" in status.text })
        Player.call(a, "say", "640×360  AI مطفأ") // what the pipeline says twice a second
        assertTrue("${status.text}", "غير مدعوم" in status.text && "AI مطفأ" in status.text)
    }

    @Test fun theSmallWindowHasAButton() {
        play(); named("نافذة مصغّرة").performClick()
        assertTrue(a.isInPictureInPictureMode)
    }

    @Test fun theLockKeepsTouchesAndBackFromTheFilm() {
        play(); val at = { player.currentPosition }
        named("قفل الشاشة").performClick(); later(100)
        val unlock = button("unlockBtn")
        assertEquals(View.GONE, controls.visibility); assertEquals(View.VISIBLE, unlock.visibility)
        later(4000); assertEquals("it steps aside", View.GONE, unlock.visibility)
        val v = a.window.attributes.screenBrightness; val p = at(); tap(0.1f); tap(0.1f); swipeUp(0.1f); later(1000)
        assertTrue("sought", at() >= p); assertEquals(v, a.window.attributes.screenBrightness); assertEquals(View.GONE, controls.visibility)
        @Suppress("DEPRECATION") a.onBackPressed()
        assertFalse("Back left the film", a.isFinishing); assertEquals(View.VISIBLE, unlock.visibility); assertTrue(player.isPlaying)
        unlock.performClick(); later(100)
        assertEquals(View.VISIBLE, controls.visibility); assertEquals(View.GONE, Player.get<View>(a, "shield").visibility)
    }

    @Test fun theBrowsersSettingsReachTheFilm() {
        prefs.edit().putBoolean("brightness", true).commit()
        play { putExtra("enhance", false) }
        assertEquals("«سطوع أعلى في ملء الشاشة»", 1f, a.window.attributes.screenBrightness)
        assertEquals("enhancement is off for this site", "AI ✗", button("aiBtn").text)
    }

    /** Buttons that are down are not rewritten (each new text lays the whole window out again); up again, they are current. */
    @Test fun hiddenButtonsAreNotRewritten() {
        play(); button("playBtn").performClick(); assertTrue(Player.until { !player.isPlaying }); later(600)
        Player.call(a, "say", "first"); val status = button("status"); val time = button("time")
        assertEquals("first", status.text.toString())
        Player.call(a, "bars", false); val was = time.text.toString()
        player.seekTo(6000); later(1100); Player.call(a, "say", "second")
        assertEquals("the hidden status line", "first", status.text.toString())
        assertEquals("the hidden clock", was, time.text.toString())
        Player.call(a, "showControls")
        assertEquals("second", status.text.toString()); assertTrue("${time.text}", time.text.toString().startsWith("0:06"))
    }

    /** «فلاتر»: one tick is kept for the next film; without a touch the setting stays unwritten (the default may change) */
    /** a model stopped after it killed the app (ModelGuard): Settings say so and allow it again; no such row otherwise */
    @Test fun aStoppedModelIsAllowedAgainInSettings() {
        play(); val app = RuntimeEnvironment.getApplication()
        fun row(): View? { val col = android.widget.LinearLayout(a); com.aib.browser.MediaGlue.settings(a, col); return Player.views(col).firstOrNull { it is TextView && it.text == "نموذج موقوف بعد عطل" } }
        assertEquals("nothing is stopped", null, row())
        app.getSharedPreferences("npu_guard", 0).edit().putStringSet("off", setOf("${com.aib.media.DeviceProfiles.appVersion(app)}|a.onnx", "-1|of an older version.onnx")).commit()
        assertEquals(listOf("a.onnx"), com.aib.media.ModelGuard.stopped(app))
        (row()!!.parent as View).performClick(); later(300)
        val all = Player.views(ShadowDialog.getLatestDialog().window!!.decorView).filterIsInstance<TextView>()
        assertTrue(all.any { "a.onnx" in it.text }); all.first { it.text == "إعادته" }.performClick(); later(300)
        assertEquals(emptyList<String>(), com.aib.media.ModelGuard.stopped(app)); assertEquals(null, row())
    }

    @Test fun theFiltersMenu() {
        play(); assertFalse(prefs.contains("videoFx")); button("fxBtn").performClick(); ShadowLooper.idleMainLooper()
        val menu = ShadowDialog.getLatestDialog() as android.app.AlertDialog
        assertTrue("the first one repairs, so it starts on", menu.listView.isItemChecked(0))
        menu.listView.performItemClick(menu.listView.getChildAt(0), 0, 0); assertEquals(0, prefs.getInt("videoFx", -1) and 1)
        menu.listView.performItemClick(menu.listView.getChildAt(0), 0, 0); assertEquals(1, prefs.getInt("videoFx", -1) and 1)
    }

    @Test fun theFilmGoesOnWhereItWasLeft() {
        play { putExtra("pos", 4000L) }
        assertTrue("from ${player.currentPosition}", player.currentPosition >= 4000)
        a.finish(); assertTrue("the page's player gets the place", shadowOf(a).resultIntent.getLongExtra("pos", 0) >= 4000)
        Resume.save(a, "https://films.example/watch/1", "فيلم", 60_000, 600_000); assertEquals(60_000L, Resume.position(a, "https://films.example/watch/1"))
    }
}
