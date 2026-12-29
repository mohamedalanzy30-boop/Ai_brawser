import android.content.Intent
import android.view.MotionEvent
import android.widget.TextView
import androidx.media3.common.C
import androidx.media3.common.Player.STATE_IDLE
import androidx.media3.exoplayer.ExoPlaybackException
import androidx.media3.exoplayer.ExoPlayer
import com.aib.browser.ActionLog
import com.aib.browser.PlayerActivity
import com.aib.browser.Resume
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import java.lang.reflect.InvocationTargetException
import java.lang.reflect.Proxy

/** The real player with the real Media3: a film plays, an error can be retried, streams without a length and live ones. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w892dp-h412dp-land-xxhdpi", manifest = Player.MANIFEST)
class PlayerPlaysTest {
    private lateinit var c: ActivityController<PlayerActivity>
    private val calls = ArrayList<String>()
    private val a get() = c.get()
    private val player: ExoPlayer get() = Player.get(a, "player")
    @Before fun codecs() = Player.decoders()
    @After fun close() { c.pause().stop().destroy() }
    private fun play(extras: Intent.() -> Unit = {}) { c = Player.open(extras = extras); assertTrue("the film did not play", Player.until { player.isPlaying }) }

    /** the player gives [answers] instead of its own; the calls that move it are only written down */
    private fun pretend(answers: Map<String, Any>): ExoPlayer {
        val real = player
        val p = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(ExoPlayer::class.java)) { _, m, args ->
            if (m.name.startsWith("seekTo")) { calls.add(m.name + (args?.joinToString(prefix = " ") ?: "")); null }
            else answers[m.name] ?: try { m.invoke(real, *(args ?: emptyArray())) } catch (e: InvocationTargetException) { throw e.targetException }
        }
        a.javaClass.getDeclaredField("player").apply { isAccessible = true }.set(a, p)
        return real
    }

    @Test fun aFilmPlaysAtItsOwnSize() {
        play(); assertTrue(synchronized(PlayerActivity.log) { PlayerActivity.log.any { "640x360" in it } })
    }

    @Test fun afterAnErrorThePlayButtonLoadsTheFilmAgain() {
        play()
        player.createMessage { _, _ -> throw ExoPlaybackException.createForUnexpected(IllegalStateException("decoder gone")) }.send()
        assertTrue(Player.until { player.playbackState == STATE_IDLE })
        Player.get<TextView>(a, "playBtn").performClick()
        assertTrue("the film stayed dead: ${player.playbackState}", Player.until(8000) { player.isPlaying })
    }

    @Test fun tenSecondsOnInAStreamWithoutALength() {
        play(); pretend(mapOf("getDuration" to C.TIME_UNSET, "getCurrentPosition" to 90_000L))
        val root = Player.content(a).getChildAt(0)
        for (i in 0..1) for (e in intArrayOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) root.dispatchTouchEvent(MotionEvent.obtain(0, 0, e, root.width * 0.9f, root.height * 0.45f, 0))
        assertEquals(listOf("seekTo 100000"), calls)
    }

    @Test fun aLiveStreamStartsLiveAndIsNotKeptForLater() {
        play { putExtra("pos", 1L) }
        val real = pretend(mapOf("isCurrentMediaItemLive" to true, "getDuration" to 600_000L, "getCurrentPosition" to 90_000L))
        real.setMediaItem(real.currentMediaItem!!)
        assertTrue("it waits at the page's time", Player.until(5000) { "seekToDefaultPosition" in calls })
        a.finish()
        assertEquals(0L, Resume.position(a, "https://films.example/watch/1"))
        assertEquals("the page's own time is given back", 1L, shadowOf(a).resultIntent.getLongExtra("pos", -1))
    }

    @Test fun aModelTooSlowInItsTestIsInTheProblemsLog() {
        play(); ActionLog.clear()
        PlayerActivity.addLog("[player] SR 640x360 test run on npu-w8a8 (realesr-x4v3-640x360-w8a8qat.onnx): 61ms per frame, 8-bit output (scale 0.0063, zero 38)")
        assertTrue(ActionLog.list().any { "أبطأ من 55ms" in it.detail })
    }
}
