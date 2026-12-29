import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.drawable.BitmapDrawable
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.view.SurfaceView
import android.view.View
import android.view.ViewGroup
import com.aib.browser.PlayerActivity
import org.robolectric.Robolectric
import org.robolectric.RuntimeEnvironment
import org.robolectric.android.controller.ActivityController
import org.robolectric.shadows.MediaCodecInfoBuilder
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowMediaCodecList
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** The real PlayerActivity under Robolectric (shared by the tests here). */
object Player {
    const val MANIFEST = "../../android/app/src/main/AndroidManifest.xml"
    val repo = File(System.getProperty("repo"))
    val clip = File(repo, "android/app/src/main/assets/selftest/clip360.mp4")

    /** H.264 and AAC decoders for Media3 to find (Robolectric's decoder hands its input back as the picture) */
    fun decoders() {
        ShadowMediaCodecList.reset()
        for ((mime, name) in listOf(MediaFormat.MIMETYPE_VIDEO_AVC to "test.avc", MediaFormat.MIMETYPE_AUDIO_AAC to "test.aac")) {
            val video = mime.startsWith("video/")
            val f = MediaFormat().apply { setString(MediaFormat.KEY_MIME, mime); if (video) { setInteger(MediaFormat.KEY_WIDTH, 1920); setInteger(MediaFormat.KEY_HEIGHT, 1080) } }
            val caps = MediaCodecInfoBuilder.CodecCapabilitiesBuilder.newBuilder().setMediaFormat(f)
            val level = MediaCodecInfo.CodecProfileLevel().apply {
                profile = if (video) MediaCodecInfo.CodecProfileLevel.AVCProfileHigh else MediaCodecInfo.CodecProfileLevel.AACObjectLC
                level = if (video) MediaCodecInfo.CodecProfileLevel.AVCLevel52 else 0
            }
            caps.setProfileLevels(arrayOf(level))
            if (video) caps.setColorFormats(intArrayOf(MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface))
            ShadowMediaCodecList.addCodec(MediaCodecInfoBuilder.newBuilder().setName(name).setCapabilities(caps.build()).build())
        }
    }

    fun open(url: String = clip.toURI().toString(), extras: Intent.() -> Unit = {}): ActivityController<PlayerActivity> {
        val i = Intent(RuntimeEnvironment.getApplication(), PlayerActivity::class.java).putExtra("url", url).putExtra("title", "الرحلة الطويلة").putExtra("page", "https://films.example/watch/1").apply(extras)
        RuntimeEnvironment.getApplication().applicationInfo.let { it.flags = it.flags or android.content.pm.ApplicationInfo.FLAG_SUPPORTS_RTL } // (as in the manifest, which Robolectric does not read for this)
        return Robolectric.buildActivity(PlayerActivity::class.java, i).also { it.get().setTheme(android.R.style.Theme_DeviceDefault_NoActionBar); it.setup() }
    }
    @Suppress("UNCHECKED_CAST") fun <T> get(a: Any, n: String): T = a.javaClass.getDeclaredField(n).apply { isAccessible = true }.get(a) as T
    fun call(a: Any, n: String, vararg args: Any?): Any? = a.javaClass.declaredMethods.first { it.name == n && it.parameterCount == args.size }.apply { isAccessible = true }.invoke(a, *args)

    fun views(v: View): List<View> = listOf(v) + if (v is ViewGroup) (0 until v.childCount).flatMap { views(v.getChildAt(it)) } else emptyList()
    fun content(a: Activity): ViewGroup = a.findViewById(android.R.id.content)

    /** runs the main thread (and lets the player's own threads work) until [done] or [ms] real time */
    fun until(ms: Long = 20_000, done: () -> Boolean): Boolean {
        val end = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < end) { ShadowLooper.idleMainLooper(10, TimeUnit.MILLISECONDS); if (done()) return true; Thread.sleep(5) }
        return done()
    }

    /** a picture of the window over [film] (what the decoder's surface would show there), as the phone's GPU draws it */
    fun shot(a: Activity, name: String, film: Bitmap?, w: android.view.Window = a.window): Bitmap {
        val root = content(a).getChildAt(0) as ViewGroup
        views(root).filterIsInstance<SurfaceView>().forEach { it.visibility = View.GONE }
        root.background = film?.let { BitmapDrawable(a.resources, it) }
        ShadowLooper.idleMainLooper()
        val v = w.decorView; val b = Bitmap.createBitmap(v.width, v.height, Bitmap.Config.ARGB_8888)
        val t = android.os.HandlerThread("copy").apply { start() }; val done = CountDownLatch(1)
        android.view.PixelCopy.request(w, b, { done.countDown() }, android.os.Handler(t.looper))
        check(done.await(30, TimeUnit.SECONDS)) { "no picture" }
        val out = File(System.getProperty("shots")).apply { mkdirs() }
        File(out, "$name.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
        println("SHOT ${File(out, "$name.png")}"); t.quitSafely()
        return b
    }
    fun picture(f: File): Bitmap = BitmapFactory.decodeFile(f.path)
}
