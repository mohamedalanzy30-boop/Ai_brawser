import android.media.MediaCodecInfo
import android.media.MediaFormat
import org.robolectric.shadows.MediaCodecInfoBuilder
import org.robolectric.shadows.ShadowMediaCodecList
import java.io.IOException
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

/**
 * Long films from a server faster than they play: /<Mbps> is up to an hour of sound without compression at that rate (its bytes are its
 * bitrate, and no video encoder is needed). [most]: the connection breaks after so many bytes of the file, as a network that goes away does;
 * [down]: nobody answers.
 */
class FilmServer {
    @Volatile var most = Long.MAX_VALUE
    @Volatile var down = false
    val refused = AtomicInteger()
    private val server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
    fun film(mbps: Int) = "http://127.0.0.1:${server.localPort}/$mbps"
    fun close() = server.close()

    init {
        Player.decoders()
        val raw = MediaFormat().apply { setString(MediaFormat.KEY_MIME, "audio/raw"); setInteger(MediaFormat.KEY_CHANNEL_COUNT, 4); setInteger(MediaFormat.KEY_SAMPLE_RATE, 48000) }
        ShadowMediaCodecList.addCodec(MediaCodecInfoBuilder.newBuilder().setName("test.raw").setCapabilities(MediaCodecInfoBuilder.CodecCapabilitiesBuilder.newBuilder().setMediaFormat(raw).setProfileLevels(arrayOf(MediaCodecInfo.CodecProfileLevel())).build()).build())
        thread(isDaemon = true) { while (true) { val s = try { server.accept() } catch (e: IOException) { break }; thread(isDaemon = true) { try { serve(s) } catch (e: IOException) { } finally { s.close() } } } } // (IOException: the player has enough, or closed)
    }
    private fun serve(s: Socket) {
        s.setSoLinger(true, 0) // closing is a reset: an end without one is the end of the file to desktop Java (Android's own client refuses both)
        if (down) { refused.incrementAndGet(); return }
        val ask = s.getInputStream().bufferedReader().let { r -> generateSequence { r.readLine()?.takeIf { it.isNotEmpty() } }.toList() }
        val from = ask.firstNotNullOfOrNull { Regex("(?i)range: bytes=(\\d+)-").find(it) }?.groupValues?.get(1)?.toLong()
        val frame = 12; val rate = (ask[0].split(" ")[1].drop(1).toDouble() * 1e6 / (8 * frame)).toInt(); val size = minOf(3600L * rate, 1_900_000_000L / frame) * frame // (a WAV file says its size in 32 bits)
        val head = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).put("RIFF".toByteArray()).putInt((36 + size).toInt()).put("WAVEfmt ".toByteArray())
            .putInt(16).putShort(1).putShort(4).putInt(rate).putInt(rate * frame).putShort(frame.toShort()).putShort(24).put("data".toByteArray()).putInt(size.toInt()).array()
        var at = from ?: 0L; val o = s.getOutputStream()
        o.write(("HTTP/1.1 ${if (from == null) "200 OK" else "206 Partial Content"}\r\nContent-Type: audio/wav\r\nAccept-Ranges: bytes\r\nConnection: close\r\nContent-Length: ${44 + size - at}\r\n" +
            (if (from == null) "" else "Content-Range: bytes $at-${43 + size}/${44 + size}\r\n") + "\r\n").toByteArray())
        if (at < 44) { o.write(head, at.toInt(), 44 - at.toInt()); at = 44 }
        val b = ByteArray(1 shl 16); while (at < most) { o.write(b); at += b.size }
        Thread.sleep(300) // (a reset also throws away what the player has not read yet)
    }
}
