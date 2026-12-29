import android.content.Intent
import android.graphics.SurfaceTexture
import android.os.Bundle
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.TextView
import androidx.media3.common.Player.STATE_IDLE
import androidx.media3.common.Player.STATE_READY
import androidx.media3.common.VideoSize
import androidx.media3.exoplayer.ExoPlayer
import com.aib.browser.OpenPlayers
import com.aib.browser.PlayerActivity
import com.aib.browser.Resume
import com.aib.media.SrPipeline
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowSurfaceView
import org.robolectric.util.ReflectionHelpers
import java.lang.reflect.Proxy
import java.util.concurrent.CountDownLatch

/** What Android does to a film in the middle of it: the real PlayerActivity with the media engine drawing to its surface. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w892dp-h412dp-land-xxhdpi", manifest = Player.MANIFEST,
    shadows = [Screen::class, GlSaysYes::class, CpuNpu::class, TinyPack::class], instrumentedPackages = ["com.aib.media"])
class LifecycleTest {
    private lateinit var c: ActivityController<PlayerActivity>
    private var server: FilmServer? = null
    private val a get() = c.get()
    private val player: ExoPlayer get() = Player.get(a, "player")
    private val renderer: SrPipeline? get() = Player.get(a, "renderer")
    private val app get() = RuntimeEnvironment.getApplication()
    private val marks get() = app.getSharedPreferences("npu_guard", 0).all.keys.filter { it.startsWith("mark.") }
    private val said get() = Player.get<TextView>(a, "noticeText").text.toString()

    @Before fun phone() { FakePhone.fresh(); Player.decoders(); Resume.remove(app, PAGE) }
    @After fun end() { CpuNpu.compiling?.countDown(); val r = renderer; if (!a.isDestroyed) leave(); server?.close(); r?.let { FakePhone.over(it) } }

    private fun open(url: String = Player.clip.toURI().toString(), extras: Intent.() -> Unit = {}) { c = Player.open(url, extras) }
    /** the window's surface comes, changes size and goes: what SurfaceView tells the player */
    private val holder by lazy { val s = Surface(SurfaceTexture(1)); Proxy.newProxyInstance(javaClass.classLoader, arrayOf(SurfaceHolder::class.java)) { _, m, _ -> if (m.name == "getSurface") s else null } as SurfaceHolder }
    private fun callbacks() = (shadowOf(Player.get<SurfaceView>(a, "surfaceView")) as ShadowSurfaceView).fakeSurfaceHolder.callbacks
    private fun surface(there: Boolean) = callbacks().forEach { if (there) { it.surfaceCreated(holder); it.surfaceChanged(holder, 1, 2676, 1236) } else it.surfaceDestroyed(holder) }
    /** the decoder's next frame, drawn */
    private fun frame(): Boolean {
        val n = Screen.swaps.get(); val r = renderer!!
        if (!Player.until { ReflectionHelpers.getField<SurfaceTexture?>(ReflectionHelpers.getField(r, "source"), "st") != null }) return false
        val st = ReflectionHelpers.getField<SurfaceTexture>(ReflectionHelpers.getField(r, "source"), "st")
        ReflectionHelpers.callStaticMethod<Any>(SurfaceTexture::class.java, "postEventFromNative", ReflectionHelpers.ClassParameter.from(java.lang.ref.WeakReference::class.java, java.lang.ref.WeakReference(st)))
        return Player.until { Screen.swaps.get() > n }
    }
    private fun model(r: SrPipeline) = r.enhancer.buckets[0]
    private fun threadOf(r: SrPipeline) = ReflectionHelpers.getField<Thread>(r, "thread")
    /** the film plays, and its decoder has said how large the picture is (Robolectric's never does) */
    private fun playing() {
        assertTrue("the film does not play", Player.until { player.isPlaying })
        ReflectionHelpers.setField(player, "videoSize", VideoSize(640, 360)); renderer!!.setVideoSize(640, 360, 1f)
    }
    /** Back: the activity ends as Android ends it, its surface with it */
    private fun leave() { if (!a.isFinishing) a.finish(); c.pause(); c.stop(); if (renderer != null) surface(false); c.destroy() }

    @Test fun closedWhileItsModelCompiles() {
        CpuNpu.compiling = CountDownLatch(1)
        open(); surface(true); playing(); assertTrue(frame())
        assertTrue("the compile did not start", Player.until { CpuNpu.opened.get() == 1 }); val r = renderer!!
        val t = System.nanoTime(); leave(); val ms = (System.nanoTime() - t) / 1_000_000
        assertTrue("leaving waited $ms ms for the compile", ms < 2000)
        assertTrue("the render thread waits for the compile", Player.until { !threadOf(r).isAlive })
        assertEquals("the compile still runs: its mark must be there", 1, marks.size)
        CpuNpu.compiling!!.countDown()
        assertTrue("the model was left open or marked", Player.until { marks.isEmpty() }); assertNull(model(r).session)
        CpuNpu.compiling = null
        open(); surface(true); playing(); assertTrue(frame()); assertTrue("the next film got no model", FakePhone.until { renderer!!.let { model(it).ready } })
    }

    @Test fun theSurfaceGoesAndComesBack() {
        open(); surface(true); playing(); assertTrue(frame()); val first = renderer!!
        assertTrue("no model", FakePhone.until { model(first).ready })
        c.pause(); c.stop(); surface(false) // Home
        assertNull(renderer); assertFalse(player.isPlaying); val at = player.currentPosition
        assertTrue("the old pipeline lives on", Player.until { !threadOf(first).isAlive })
        c.restart(); c.start(); c.resume(); surface(true)
        val second = renderer!!; assertTrue(second !== first)
        assertTrue("nothing is drawn on the new surface", frame())
        assertTrue("the model did not come back", FakePhone.until { model(second).ready }); assertEquals("opened a second time", 1, CpuNpu.opened.get())
        assertTrue("the place in the film: ${player.currentPosition}, was $at", Math.abs(player.currentPosition - at) < 100); assertFalse("it plays by itself behind the viewer's back", player.isPlaying)
        player.play(); assertTrue(Player.until { player.isPlaying && player.currentPosition > at })
    }

    /** gone and back in the same moment, several times (rotation of the phone, the lock screen): one pipeline is left */
    @Test fun aSurfaceThatFlickersLeavesOnePipeline() {
        open(); val all = ArrayList<SrPipeline>()
        repeat(6) { surface(true); all.add(renderer!!); if (it < 5) surface(false) }
        playing(); assertTrue(frame())
        assertTrue("old pipelines live on", Player.until { all.dropLast(1).none { threadOf(it).isAlive } }); assertTrue(threadOf(all.last()).isAlive)
        assertTrue(FakePhone.until { model(all.last()).ready })
    }

    @Test fun theSmallWindowIsClosed() {
        open(); surface(true); playing(); val live = OpenPlayers.live
        a.enterPictureInPictureMode(android.app.PictureInPictureParams.Builder().build())
        a.onPictureInPictureModeChanged(true, a.resources.configuration); c.pause()
        assertTrue("it plays on in the small window", player.playWhenReady); assertTrue(frame())
        val at = player.currentPosition; assertFalse(a.isFinishing)
        shadowOf(a).let { ReflectionHelpers.setField(org.robolectric.shadows.ShadowActivity::class.java, it, "isInPictureInPictureMode", false) }
        a.onPictureInPictureModeChanged(false, a.resources.configuration); c.stop() // the window's X
        assertTrue("the film goes on with no window", a.isFinishing); assertEquals(STATE_IDLE, player.playbackState)
        assertEquals("the browser still thinks a film is open", live - 1, OpenPlayers.live)
        assertTrue("the page's player gets the place", shadowOf(a).resultIntent.getLongExtra("pos", 0) >= at)
        val r = renderer!!; surface(false); c.destroy(); assertTrue("the pipeline lives on", Player.until { !threadOf(r).isAlive })
    }

    /** Android ends the app in the background, and the viewer comes back to the film from Recents */
    @Test fun theProcessIsKilledAndTheFilmComesBack() {
        server = FilmServer(); val film = server!!.film(2)
        open(film) { putExtra("pos", 60_000L) }; assertTrue(Player.until { player.playbackState == STATE_READY })
        player.seekTo(600_000); assertTrue(Player.until { player.playbackState == STATE_READY && player.currentPosition >= 600_000 })
        val state = Bundle(); val intent = a.intent; c.pause(); c.stop(); c.saveInstanceState(state)
        c.destroy() // (the process's own end has no callback; what the next one has is what was saved until here)
        c = org.robolectric.Robolectric.buildActivity(PlayerActivity::class.java, intent).also { it.get().setTheme(android.R.style.Theme_DeviceDefault_NoActionBar); it.setup(state) }
        assertTrue(Player.until { player.playbackState == STATE_READY }); assertTrue("back at ${player.currentPosition}", player.currentPosition >= 600_000)
    }

    @Test fun threeFilmsLeaveNothingBehind() {
        val old = ArrayList<SrPipeline>()
        repeat(3) { n ->
            open(); surface(true); playing(); assertTrue(frame()); val r = renderer!!; old.add(r)
            assertTrue("film ${n + 1} has no model", FakePhone.until { model(r).ready }); leave()
            assertTrue("film ${n + 1}: its render thread lives on", Player.until { !threadOf(r).isAlive })
            assertNull(model(r).session)
        }
        assertEquals("the model is opened once and kept", 1, CpuNpu.opened.get()); assertEquals(0, OpenPlayers.live)
        assertTrue("$marks", Player.until { marks.isEmpty() })
        // the loader and worker threads of a closed film end too
        assertTrue("threads left: ${old.map { workers(it) }}", Player.until { old.all { workers(it) == 0 } })
    }
    private fun workers(r: SrPipeline) = listOf("loader", "pool").count { f -> !ReflectionHelpers.getField<java.util.concurrent.ExecutorService>(r.enhancer, f).isTerminated }

    /**
     * paused in a tunnel: the player goes on asking, and the rest loads once the network is back, with nothing to press. (Robolectric's
     * sound output takes what is loaded at once, so here the film is at the end of its loaded part from the start: the hard case.)
     */
    @Test fun theNetworkGoesWhileTheFilmIsPaused() {
        server = FilmServer(); val s = server!!; s.most = 20L * 250_000 // 20 s of the film
        open(s.film(2)); assertTrue(Player.until { player.currentPosition > 0 }); player.pause(); s.down = true
        assertTrue(Player.until { s.refused.get() > 0 }); Player.until(4_000) { false }
        val n = s.refused.get(); assertTrue("it no longer asks", Player.until { s.refused.get() > n }); assertFalse(player.playWhenReady)
        s.most = Long.MAX_VALUE; s.down = false; assertTrue("it does not load again: ${player.playerError}", Player.until { player.playbackState == STATE_READY })
        player.play(); assertTrue("it stopped at ${player.currentPosition}: ${player.playerError}", Player.until(40_000) { player.currentPosition > 30_000 })
    }

    /** the network is gone when the loaded part ends; the viewer pauses while the player tries again: it stays paused, at its place */
    @Test fun pausedDuringTheWaitForTheNetwork() {
        server = FilmServer(); server!!.most = 8L * 250_000
        open(server!!.film(2)); assertTrue(Player.until { player.currentPosition > 0 }); server!!.down = true
        assertTrue("no error: ${player.currentPosition}", Player.until(60_000) { player.playerError != null }); val at = player.currentPosition
        assertTrue(said, "انقطع الاتصال" in said)
        player.pause(); server!!.most = Long.MAX_VALUE; server!!.down = false
        assertTrue("never tried again", Player.until(40_000) { player.playbackState == STATE_READY })
        assertFalse(player.isPlaying); assertTrue("at ${player.currentPosition}, was $at", Math.abs(player.currentPosition - at) < 1500)
        player.play(); assertTrue(Player.until(30_000) { player.currentPosition > at + 3000 })
    }

    private companion object { const val PAGE = "https://films.example/watch/1" }
}
