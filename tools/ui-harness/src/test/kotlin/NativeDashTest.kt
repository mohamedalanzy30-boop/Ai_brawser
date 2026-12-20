import android.webkit.WebView
import com.aib.browser.MainActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File

/**
 * DASH (plan 4): a page that plays a DASH film (dash.js, Shaka: the video's source is a blob:) loads its .mpd manifest and then
 * pieces of the film. «AI ▶» opens the native player on the manifest, marked DASH, never on the last piece (pieces named .mp4
 * look like whole files). HLS and plain files are handed over as before. Playing DASH itself is checked on the CI emulator.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class NativeDashTest {
    private val app get() = RuntimeEnvironment.getApplication()

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).commit()
    }

    private fun page(): Pair<MainActivity, WebView> {
        val a = App.start(scripts = true).get(); val w = App.web(a)
        App.call(a, "load", "https://films.example/watch/1", w, true)
        return a to w
    }
    private fun loaded(a: MainActivity, w: WebView, url: String) = App.call(a, "noteMedia", w, App.req(url, main = false))
    private fun opened(a: MainActivity) = shadowOf(a).nextStartedActivityForResult?.intent

    @Test fun aDashPageOpensThePlayerOnItsManifest() {
        val (a, w) = page()
        loaded(a, w, "https://cdn.films.example/v/manifest.mpd?token=abc")
        for (n in 1..3) loaded(a, w, "https://cdn.films.example/v/video-$n.mp4") // pieces of the film, not whole files
        App.call(a, "openNative", "blob:https://films.example/7f3a", 0.0, 0.0)
        val i = opened(a)!!
        assertEquals("https://cdn.films.example/v/manifest.mpd?token=abc", i.getStringExtra("url"))
        assertTrue(i.getBooleanExtra("dash", false)); assertFalse(i.getBooleanExtra("hls", false))
        assertTrue((App.call(a, "logText") as String).contains("native player: DASH"))
    }

    @Test fun aManifestGivenAsTheVideosAddressIsDash() {
        val (a, _) = page()
        App.call(a, "openNative", "https://cdn.films.example/live/stream.MPD", 0.0, 0.0)
        val i = opened(a)!!
        assertTrue(i.getBooleanExtra("dash", false)); assertEquals("https://cdn.films.example/live/stream.MPD", i.getStringExtra("url"))
    }

    @Test fun hlsAndPlainFilesAreHandedOverAsBefore() {
        val (a, w) = page()
        loaded(a, w, "https://cdn.films.example/v/manifest.mpd")
        loaded(a, w, "https://cdn.films.example/h/master.m3u8")
        App.call(a, "openNative", "blob:https://films.example/1", 0.0, 0.0)
        opened(a)!!.let { assertEquals("https://cdn.films.example/h/master.m3u8", it.getStringExtra("url")); assertTrue(it.getBooleanExtra("hls", false)); assertFalse(it.getBooleanExtra("dash", false)) }
        // a whole file as the video's address: neither HLS nor DASH ("mpd" in its query changes nothing)
        App.set(a, "lastNativeAt", 0L); App.set(a, "nativeOpen", false)
        App.call(a, "openNative", "https://cdn.films.example/f/film.mp4?from=x.mpd", 0.0, 0.0)
        opened(a)!!.let { assertFalse(it.getBooleanExtra("dash", false)); assertFalse(it.getBooleanExtra("hls", false)) }
    }
}
