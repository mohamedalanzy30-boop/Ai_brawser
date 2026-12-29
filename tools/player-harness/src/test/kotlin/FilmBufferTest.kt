import android.app.ActivityManager
import android.content.Context
import android.media.MediaCodecInfo
import android.media.MediaFormat
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.upstream.DefaultAllocator
import com.aib.browser.FilmBuffer
import com.aib.browser.PlayerActivity
import com.sun.net.httpserver.HttpServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.shadows.MediaCodecInfoBuilder
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowMediaCodecList
import java.io.IOException
import java.net.InetSocketAddress
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** What the real player holds in memory while it loads a long film from a server faster than the film plays. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w892dp-h412dp-land-xxhdpi", manifest = Player.MANIFEST)
class FilmBufferTest {
    private lateinit var c: ActivityController<PlayerActivity>
    private lateinit var server: HttpServer
    private val threads = Executors.newCachedThreadPool()
    private val player: ExoPlayer get() = Player.get(c.get(), "player")
    private val allocator: DefaultAllocator get() = DefaultLoadControl::class.java.getDeclaredField("allocator").apply { isAccessible = true }.get(Player.get(Player.get(player, "internalPlayer"), "loadControl")) as DefaultAllocator

    /** /<Mbps>: up to an hour of sound without compression at that rate (its bytes are its bitrate, no video encoder needed) */
    @Before fun films() {
        Player.decoders()
        val raw = MediaFormat().apply { setString(MediaFormat.KEY_MIME, "audio/raw"); setInteger(MediaFormat.KEY_CHANNEL_COUNT, 4); setInteger(MediaFormat.KEY_SAMPLE_RATE, 48000) }
        ShadowMediaCodecList.addCodec(MediaCodecInfoBuilder.newBuilder().setName("test.raw").setCapabilities(MediaCodecInfoBuilder.CodecCapabilitiesBuilder.newBuilder().setMediaFormat(raw).setProfileLevels(arrayOf(MediaCodecInfo.CodecProfileLevel())).build()).build())
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0); server.executor = threads
        server.createContext("/") { x ->
            val rate = (x.requestURI.path.drop(1).toDouble() * 1e6 / (4 * 24)).toInt(); val frame = 12; val size = minOf(3600L * rate, 1_900_000_000L / frame) * frame // (a WAV file says its size in 32 bits)
            val head = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).put("RIFF".toByteArray()).putInt((36 + size).toInt()).put("WAVEfmt ".toByteArray())
                .putInt(16).putShort(1).putShort(4).putInt(rate).putInt(rate * frame).putShort(frame.toShort()).putShort(24).put("data".toByteArray()).putInt(size.toInt()).array()
            val from = x.requestHeaders.getFirst("Range")?.let { Regex("bytes=(\\d+)-").find(it)!!.groupValues[1].toLong() } ?: 0L
            x.responseHeaders.add("Content-Type", "audio/wav"); x.responseHeaders.add("Accept-Ranges", "bytes"); x.responseHeaders.add("Content-Range", "bytes $from-${43 + size}/${44 + size}")
            x.sendResponseHeaders(if (x.requestHeaders.containsKey("Range")) 206 else 200, 44 + size - from)
            try { x.responseBody.use { o -> if (from < 44) o.write(head, from.toInt(), 44 - from.toInt()); val b = ByteArray(1 shl 16); while (true) o.write(b) } } catch (e: IOException) { } // the player has enough, or closed
        }
        server.start()
    }
    @After fun close() { c.pause().stop().destroy(); server.stop(0); threads.shutdownNow() }

    private fun open(mbps: Int) { c = Player.open("http://127.0.0.1:${server.address.port}/$mbps"); player.playWhenReady = false }
    private fun held() = (allocator.totalBytesAllocated.toLong() + allocator.unusedBytesAllocated) shr 20
    private fun ahead() = player.totalBufferedDuration / 1000
    /** the phone's free memory, over the 500 MB under which Android closes apps */
    private fun phoneCanSpare(mb: Int) {
        val m = ActivityManager.MemoryInfo().apply { totalMem = 12000L shl 20; threshold = 500L shl 20; availMem = (500L + mb) shl 20 }
        shadowOf(RuntimeEnvironment.getApplication().getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager).setMemoryInfo(m)
    }
    /** loads until the player wants no more: MB held */
    private fun fill(): Long {
        var last = -1; var still = 0
        assertTrue("it never stopped loading", Player.until(60_000) { val n = allocator.totalBytesAllocated; if (n == last && n > 0) still++ else still = 0; last = n; still > 60 })
        return held()
    }
    /** two looks of the player at the phone's memory */
    private fun looks() = ShadowLooper.idleMainLooper(2 * FilmBuffer.LOOK_EVERY_MS + 1000, TimeUnit.MILLISECONDS)

    /** the minutes kept ahead, as they were with a fixed 300 MB and 2 minutes behind: 10, 6.4 and 2.2 (measured the same way) */
    @Test fun aWeakConnectionHasAsMuchAheadAsBefore() {
        phoneCanSpare(1024) // 256 MB for the film: a phone whose apps get a heap of 512 MB
        for ((mbps, min) in listOf(2 to 10.0, 5 to 6.0, 10 to 2.4)) {
            open(mbps); fill(); player.seekTo(120_000); val mb = fill(); val m = ahead() / 60.0
            println("AHEAD $mbps Mbps: $mb MB, %.1f min".format(m)); assertTrue("$mbps Mbps: only $m min", m >= min - 0.05); assertTrue("$mb MB", mb <= 257)
            c.pause().stop().destroy()
        }
        open(2)
    }

    @Test fun aFilmTakesNoMoreThanThePhoneCanSpare() {
        phoneCanSpare(400); open(10)
        val mb = fill(); assertTrue("$mb MB of a phone that can spare 100 for it", mb in 95..101)
    }

    /** memory runs short while the film plays: it gives back, plays on with what it needs, and loads ahead again afterwards */
    @Test fun shortOfMemoryTheFilmGivesBackAndPlaysOn() {
        phoneCanSpare(1200); open(10); val before = fill(); assertTrue("$before MB", before > 250)
        phoneCanSpare(-100); looks(); player.seekTo(player.currentPosition + 190_000); looks(); val short = fill()
        assertTrue("$before MB before, $short MB when the phone has none left", short < before * 0.6); assertTrue("only ${ahead()} s ahead", ahead() >= 30)
        assertEquals("the film goes on", androidx.media3.common.Player.STATE_READY, player.playbackState); assertEquals(null, player.playerError)
        phoneCanSpare(1200); looks(); assertTrue("it loads ahead again", fill() > 250)
    }

    /** a film of so many bits that the smallest limit holds 22 s of it */
    @Test fun halfAMinuteAheadIsKeptAtAnyBitrate() { phoneCanSpare(0); open(18); fill(); assertTrue("${ahead()} s", ahead() in 29..32) }

    @Test fun theThirdFilmTakesNoMoreThanTheFirst() {
        phoneCanSpare(400)
        fun heap(): Long { for (i in 0 until 4) { System.gc(); Thread.sleep(50) }; val r = Runtime.getRuntime(); return (r.totalMemory() - r.freeMemory()) shr 20 }
        val used = (1..3).map { open(10); fill(); val mb = heap(); if (it < 3) { c.get().finish(); c.pause().stop().destroy(); Player.until(500) { false }; println("closed: ${heap()} MB") }; mb }
        println("FILMS $used"); assertTrue("the app's heap with the first, second and third film open: $used MB", used[2] <= used[0] * 1.1)
    }
}
