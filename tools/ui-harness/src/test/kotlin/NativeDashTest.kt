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
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowSystemClock
import java.time.Duration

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
        App.forgetTabs()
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

    /** a link to another page of the same site: WebView says a new document began, 5 s after the last request of the one before */
    private fun next(w: WebView, url: String) {
        ShadowSystemClock.advanceBy(Duration.ofSeconds(5)); shadowOf(w).webViewClient.onPageStarted(w, url, null); ShadowLooper.idleMainLooper()
    }

    /** found by the release check on the CI emulator: the DASH page opened the HLS film of the page before it */
    @Test fun aPageGetsItsOwnFilmNotTheOneOfThePageBefore() {
        val (a, w) = page(); next(w, "https://films.example/watch/1")
        loaded(a, w, "https://cdn.films.example/1/master.m3u8"); loaded(a, w, "https://cdn.films.example/1/ar.vtt")
        next(w, "https://films.example/watch/2")
        loaded(a, w, "https://cdn.films.example/2/manifest.mpd"); loaded(a, w, "https://cdn.films.example/2/ar.vtt")
        App.call(a, "openNative", "blob:https://films.example/2", 0.0, 0.0)
        opened(a)!!.let { assertEquals("https://cdn.films.example/2/manifest.mpd", it.getStringExtra("url")); assertTrue(it.getBooleanExtra("dash", false)); assertEquals(listOf("https://cdn.films.example/2/ar.vtt"), it.getStringArrayListExtra("subs")) }
        // back on the first page, which loads the same playlist again
        App.set(a, "lastNativeAt", 0L); App.set(a, "nativeOpen", false)
        next(w, "https://films.example/watch/1"); loaded(a, w, "https://cdn.films.example/1/master.m3u8")
        App.call(a, "openNative", "blob:https://films.example/1", 0.0, 0.0)
        opened(a)!!.let { assertEquals("https://cdn.films.example/1/master.m3u8", it.getStringExtra("url")); assertEquals("subtitles of another film", emptyList<String>(), it.getStringArrayListExtra("subs")) }
    }

    /** the page before loaded the playlist and this one only plays it (from its own storage): the list still finds the film */
    @Test fun aPageThatLoadsNothingItselfGetsTheFilmOfThePageBefore() {
        val (a, w) = page(); next(w, "https://films.example/watch/1")
        loaded(a, w, "https://cdn.films.example/1/master.m3u8"); loaded(a, w, "https://cdn.films.example/1/ar.vtt")
        next(w, "https://films.example/play/1")
        App.call(a, "openNative", "blob:https://films.example/1", 0.0, 0.0)
        opened(a)!!.let { assertEquals("https://cdn.films.example/1/master.m3u8", it.getStringExtra("url")); assertEquals(listOf("https://cdn.films.example/1/ar.vtt"), it.getStringArrayListExtra("subs")) }
    }

    /** a request of the new page can reach the app a moment before WebView says that the page began */
    @Test fun aPlaylistAskedForAsThePageBeginsIsThePagesOwn() {
        val (a, w) = page(); next(w, "https://films.example/watch/1")
        loaded(a, w, "https://cdn.films.example/1/master.m3u8")
        ShadowSystemClock.advanceBy(Duration.ofSeconds(5)); loaded(a, w, "https://cdn.films.example/2/manifest.mpd")
        ShadowSystemClock.advanceBy(Duration.ofMillis(100)); shadowOf(w).webViewClient.onPageStarted(w, "https://films.example/watch/2", null); ShadowLooper.idleMainLooper()
        App.call(a, "openNative", "blob:https://films.example/2", 0.0, 0.0)
        assertEquals("https://cdn.films.example/2/manifest.mpd", opened(a)!!.getStringExtra("url"))
    }

    /** found by the release check (CI run 222): the screen's thread was busy, and WebView's word that the page began came after the page
     *  had asked for its film: the film counted as the page before's, and that page's own opened */
    @Test fun aPageKeepsItsFilmWhenWebViewSaysLateThatItBegan() {
        val (a, w) = page(); next(w, "https://films.example/watch/1")
        loaded(a, w, "https://cdn.films.example/1/master.m3u8"); loaded(a, w, "https://cdn.films.example/1/video.m3u8")
        ShadowSystemClock.advanceBy(Duration.ofSeconds(5))
        shadowOf(w).webViewClient.shouldInterceptRequest(w, App.req("https://films.example/watch/2")) // the page itself, then what it loads
        ShadowSystemClock.advanceBy(Duration.ofMillis(600)); loaded(a, w, "https://cdn.films.example/2/manifest.mpd")
        ShadowSystemClock.advanceBy(Duration.ofSeconds(4)); shadowOf(w).webViewClient.onPageStarted(w, "https://films.example/watch/2", null); ShadowLooper.idleMainLooper()
        App.call(a, "openNative", "blob:https://films.example/2", 0.0, 0.0)
        assertEquals("https://cdn.films.example/2/manifest.mpd", opened(a)?.getStringExtra("url"))
    }

    /** the same on the way to another site, whose first page empties the list: of the films of the site left behind only */
    @Test fun theFirstPageOfAnotherSiteKeepsItsFilmToo() {
        val (a, w) = page(); next(w, "https://films.example/watch/1"); loaded(a, w, "https://cdn.films.example/1/master.m3u8")
        ShadowSystemClock.advanceBy(Duration.ofSeconds(5))
        shadowOf(w).webViewClient.shouldInterceptRequest(w, App.req("https://other.example/play"))
        ShadowSystemClock.advanceBy(Duration.ofMillis(600)); loaded(a, w, "https://cdn.other.example/manifest.mpd"); loaded(a, w, "https://cdn.other.example/ar.vtt")
        ShadowSystemClock.advanceBy(Duration.ofSeconds(4)); shadowOf(w).webViewClient.onPageStarted(w, "https://other.example/play", null); ShadowLooper.idleMainLooper()
        assertEquals("the other site's film is forgotten", 1, (App.call(a, "mediaOf", w) as Collection<*>).size)
        App.call(a, "openNative", "blob:https://other.example/1", 0.0, 0.0)
        opened(a)!!.let { assertEquals("https://cdn.other.example/manifest.mpd", it.getStringExtra("url")); assertEquals(listOf("https://cdn.other.example/ar.vtt"), it.getStringArrayListExtra("subs")) }
    }
}
